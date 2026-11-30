---
title: Four queues, four personalities, one Datum
author: Daniel Lotterman
date: Draft, Nov 2026
reference file: https://github.com/datum-labs/shorts/blob/main/shorts/streaming-personalities/short-streaming-personalities-reference.md
---

![NSQ, NATS, Kafka and S2 plus Datum](assets/00-streaming-personalities.svg)

*Datum Compute · NSQ 1.3.0 · NATS 2.15.3 · Kafka 4.4.0 · S2 Lite 0.50 · captured 24–26 Nov 2026*

Every queue has a personality, and the most telling part is how much it cares about its neighbours. NSQ cares about nothing outside its own process. Kafka cares about every replica it has. NATS wants a majority, and S2 wants exactly one owner. We ran all four on Datum Compute, where the metros, the network and the disposable Instance disks stay the same, and watched what each personality did with them.

![Four cards: NSQ counts nothing, NATS counts a majority, Kafka counts every in-sync replica, S2 counts one owner](assets/01-four-counts.png)

*What each one waits for before it calls a write safe.*

## What stays the same

Compute runs in three metros: `us-central-1` (DFW), `us-east-1` (IAD) and `us-west-1` (SJC). The project's gVPC gives Instances private IPv6 names across all three. Round-trip times we measured between them:

| Path | TCP connect p50 |
|---|---|
| Inside one metro | 0.3–0.7 ms |
| DFW ↔ IAD | 39 ms |
| DFW ↔ SJC | 44 ms |
| IAD ↔ SJC | 63 ms |

![Three metros, SJC, IAD and DFW, with 63 ms between SJC and IAD, 44 ms between SJC and DFW, 39 ms between DFW and IAD, and a client reaching them through the anycast ALB](assets/02-metros.png)

*Round trips between metros, TCP connect p50, and the public entry point.*

Two more constants. A public URL is an anycast ALB that sends a caller to the nearest metro. An Instance's disk does not survive a rollout or restart; the replacement starts empty.

[Platform notes](short-streaming-personalities-reference.md#1-what-datum-supplies)

## NSQ is a good neighbour

```bash
curl -fsS -d hello "$DFW/pub?topic=postcard"      # OK
curl -fsS "$DFW/stats?format=json"                # postcard: depth 1, message_count 1, message_bytes 5
curl -fsS "$IAD/stats?format=json"                # "topics": []
```

NSQ keeps its state in one process and leaves the rest to you. You run one `nsqd` beside each producer, and nothing else coordinates them. We started one in Dallas, added one in Ashburn and sent five bytes from Ashburn to Dallas. Both answered their health checks. Only Dallas had heard of the topic.

![A probe in Ashburn posts hello to the Dallas nsqd, which shows topic postcard at depth 1. The Ashburn nsqd shows no topics. Lookupd tells consumers where to look](assets/03-nsq-neighbour.png)

*An nsqd does not know its neighbours hold work. Lookupd only tells consumers where to look.*

That fits Datum, because Datum adds nothing for it to coordinate. With a daemon and a reader in every metro, about 97% of each reader's messages came from the daemon in its own metro, with no configuration. Locality fell to about 62% once each message cost 20 ms of work, because readers were no longer waiting on the network.

It doesn't fit the disk. We queued 500 messages on the SJC daemon and ran `datumctl compute restart`. The topic and channel were gone.

```bash
datumctl compute restart g-nsq-sjc
curl -fsS "$SJC/stats?format=json"    # topic absent
```

**On Datum:** NSQ is the right neighbour for work you can regenerate. Put a daemon beside each producer and accept that the backlog lives on one Instance's disk.

[NSQ details](short-streaming-personalities-reference.md#3-nsq-the-good-neighbour)

## NATS counts votes

NATS wants a vote. JetStream acknowledges a write when a majority of replicas has it, so on Datum the question is where the majority sits.

| Layout (writer in DFW) | Ack p50 | If DFW is lost |
|---|---|---|
| 3 replicas in DFW, mirrors in IAD and SJC | 0.74 ms | Writes fail, mirrors hold the data |
| 2 in DFW, 1 in SJC | 0.5 ms | Read-only: 1 of 3 left |
| IAD, IAD, DFW (majority across metros) | 40 ms | Keeps accepting writes |

![Three NATS layouts with the writer in DFW: three replicas in DFW acknowledge in 0.74 ms and writes fail if DFW is lost, two in DFW and one in SJC acknowledge in 0.5 ms and go read-only, and IAD, IAD, DFW acknowledge in 40 ms and keep accepting writes](assets/04-nats-majority.png)

*Same app, same disk, about 50× apart in ack time. The difference is where the second vote sits.*

![Three panes: a metro map showing each layout's replicas and the write travelling to its majority, bars for ack p50 per layout with what survives a DFW loss, and the recorded output below](assets/10-nats-majority.gif)

*Replay of the three runs. Pulses are slowed 20×, so 1 s on screen is 50 ms.*

The restart path shows the same personality. Restarting the leader of a stretched three-replica stream moved leadership, and the replacement rejoined with all 1,250 messages intact. On Datum, replication is the only durability there is, and NATS replicates.

![Three panes: the NSQ daemon in SJC is restarted and its topic is absent afterwards, then the NATS stream leader in SJC is restarted, leadership moves to DFW and all 1,250 messages are still there](assets/11-same-restart.gif)

*The same `datumctl compute restart`, two outcomes. Recorded results, replayed.*

The trap is a stream with one replica. A single-replica stream with a mirror, restarted onto an empty disk, came back empty and accepted new writes from sequence 1. Both mirrors froze at 1,242 and reported `lag: 0`.

![Before the restart the origin stream and both mirrors hold 1,242 messages. After it, the origin holds 0 and both mirrors are frozen at 1,242 with lag 0](assets/05-nats-trap.png)

```json
{"ORD":     {"first": 0, "last": 0,    "msgs": 0},
 "ORD_SJC": {"first": 1, "last": 1242, "msgs": 1242, "lag": 0},
 "ORD_IAD": {"first": 1, "last": 1242, "msgs": 1242, "lag": 0}}
```

**On Datum:** put the majority where you want the guarantee: spread for metro loss, local for speed. Avoid single-replica streams.

[NATS details](short-streaming-personalities-reference.md#4-nats-counts-votes)

## Kafka waits for the farthest

Kafka does the opposite of NSQ. It works hard to keep every replica of a partition in step, and `acks=all` waits for all of the in-sync ones. On a network where the metros are 39 to 63 ms apart, that makes the farthest replica the price of every write.

| Replica set, producer in DFW | `acks=all` p50 |
|---|---|
| 3 brokers in DFW | 1.9 ms |
| DFW, DFW, IAD | 38.6 ms |
| DFW, IAD, SJC | 49–65 ms |

![Three Kafka replica sets with the producer in DFW and bars for the acks=all p50: DFW, DFW, DFW is 1.9 ms, DFW, DFW, IAD is 38.6 ms, and DFW, IAD, SJC is 49 to 65 ms](assets/06-kafka-farthest.png)

*The farthest in-sync replica is the price of every write.*

Kafka also adapts quietly. We deleted the IAD broker from the lopsided set, and the in-sync set shrank to match. Writes went from 26/s to about 1,100/s with zero errors. The topic had become metro-local, and the producers were never told.

```bash
datumctl delete workload t-k-iad3      # the IAD broker
# ISR [1,2,4] -> [1,2]   ok 58,024   fail 0   maxAckGapMs 68
```

![Three panes: the IAD broker leaves the in-sync set, the writes-per-second line jumps from about 26 to about 1,100, and the produce result is below](assets/13-kafka-drop-iad.gif)

*Recorded run, 75 s shown in 10 s. The marker sits where the rate jumps.*

Datum's load balancing suits Kafka's shape, though. One NetworkLoadBalancer fronting one broker per metro gave each metro its own public hostname. A client bootstrapped on the SJC name, learned all three brokers and produced to six partitions. It stops working once you want more than one broker per metro.

![A Kafka client bootstraps on the us-west-1 name of one NLB, learns the three per-metro broker names, and produces to all of them](assets/07-kafka-nlb.png)

```yaml
kind: NetworkLoadBalancer
spec:
  listeners: [{name: kafka, port: 443, protocol: TCP}]
---
kind: NetworkService
spec:
  networkInterfaces: {selector: {matchExpressions: [{key: compute.datumapis.com/workload-name, operator: In, values: [g-kafka-dfw, g-kafka-iad, g-kafka-sjc]}]}}
  ports: [{name: ext, port: 9094}]
  ...
```

**On Datum:** Kafka suits a cluster that lives in one metro, where the in-sync set can be fast. Alert on its membership by metro, because `min.insync.replicas` counts replicas, not places.

[Kafka details](short-streaming-personalities-reference.md#5-kafka-waits-for-the-farthest)

## S2 has one owner

S2 Lite takes the strictest line. It is a log per entity over plain HTTP, made durable by an object store, with one writer process per bucket path and no replication between servers. If the owner dies, another takes over by fencing, and the bucket does the copying.

![One S2 Lite owner in DFW and ranked standbys in IAD and SJC, all on one object-store bucket path, with an ALB routing to the healthy owner](assets/08-s2-one-owner.png)

- **Latency:** sequential appends took about 51 ms from DFW, IAD and SJC alike. The default 50 ms flush tick dominates, so any store closer than about 50 ms is invisible.
- **Takeover:** three Lite Instances shared one path, with a supervisor on each. When we deleted the owner, the next-ranked metro took over. Writes stopped for about 23 s in one run and 25 s in another. A reader with a stall timeout and `Last-Event-ID` saw records 0 to 605 with no gaps and no duplicates.
- **Mirroring:** three workers raced to copy a DFW stream into SJC using `match_seq_num` appends. The result was 400 of 400 records, identical in sequence and body. The losers got a 412 and skipped ahead.

![Three panes: the DFW owner is deleted, the IAD standby waits its rank and opens the path, one tick per write request turns from green to red and back, and the writer log is below](assets/12-s2-takeover.gif)

*Recorded run, waits compressed. The write outage was 25 s, and the reader saw records 0 to 605 with no gaps.*

```text
w51   200 dfw  seq 496  335ms
w52   502   -    -        237ms
w53   503   -    -        151ms
...                       (50 more 503s)
w104  200 iad  seq 497  431ms
```

```text
sjc worker  won 97   lost 412 ×103
sjc worker  won 103  lost 412 ×97
iad worker  won 0    lost 412 ×198      dst == src: 400 of 400, identical
```

The trap: a writer and its local WAL lost together reopened the path healthy but empty. There were no basins, and the next tail returned `basin_not_found`. Nothing flagged that records had been lost.

**On Datum:** give each basin one home metro, with an ALB as the router, and keep the bucket outside the Compute failure domain.

[S2 details](short-streaming-personalities-reference.md#6-s2-has-one-owner)

## How the personalities map to Datum

![A four-row map from each system to what it counts, the Datum placement that fits, and what Datum's disk does to it: NSQ loses its backlog on restart, NATS survives if replicated, Kafka must roll one broker at a time, S2 needs an external bucket](assets/09-personality-map.png)

What fits each, from our measurements:

| If you have | Start with |
|---|---|
| Orders, payments, ledger events | NATS with a cross-metro majority, or S2 with fencing takeover |
| High-volume telemetry | NATS local replicas plus mirrors, or Kafka in one metro |
| Background jobs | NATS queue groups per metro, or NSQ if losing backlog is acceptable |
| Per-entity streams (sessions, rooms, docs) | S2 with a home metro per basin |

Metro loss here meant deleting a Workload, which is probably a graceful shutdown. Hard partitions were not tested.

[Lab commands, observed results and operator notes](short-streaming-personalities-reference.md)
