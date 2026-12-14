# Apache Kafka (KRaft era, 3.x to 4.4) for a multi-metro edge cloud: operator reference

Researched 2026-11-25. Current Apache Kafka release is **4.4.0** (22 Oct 2026). 4.3.2 is the latest 4.3 bugfix. ZooKeeper was removed in 4.0, so every cluster below is KRaft.
- 4.4.0 announcement: https://kafka.apache.org/blog/2026/10/22/apache-kafka-4.4.0-release-announcement/
- 4.3.0: https://kafka.apache.org/blog/2026/05/22/apache-kafka-4.3.0-release-announcement/
- 4.2.0: https://kafka.apache.org/blog/2026/02/17/apache-kafka-4.2.0-release-announcement/
- 4.3.2 fixed "two potential data loss issues in tiered storage size-based retention and time index truncation": https://kafka.apache.org/blog/2026/10/23/apache-kafka-4.3.2-release-announcement/

Unless a line cites a source, it is my own inference and is marked **(inference)**. Datum-specific facts come from the sibling file `research/datum.md`.

---

## 0. TL;DR for the edge-cloud study

1. **Kafka is not "anycast-able".** After bootstrap, a client connects to the specific broker that leads each partition, using the address that broker advertises. An anycast VIP or an L7 HTTP ALB can't carry this traffic. On Datum, that means one NLB route per broker, or a Kafka-aware proxy (Kroxylicious, Envoy kafka_broker) that rewrites metadata. Kafka 4.4 (KIP-1242) now *detects* a connection that a load balancer routed to the wrong broker and forces a rebootstrap. It still doesn't make routing through a VIP work.
2. **`acks=all` waits for the whole ISR, not a quorum of it.** `min.insync.replicas` is only a floor. In a cluster stretched over three metros with RF=3, every write therefore pays the RTT to the *farthest* in-sync replica. A slow metro is dropped from the ISR only after `replica.lag.time.max.ms` (30 s).
3. **The defaults are tuned for a LAN.** Followers pin `SO_RCVBUF` at 64 KiB, consumers at 64 KiB and producers at 128 KiB `SO_SNDBUF`. Producers keep only 5 requests in flight per connection, with 16 KiB batches. At 30 to 80 ms RTT, these caps can bound per-connection throughput to a few MB/s **(inference, test it)**.
4. **KRaft controllers across metros:** use 3 or 5 voters, one per metro. Every metadata commit pays the RTT to a majority. The election and fetch timeouts are 1 s and 2 s, which is fine at 80 ms but sensitive to WAN jitter. Dynamic quorum (KIP-853) has been usable since 3.9, and you can upgrade a static quorum to it since 4.1.
5. **Consumer groups are capped at one consumer per partition. Share groups lift that cap.** Share groups (Queues for Kafka, KIP-932) are production-ready since **4.2**, and 4.4 adds DLQs. The new consumer protocol (KIP-848) is GA since 4.0, but it is *still opt-in on the client* (`group.protocol=consumer`). Its server-side assignors are **not yet rack-aware** (KAFKA-19387, In Progress).
6. **Diskless Kafka (KIP-1150) is accepted but not shipped.** Its target produce latency is about 500 ms at p50 and 1 to 2 s at p99, which is the price of using object storage. KIP-1176 was withdrawn, and KIP-1183 is still under discussion. Datum has no in-platform object store, so diskless is a poor fit here **(inference)**.

---

## 1. Data model

### Topics, partitions, replicas, leaders, ISR
- A topic has N partitions. Each partition is an ordered log with RF replicas. One replica is the **leader**, which serves produce requests and, by default, fetches. The **followers** pull from the leader using the Fetch protocol, the same one consumers use.
- **ISR** (in-sync replicas) are the replicas that are caught up. *"If a follower hasn't sent any fetch requests or hasn't consumed up to the leader's log end offset for at least this time, the leader will remove the follower from ISR. Default: 30000 (30 seconds)"* (`replica.lag.time.max.ms`). https://kafka.apache.org/44/configuration/broker-configs/
- `min.insync.replicas`: *"In the acks=all case, every in-sync replica must acknowledge a write for it to be considered successful. E.g., if a topic has replication.factor of 3 and the ISR set includes all three replicas, then all three replicas must acknowledge an acks=all write for it to succeed, even if min.insync.replicas happens to be less than 3."* (same page). **This is the most important multi-metro fact in this file.**
- The producer `acks` default is `all`, and `linger.ms` defaults to `5` in 4.x. https://kafka.apache.org/44/configuration/producer-configs/
- **Eligible Leader Replicas (KIP-966 part 1):** this feature is in 4.0 and *"enabled by default on new clusters starting 4.1."* Because of the strict min-ISR rule, *"the high watermark … can't advance if the size of the ISR is smaller than the min ISR"*, so some replicas outside the ISR are still safe leaders. Election order is: ISR, then unfenced ELR, then the last known leader. One gotcha: with ELR enabled, broker-level `min.insync.replicas` changes are not allowed, and *"If min.insync.replicas is updated for a topic, the ELR state will be cleaned."* https://kafka.apache.org/44/operations/eligible-leader-replicas/

### Sharding (producer partitioning)
- In the default partitioner, *"If no partition is specified but a key is present, choose a partition based on a hash of the key"* (murmur2 mod numPartitions). *"If no partition or key is present, choose the sticky partition that changes when the batch is full"*, as in KIP-480 and KIP-794. https://kafka.apache.org/44/configuration/producer-configs/ (`partitioner.class`)
- `partitioner.adaptive.partitioning.enable=true` (default): *"produce more messages to partitions hosted on faster brokers."* For keyless traffic, partitions led in a far or slow metro get less of it.
- `partitioner.ignore.keys=false` (default). `UniformStickyPartitioner` has been deprecated since 3.3 (https://kafka.apache.org/38/javadoc/org/apache/kafka/clients/producer/UniformStickyPartitioner.html).
- **New in 4.4: `partitioner.rack.aware` (KIP-1123, KAFKA-19193, fixed 4.4.0).** It defaults to `false`. For keyless records, *"If the client rack is specified and there are partition leaders in the same rack, select the next partition from those 'nearby' partitions."* https://cwiki.apache.org/confluence/display/KAFKA/KIP-1123:+Rack-aware+partitioning+for+Kafka+Producer. The KIP warns that *"if there are 2 producers in 2 (of 3 total) AZs … the third one [partition stays] empty."* This is relevant: it lets keyless producers write only to partitions whose leader is in their own metro.

### Partition count bounds parallelism
- *"the partition count impacts the maximum parallelism of your consumers"*, and *"if you have 20 partitions the full data set … will be handled by no more than 20 servers (not counting replicas)."* https://kafka.apache.org/44/operations/basic-kafka-operations/
- In a classic or KIP-848 consumer group, each partition goes to at most one member, so extra members sit idle. Share groups remove this limit (see section 2).

### Cost of repartitioning
- *"Kafka does not currently support reducing the number of partitions for a topic,"* and adding partitions means *"Kafka will not attempt to automatically redistribute existing data."* (basic-kafka-operations, above). Because the mapping is hash-mod-N, adding partitions moves most keys to a new partition. Per-key ordering then breaks across the boundary: old records sit in partition p and new ones in p′. The usual operator advice is to over-provision partitions up front, or to create a new topic and dual-write **(inference, standard practice)**.
- Moving replicas (reassignment) copies the full partition. The docs say *"Kafka will add the new server as a follower of the partition it is migrating and allow it to fully replicate the existing data."* They recommend throttles, and warn *"If the throttle is set too low … it is possible for replication to not make progress"* and that operators must remember to remove throttles with `--verify`. (same page)

### Max practical partitions under KRaft
- Confluent: *"a Kafka cluster running 2 million partitions, which is 10 times the maximum number of partitions for a cluster running ZooKeeper"*, with *"near-instantaneous controller failover."* Also: *"Kafka's scalability still primarily depends on adding nodes … the cluster-wide limit still defines the upper bounds."* https://docs.confluent.io/platform/current/kafka-metadata/kraft.html
- The old ZK-era guidance was 4,000 partitions per broker and 200,000 per cluster (KIP-578 motivation: https://cwiki.apache.org/confluence/spaces/KAFKA/pages/148641509/KIP-578+Add+configuration+to+limit+number+of+partitions). The per-broker limit is still about replica fetchers, open files and page cache, not metadata. Treat a few thousand partitions per broker as the practical limit for small edge VMs **(inference)**.

---

## 2. Consumer groups

### Rebalance protocols
| Protocol | Behaviour | Source |
|---|---|---|
| Classic **eager** (Range, RoundRobin, Sticky) | *"Stop-The-World Effect"*: every member revokes every partition on each rebalance | KIP-429 https://cwiki.apache.org/confluence/display/KAFKA/KIP-429%3A+Kafka+Consumer+Incremental+Rebalance+Protocol |
| Classic **cooperative-sticky** (KIP-429) | Incremental: only the partitions that move are revoked, over two rounds. The client still runs the assignor ("thick client"). | KIP-429 |
| **KIP-848 "consumer" protocol** | GA in 4.0. *"fully incremental design, which no longer relies on a global synchronization barrier."* Assignors run on the server. Heartbeat and session timeouts are set on the broker (`group.consumer.heartbeat.interval.ms`, `group.consumer.session.timeout.ms`). Assignors are `uniform` (default) and `range`. | https://kafka.apache.org/44/operations/consumer-rebalance-protocol/ |

- KIP-848 motivation: *"a single misbehaving consumer can take down or disturb the whole group because a rebalance of the whole group is required whenever a consumer joins, leaves or fails."* https://cwiki.apache.org/confluence/display/KAFKA/KIP-848%3A+The+Next+Generation+of+the+Consumer+Rebalance+Protocol
- **Client opt-in is still required.** The consumer `group.protocol` default is `classic` (https://kafka.apache.org/44/configuration/consumer-configs/). The timeline in KIP-1274 is that the KafkaConsumer defaults to the new protocol in **5.0** and supports only the new protocol in **6.0** (consumer-rebalance-protocol page). 4.3 already logs a warning when a consumer uses the classic protocol (KIP-1274 Phase 1, 4.3 announcement).
- **Limitations that matter for multi-metro:** *"Client-side assignors are not supported"* (KAFKA-18327, Open). *"Rack-aware assignment strategies are not fully supported yet (work is in progress, see KAFKA-19387)"* (KAFKA-19387, "Support rack awareness in Range and Uniform assignors", **In Progress** as of today). In other words, switching to KIP-848 today can *lose* KIP-881 locality.
- Online migration is supported: *"When the first consumer using the new Consumer rebalance protocol joins the group, the group is converted from Classic to Consumer"*, but *"only … when the classic group uses an assignor that does not embed custom metadata."*
- 4.3 added KIP-1251 (assignment epochs, *"avoid unnecessary fencing"*) and KIP-1263 (assignment batching). 4.2 made the Streams rebalance protocol (KIP-1071) GA with a limited feature set.

### Static membership (KIP-345)
- `group.instance.id`: *"the consumer is treated as a static member … This can be used in combination with a larger session timeout to avoid group rebalances caused by transient unavailability."* https://kafka.apache.org/43/configuration/consumer-configs/
- Motivation: *"rebalance is the major performance killer with large state application scaling."* https://cwiki.apache.org/confluence/display/KAFKA/KIP-345%3A+Introduce+static+membership+protocol+to+reduce+consumer+rebalances
- The trade-off is that a crashed static member's partitions stay unowned for the full session timeout (https://www.conduktor.io/kafka/consumer-incremental-rebalance-and-static-group-membership).

### Share groups / Queues for Kafka (KIP-932)
- **Status:** early access in 4.0, preview in 4.1, **production-ready in 4.2** (*"Queues for Kafka (KIP-932) is production-ready in Apache Kafka 4.2"*: https://kafka.apache.org/42/getting-started/upgrade/). 4.3 added KIP-1240 group configs. **4.4 added DLQs (KIP-1191)**. DLQs need `share.version=2` and are configured with `errors.deadletterqueue.topic.name` and related settings. 4.4 also added KIP-1323, which initialises share-group offsets from a consumer group's committed offsets so you can migrate a group.
- **How it changes the readers > partitions limit:** *"The number of consumers in a share group can exceed the number of partitions in a topic."* Records are acknowledged one at a time, with delivery counts. https://cwiki.apache.org/confluence/spaces/KAFKA/pages/255070434/KIP-932+Queues+for+Kafka
- **What you give up:** ordering. *"The records in a share-partition can be delivered out of order to a consumer, in particular when redeliveries occur."* The delivery-attempt limit defaults to 5, after which a record is archived (or sent to the DLQ in 4.4). The acquisition lock lasts 30 s by default, and 4.2 added a `RENEW` ack type (KIP-1222) to extend it. **Per-partition concurrency is still bounded:** `group.share.partition.max.record.locks` (*"Default 2000, minimum 100, maximum 10000"*) caps the in-flight records in each share-partition, so a 1-partition topic can't feed unlimited consumers. Delivery counts *"are only maintained approximately"*. (KIP-932)
- In a multi-metro setup, share consumers in every metro still fetch from the partition leader. Share-fetch from a follower isn't in the KIP. A "queue" therefore has a single metro of truth per partition, and remote consumers pay the WAN RTT on every fetch and every acknowledgement **(inference from KIP design: the share-partition state lives at the leader)**.

---

## 3. Multi-region

### Three architectures
| Option | What it is | RPO/RTO | Key costs and opinions |
|---|---|---|---|
| **Stretched cluster** | One cluster with brokers and KRaft voters across 3 sites | RPO=0, RTO≈0 | Confluent: use it *"when … three data centers are connected by a low latency (sub-100ms) and stable (very tight p99s) network"*, and *"Do not use a stretched cluster when data centers are far apart (for example, in distant geographic regions) or when network performance is poor or unknown."* https://docs.confluent.io/platform/current/multi-dc-deployments/multi-region-architectures.html. It needs at least 3 sites because of the quorum (Cloudera: *"A stretch cluster requires at least three DCs to function properly"*: https://docs.cloudera.com/runtime/latest/kafka-overview/topics/kafka-overview-stretch-overview.html). A 2.5-DC variant puts only controllers in the third site. |
| **MirrorMaker 2** (Apache, Connect-based) | Asynchronous replication between independent clusters | RPO>0 | Offsets differ between clusters, so it needs offset translation through offset-syncs and checkpoints. Apache's guidance is *"Consume from Remote, Produce to Local"*, because *"Kafka producers typically struggle more with unreliable or high-latency network connections than Kafka consumers."* https://kafka.apache.org/44/operations/geo-replication-cross-cluster-data-mirroring/. Talk title: "MirrorMaker 2's offset translation isn't exactly-once" (https://current.confluent.io/2024-sessions/mirrormaker-2s-offset-translation-isnt-exactly-once-and-thats-okay). 4.3 added batch `RemoteClusterUtils.translateOffsets()` (KIP-1239). |
| **Cluster Linking** (Confluent, proprietary) | Broker-to-broker, *"byte-for-byte, offset-preserving copy"* into read-only mirror topics | RPO>0 | Removes offset translation. https://docs.confluent.io/platform/current/multi-dc-deployments/cluster-linking/index.html. Not in Apache Kafka. |
| Confluent **MRC / observers** (proprietary) | Asynchronous "observer" replicas outside the ISR. They can be auto-promoted. | Per topic | *"An observer … replicates data from the leader without joining the in-sync replicas (ISR) by default."* https://docs.confluent.io/platform/current/multi-dc-deployments/multi-region.html. Apache Kafka has **no equivalent**. Every replica is a full ISR candidate. |

- Operator story: a London to Frankfurt (about 15 ms) stretch cluster saw split-brain and "brain-dead" controller states during a WAN disruption (ZK era): *"poses a high risk of service unavailability during WAN disruptions, often leading to split-brain or brain-dead scenarios."* Also: *"an uneven data load on a single node can cause a stretch cluster failure."* https://www.infoq.com/articles/apache-kafka-stretch-cluster-failures/

### Rack awareness: exact configs
| Where | Config | Effect | Source |
|---|---|---|---|
| broker | `broker.rack=<metro>` (e.g. `dfw`) | *"used in rack aware replication assignment for fault tolerance"*. Replicas are spread across racks when topics are created. | broker-configs |
| broker | `replica.selector.class=org.apache.kafka.common.replica.RackAwareReplicaSelector` | Default `null`, which means the leader. With this class, consumers fetch from a same-rack replica (KIP-392, since 2.4). | broker-configs; KIP-392 https://cwiki.apache.org/confluence/display/KAFKA/KIP-392:+Allow+consumers+to+fetch+from+closest+replica |
| consumer | `client.rack=<metro>` | Matches `broker.rack`. Drives KIP-392 follower fetch and KIP-881 assignment. | consumer-configs |
| producer (4.4+) | `client.rack=<metro>` + `partitioner.rack.aware=true` | Keyless records go to partitions led in the same rack (KIP-1123) | producer-configs |
| classic consumer | `partition.assignment.strategy=…RangeAssignor` or `CooperativeStickyAssignor` | Rack-aware when `client.rack` is set (KIP-881, 3.5). *"The built-in assignors will prioritize balancing partitions over improving locality."* | https://cwiki.apache.org/confluence/display/KAFKA/KIP-881:+Rack-aware+Partition+Assignment+for+Kafka+Consumers |
| KIP-848 consumer | n/a | **Not rack-aware yet** (KAFKA-19387) | consumer-rebalance-protocol |

- **Follower fetch latency penalty:** *"Due to this propagation delay [of the high watermark], follower fetching may have higher latency"* (KIP-392). Put plainly: *"Because the high watermark needs an extra request to propagate from the leader to the follower, it artificially throttles when the follower can 'reveal' the record."* https://blog.2minutestreaming.com/p/kafka-kip-392-follower-fetching. Out-of-range errors from a follower *"cannot be taken as definitive."* So follower fetch trades end-to-end latency for WAN bytes saved.
- A related KRaft fix, KIP-1166 (released 4.1), removed up to 500 ms of HWM-propagation delay in the *metadata* log: *"admin operations can take up to 500 milliseconds … to show up in other clients."* https://cwiki.apache.org/confluence/spaces/KAFKA/pages/352618936/KIP-1166+Improve+high-watermark+replication

### acks=all + min.insync.replicas over a WAN
- The produce latency for `acks=all` is roughly the producer-to-leader RTT plus about 1 RTT from the leader to the **slowest ISR follower**. The follower's parked long-poll fetch returns the data, and its next fetch confirms the offset, which advances the high watermark **(inference from the replication protocol)**. With RF=3 in DFW, IAD and SJC led from DFW, that means waiting on max(DFW→IAD, DFW→SJC) and not the median. min.insync=2 does **not** make it a 2-of-3 quorum. It only sets the floor for rejecting writes (`NotEnoughReplicas`).
- A follower in a degraded metro keeps adding latency for up to 30 s (`replica.lag.time.max.ms`) before the leader drops it from the ISR. On a jittery WAN, the ISR shrinks and expands repeatedly ("ISR flapping") **(inference; widely observed)**.
- `replica.fetch.wait.max.ms` is 500 ms, the follower's long-poll ceiling. `num.replica.fetchers` is 1 per source broker: *"Increasing this value can increase the degree of I/O parallelism."* (broker-configs)

### KRaft controller quorum placement
- *"A Kafka admin will typically select 3 or 5 servers for this role … With 3 controllers, the cluster can tolerate 1 controller failure; with 5 controllers … 2."* https://kafka.apache.org/44/operations/kraft/
- **Dynamic quorum (KIP-853):** *"allow the user to dynamically change the set of voters … storing the set of voters and their known endpoints in the log instead of the controller.quorum.voters properties."* https://cwiki.apache.org/confluence/display/KAFKA/KIP-853:+KRaft+Controller+Membership+Changes. The docs say: *"Dynamic controller cluster was added in kraft.version=1 or release-version 4.1"*, and *"The recommended method for creating a new KRaft controller cluster is to bootstrap it with one voter and dynamically add the rest."* Configure it with `controller.quorum.bootstrap.servers` (an "essential" config in 4.4). Related: 4.2 added KIP-1186 (`AckWhenCommitted` for auto-join), and 4.4 added KIP-1312 (`kafka-metadata-quorum.sh remove-controller --unregister`, `kafka-cluster.sh unregister-controller`).
- WAN-sensitive defaults: `controller.quorum.election.timeout.ms=1000`, `controller.quorum.fetch.timeout.ms=2000`, `broker.heartbeat.interval.ms=2000`, `broker.session.timeout.ms=9000` (broker-configs). At 80 ms RTT these leave headroom, but a 1 to 2 s WAN brownout causes controller re-elections and broker fencing **(inference)**.
- Placement: one voter per metro, never two in one metro with 3 voters. Metadata commit latency is the RTT to the nearest *other* voter (majority = 2 of 3) **(inference from Raft)**.

---

## 4. Networking

### Why clients must reach every broker
- `advertised.listeners`: *"Specifies the listener addresses that the Kafka brokers will advertise to clients and other brokers … In IaaS environments, this may need to be different from the interface to which the broker binds."* https://kafka.apache.org/44/configuration/broker-configs/
- Flow: bootstrap → Metadata response (the advertised host:port of every broker plus the partition→leader map) → direct connections to leaders. *"What often goes wrong is that the broker is misconfigured and returns an address (the advertised.listener) on which the client cannot correctly connect."* https://www.confluent.io/blog/kafka-client-cannot-connect-to-broker-on-aws-on-docker-etc/ and https://www.confluent.io/blog/kafka-listeners-explained/
- **An LB or anycast VIP works only for bootstrap.** For produce and fetch, the client must land on *that specific* broker. A VIP that spreads connections hits the wrong broker and gets `NOT_LEADER_OR_FOLLOWER`. Through anycast, a "broker" address may also resolve to a different PoP's backend. The Kafka protocol is binary TCP, so an L7 HTTP ALB can't carry it at all **(inference)**.
- **KIP-1242 (4.4, KAFKA-20246 Resolved):** ApiVersions v5 carries ClusterId and NodeId. If they don't match, *"the request fails and the error code REBOOTSTRAP_REQUIRED is returned."* The motivation is that *"a client may unwittingly use stale information to connect to a particular broker, only to connect to a different broker without realising … the only way to recover … is to restart the client."* https://cwiki.apache.org/confluence/spaces/KAFKA/pages/399278683/KIP-1242+Detection+and+handling+of+misrouted+connections. This makes misrouting through a VIP or anycast *fail loudly* instead of silently.
- KIP-909 (4.4): `bootstrap.resolve.timeout.ms` enables asynchronous bootstrap DNS resolution, which is useful when bootstrap is a DNS name that isn't up yet.

### Patterns for exposing Kafka through load balancers
| Pattern | How | Notes |
|---|---|---|
| **One LB per broker + bootstrap LB** | Each broker advertises its own LB address | Strimzi: *"a separate load balancer instance for each Kafka broker plus the additional one for the bootstrap service."* https://strimzi.io/blog/2020/01/02/using-strimzi-with-amazon-nlb-loadbalancers/. On Datum, NLB routes serve one backend each, so you need one route per broker (datum.md). |
| **Port per broker on one LB** | Brokers advertise `lb:9093`, `lb:9094`, … | Kroxylicious calls this "Port Identifies Node" |
| **SNI routing** | TLS is required. Each broker advertises `broker-N.domain:443` and the proxy routes by SNI. | Kroxylicious: *"unique broker hostnames are used to know where to route the traffic … As this scheme relies on SNI … TLS connections are required."* https://kroxylicious.io/documentation/0.15.0/html/kroxylicious-proxy/. The LB must pass TLS through unchanged: *"The load balancer has to preserve SNI."* https://www.conduktor.io/blog/kafka-proxy-sni-routing-vs-port-routing |
| **Envoy kafka_broker filter** | Rewrites the addresses in Metadata responses to Envoy listeners | *"rewrite rules so the addresses advertised by the Kafka brokers can be changed to the Envoy listener addresses"*. It is still **experimental**. https://www.envoyproxy.io/docs/envoy/latest/configuration/listeners/network_filters/kafka_broker_filter |
| **Envoy kafka_mesh filter** | A facade that routes by topic prefix to several clusters | **Experimental**. The sample config uses an embedded librdkafka producer with `acks: "1"`. https://www.envoyproxy.io/docs/envoy/latest/configuration/listeners/network_filters/kafka_mesh_filter |
| **Kroxylicious** | L7 Kafka proxy with virtual clusters and filters (encryption, multi-tenancy) | Same per-node addressing requirement, solved by port or SNI |
| **HTTP bridge** (Strimzi Kafka Bridge / Confluent REST Proxy) | HTTP in, Kafka out | The only way to put Kafka behind an **anycast HTTP ALB**. It loses consumer-group semantics or makes them sticky **(inference)**. |

### IPv6-only
- The core works: the host:port parser accepts brackets (`HOST_PORT_PATTERN` in `clients/.../Utils.java`, `\[?([0-9a-zA-Z\-%._:]*)]?:([0-9]+)`). `kafka-run-class.sh` does not force `preferIPv4Stack` (checked in apache/kafka trunk). Use `listeners=PLAINTEXT://[::]:9092` and bracketed addresses, or DNS names, in `advertised.listeners` and `controller.quorum.bootstrap.servers`.
- Historical bugs: KAFKA-1123 (IPv6 address parsing), KAFKA-3930 (`:` in JMX object names), and KAFKA-6444 (clients not trying IPv6). KAFKA-13299 (fixed 3.6) allows IPv4 and IPv6 listeners on the same port. KAFKA-18281 (fixed 3.9.1/4.0) fixed over-strict validation of non-advertised controller listeners. https://issues.apache.org/jira/browse/KAFKA-13299 , https://issues.apache.org/jira/browse/KAFKA-18281
- Datum-specific (from datum.md): there is no IPv4 in the VPC, apps must bind `::` (because `0.0.0.0` is unreachable), and the MTU is 1440. Many Docker images and Helm charts default to `0.0.0.0` listeners, which silently breaks on Datum **(inference)**. Third-party clients (librdkafka, kafka-go, etc.) have their own IPv6 quirks. Test each language.

---

## 5. Tiered storage and diskless Kafka

### Tiered storage (KIP-405, GA in 3.9)
- Old segments move to remote storage, and only `local.retention.*` stays on disk. KIP motivation: *"a node failure is a common occurrence, with a lot of time spent in recovery."* https://cwiki.apache.org/confluence/display/KAFKA/KIP-405%3A+Kafka+Tiered+Storage
- **The broker is still not stateless.** The active segment and the recent local segments are replicated broker-to-broker. Leaders, ISR and acks are unchanged. What tiering changes is how much data a new or replacement broker must copy.
- **KIP-1023 (4.3): `follower.fetch.last.tiered.offset.enable`** (default false). A new follower bootstraps from the last tiered offset: *"the amount of data the follower needs to replicate from the leader can be as low as 10-15% … the time for the new follower to join the ISR list is also 10-15%."* The catch is that such a follower, if it becomes leader, must read older segments from remote storage. https://cwiki.apache.org/confluence/display/KAFKA/KIP-1023%3A+Follower+fetch+from+tiered+offset
- 4.4 added KIP-1241 delayed upload (`remote.copy.lag.bytes/ms`) to reduce data stored twice. 4.3 added KIP-1235 (min ISR 2 for `__remote_log_metadata`).
- Limitations: *"No support for compacted topics"*. Disabling tiered storage per topic is required before disabling it on the broker. https://kafka.apache.org/44/operations/tiered-storage/
- Apache ships no RemoteStorageManager for S3 or GCS (you use a plugin such as Aiven's) **(inference; known ecosystem state, not re-verified)**.

### Diskless proposals (status as of 2026-11-25)
| KIP | Idea | Status |
|---|---|---|
| **KIP-1150 Diskless Topics** | *"Data in diskless topics is durably stored solely in object storage … no broker is uniquely considered the leader of a partition."* Producers write to *any* broker. A Batch Coordinator assigns offsets. | **Accepted**, but only as a high-level design. *"This KIP will not require any changes to the codebase."* JIRA KAFKA-19161 is **Open** with no fix version. https://cwiki.apache.org/confluence/spaces/KAFKA/pages/345377898/KIP-1150+Diskless+Topics |
| KIP-1163 Diskless Core, KIP-1164 Batch Coordinator, KIP-1181 metadata rack awareness | Implementation sub-KIPs | KIP-1163 **Under Discussion** |
| **KIP-1176** Tiered storage for the active segment (Slack) | Replicate through "fast object storage" (S3 Express One Zone) | **Withdrawn** |
| **KIP-1183** Unified Shared Storage (AutoMQ) | A pluggable log layer for shared storage | **Under Discussion** |

- KIP-1150 target latency: *"Buffering: up to 250ms or 8MiB … Upload … P99 ~200-400ms, P50 ~100ms … aiming for a Produce request latency of P50 ~500ms P99 ~1-2 sec."* Diskless topics *"will not immediately support compaction … transactional writes."* (Luke Chen's comparison page: https://cwiki.apache.org/confluence/display/KAFKA/The+Path+Forward+for+Saving+Cross-AZ+Replication+Costs+KIPs, which also lists the concern that there is *"no design for supporting APIs like transactions and queues."*)
- Aiven already ships KIP-1150-style diskless topics in its BYOC product (https://aiven.io/blog/diskless-kafka-is-the-tide-and-its-rising), before it lands in Apache.

### Object-store Kafka-compatible systems
| System | Latency claims | Multi-AZ/region model | Source |
|---|---|---|---|
| WarpStream | Default p99 produce about 400 ms. With S3 Express One Zone, *"P99 Produce latency of 169ms and a median … 105ms"*. Their docs claim p99 under 100 ms with "lightning topics". | Stateless agents. *"70-90% of the cost of the workload is just inter-zone bandwidth fees"* (vendor claim). Multi-region RPO=0 by writing *"to multiple object storage buckets across more than one region"*. | https://www.warpstream.com/blog/the-art-of-being-lazy-log-lower-latency-and-higher-availability-with-delayed-sequencing , https://www.warpstream.com/blog/warpstream-s3-express-one-zone-benchmark-and-total-cost-of-ownership , https://www.warpstream.com/blog/kafka-is-dead-long-live-kafka , https://www.warpstream.com/multi-region-clusters |
| AutoMQ | "Single-digit ms" with an EBS WAL (commercial). *"AutoMQ Open Source supports only S3-compatible storage services as WAL storage options."* | Still has partition leaders. A rack-aware router hands clients in each AZ a same-AZ "leader". Cross-AZ visibility waits on about a 1 s commit interval (issue #2642). | https://docs.automq.com/automq/architecture/overview , https://github.com/AutoMQ/automq/issues/2642 |
| Bufstream | *"median latency is 260 ms, and p99 latency is 500 ms"* | Multi-region active-active on GCP dual-region buckets and Spanner | https://webflow.buf.build/blog/bufstream-kafka-lower-cost , https://webflow.buf.build/blog/bufstream-multi-region |

**Effect on the "leader" concept:** in classic Kafka, the leader orders writes and is a single per-partition point of the WAN. In WarpStream, Bufstream and KIP-1150, a metadata sequencer or coordinator orders writes, and any broker can accept a produce. That moves the WAN cost from data replication to a metadata round trip plus object-store durability. Multi-region RPO=0 then depends on how the object store replicates (dual-region buckets, quorum writes) **(inference)**. On Datum, object storage is external and reached through NAT64 or NAT66 egress (datum.md), so every produce would pay internet egress to a third-party store. Classic disk-based Kafka fits better **(inference)**.

---

## 6. Operator pain points

1. **Rebalancing storms.** A consumer that exceeds `max.poll.interval.ms` is evicted, which triggers a rebalance, which slows everyone else, and so on. With eager assignors the whole group stops. https://www.netdata.cloud/guides/kafka/kafka-consumer-rebalance-storm/ , https://www.conduktor.io/glossary/kafka-consumer-rebalancing. Fixes: cooperative-sticky, static membership, KIP-848. Over a WAN, a classic group's JoinGroup/SyncGroup round trips go to a single coordinator broker in one metro, so remote members pay several RTTs per rebalance **(inference)**.
2. **Under-replicated partitions and ISR flapping.** The standard alert is the `UnderReplicatedPartitions` metric. Causes are slow disks, GC, network, or one hot broker. *"an uneven data load on a single node can cause a stretch cluster failure"* (InfoQ, above).
3. **Partition reassignment cost.** Every move is a full copy, and the throttle has to be set by hand (too low and it never finishes, forgotten and it throttles normal replication). That is why Cruise Control exists: *"the first of its kind to fully automate the dynamic workload rebalance and self-healing of a Kafka cluster."* https://github.com/linkedin/cruise-control. 4.3 added KIP-1066, which cordons brokers and log dirs during scale-down. Over a WAN, cross-metro moves are bounded by the per-fetcher window (see section 7).
4. **Cross-AZ/region traffic cost.** A producer to leader to 2 followers in other zones, plus consumers in other zones, adds up to 2 or 3 crossings per byte. *"A Kafka in the cloud doing 30MB/s costs more than $110,000 a year"* and *"KIP-392 can basically eliminate ALL of the consumer networking costs"* (vendor and blog claims: https://blog.2minutestreaming.com/p/kafka-kip-392-follower-fetching). This is the main reason diskless designs exist.
5. **Consumer lag.** Monitor it with `kafka-consumer-groups.sh --describe`. Share groups got lag metrics in 4.2 (KIP-1226). With follower fetching, lag measured against the leader's log end offset over-reports, because a follower-fetching consumer is always at least one HWM propagation behind **(inference)**.
6. **Unclean leader election.** It defaults to `false`. Enabling it trades data loss for availability: *"Data loss takes place when the new leader replica chosen during the recovery election has a lower offset than the high water mark."* In KRaft, a dynamic enable waits for a periodic thread (*"default is 5 minutes"*) unless you run `kafka-leader-election.sh --election-type unclean`. KIP-1275 proposes a new unclean-recovery CLI. https://cwiki.apache.org/confluence/spaces/KAFKA/pages/406619740/KIP-1275+New+command+line+tool+for+unclean+recovery , https://docs.confluent.io/platform/current/installation/configuration/topic-configs.html. ELR (on by default since 4.1) reduces how often you need it.
7. **ZK to KRaft migration bugs.** These still appear on the 3.9.x line. Examples: KAFKA-21062 (Blocker, *"Potential data loss during KRaft migration due to a lost ZooKeeper acknowledgement"*, fixed 3.9.3), KAFKA-20488 (Blocker, rollback causes offline partitions, fixed 3.9.3), and KAFKA-18871 (Critical, *"KRaft migration rollback causes downtime"*, **Open**). KAFKA-17146 (stuck in pre-migration) and KAFKA-21022 (broker crash, missing topic ID) are also Open. Migration requires 3.9.x because 4.0 removed the migration code (KAFKA-18136). Greenfield KRaft clusters avoid all of this. Search: https://issues.apache.org/jira/browse/KAFKA-21062
8. **Upgrade trap in 4.4:** *"a broker must now be the same version as, or newer than, the kafka-storage tool that formatted its directory"* (KIP-1170). Pin tool versions in images.

---

## 7. Throughput vs consistency with brokers 30 to 80 ms apart

Notation: RTT_far is the RTT from the leader's metro to the farthest in-sync replica. RTT_p is from the producer to the leader, and RTT_c from the consumer to the replica it reads from.

| Knob | Consistency / durability effect | Latency / throughput effect across metros |
|---|---|---|
| **RF** (replicas in N metros) | Survives N−1 metro losses (with ISR intact) | Each extra metro adds WAN replication bytes. With acks=all, the latency is the max over replicas, so adding a far metro raises latency for **every** write. |
| **acks=all** | No loss of acknowledged writes while any ISR member survives | Produce ≈ RTT_p + ~RTT_far + batching. Example: a DFW leader with IAD and SJC followers ≈ 35 to 40 ms, plus 30 to 40 ms if the producer is remote **(estimate)**. |
| **acks=1** | Leader loss before replication loses acknowledged data. A metro partition plus unclean election can lose more. | Produce ≈ RTT_p. Throughput is limited only by producer pipelining. |
| **min.insync.replicas** | Floor for accepting writes. With RF=3 and min.insync=2, you can lose one metro and keep writing. | It does **not** lower latency (the whole ISR is still awaited) until the slow replica is dropped after 30 s. Lowering `replica.lag.time.max.ms` drops a slow metro sooner, but causes more ISR churn on a jittery WAN. |
| **Partitions** | Ordering only within a partition | More partitions give more parallel in-flight batches and more parallel fetcher work. That is the main way to beat per-connection BDP limits on a WAN. The cost is more metadata, more files and more leader-election work. |
| **Leader placement** (`kafka-leader-election`, preferred replica order, `auto.leader.rebalance.enable=true` by default) | None | Put leaders in the producer's metro to remove RTT_p. Auto leader rebalance moves leaders back to the "preferred" replica, which may be remote **(inference)**. |
| **Follower fetch** (`client.rack` + RackAwareReplicaSelector) | Reads only committed data (HW), same as from the leader | Saves WAN bytes and fetch RTT for consumers. End-to-end latency *rises* by about one leader→follower HW propagation (≈0.5 to 1 × RTT). |
| **Consumer count** | n/a | Capped at the partition count in consumer groups. Share groups allow more, at the cost of ordering. Remote consumers pay WAN for fetches and acks. |
| **Producer pipelining** (`max.in.flight.requests.per.connection=5`, `batch.size=16384`, `linger.ms=5`) | Idempotence keeps ordering with up to 5 in flight | Per-partition ceiling ≈ 5 × batch.size / RTT_p ≈ 5×16 KiB/60 ms ≈ **1.3 MB/s** with defaults **(inference)**. Raise `batch.size` and `linger.ms`. |
| **Socket buffers** (follower `replica.socket.receive.buffer.bytes=65536`, consumer `receive.buffer.bytes=65536`, producer `send.buffer.bytes=131072`; `-1` means OS default) | n/a | An explicit SO_RCVBUF/SO_SNDBUF disables Linux autotuning. The window is then about 64 to 128 KiB, so ≈ **1 to 2 MB/s per connection at 60 ms** **(inference, test it)**. Set these to `-1` or several MB for WAN links. `num.replica.fetchers=1` per source broker also serialises replication. |

Rule of thumb **(inference)**: a stretched Kafka cluster across 30 to 80 ms metros gives RPO=0 and produce p99 of roughly 1.5 to 2 × the worst RTT. The defaults leave per-connection throughput far below link capacity. For latency-sensitive local pub/sub with global fan-out, the usual answer is a **cluster per metro plus asynchronous MM2**, with RPO>0 and offset translation pain.

---

## Hypotheses worth testing on a multi-metro edge cloud

Setup: 3 brokers plus 3 KRaft voters, one each in DFW, IAD and SJC (add FRA/SIN later), on the IPv6-only gVPC. Kafka 4.4.0. Use `kafka-producer-perf-test` (with KIP-1299 key distribution and KIP-1052 warmup) and the `EndToEndLatency` tool (KIP-1172).

1. **acks=all latency follows the farthest ISR member, not min.insync.** Use RF=3 across DFW/IAD/SJC with min.insync=2 and the leader in DFW. *Expect* produce p50 ≈ max(RTT DFW→IAD, DFW→SJC) plus a few ms. Moving the SJC replica to SIN should raise p50 by about the RTT difference, even though min.insync=2 is already met by IAD. Use `tc netem` to add 500 ms on one follower. *Expect* produce latency to jump for about 30 s, then recover once the ISR shrinks.
2. **LAN-tuned socket buffers cap WAN throughput.** Measure single-partition cross-metro replication and produce throughput with the defaults, then with `replica.socket.receive.buffer.bytes=-1`, `socket.receive.buffer.bytes=-1`, producer `send.buffer.bytes=-1`, and `batch.size=1MB, linger.ms=20`. *Expect* the default to plateau at about 1 to 3 MB/s per partition at 60 ms (at the 1440 MTU), and the tuned setting to improve it by 5 to 20 times. If both plateau at the same level, the gVPC/SRv6 path is the limit, not Kafka.
3. **Follower fetching cuts WAN bytes but adds end-to-end latency.** Put consumers in IAD with `client.rack=iad` and a DFW leader. Compare `replica.selector.class` unset against RackAwareReplicaSelector. *Expect* cross-metro consumer bytes to drop to about 0 and end-to-end p50 to rise by about 0.5 to 1 × RTT(DFW→IAD). Also run with `group.protocol=consumer` (KIP-848). *Expect* KIP-881 locality to be lost (KAFKA-19387): some partitions assigned to consumers in other racks.
4. **The anycast ALB, and any non-Kafka-aware VIP, works only as an HTTP bridge.** Try to point `bootstrap.servers` at the ALB hostname. *Expect* failure, because the ALB is HTTP-only. Next, put all brokers behind one NLB route. *Expect* `NOT_LEADER_OR_FOLLOWER` errors, and with 4.4 clients, `REBOOTSTRAP_REQUIRED` from KIP-1242. Then run one NLB per broker with matching `advertised.listeners` (a per-location IPv6 hostname). *Expect* this to work, at the cost of N NLBs and no cross-location failover. As a separate experiment, try Kroxylicious with SNI behind a TCP passthrough NLB, so that one IP serves all brokers.
5. **Controller quorum over a WAN tolerates RTT but not brownouts.** Use 3 voters in 3 metros with the default 1 s election and 2 s fetch timeouts. Inject 1.5 s of packet loss bursts between two metros. *Expect* leader re-elections (watch the metadata quorum `current-leader` changes) and possibly broker fencing (`broker.session.timeout.ms=9000`). Also time a dynamic `add-controller`/`remove-controller` (KIP-853) to replace a metro's voter. *Expect* it to finish without downtime in seconds.
6. **IPv6-only footguns.** Deploy stock container images with default configs. *Expect* failures where listeners bind `0.0.0.0` or advertise an IPv4 or unbracketed v6 address. Test the Java, librdkafka (Python/Go) and franz-go clients against `[fdxx::]` literals and private DNS names. Record which clients need `client.dns.lookup` or `broker.address.family=v6` (librdkafka) settings.
7. **Share groups make readers > partitions possible, but WAN acks bound throughput.** Use a 3-partition topic led in DFW with 30 share consumers spread over 3 metros. *Expect* every consumer to receive work, unlike a consumer group (where only 3 would be active). Remote consumers should see throughput roughly proportional to `max.record.locks / RTT`, with redelivery and out-of-order delivery after you kill a consumer. Try a DLQ with `share.version=2`.
8. **Adding a broker in a new metro is bounded by WAN catch-up, and tiered storage would help but needs an object store.** Add an FRA broker and reassign 10 GB of partitions to it with and without a throttle. *Expect* the reassignment time ≈ data / (per-fetcher WAN throughput × `num.replica.fetchers`). With tiered storage and `follower.fetch.last.tiered.offset.enable=true`, *expect* about 85 to 90% less copied (KIP-1023), but the object store sits outside Datum and is reached through NAT egress, so the reads become cross-provider. Compare total time and egress.
