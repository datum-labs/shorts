# Geo lab findings · 25 November 2026 (round 2)

Datum Compute runs only in DFW (us-central-1), IAD (us-east-1), SJC (us-west-1). `de-central-1` etc. are rejected for Workloads even though ALB/edge POPs are global.
Versions: Kafka 4.4.0, NATS 2.15.3, NSQ 1.3.0, S2 Lite latest (0.50.x), rclone 1.76.0. One d1-standard-2 per product per metro.
Generator: [lab.cjs](lab.cjs). Tests: [t/](t/). Evidence: [ev/](ev/). Deep research: [../research/](../research/) (kafka, nats, nsq, s2, datum).

## gVPC baseline
TCP connect RTT (p50): intra-metro 0.3–0.7 ms · DFW–IAD 39 ms · DFW–SJC 44 ms · IAD–SJC 63 ms. [ev/rtt.jsonl](ev/rtt.jsonl)
Public probes: Dallas → IAD NLB address 27.7 ms (Dallas → DFW NLB 2–3 ms) vs 39 ms over gVPC. One sample; ask network team whether the overlay path is longer than transit. [ev/globalping-nlb-*.json](ev/)

## NATS: topology decides locality
| Test | Supercluster (cluster per metro + gateways) | Stretched (one cluster, routes across metros) |
|---|---|---|
| 3,000 queue msgs published in DFW, queue subs in all 3 metros | 100% DFW | 992 / 1044 / 1024 (≈⅓ each) |
| request p50 from DFW | 0.38 ms | 40 ms |
| DFW sub absent | 100% → IAD (39 ms) , 0 → SJC (44 ms) | n/a |
- Failover is all-or-nothing to the lowest-RTT gateway: a 5 ms difference sends the whole load to one neighbour. Losing a metro's workers doubles one other metro, not two. [ev/nats-queue-failover.log](ev/nats-queue-failover.log)
- JetStream publish ack (sequential p50) [ev/js-pub.log](ev/js-pub.log): local R1 0.24 ms; remote R1 = RTT to leader; stretched R3 = RTT(client→leader) + RTT(leader→nearest follower): leader SJC gave 44 / 87 / 106 ms from SJC / DFW / IAD. Pipelined throughput fell 15k → ~1.5–3k msg/s.
- Stream create pays the meta-group quorum across metros (~80 ms for a DFW-local R1, 260 ms for R3). Stretched R1 placement ignores client location (DFW client got an IAD stream).
- Mirrors in each metro become visible within ~1 RTT. [ev/js-mirror-lag.log](ev/js-mirror-lag.log)
- DFW server deleted: source stream offline, publish → 503, local mirror reads still 1 ms, new streams still creatable (meta 2/3). [ev/js-fault-dfw-down.log](ev/js-fault-dfw-down.log)
- **DFW server recreated on a fresh instance (empty disk): stream ORD came back EMPTY (meta remembered the assignment), accepted new writes from seq 1, and both mirrors froze at 1242 reporting `lag: 0` and no error.** Silent divergence; ephemeral Compute disks turn R1 + mirror into a trap. [ev/js-after-restore.log](ev/js-after-restore.log)
- Layout rules NATS enforced on us: a single-node cluster with JetStream inside a gateway supercluster refuses to start without `routes`; gateways + leafnodes require a system account.
- Anycast ALB → per-metro leaf node (WebSocket) → local supercluster member: 30/30 requests answered in SJC (nearest to us), p50 18 ms, INFO exposed no private connect_urls. Queue locality survives the edge hop. [ev/nats-ws-leaf-locality.log](ev/nats-ws-leaf-locality.log)

## Kafka: farthest replica sets the price; NLB fits one-broker-per-metro
- acks=all p50 (producer metro → leader metro) [ev/kafka-acks.log](ev/kafka-acks.log): leader DFW 49 ms local (farthest follower SJC 44); leader IAD 64.5 ms local (farthest SJC 63); leader SJC 64.8 ms local. acks=1 local ≈ 0.4–1 ms. `min.insync.replicas=2` did not shorten acks=all: the leader waits for the whole ISR. Compare NATS R3 quorum ≈ nearest follower.
- Follower fetching (broker.rack + client rackId) made e2e latency worse: SJC consumer of a DFW-led partition p50 93 ms from leader vs 240 ms from the local follower (high-watermark propagation). It saves WAN fan-out bytes, not latency. [ev/kafka-follower-fetch.log](ev/kafka-follower-fetch.log)
- Broker deleted and recreated empty: ISR back to 3/3 in ~1 min (small topic); leadership did not rebalance (SJC led 4/6). [ev/kafka-iad-replaced.log](ev/kafka-iad-replaced.log)
- Rolling a config change one broker at a time on ephemeral disks kept all 1,160 records; changing all three Workloads at once would wipe the cluster. [ev/kafka-offsets-*.log](ev/)
- **NLB**: one NetworkLoadBalancer, one TCP listener (443 → broker port 9094), one NetworkService selecting the three broker workloads. Each location got its own IPv6 + hostname `<location>.<label>.datumproxy.net`, and each location's address hashes only to that location's broker. Advertising `EXTERNAL://<location>.<label>.datumproxy.net:443` per broker gave a working external Kafka: a client bootstrapped on the SJC hostname, got three per-metro public brokers, and produced acks=all to all 6 partitions (108–198 ms from DFW, close to the private path). [ev/kafka-nlb-from-compute.log](ev/kafka-nlb-from-compute.log)
  - IPv4 address claims hit project quota; IPv6-only worked. Unicast confirmed: Frankfurt → IAD 89 ms vs → SJC 161 ms. [ev/globalping-nlb-*.json](ev/)
  - Pattern breaks at >1 broker per metro (needs a listener/port per broker).

## NSQ: locality is emergent, not configured
- Every metro publishing 600 to its local nsqd, a reader per metro on one channel (max_in_flight 20): ~97% of each reader's messages were local. [ev/nsq-locality.log](ev/nsq-locality.log)
- Add 20 ms of work per message: locality falls to ~62%. Per-connection rate ≈ RDY/RTT, so locality only appears while readers are RTT-bound. [ev/nsq-locality-cpubound.log](ev/nsq-locality-cpubound.log)
- One DFW reader draining 900 messages spread over 3 nsqd: max_in_flight 1 → 40.8 s, 3 → 13.9 s, 30 → 1.55 s. [ev/nsq-mif.log](ev/nsq-mif.log)
- Readers started before a topic exists discover producers on their own lookupd poll schedule: in one run DFW found none, SJC found only itself, IAD found all three within 25 s.
- Anycast ALB as ingest: HTTPS `/mpub` from outside landed on the SJC edge nsqd, which registered with lookupd; a DFW reader drained 300 in 0.44 s. Publish-nearest / consume-everywhere works, but the backlog lives on that edge instance's ephemeral disk. [ev/nsq-alb-ingest.log](ev/nsq-alb-ingest.log)

## S2 Lite: the flush tick hides store distance
- Sequential append ack p50 ≈ 51 ms in every metro for local store, store in DFW, and local WAL + DFW store. The 50 ms flush tick dominates and the writer phase-locks to it; store RTTs < ~50 ms do not show. Placement would matter beyond that (not available within 3 US metros). [ev/s2-placement.log](ev/s2-placement.log)
- SSE tail through the anycast ALB to a DFW origin survived 150 s idle (server pings), append→event ≈ 220 ms from outside. [ev/s2-sse-alb.log](ev/s2-sse-alb.log)

## Anycast ALB placement (Globalping, /info on the 3-metro edge workload)
Dallas, Atlanta, Denver → DFW · Ashburn, New York, Chicago, London, Frankfurt, São Paulo → IAD · Seattle, Tokyo → SJC · Los Angeles → IAD (anomaly). [ev/globalping-edge.json](ev/globalping-edge.json)

## Platform notes from this round
- A 560 KB ConfigMap volume left instances stuck in "runtime starting" with no error; removing the volume fixed it.
- `datumctl compute exec` needs a direct peer-to-peer (iroh) path; it fails behind an HTTP-only egress proxy. Control here went through a token-protected ALB route instead.
- `compute scale --min` cannot go below 1; simulating metro loss means deleting the Workload (which also removes its private DNS name).
- Any Workload rollout replaces the instance with an empty disk.

## Round 3 follow-ups
- **NSQ, routine restart = backlog loss.** 500 messages queued on the SJC nsqd (channel depth 500). After `datumctl compute restart g-nsq-sjc` the topic and channel were absent. nsqd persists its queue to disk on SIGTERM, but a Compute restart brings a fresh disk. [ev/nsq-restart-backlog.log](ev/nsq-restart-backlog.log)
- **NATS, stretched R3 survives the same restart.** Restarting the leader (SJC) moved leadership to DFW. The rebuilt SJC replica rejoined, and all 1,250 messages plus new writes were intact. Replication is the only durability on Compute. [ev/nats-r3-restart.log](ev/nats-r3-restart.log)
- **NATS mirror freeze is a known family** ([#8346](https://github.com/nats-io/nats-server/issues/8346), [#6206](https://github.com/nats-io/nats-server/issues/6206)). The 2.15 fix ([#8384](https://github.com/nats-io/nats-server/pull/8384)) detects a *recreated* source by `Nats-Stream-Identity` (created-time hash). In our case the meta layer re-instantiated the same assignment on an empty disk, so the identity probably did not change, and 2.15.3 froze anyway. Candidate upstream report; not filed.
- **Kafka share groups (4.4).** One partition (leader on SJC broker 3), share consumers in DFW, IAD and SJC, 900 tiny records: SJC got all 900, DFW and IAD got 0 and timed out. Like NSQ, the consumer nearest the leader wins every fetch when there is no per-record work. Not a fair distribution test; repeat with a real consumer that does work. [ev/kafka-share-groups.log](ev/kafka-share-groups.log)
- S2 deep dive: [../s2lab/FINDINGS.md](../s2lab/FINDINGS.md)
