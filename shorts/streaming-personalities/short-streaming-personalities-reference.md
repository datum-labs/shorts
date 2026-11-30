---
title: "Technical reference: streaming and queue personalities on Datum Compute"
author: Daniel Lotterman
date: Draft, Nov 2026
short file: https://github.com/datum-labs/shorts/blob/main/shorts/streaming-personalities/short-streaming-personalities.md
---

# Technical reference: streaming and queue personalities on Datum Compute

Companion to the short [Four queues, four personalities, one Datum](short-streaming-personalities.md). Use this reference to place ingress, workers and durable state independently, and to rerun the lab.

Tags:

| Tag | Meaning |
|---|---|
| **[V]** | Verified against a live Datum project, 24–26 Nov 2026. Evidence under [assets/lab/](assets/lab/README.md) |
| **[D]** | Datum or product documentation, linked |
| **[N]** | Field notes, not re-tested |
| **[?]** | Open (§10) |

## 1. What Datum supplies

A placement selects locations and sets a replica count per location. Two replicas in two locations budget four Instances. **[D]**

A project gVPC gives peers private IPv6 reachability across those locations. Read each Instance's published hostname from `status.dns`. Bind the server to IPv6 and advertise a name every intended peer can resolve. Broker discovery responses can send a client to a different endpoint after the first connection, so test from inside the consumer's network. **[D]** [Placement and scaling](https://www.datum.net/docs/datumctl/compute/scaling-and-operations) · [Private DNS](https://www.datum.net/docs/compute/private-dns)

Datum's public Compute URL terminates HTTPS on the ALB and forwards HTTP toward a healthy origin. Anycast gets a connection onto Datum's edge. The selected backend, partition leader and storage quorum can each live elsewhere, so map the hops before promising local writes. **[D]** [Compute and ALB](https://www.datum.net/docs/compute/compute-and-alb) · [gVPC](https://www.datum.net/docs/galactic-vpc/overview)

Measured facts **[V]**:

| Fact | Value | Evidence |
|---|---|---|
| Workload locations | Only DFW `us-central-1`, IAD `us-east-1`, SJC `us-west-1`. Other region names are rejected for Workloads | [geo/FINDINGS.md](assets/lab/geo/FINDINGS.md) |
| gVPC TCP connect RTT p50 | Intra-metro 0.3–0.7 ms · DFW–IAD 39 ms · DFW–SJC 44 ms · IAD–SJC 63 ms | [geo/ev/rtt.jsonl](assets/lab/geo/ev/rtt.jsonl) |
| Instance disk across a rollout | Replaced with an empty disk | [geo/FINDINGS.md](assets/lab/geo/FINDINGS.md) |
| `compute scale --min` | Cannot go below 1. Simulating metro loss means deleting the Workload, which also removes its private DNS name | [geo/FINDINGS.md](assets/lab/geo/FINDINGS.md) |
| Anycast ALB landing | Dallas, Atlanta, Denver → DFW · Ashburn, New York, Chicago, London, Frankfurt, São Paulo → IAD · Seattle, Tokyo → SJC · Los Angeles → IAD (anomaly) | [geo/ev/globalping-edge.json](assets/lab/geo/ev/globalping-edge.json) |
| Compute runtimes | Both classes list disk volumes as unsupported **[D]** [Runtime comparison](https://www.datum.net/docs/compute/runtimes/overview) | |

An Instance filesystem is a poor contract for an acknowledged log across replacement. Place durable state on replication (NATS, Kafka), an external store (S2), or accept loss (NSQ).

## 2. Personality map

| Service | What it counts | Unit of parallelism | Where the operator feels it |
|---|---|---|---|
| NSQ | Nothing: each nsqd is independent | Daemon, channel, consumer | Each channel gets a copy. Consumers on one channel divide work. Adding a daemon adds another queue owner |
| NATS | A majority of replicas | Subject, queue group, JetStream stream | Majority placement sets latency and survivability. Core queue groups share live work. JetStream adds replay |
| Kafka | Every in-sync replica | Partition and consumer group | The farthest in-sync replica sets `acks=all` latency. Each partition has one active owner per group |
| S2 | One owner per bucket path | Stream and reader position | Ownership moves by fencing. The bucket carries the data |

## 3. NSQ: the good neighbour

[NSQ design](https://nsq.io/overview/design.html) · [Deployment](https://nsq.io/deployment/production.html)

A publisher chooses a daemon. Lookupd tracks which daemons serve a topic and does not carry the payload. Give each nsqd a reachable broadcast address and poll discovery during rollout so workers find new owners. A timed-out consumer can receive the same work again, so use an idempotency key at the side effect. Acknowledgement by a daemon gives no cross-metro replica.

### 3.1 Five bytes, two metros **[V]**

Used general-purpose Instances on the default gVPC. Created one Dallas placement for `docker.io/nsqio/nsq:v1.3.0` and added an Ashburn placement, each at minReplicas 1. Overrode the entrypoint with `/nsqd` and arguments `--tcp-address=[::]:4150 --http-address=[::]:4151`. Started `ghcr.io/s2-streamstore/s2:latest` with argument `lite` in Dallas. This exploratory image tag floats. No public URL, lookupd, bucket or external credentials were configured. Captured 25 Nov 2026.

From a separate `curlimages/curl:8.12.1` Instance in Ashburn, set `DFW` and `IAD` to the private HTTP URLs of the two NSQ Instances (port 4151), and `LITE` to the Dallas Lite Instance URL (port 80), using the hostnames from Instance status. On fresh daemons:

```sh
curl -fsS "$DFW/ping"
curl -fsS "$IAD/ping"
curl -fsS -d hello "$DFW/pub?topic=postcard"
curl -fsS "$DFW/stats?format=json"
curl -fsS "$IAD/stats?format=json"
curl -fsS "$LITE/v1/basins"
```

Expected: the first three return `OK`. Dallas reports `postcard` with depth 1, `message_count` 1, `message_bytes` 5. Ashburn reports an empty `topics` array. Lite returns an empty basins array and `has_more: false`.

### 3.2 Locality is emergent **[V]**

| Test | Result | Evidence |
|---|---|---|
| Each metro publishes 600 to its local nsqd, one reader per metro on one channel, `max_in_flight` 20 | About 97% of each reader's messages were local | [nsq-locality.log](assets/lab/geo/ev/nsq-locality.log) |
| Same, with 20 ms of work per message | Locality fell to about 62%. Rate per connection is about RDY/RTT, so locality only appears while readers are RTT-bound | [nsq-locality-cpubound.log](assets/lab/geo/ev/nsq-locality-cpubound.log) |
| One DFW reader drains 900 messages spread over 3 daemons | `max_in_flight` 1 → 40.8 s, 3 → 13.9 s, 30 → 1.55 s | [nsq-mif.log](assets/lab/geo/ev/nsq-mif.log) |
| Readers started before the topic exists | Discover producers on their own lookupd poll schedule. One run: DFW found none, SJC only itself, IAD all three within 25 s | [geo/FINDINGS.md](assets/lab/geo/FINDINGS.md) |
| Anycast ALB as ingest, HTTPS `/mpub` from outside | Landed on the SJC edge nsqd. A DFW reader drained 300 in 0.44 s. The backlog lives on that Instance's disk | [nsq-alb-ingest.log](assets/lab/geo/ev/nsq-alb-ingest.log) |

### 3.3 Restart loses the backlog **[V]**

500 messages were queued on the SJC nsqd (channel depth 500). After `datumctl compute restart g-nsq-sjc` the topic and channel were absent. nsqd persists its queue on SIGTERM, but a Compute restart brings a fresh disk. [nsq-restart-backlog.log](assets/lab/geo/ev/nsq-restart-backlog.log)

Redundancy is the producer's job (publish twice and dedupe downstream) or a bridge's (`nsq_to_nsq`). Either way, drain each daemon before removing it.

## 4. NATS counts votes

[NATS](https://docs.nats.io/concepts/what-is-nats) · [JetStream clustering](https://docs.nats.io/running-a-nats-service/configuration/clustering/jetstream_clustering)

### 4.1 Core: topology decides locality **[V]**

| Test | Supercluster (cluster per metro + gateways) | Stretched (one cluster, routes across metros) |
|---|---|---|
| 3,000 queue messages published in DFW, queue subscribers in all 3 metros | 100% DFW | 992 / 1,044 / 1,024 (about a third each) |
| Request p50 from DFW | 0.38 ms | 40 ms |
| DFW subscriber absent | 100% → IAD (39 ms), 0 → SJC (44 ms) | n/a |

Failover is all-or-nothing to the lowest-RTT gateway. A 5 ms difference sends the whole load to one neighbour. [nats-queue-failover.log](assets/lab/geo/ev/nats-queue-failover.log)

Anycast ALB → per-metro leaf node (WebSocket) → local supercluster member: 30 of 30 requests answered in SJC, p50 18 ms. Queue locality survives the edge hop. [nats-ws-leaf-locality.log](assets/lab/geo/ev/nats-ws-leaf-locality.log)

Layout rules NATS enforced: a single-node cluster with JetStream inside a gateway supercluster refuses to start without `routes`. Gateways plus leafnodes require a system account.

### 4.2 JetStream ack path **[V]**

Writer in DFW unless noted. Evidence in [topo/ev/](assets/lab/topo/ev/) (`nl-*`, `ny-*`) and [geo/ev/js-pub.log](assets/lab/geo/ev/js-pub.log).

| Pattern | Ack p50 | Pipelined | Lose the home metro |
|---|---|---|---|
| R3 inside DFW, mirrors R3 in IAD and R1 in SJC | 0.74 ms | 21k/s | Writes fail for 26 s, then `stream is offline`. Mirrors held 334,700 against 334,680 acked. No acked loss on a graceful delete |
| Stretched R3 lopsided (DFW, DFW, SJC) | 0.5 ms | 2.5k/s | Read-only. 400 messages readable, publish 503 |
| Stretched R3 spread (IAD leader, IAD, DFW) | 40 ms | 3.2k/s | Survived, writes OK |
| Stretched R5 (2 DFW, 2 IAD, 1 SJC) | 39 ms | 3.5k/s | Survived, writes OK |
| Local R1 | 0.24 ms | | |
| Stretched R3, leader in SJC | 44 / 87 / 106 ms from SJC / DFW / IAD | 1.5–3k/s | |

- Leader deleted under load in the DFW R3 layout: 0 failed publishes in 262,860.
- Mirror visibility: IAD 19 ms, SJC 23 ms p50 (about one-way), p99 about 90 ms. Right after a burst the IAD mirror held 401 of 600 while reporting `mirrorLag: 0`. [nl-mirror-visible.log](assets/lab/topo/ev/nl-mirror-visible.log)
- Stream create pays the meta-group quorum across metros: about 80 ms for a DFW-local R1, 260 ms for R3. A stretched R1 ignores client location (a DFW client got an IAD stream).
- Placement tags cannot express "one per metro". A tag must match every replica, and random placement never produced DFW+IAD+SJC in 31 tries. `jetstream.unique_tag` fixes that but applies to every stream in the cluster, which rules out lopsided streams.

### 4.3 Restart and the empty-disk trap **[V]**

- Stretched R3: restarting the SJC leader moved leadership to DFW. The rebuilt replica rejoined and all 1,250 messages plus new writes were intact. [nats-r3-restart.log](assets/lab/geo/ev/nats-r3-restart.log)
- R1 plus mirrors: the DFW server was recreated on an empty disk. The stream came back empty (the meta layer remembered the assignment), accepted new writes from sequence 1, and both mirrors froze at 1,242 with `lag: 0` and no error. [js-after-restore.log](assets/lab/geo/ev/js-after-restore.log)
- This is a known family of mirror-freeze issues ([#8346](https://github.com/nats-io/nats-server/issues/8346), [#6206](https://github.com/nats-io/nats-server/issues/6206)). The 2.15 fix ([#8384](https://github.com/nats-io/nats-server/pull/8384)) detects a recreated source by `Nats-Stream-Identity`. Here the same assignment was re-instantiated on an empty disk, so the identity probably did not change. **[?]** Candidate upstream report, not filed.
- Promotion after losing the origin metro: delete the dead origin (127 ms) and remove the mirror config (127 ms). The SJC mirror stays pinned to the deleted origin.

## 5. Kafka waits for the farthest

[Apache Kafka introduction](https://kafka.apache.org/44/getting-started/introduction/) · [Confluent Kafka docs](https://docs.confluent.io/kafka/overview.html)

A bootstrap address starts metadata discovery. Clients then reach advertised broker listeners and write to partition leaders. Verify each advertised endpoint over the gVPC.

### 5.1 Ack path **[V]**

| Layout | `acks=all` p50 | Evidence |
|---|---|---|
| RF3 inside DFW | 1.9 ms | [k-lopsided-acks.log](assets/lab/topo/ev/k-lopsided-acks.log) |
| Lopsided RF3 (DFW, DFW, IAD), `min.insync.replicas` 2 | 38.6 ms | same |
| Stretched RF3, leader DFW / IAD / SJC | 49 / 64.5 / 64.8 ms | [kafka-acks.log](assets/lab/geo/ev/kafka-acks.log) |
| `acks=1`, local | 0.4–1 ms | same |

`min.insync.replicas=2` did not shorten `acks=all`. The leader waits for the whole ISR. NATS R3 waits only for the nearest follower.

### 5.2 Losing the far replica **[V]**

The IAD broker was deleted from the lopsided set. The ISR dropped to the two DFW brokers immediately, throughput went from 26/s to about 1,100/s with no errors, and the cross-metro copy was silently gone. Producers get no signal. Alert on ISR membership by rack. [k-remote-replica-loss.log](assets/lab/topo/ev/k-remote-replica-loss.log)

### 5.3 Other results **[V]**

| Test | Result |
|---|---|
| Follower fetching (`broker.rack` + client `rackId`) | Worse end-to-end latency: SJC consumer of a DFW-led partition p50 93 ms from the leader vs 240 ms from the local follower. Saves WAN bytes, not latency. [kafka-follower-fetch.log](assets/lab/geo/ev/kafka-follower-fetch.log) |
| Broker deleted and recreated empty | ISR back to 3/3 in about 1 minute (small topic). Leadership did not rebalance. [kafka-iad-replaced.log](assets/lab/geo/ev/kafka-iad-replaced.log) |
| Config change rolled one broker at a time on ephemeral disks | All 1,160 records kept. Changing all three Workloads at once would wipe the cluster |
| MirrorMaker 2 from a DFW cluster to a one-broker IAD cluster | 500/500 copied. Offset translation broke: MM2 put `mm2-offset-syncs.iad.internal` on the source cluster with the target's RF=1, it landed on the deleted IAD broker, and that partition has no leader. [k-mm2.log](assets/lab/topo/ev/k-mm2.log) |
| Share groups (4.4), one partition led from SJC, consumers in three metros, 900 tiny records | SJC got all 900. The nearest consumer wins when there is no per-record work. Not a fairness test **[?]**. [kafka-share-groups.log](assets/lab/geo/ev/kafka-share-groups.log) |

### 5.4 One NLB, one broker per metro **[V]**

One NetworkLoadBalancer with a TCP listener (443 → broker port 9094) and one NetworkService selecting the three broker Workloads. Each location got its own IPv6 address and hostname `<location>.<label>.datumproxy.net`, and each address hashes only to that location's broker. Advertising `EXTERNAL://<location>.<label>.datumproxy.net:443` per broker gave a working external Kafka: a client bootstrapped on the SJC hostname, got three per-metro brokers, and produced `acks=all` to all 6 partitions (108–198 ms from DFW). [kafka-nlb-from-compute.log](assets/lab/geo/ev/kafka-nlb-from-compute.log)

- IPv4 address claims hit project quota. IPv6-only worked.
- The pattern breaks at more than one broker per metro: it needs a listener or port per broker.

## 6. S2 has one owner

[Hosted API](https://s2.dev/) · [Lite modes](https://github.com/s2-streamstore/s2#s2-lite)

S2 Lite runs the API in one process. Without a bucket or local root it runs in memory. A bucket gives that process object-backed durability. Scaling the number of independent Lite servers is a change to data ownership.

### 6.1 Data model **[V]**

Details and raw output in [s2lab/FINDINGS.md](assets/lab/s2lab/FINDINGS.md) and [tour.txt](assets/lab/s2lab/ev/tour.txt).

- Streams are created on first append. Appends are atomic batches of up to 1,000 records and 1 MiB. `match_seq_num` gives optimistic concurrency, and a stale value returned `412`.
- Fencing tokens are cooperative: an append with no token still succeeded.
- 50 concurrent single appends were acknowledged with 5 order inversions. Use an append session or one writer.
- 20k streams used 237 MB RSS. Stream-per-entity is cheap on one node.

### 6.2 Ack latency **[V]**

Sequential append p50 with a TCP delay proxy in front of the object store: [flush-vs-rtt.log](assets/lab/s2lab/ev/flush-vs-rtt.log)

| Store RTT | Flush 50 ms (default) | Flush 10 ms |
|---|---|---|
| 0 | 51 | 11 |
| 20 | 51 | 36 |
| 50 | 107 | 67 |
| 100 | 157 | 117 |
| 200 | 257 | 217 |

Any store under about 50 ms is invisible at the default flush. That is why DFW, IAD and SJC writers all measured about 51 ms against a DFW store. [s2-placement.log](assets/lab/geo/ev/s2-placement.log)

### 6.3 The WAL trap **[V]**

With a split WAL (local WAL, remote main store), 20 records were acked. Main store held 6 objects, WAL store 23. The writer and its WAL store were then lost together. Reopening the path with a fresh WAL store came up healthy but empty: `basins: []`, and a tail returned `basin_not_found`. Nothing flagged that records had been lost. A metro-local WAL makes that metro's disk the durability boundary. [wal-loss.txt](assets/lab/s2lab/ev/wal-loss.txt)

### 6.4 Two Lite servers, one path **[V]**

The newest opener wins. B opened the path about 2 s after A and fenced it. A stayed running but returned 500 `detected newer DB client` for reads and writes, and its `/health` returned 503. Restarting A took ownership back, so naive restart loops flap. [fencing.txt](assets/lab/s2lab/ev/fencing.txt)

### 6.5 Standby takeover across metros **[V]**

One Workload per metro, each with a supervisor and a router ([s2ha.cjs](assets/lab/s2lab/s2ha.cjs), [sup.sh](assets/lab/s2lab/sup.sh), [router.js](assets/lab/s2lab/router.js)). A supervisor stays standby while any peer's `/health` returns 200. Otherwise it waits `rank × 20 s` (DFW 0, IAD 1, SJC 2), re-checks and opens the path. It steps down after 3 failed local health checks. One NetworkService behind one anycast ALB fronts all three routers.

| Run | Event | Write outage | Records |
|---|---|---|---|
| 1 | Delete owner DFW, IAD promotes | About 23 s | seq 39 → 40, no gap |
| 2 | Redeploy DFW | None, DFW stayed standby | |
| 2 | Delete owner IAD, DFW promotes | About 2.6 s | Continuous |
| 2 | SSE reader during the same failover | Reader stalled silently for 90 s | Last record 274 |
| 3 | Delete owner DFW, reader with 8 s stall timeout and `Last-Event-ID` | About 25 s | 0–605, no gaps, no duplicates |

Evidence: [failover1.log](assets/lab/s2lab/ev/failover1.log), `failover2-*`, `failover3-*`. The object store (rclone on a DFW instance) was the single point of failure and was kept alive. A real deployment needs a store outside the Compute failure domain. Failover time is a dial: rank backoff against the risk of two promoters fencing each other, which is safe but noisy.

### 6.6 Home metro per basin **[V]**

One ALB hostname with three rules, each matching the `s2-basin` header by regex (`^dfw-|^iad-|^sjc-`) and an exact token, routes to that metro's Lite owner. Appends from an SJC edge took 125 ms (SJC home), 176 ms (DFW) and 275 ms (IAD). Requests without the token returned 404 at the edge. [s2-home-routing.log](assets/lab/s2lab/ev/s2-home-routing.log)

### 6.7 Cross-metro mirror **[V]**

Three racing workers (2 in SJC, 1 in IAD) copied a DFW stream using read plus `match_seq_num` append: 400 of 400 records, identical sequence and body. Losers got 412 and skipped ahead. The IAD worker lost all 198 races. Lag p50 168 ms. [s2-mirror-race.log](assets/lab/topo/ev/s2-mirror-race.log)

## 7. Ingress

Give a publisher one HTTPS URL. Put a small handler behind the ALB, run it in more than one metro, and have each copy send a customer's events to the same owner. If a 200 means "we can replay this", the handler has to wait for the durable write, so moving it closer saves only part of the trip. Keep administration and native broker listeners private. This layout is a proposed design **[N]**. The edge-only pieces measured above are the NSQ `/mpub` landing (§3.2), the NATS leaf (§4.1), the S2 SSE tail (150 s idle, about 220 ms append-to-event) and the Kafka NLB (§5.4).

## 8. Data type to pattern

| Data | Guarantee wanted | Pattern that matched |
|---|---|---|
| Orders, payments, ledger | No acked loss, survives a metro, ordered | NATS R5 2+2+1 or spread R3 (about 40 ms). S2 single owner on an off-metro store with fencing takeover. Stretched Kafka pays the farthest metro (49–65 ms) |
| High-volume telemetry | Throughput. An RPO of about one-way latency is fine | NATS local R3 plus mirrors (0.74 ms, 21k/s, 20 ms copy). Kafka local RF3 plus MM2 |
| Background jobs | At-least-once, near the producer | NATS queue groups per metro. NSQ if losing backlog on restart is acceptable |
| Per-entity streams | Replay from a cursor, single writer | S2 home metro per basin plus a `match_seq_num` mirror for read locality |

## 9. What to measure before expanding

Record publish-to-ack and publish-to-processing latency separately, partitioned by producer metro and state owner. Increase worker count with the same key distribution and check whether backlog drains faster. If one key owns most of the backlog, adding generic workers can leave the bottleneck intact. Stop one worker after its side effect and before its acknowledgement and count duplicates. For a planned owner replacement, record the last acknowledged message ID, restart, replay and reconcile IDs. Run these tests independently of an ingress failover.

## 10. Caveats and open questions

- Metro loss was simulated by deleting Workloads, which is probably a graceful shutdown. Hard partitions (Kafka's 30 s `replica.lag.time.max.ms` stall, NATS ack loss in flight) were not reproduced. **[?]**
- Three Instances "in DFW" are three Instances in one Datum location. Whether they share hosts or power is undocumented. **[?]**
- NATS used d1-micro, so throughput compares patterns, not hardware ceilings.
- Public probe from Dallas to the IAD NLB address took 27.7 ms against 39 ms over the gVPC. One sample. **[?]** Ask the network team whether the overlay path is longer than transit.
- Hosted S2 durability and throughput under load were not tested. Lite was run against rclone as the object store.
- The GIFs are replays of recorded logs, with the clock compressed where the frame says so. Figures and GIFs are generated by [figures.py](assets/lab/figures.py) and [gifs.py](assets/lab/gifs.py), and were checked as PNG frames, not yet in a browser at phone width.

## 11. Rerun

Prerequisites: `datumctl` signed in, Node 22+, `jq`, and a project with Compute in the three US metros. Full notes in [assets/lab/README.md](assets/lab/README.md).

```sh
export DATUM_PROJECT=<your-project>
cd assets/lab/geo && node lab.cjs deploy
openssl rand -hex 12 > .token
datumctl apply -f ctl-proxy.json
echo https://<alb-host>.datumproxy.net > .url
npm i kafkajs@2.2.4 nats@2.29.3 nsqjs@0.12.1 esbuild@0.28.2
npx esbuild runner-src.cjs --bundle --platform=node --target=node22 --outfile=runner.cjs
./up.sh
./x.sh dfw t/rtt.js
cd ../topo && node lab.cjs deploy
```

Platform notes: `datumcloud-d1-micro-1` must be spelled with dashes. A ConfigMap volume of about 560 KB hangs the Instance at "runtime starting", which is why the runner is uploaded over the ALB. `compute exec` needs a direct peer-to-peer path and fails behind an HTTP-only proxy.

## 12. Teardown

```sh
node assets/lab/geo/lab.cjs destroy && node assets/lab/topo/lab.cjs destroy
datumctl delete httpproxy g-ctl g-s2ha g-s2home
datumctl get workloads,networkservices,httpproxies,networkinterfaces
```

State at capture: every lab Workload, NetworkService, HTTPProxy and ConfigMap was deleted on 26 Nov 2026, and an inventory returned nothing from the lab. `.token`, `.url` and `runner.cjs` are not committed. Torn-down ALB and NLB hostnames are `<alb-host>` and `<nlb-label>`, and the lab token is `‹redacted›`.
