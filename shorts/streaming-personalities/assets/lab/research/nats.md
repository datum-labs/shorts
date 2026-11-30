# NATS / JetStream: operator reference for a multi-metro edge cloud

Researched 2026-11-25. The current release is **v2.15.3**. Release dates: 2.11.0 on 2025-03-19, 2.12.0 on 2025-09-22, 2.14.0 on 2026-04-30 (2.13 was skipped: "Please note that the 2.13.x version was skipped", [v2.14.0 notes](https://github.com/nats-io/nats-server/releases/tag/v2.14.0)), and 2.15.0 on 2026-09-17.

Citation key:
- **[docs:X]** is a file in `github.com/nats-io/nats.docs` (master), served at `docs.nats.io`.
- **[learn:X]** is the newer `docs.nats.io/learn/...` tutorial tree.
- **[src:X]** is `nats-server` main at v2.15.x.
- **#NNNN** is a `nats-io/nats-server` issue.

Where this document reasons from code instead of quoting docs, it says so.

---

## 1. Core NATS data model and cluster discovery

- **Subjects, wildcards and interest.** Subjects are dot-separated tokens. `*` matches one token and `>` matches the tail. A message only travels where a matching subscription exists. Core NATS is at-most-once and has no storage.
- **Queue groups.** Each message goes to exactly one member of a queue group. The queue-group page has a section on geo-affinity: "a service request message will only be routed to another cluster (i.e. another region) if there are no listeners on the cluster available to handle the request locally" ([docs:nats-concepts/core-nats/queue-groups/queue.md](https://docs.nats.io/nats-concepts/core-nats/queue-groups/queue)).
- **A cluster is a gossiped full mesh.** "NATS servers achieve this by gossiping about and connecting to, all of the servers they know, thus dynamically forming a full mesh. Once clients connect … they are informed about current cluster members." Seed servers are just a starting point: "There is no explicit configuration for _seed server_" ([docs:clustering/README.md](https://docs.nats.io/running-a-nats-service/configuration/clustering)).
- **Route pooling (2.10+).** By default the server opens 3 route connections per server pair, with accounts hashed across them. A dedicated route always carries the system account. `pool_size` must match on every server, or clustering fails. Route compression is S2 and is **off by default** (`accept`). `s2_auto` picks a mode from the measured RTT, with default thresholds of `[10ms, 50ms, 100ms]` ([docs:clustering/v2_routes.md](https://docs.nats.io/running-a-nats-service/configuration/clustering/v2_routes)).

### Client bootstrap and `connect_urls`

**The server advertises its interface IPs.** If the server listens on `0.0.0.0` or `::`, it enumerates every global-unicast IP on every interface and advertises them all (`getNonLocalIPsIfHostIsIPAny`, [src:server/server.go](https://github.com/nats-io/nats-server/blob/main/server/server.go)). The default host is `0.0.0.0` (`DEFAULT_HOST`, [src:const.go](https://github.com/nats-io/nats-server/blob/main/server/const.go)). On a VM with public IPv4, public IPv6 and a private IPv6 address, clients will be gossiped all of them.

**`no_advertise` and `client_advertise` control this.** The cluster option `no_advertise: true` means "the server will not gossip its server URLs to clients … useful if the server can be reached via different load balancers and interfaces from different networks. Automatically advertising an internal IP address could result in reconnect delays due to failed attempts." The `advertise` option matters for TLS, because "by default this will be an IP, otherwise TLS hostname verification may fail with an IP SANs error" ([docs:clustering/cluster_config.md](https://docs.nats.io/running-a-nats-service/configuration/clustering/cluster_config)).

**What the client does with the gossip (nats.go).**
- It adds discovered URLs to its pool as *implicit* servers.
- It remembers the original TLS hostname for implicit IP-only URLs (`tlsName`).
- It prunes implicit servers that drop out of `connect_urls`.
- `IgnoreDiscoveredServers()` turns discovery off.

Source: [nats.go/nats.go](https://github.com/nats-io/nats.go/blob/main/nats.go), `parseServerURL` and `IgnoreDiscoveredServers`.

**Gateways stay hidden from clients.** "Gateways … don't gossip gateway nodes to clients" ([docs:gateways/README.md](https://docs.nats.io/running-a-nats-service/configuration/gateways)). A client that bootstraps through an anycast address therefore learns only the **servers of the cluster it landed in**, never the other metros. That is the right behaviour for geo-locality. It also means failover outside the metro relies on the client's own URL list or on DNS.

**Implication for anycast.** Bootstrapping through an anycast or LB address works, because any server answers INFO. Afterwards there are two choices:
- Let the client learn direct peer IPs, which must be reachable from the client.
- Set `no_advertise` and keep reconnecting through the anycast address. This is the documented LB pattern.

**Anycast HTTP ALB constraint (my inference).** Raw NATS is a TCP protocol. An HTTP-only ALB can carry only the **WebSocket** listener for clients, or leafnode remotes using `ws://`/`wss://` ("Since NATS 2.2.0, Leaf nodes support outbound WebSocket connections", [docs:leafnodes/leafnode_conf.md](https://docs.nats.io/running-a-nats-service/configuration/leafnodes/leafnode_conf)).

### IPv6

The server listens on **one address** per protocol ([#911](https://github.com/nats-io/nats-server/issues/911), "Listen on multiple addresses"). Known IPv6 problems:
- `ClientURL()` produced `nats://::1:4222` without brackets ([#5721](https://github.com/nats-io/nats-server/issues/5721), fixed).
- Leafnode remotes have no Happy Eyeballs. Go "gives it just one random IP per connect attempt" ([#4614](https://github.com/nats-io/nats-server/issues/4614), open).
- There is no way to disable v4 or v6 for outbound dials ([#3698](https://github.com/nats-io/nats-server/issues/3698), open).
- An old client issue saw advertised IPv4 addresses discovered unexpectedly ([nats.go#366](https://github.com/nats-io/nats.go/issues/366)).

Unverified inference: Go's `net.Listen("tcp","0.0.0.0:p")` opens a dual-stack socket on Linux, so the default may accept IPv6. Set `listen: "[::]:4222"` explicitly anyway, and bracket every IPv6 address in routes, gateways and advertise.

---

## 2. Superclusters, gateways and leaf nodes

**Gateways join clusters, not servers.** "don't form a full mesh between gateway nodes, but form a full mesh between clusters instead … each node in the cluster will make a connection to a single node in every remote cluster." All servers in a cluster need a gateway block with the same name, and "every gateway node needs to be able to **connect to any** other gateway node" ([docs:gateways/README.md](https://docs.nats.io/running-a-nats-service/configuration/gateways)). With 30 nodes per cluster across 3 clusters, a full mesh needs 4005 connections and gateways need 180.

**Interest propagation.**
- The docs describe "Interest-only Mode: Gateway A sends messages only for subjects that gateway B has explicitly expressed interest in."
- In the code, the legacy *Optimistic* mode still exists: send everything and learn "no interest", then switch after 1000 RS- (`defaultGatewayMaxRUnsubBeforeSwitch = 1000`).
- "Starting 2.9.0, we are phasing out the optimistic mode, so change all accounts to interest-only mode" ([src:gateway.go](https://github.com/nats-io/nats-server/blob/main/server/gateway.go), around lines 40 and 1222).
- In practice every account runs interest-only on 2.9+.

**Queue geo-affinity in a supercluster.**
- "the server will pick one member from the queue group in its cluster, only sending to a different cluster if there is no interest in its cluster … The server will pick the cluster with the lowest RTT" ([docs:gateways/README.md](https://docs.nats.io/running-a-nats-service/configuration/gateways)).
- Code: `outo []*client // outbound gateways maintained in an order … based on RTT`, sorted by `getRTTValue()` ([src:gateway.go](https://github.com/nats-io/nats-server/blob/main/server/gateway.go), around line 1750).
- Queue interest is "only propagated _once_ per _Account_ and subject" for each queue group, so remote clusters know that a group exists, not how many members it has.

**Pitfall: centralised workers defeat geo-affinity.** "Run all your order-workers in east and let west clients publish, and every west order crosses the gateway … Place a queue subscriber for each workload in every region" ([learn:topologies/super-clusters](https://docs.nats.io/learn/topologies/super-clusters)).

**Pitfall: a gateway name typo can hide.** "a working cross-region publish doesn't prove your config is right — the typo keeps failing in the background" because the reverse connection plus gossip still forms the supercluster (same page).

**Inside one cluster there is no locality** (read from code). For a client publish, `processMsgResults` picks a queue member by weighted random across local clients *and* route-represented subs. Routed members are not deprioritised for client-origin messages; only leaf members are (they are kept as a fallback `rsub`). Messages arriving *from a route* prefer local clients ([src:client.go](https://github.com/nats-io/nats-server/blob/main/server/client.go), around lines 5766-5880). **So a cluster stretched across metros spreads queue work randomly over the WAN**, while a supercluster keeps it local.

**Gateway transport limits.**
- There is one outbound connection per server per remote cluster. Multiple connections were requested in [#6059](https://github.com/nats-io/nats-server/issues/6059), still open.
- Gateways have **no S2 compression**, unlike routes and leafnodes ([#8719](https://github.com/nats-io/nats-server/issues/8719), opened 2026-10).
- 2.12 added exponential backoff on route and gateway reconnects (#7042) ([v2.12.0 notes](https://github.com/nats-io/nats-server/releases/tag/v2.12.0)).
- Historical problems include outbound gateway connections stuck waiting for the first INFO ([#5349](https://github.com/nats-io/nats-server/issues/5349), [#7419](https://github.com/nats-io/nats-server/issues/7419)) and a gateway/cluster name collision ([#6610](https://github.com/nats-io/nats-server/issues/6610)).

**Cluster-scoped subject mappings** rewrite subjects only for messages published in a given cluster, for example `foo` becomes `foo.east` ([docs:subject_mapping.md#cluster-scoped-mappings](https://docs.nats.io/nats-concepts/subject_mapping)). This is useful for tagging the origin metro.

### Leaf nodes

**Leafs are outbound-only and good for the edge.** "leaf nodes do not need to be reachable themselves and can be used to explicitly configure any acyclic graph topologies … NATS' queue semantics are honored across leaf connections by serving local queue consumers first" ([docs:leafnodes/README.md](https://docs.nats.io/running-a-nats-service/configuration/leafnodes)). Leaf compression defaults to `s2_auto`.

**Notable leafnode changes:**
- 2.12: `isolate_leafnode_interest` (hub side) suppresses east-west interest between leafs. Also a `disabled` flag on remotes.
- 2.14: remotes can be added or removed by config reload, and `ignore_discovered_servers` was added ([v2.14.0 notes](https://github.com/nats-io/nats-server/releases/tag/v2.14.0)).
- 2.15: `no_advertise` no longer includes the hub's own listener ([v2.15.0](https://github.com/nats-io/nats-server/releases/tag/v2.15.0); bug [#8367](https://github.com/nats-io/nats-server/issues/8367), "Hub IPs are leaking to leafnodes even if no_advertise is set").

**Leafnode queue balancing has edge cases.** Queue groups did not balance in asymmetric leaf-cluster topologies ([#6040](https://github.com/nats-io/nats-server/issues/6040), [#5972](https://github.com/nats-io/nats-server/issues/5972)). A queue sub could also miss messages in "leafnode daisy-chain and gateway setups" ([#6125](https://github.com/nats-io/nats-server/issues/6125)).

### JetStream domains

A domain is a separate JetStream (separate meta group) across a leaf boundary:
- "Every server in a cluster and super cluster needs to have the same domain name … domain names can only change between two servers if they are connected via a leaf node connection."
- The API is exposed as `$JS.<domain>.API.>`.
- "each domain is an independent name space … if the same subject is subscribed to by different streams in the same account in different domains … each stream will store the message."

Source: [docs:leafnodes/jetstream_leafnodes.md](https://docs.nats.io/running-a-nats-service/configuration/leafnodes/jetstream_leafnodes).

**This is the key architectural fork:**
- **Supercluster:** one meta group across all metros.
- **Leaf with domains:** an independent meta group per metro, with sources and mirrors across.

---

## 3. JetStream

### RAFT layout

- **Meta group.** "all servers join the Meta Group and the JetStream API is managed by this group. A leader is elected and this owns the API and takes care of server placement."
- **Stream group.** "each Stream creates a RAFT group … if there is no leader the stream will not accept messages."
- **Consumer group.** "each Consumer creates a RAFT group."
- **Cluster size.** 3 or 5 servers are recommended ("two servers in one zone, two in another, and the remaining server in a third").

Source: [docs:jetstream_clustering/README.md](https://docs.nats.io/running-a-nats-service/configuration/clustering/jetstream_clustering).

**Consumer leaders are elected independently of the stream leader.** "a consumer can lead on … `-east` while its stream leads on `n3-east`" ([learn:jetstream-in-a-cluster](https://docs.nats.io/learn/topologies/jetstream-in-a-cluster)). Derek Collison: "Consumers leaders do not have to be on the same server as the stream leader" ([discussion #5350](https://github.com/nats-io/nats-server/discussions/5350)).

**Ephemeral consumers default to R1** "unless the stream has WorkQueue or Interest retention policies" (Collison, [discussion #3210](https://github.com/nats-io/nats-server/discussions/3210)).

**The meta group spans the whole supercluster.** This follows from the single domain across a supercluster, and is confirmed operationally:
- With two gateway-connected clusters, "any split between clusters results in a situation where neither side has a majority … 3 clusters minimum" (ripienaar, [#4502](https://github.com/nats-io/nats-server/issues/4502)).
- Stream and consumer CRUD therefore needs a meta quorum that may sit across the WAN.

**Placement.** "A given stream, including all replicas (not mirrors), are bound to a single cluster." Without explicit placement, the stream goes to the cluster the client is connected to. Placement takes a `cluster` and/or `tags`, and `jetstream.unique_tag` spreads replicas across tag values such as AZ ([docs:jetstream/streams.md#placement](https://docs.nats.io/nats-concepts/jetstream/streams)). Since 2.11, stepdown accepts `preferred` placement tags or clusters ([v2.11.0](https://github.com/nats-io/nats-server/releases/tag/v2.11.0)).

**Leadership operations.**
- 2.12: "Replicated streams can now be created even if some of the replica nodes are offline" (#7075), and `leader_since` appears in info responses.
- 2.15: a **desired-state metalayer** (ADR-62) makes moves and scales safer. It adds `$JS.API.STREAM.CANCEL_MOVE`, `$JS.API.SERVER.EVACUATE`, `$JS.API.STREAM.PEER.EVACUATE.*`, and `$JS.API.META.RESCUE`, which "can temporarily lower the quorum-needed for the metalayer" for permanently lost nodes ([v2.15.0](https://github.com/nats-io/nats-server/releases/tag/v2.15.0)).

### Stretched cluster vs supercluster

**Official stance:** "Join regions with a gateway {} block, never a cluster {} stretched across them" ([learn:where-next](https://docs.nats.io/learn/topologies/where-next)). Also: "Stretch one cluster across both regions and every server holds a route to every server in the other region — a full mesh running over the slow link … A full mesh assumes the members are close together" ([learn:super-clusters](https://docs.nats.io/learn/topologies/super-clusters)).

**Why stretching still happens.** A stretched cluster is the only way to get **one R3 stream that survives a whole-metro loss**, because streams are bound to one cluster. The cost is:
- Every publish acknowledgement waits for leader plus one follower: "the PubAck returns only after the leader has the write committed to a quorum (itself plus one follower)" ([learn:clustering/replication-and-r3](https://docs.nats.io/learn/clustering/replication-and-r3)).
- So publish latency is at least the RTT from the leader to its *nearest* follower, plus the client-to-leader RTT.
- Queue groups lose locality (see section 2).

**The supercluster alternative.** Run per-metro R3 clusters and replicate between them asynchronously with mirrors and sources. This gives local quorum latency and eventual cross-metro copies.

### Sharding and partitioning

- **`partition(n, tokens...)`.** Example: `"neworders.*" : "neworders.{{wildcard(1)}}.{{partition(3,1)}}"`. The docs explain the motivation: "a single nats-server process is acting as the RAFT leader … distributing (i.e. partitioning) that stream into a number of smaller streams (each one with its own RAFT leader …)" ([docs:subject_mapping.md](https://docs.nats.io/nats-concepts/subject_mapping)).
- **2.12 additions.** `partition(n)` (whole-subject hash) and `random(n)` were added (#6950).
- **Load concentrates on one node.** ripienaar: "Consumers are bound to a single node and writes into a stream also … that's what we have today". He suggests server-side mapping plus N streams, or "one limits stream that sources into n other WQ streams" ([discussion #5350](https://github.com/nats-io/nats-server/discussions/5350)).
- **Asset limits.** Collison: "In our global clusters we limit servers … to 2k HA Assets" and "We suggest folks use muxed streams and have consumers filter … or R1 mirrors" ([discussion #5128](https://github.com/nats-io/nats-server/discussions/5128)).
- **Default consumer cap (2.15).** Streams default to **max 1000 consumers** (`default_max_consumers`) ([v2.15.0](https://github.com/nats-io/nats-server/releases/tag/v2.15.0)).

### Mirrors and sources

The source/mirror doc ([docs:jetstream/source_and_mirror.md](https://docs.nats.io/nats-concepts/jetstream/source_and_mirror)) says:
- "automatically and asynchronously replicate … suitable for geographic distribution over high latency and unreliable connections."
- "All configurations are made on the receiving side."
- "Deletes in the origin stream are NOT replicated."
- "recovery interval in case of a disconnect is 10-20s."

**How mirrors and sources differ:**

| | Mirror | Source |
|---|---|---|
| Origin streams | Exactly one | Many |
| Sequence numbers | Keeps origin sequence and timestamps | Not kept |
| Direct client publishes | No | Allowed |
| Reads | `MirrorDirect` serves direct-gets near the reader | — |

**Read consistency.** The docs do "not guarantee read your writes … reads through direct get requests may be served by followers or mirrors" ([docs:jetstream/README.md](https://docs.nats.io/nats-concepts/jetstream)).

**Changes by version:**
- 2.12: a mirror can be **promoted** to a normal stream for DR ("cannot be undone").
- 2.14: sourcing and mirroring from **WorkQueue and Interest streams**, using a durable `AckFlowControl` consumer.
- 2.15: source-stream recreation is detected, and source indexes are persisted, which removes expensive backward scans on restart ([v2.12](https://github.com/nats-io/nats-server/releases/tag/v2.12.0), [v2.14](https://github.com/nats-io/nats-server/releases/tag/v2.14.0), [v2.15](https://github.com/nats-io/nats-server/releases/tag/v2.15.0)).

**Open issue:** "Messages stuck in WorkQueue source stream, not replicated to destination stream [v2.12.2]" ([#8041](https://github.com/nats-io/nats-server/issues/8041)).

### Consumers and retention

- **Push vs pull.** Pull is for horizontal scale. Ordered consumers are always ephemeral, R1 and flow-controlled. A consumer is durable only when `Durable` is set; `InactiveThreshold` does not make it durable.
- **`MaxAckPending`.** The default is **1000** and it "applies across _all_ of the consumer's bound subscriptions". For push consumers it is the only flow control. "For high throughput, set MaxAckPending to a high value" ([docs:jetstream/consumers.md](https://docs.nats.io/nats-concepts/jetstream/consumers)).
- **Retention.**
  - **WorkQueue:** "each subject captured by the stream can only have one consumer at a time".
  - **Interest:** messages are removed when all consumers have acked.
  - **Limits:** the default.
  - `AckFlowControl` is a 2.14 ack policy ([docs:using-nats/jetstream/model_deep_dive.md](https://docs.nats.io/using-nats/jetstream/model_deep_dive)).
- **Scaling.** Many workers on one pull consumer share load, which is the standard worker pool ([learn:jetstream/worker-pool](https://docs.nats.io/learn/jetstream/worker-pool)). But one consumer has one leader and one `MaxAckPending` window. Past that ceiling, scale by more consumers on partitioned filter subjects, or by more streams.

**Priority groups (ADR-42, 2.11; `prioritized` added in 2.12):**
- **`pinned_client`:** one active puller, "When a pinned client has not done any pulls in the last 2 minutes the server will switch".
- **`overflow`:** serve only when `min_pending`/`min_ack_pending` are exceeded. It is pitched for regional spill ("`us-west-1` region handling some overflow").
- **Caveat:** "As of NATS Server 2.14 the `failover` option is not implemented; the server silently ignores the field" ([ADR-42](https://github.com/nats-io/nats-architecture-and-design/blob/main/adr/ADR-42.md)). The cross-region standby feature that would fit multi-metro use is **not shipped**.

### Features by version (2.11 to 2.15)

**2.11** ([notes](https://github.com/nats-io/nats-server/releases/tag/v2.11.0)):
- Distributed message tracing with `Nats-Trace-Dest`. Events cover routes, gateways and leafnodes. `Nats-Trace-Only` traces without delivering.
- Per-message TTL (`Nats-TTL`, ADR-43) and subject delete markers.
- Consumer pause.
- Ingest rate limiting (`max_buffered_msgs`/`size`, returning 429).
- `cluster_traffic`, which moves RAFT traffic into the asset account.
- `js_cluster_migrate` delay.
- `healthz?js-meta-only`.

**2.12** ([notes](https://github.com/nats-io/nats-server/releases/tag/v2.12.0)):
- **Atomic batch publish** (ADR-50, at most 1000 messages per batch).
- Counter streams (`Nats-Incr`, aggregated across sources and mirrors).
- Delayed message scheduling.
- Offline assets after a downgrade.
- `partition(n)`/`random(n)`.
- Trusted proxies.
- **R1 `persist_mode: async`**: "can double write performance … Writes could be lost if the server is hard killed" ([PR #7315](https://github.com/nats-io/nats-server/pull/7315)). Batches must fail on async-persist streams (ADR-50).
- **Replicated streams default to async flush**: "Writes to a replicated stream are still persisted synchronously in the Raft log prior to committing" ([docs:whats_new_212](https://docs.nats.io/release-notes/whats_new/whats_new_212)).
- API strict mode and API level 2.
- Insecure TLS ciphers disabled by default.

**2.14** ([notes](https://github.com/nats-io/nats-server/releases/tag/v2.14.0)):
- **Fast-ingest batch publishing**: flow-controlled, unlimited size, can survive leader changes, and is meant to replace async publish.
- Repeating and cron schedules, schedule sampling and rollups.
- Consumer reset API.
- Async stream snapshots.
- `js_ack_fc_v2` feature flag for domain-aware `$JS.ACK.domain.acchash...`, which becomes default in 2.16 and **breaks ACLs on ack subjects**.
- Info and list API calls deprioritised behind CRUD.

**2.15** ([notes](https://github.com/nats-io/nats-server/releases/tag/v2.15.0)):
- Desired-state metalayer, evacuate, and meta rescue.
- Backup v2.
- `sync: always` on replicated streams now fsyncs only the WAL, which "dramatically improves performance".
- `js_raft_delete_range` on by default.
- 1000-consumer default.

---

## 4. Operator pain points

**Meta-group sizing ghosts.**
- A 3-node cluster becomes unavailable after one node is replaced, because the meta group "believed there are 4 nodes". The fix is `nats server cluster peer-remove`. Quorum is `(size/2)+1` ([#4003](https://github.com/nats-io/nats-server/issues/4003), neilalexander, 2.12.0 on Azure Container Instances).
- Brand new (2026-11-15): a 3-server cluster started at the same instant can form a **meta group of 2 permanently**. Health checks stay green until R3 placement fails with "no suitable peers for placement, peer offline". The reporter says `checkClusterSize` is unchanged through v2.15.3 ([#8898](https://github.com/nats-io/nats-server/issues/8898)).

**Supercluster meta quorum.** Two gateway clusters cannot survive a split ("3 clusters minimum"), and a user still saw "JetStream cluster no metadata leader" with 3 clusters ([#4502](https://github.com/nats-io/nats-server/issues/4502)).

**"JetStream system temporarily unavailable (10008)" and no responders.**
- These are transient during elections. "for publishing messages whenever there is a 503 / no responders errors default retry that waits 250ms" (wallyqs, [#4003](https://github.com/nats-io/nats-server/issues/4003)).
- Since 2.12, no-responder errors carry `Nats-Subject`.
- See also [#4913](https://github.com/nats-io/nats-server/issues/4913).

**Catchup storms and restarts in Kubernetes:**
- [#5205](https://github.com/nats-io/nats-server/issues/5205), "pod gets stuck in KV stream catchup after restart", 46 comments.
- [#5976](https://github.com/nats-io/nats-server/issues/5976), "Each NATS cluster restart triggers … Falling behind in health check, commit 59078 != applied 58988 … JetStream is not current with the meta leader". Suspected readinessProbe interaction.
- [#4866](https://github.com/nats-io/nats-server/issues/4866), crash loop on catchup.
- [#8738](https://github.com/nats-io/nats-server/issues/8738) (2.14.6, open): after a rolling restart, R3 interest-stream followers hit "Quorum paused, falling behind … NO quorum, stalled … catchup failed, too many retries" at only about 1.4k msg/s on idle hardware.
- [#7791](https://github.com/nats-io/nats-server/issues/7791): replicas stuck `UNSYNCED`.
- `max_outstanding_catchup` defaults to 64MB in flight ([docs:configuration](https://docs.nats.io/running-a-nats-service/configuration)).

**Durability (Jepsen, 2025-12-08, NATS 2.12.1).**
- Data loss with file corruption ([#7549](https://github.com/nats-io/nats-server/issues/7549)).
- Snapshot corruption leads to total stream loss ([#7556](https://github.com/nats-io/nats-server/issues/7556)).
- Default fsync every 2 minutes: "even killing a single node at a time is sufficient to cause data loss, so long as nodes fail within a few seconds of each other" ([#7564](https://github.com/nats-io/nats-server/issues/7564)).
- "A Single OS Crash Can Cause Split-Brain" ([#7567](https://github.com/nats-io/nats-server/issues/7567)).

Source: [jepsen.io/analyses/nats-2.12.1](https://jepsen.io/analyses/nats-2.12.1). The docs now say: "By default JetStream relies on stream replication … `sync_interval` … default value of 2 minutes" ([docs:jetstream/README.md](https://docs.nats.io/nats-concepts/jetstream)).

**Memory and OOM.**
- "jetstreams on hardware with slow disk is prone to OOM" ([#3517](https://github.com/nats-io/nats-server/issues/3517)).
- errPartialCache after OOM kill ([#2732](https://github.com/nats-io/nats-server/issues/2732)).
- 2.12 moved filestore caches to weak pointers to respond to GC pressure.

**Slow consumers.** `write_deadline` defaults to 10s: "Once this threshold is exceeded the connection will be closed" ([docs:configuration](https://docs.nats.io/running-a-nats-service/configuration)). Over a WAN gateway, one slow peer link carries everything for that cluster pair.

**Lingering stuck states:**
- R1 pull consumer redelivering forever after a server stall ([#8789](https://github.com/nats-io/nats-server/issues/8789), open).
- Offline or inaccessible streams ([#6760](https://github.com/nats-io/nats-server/issues/6760)).

**Leafnodes:** loop detection on reconnect ([#1606](https://github.com/nats-io/nats-server/issues/1606)), stale closed leaf connections ([#8827](https://github.com/nats-io/nats-server/issues/8827)), and a `healthz` option to require connected remotes ([#8736](https://github.com/nats-io/nats-server/issues/8736)).

---

## 5. Throughput vs consistency at 30-80 ms RTT

| Knob | Effect with metros 30-80 ms apart |
|---|---|
| R1 / R3 / R5 within one metro | Commit needs quorum (leader+1 for R3, leader+2 for R5). Sub-ms inside a metro, so cheap. |
| R3 stretched over 3 metros | Each PubAck costs at least the RTT from leader to its nearest follower (~30 ms DFW to IAD), plus client-to-leader RTT if the client is remote. Synchronous publishers get roughly 1/RTT msgs/s per in-flight request, so async/batch publishing is mandatory. |
| Meta ops in a supercluster | Stream/consumer create, update and delete go to one meta leader somewhere in the supercluster, so they pay WAN RTT. Per-metro domains (leaf topology) avoid this. |
| `sync_interval` (default 2m) | Fast. Exposed to correlated crash loss (Jepsen). `always` gives "a few hundred msg/s" (docs). In 2.15, replicated streams with `always` fsync only the WAL, which narrows the penalty. |
| `persist_mode: async` (R1, 2.12) | About 2× R1 write throughput. Loses unflushed writes on a hard kill. Incompatible with atomic batches. |
| Async flush (replicated, 2.12 default) | Free throughput: the RAFT log is still synced before commit (per the 2.12 notes). |
| Atomic batch (2.12) / fast-ingest batch (2.14) | Amortises RAFT appends. Fast-ingest replaces per-message acks with flow-control windows. Biggest win when RTT is high. |
| `MaxAckPending` (default 1000) | Per-consumer in-flight ceiling across all its subscribers. A worker in another metro holding acks for 80 ms gives throughput of about MaxAckPending / (RTT + processing). Raise it for WAN consumers. |
| Number of pull consumers | One consumer means one leader and one window. Partitioned filter subjects (`partition(n)`) give N leaders and N windows, keeping per-key order. |
| Mirrors per metro | Async, eventually consistent, no write-quorum cost. `MirrorDirect` gives local reads (no read-your-writes). Mirrors catch up from lag after a partition; the recovery tick is 10-20 s. |
| Placement tags + `unique_tag` | `unique_tag: metro` forces a stretched R3 to really span metros, so you get metro-loss tolerance at WAN latency. |

---

## Hypotheses worth testing on a multi-metro edge cloud

1. **Gateway queue-group locality.**
   - Setup: a supercluster of per-metro clusters (DFW, IAD, SJC, FRA, SIN), each running `svc` queue workers. Request from DFW, then kill the DFW workers.
   - Expected: 100% of requests are served in DFW. After the kill, they fail over to the **lowest-RTT** cluster (IAD or SJC), not a random one. p50 latency jumps from about 1 ms to about the gateway RTT plus processing.
   - Variant: restart the DFW workers. Locality should resume immediately.
   - Measure with `Nats-Trace-Dest` (2.11 tracing shows the gateway egress hop).

2. **Stretched cluster has no queue locality.**
   - Setup: one 3-node cluster across DFW, IAD and SJC with workers in every metro.
   - Expected: work is distributed roughly uniformly across metros (weighted random, per `client.go`), so about two thirds of requests cross the WAN.
   - This is the clearest operator-visible argument for gateways.

3. **Anycast / LB bootstrap.**
   - Setup: a client with a single anycast URL and the default advertise behaviour.
   - Expected: it connects, then receives `connect_urls` for *only its own metro's cluster*, including every global-unicast interface IP (public v4, v6 and private v6). If any of those are unreachable from the client, reconnects show delays.
   - With `no_advertise: true` (and/or `IgnoreDiscoveredServers`), reconnects always go back through anycast and land on the nearest healthy metro.
   - Over the HTTP ALB, only the WebSocket listener works, and the TLS hostname must match the ALB name.

4. **R3 publish latency stretched vs local.**
   - Setup: compare an R3 stream inside one metro against R3 with `unique_tag: metro` across DFW, IAD and SJC.
   - Expected: synchronous `js.Publish` p50 is about 0.5-1 ms locally, against about the leader-to-nearest-follower RTT (roughly 25-35 ms) stretched.
   - Async or fast-ingest batch publishing should recover most of the throughput but not the latency.
   - Moving the stream leader (stepdown with `preferred`) to the metro equidistant from the others should minimise p50.

5. **Meta quorum and the 2-vs-3 metro rule.**
   - Setup: a supercluster with JetStream in 2 metros, then cut the gateway.
   - Expected: no meta leader on either side, and stream CRUD fails with 10008, while existing streams inside each cluster keep accepting writes (stream RAFT is cluster-local).
   - With 3 metros, the minority side loses CRUD only.
   - Repeat with leafnode domains (one domain per metro): CRUD should keep working everywhere.

6. **Mirror lag and failover under partition.**
   - Setup: an origin stream in IAD with mirrors in FRA and SIN (`MirrorDirect`). Partition SIN for 5 minutes.
   - Expected: SIN reads stay available but stale. After the heal it catches up, starting within about 10-20 s.
   - The 2.12 mirror promotion makes FRA writable, but the promotion cannot be undone, so measure how much data was lost when the window crossed.

7. **Cold-start meta group size (#8898).**
   - Setup: start a 3-node JetStream cluster simultaneously on 3 Datum instances, 50 times, on v2.15.3.
   - Expected: occasionally `/varz jetstream.meta.cluster_size=2` with green `healthz`. Probe with an R3 stream create.
   - This is a cheap, high-value check for any orchestration that starts nodes together.

8. **IPv6-only bring-up.**
   - Setup: default config (`0.0.0.0`) against explicit `[::]` listeners, and routes and gateways using bracketed IPv6 versus AAAA hostnames.
   - Expected: explicit `[::]` and bracketed advertise addresses work cleanly. Dual A/AAAA names on leaf remotes may dial an unreachable family (#4614), because there is no Happy Eyeballs.
   - Also enable S2 on routes and leafs (`s2_auto`) and confirm that gateways cannot be compressed (#8719). Measure cross-metro bandwidth for a fan-out workload.
