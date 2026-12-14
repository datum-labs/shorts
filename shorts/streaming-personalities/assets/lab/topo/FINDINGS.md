# Redundancy permutations: in-metro quorum, async copies, stretched, lopsided · 26 Nov 2026

Generator: [lab.cjs](lab.cjs) (NATS 2.15.3 on d1-micro, Kafka 4.4.0 on d1-standard-2). Tests: [t/](t/). Evidence: [ev/](ev/). Clients ran in the geo lab's per-metro containers. Round-trip times: DFW–IAD 39 ms, DFW–SJC 44 ms, IAD–SJC 63 ms.

## Measured matrix (writer in DFW unless noted)
| Pattern | Ack p50 | Pipelined | Lose one node | Lose the home metro | Evidence |
|---|---|---|---|---|---|
| NATS R3 inside DFW (3 instances), mirrors R3 in IAD and R1 in SJC via gateways | **0.74 ms** | **21k/s** | Leader deleted under load: **0 failed publishes** in 262,860 | Writes fail for 26 s, then `stream is offline`. Mirrors held 334,700 against 334,680 acked (**no acked loss**, graceful delete). Promotion = delete dead origin (127 ms) + remove mirror config (127 ms). The SJC mirror stays pinned to the deleted origin. | [ev/nl-*](ev/) |
| NATS mirror visibility (async copy) | — | — | — | IAD 19 ms, SJC 23 ms p50 (≈ one-way), p99 ~90 ms. Right after a burst the IAD R3 mirror held 401/600 while reporting `mirrorLag: 0`. | [ev/nl-mirror-visible.log](ev/nl-mirror-visible.log) |
| NATS stretched R3 lopsided (DFW, DFW, SJC) | **0.5 ms** | 2.5k/s | — | **Read-only**: 400 msgs readable, publish 503 (1/3 left) | [ev/ny-*](ev/) |
| NATS stretched R3 "spread" (IAD leader, IAD, DFW) | 40 ms | 3.2k/s | — | Survived, writes OK | [ev/ny-*](ev/) |
| NATS stretched R5 (2 DFW, 2 IAD, 1 SJC) | 39 ms (3rd member = nearest remote) | 3.5k/s | — | Survived, writes OK; meta 3/5 | [ev/ny-*](ev/) |
| Kafka RF3 inside DFW (3 brokers), acks=all | **1.9 ms** | — | — | — | [ev/k-lopsided-acks.log](ev/k-lopsided-acks.log) |
| Kafka lopsided RF3 (DFW, DFW, IAD), min.insync 2 | **38.6 ms** (farthest ISR member) | 26/s sequential | IAD broker deleted: ISR → {DFW, DFW} immediately (controlled shutdown), throughput **26/s → ~1,100/s**, no errors. **Cross-metro copy silently gone**; producers get no signal. | — | [ev/k-remote-replica-loss.log](ev/k-remote-replica-loss.log) |
| Kafka DFW cluster → MirrorMaker 2 → 1-broker IAD cluster | local | — | — | 500/500 copied to `dfw.orders1`. Offset translation **broken**: MM2 put `mm2-offset-syncs.iad.internal` on the *source* cluster with the RF=1 meant for the target, it landed on the deleted IAD broker, and that partition has no leader forever | [ev/k-mm2.log](ev/k-mm2.log) |
| S2 Lite stream in DFW → mirror via read + `match_seq_num` append in SJC | 51 ms source ack | — | — | 3 racing mirror workers (2 SJC, 1 IAD): 400/400 records, **identical seq + body**, losers got 412 and skipped ahead; the IAD worker lost all 198 races (farther from target). Lag p50 168 ms. Exactly-once copy with no coordinator. | [ev/s2-mirror-race.log](ev/s2-mirror-race.log) |

Earlier rounds that complete the picture: stretched Kafka RF3 across 3 metros 49–65 ms ([../geo/ev/kafka-acks.log](../geo/ev/kafka-acks.log)); stretched NATS R3 44–106 ms ([../geo/ev/js-pub.log](../geo/ev/js-pub.log)); R1 + mirror freezes after the origin restarts empty ([../geo/ev/js-after-restore.log](../geo/ev/js-after-restore.log)); S2 cross-metro takeover by fencing ([../s2lab/FINDINGS.md](../s2lab/FINDINGS.md)); NSQ backlog lost on restart ([../geo/ev/nsq-restart-backlog.log](../geo/ev/nsq-restart-backlog.log)).

## What the systems' opinions turn out to be
- **NATS counts a quorum.** The ack waits for the fastest majority. Where the majority sits is therefore a direct latency/availability dial:
  - majority in one metro: sub-ms acks, read-only after that metro is lost;
  - majority needs a second metro: one WAN hop of latency, survives a metro.
  - Placement tags cannot express "one per metro". A tag must match *every* replica, and random placement never produced DFW+IAD+SJC in 31 tries. `jetstream.unique_tag` fixes this but applies to every stream in the cluster, which rules out lopsided streams.
- **Kafka counts the ISR.** acks=all waits for every in-sync member, so a lopsided replica set buys nothing: the far replica sets the price (38.6 ms vs 1.9 ms). The far replica can leave the ISR without errors, and the topic quietly becomes metro-local. `min.insync.replicas` counts replicas, not metros. Alert on ISR membership by rack.
- **S2 has one owner and makes the bucket do replication.** Redundancy inside the metro is whatever the object store provides. Copies across metros are easy and exact because append-with-`match_seq_num` is idempotent: anyone can run the mirror, any number of times.
- **NSQ does not replicate.** Redundancy is the producer's job (publish twice and dedupe downstream) or a bridge's (`nsq_to_nsq`). Either way, the backlog is gone on any instance restart.

## Data type → pattern (from these measurements)
| Data | Guarantee wanted | Pattern that matched |
|---|---|---|
| Orders, payments, ledger events | No acked loss, survives a metro, ordered | NATS R5 2+2+1 or spread R3 (~40 ms); S2 single owner on an off-metro store + fencing takeover; Kafka stretched pays the farthest metro (49–65 ms) |
| High-volume telemetry, clickstream | Throughput, RPO of ~one-way latency is OK | NATS local R3 + mirrors (0.74 ms, 21k/s, 20 ms copy); Kafka local RF3 + MM2 (watch where MM2's internal topics live) |
| Background jobs, work queues | At-least-once, do it near the producer | NATS queue groups per metro (round 2: 100% local, failover to nearest); NSQ only if losing backlog on restart is acceptable |
| Per-entity streams (agent sessions, docs, rooms) | Replay from a cursor, single writer | S2 home metro per basin + `match_seq_num` mirror for read locality |

## Caveats
- Metro loss was simulated by deleting workloads, which is probably a graceful shutdown. Hard partitions (Kafka's 30 s `replica.lag.time.max.ms` stall, NATS ack loss in flight) were not reproduced.
- Three instances "in DFW" are three Instances in one Datum location; whether they share hosts or power is undocumented.
- Small instances (d1-micro for NATS): throughput figures compare patterns, not hardware ceilings.
