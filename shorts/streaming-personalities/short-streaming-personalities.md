---
title: Four queues, four personalities, one Datum
author: Daniel Lotterman
date: Draft, Nov 2026
reference file: https://github.com/datum-labs/shorts/blob/main/shorts/streaming-personalities/short-streaming-personalities-reference.md
---

<!-- TODO hero: assets/00-streaming-personalities.svg (not yet drawn) -->

*Datum Compute · NSQ 1.3.0 · NATS 2.15.3 · Kafka 4.4.0 · S2 Lite 0.50 · captured 24–26 Nov 2026*

We explored streaming on Datum Compute. The platform stayed the same for every run: the same three metros, the same private network, the same disposable Instance disks. What changed was the queue we put on it. Each stream or queue application had its own personality, and Datum's placement, network and storage model brought that personality out in a different way.

This short follows one idea through four systems: **what does this application count, and where on Datum does that count happen?**

## What stays the same

Compute runs in three metros: `us-central-1` (DFW), `us-east-1` (IAD) and `us-west-1` (SJC). The project's gVPC gives Instances private IPv6 names across all three. Round-trip times we measured between them:

| Path | TCP connect p50 |
|---|---|
| Inside one metro | 0.3–0.7 ms |
| DFW ↔ IAD | 39 ms |
| DFW ↔ SJC | 44 ms |
| IAD ↔ SJC | 63 ms |

Two more constants. A public URL is an anycast ALB, and it sends a caller to the nearest metro. An Instance's disk does not survive a rollout or restart: the replacement starts empty.

[Platform notes](short-streaming-personalities-reference.md#1-what-datum-supplies)

## NSQ is a good neighbour

```bash
curl -fsS -d hello "$DFW/pub?topic=postcard"
curl -fsS "$DFW/stats?format=json"    # postcard, depth 1
curl -fsS "$IAD/stats?format=json"    # topics: []
```

We started NSQ in Dallas, added a placement in Ashburn and sent five bytes from Ashburn to Dallas. Both daemons answered their health checks. Only Dallas had heard of the topic.

```mermaid
flowchart LR
  P[Probe in Ashburn] -->|POST hello over gVPC| D[Dallas nsqd]
  D --> T[postcard · depth 1]
  P -->|read local stats| A[Ashburn nsqd]
  A --> E[zero topics]
```

*An nsqd does not know its neighbours hold work. Lookupd only tells consumers where to look.*

NSQ does no replication and no placement. That turned out to be a feature. With a daemon and a reader in every metro, about 97% of each reader's messages came from the daemon in its own metro, with no configuration. Locality fell to about 62% once each message cost 20 ms of work, because readers were no longer waiting on the network.

The cost is on the restart path. We queued 500 messages on the SJC daemon and ran `datumctl compute restart`. The topic and channel were gone.

**On Datum:** NSQ is the right neighbour for work you can regenerate. Put a daemon beside each producer. Accept that the backlog lives on one Instance's disk.

[NSQ details](short-streaming-personalities-reference.md#3-nsq-the-good-neighbour)

## NATS counts votes

JetStream acknowledges a write when a majority has it. On Datum, you choose where the majority sits.

| Layout (writer in DFW) | Ack p50 | If DFW is lost |
|---|---|---|
| 3 replicas in DFW, mirrors in IAD and SJC | 0.74 ms | Writes fail, mirrors hold the data |
| 2 in DFW, 1 in SJC | 0.5 ms | Read-only: 1 of 3 left |
| IAD, IAD, DFW (majority across metros) | 40 ms | Keeps accepting writes |

*Same app, same disk, about 50× apart in ack time. The difference is where the second vote sits. [Diagram source](assets/diagrams/f-major.mmd).*

The same personality showed up on the restart path, in a good way. Restarting the leader of a stretched three-replica stream moved leadership, and the replacement rejoined with all 1,250 messages intact. On Datum, replication is the only durability there is. NATS counts replicas, so it has some.

It has one trap. A single-replica stream with a mirror, restarted onto an empty disk, came back empty and accepted new writes from sequence 1. Both mirrors froze at 1,242 and reported `lag: 0`.

**On Datum:** pick the majority's location deliberately. Spread it for a metro-loss guarantee, keep it local for speed. Avoid single-replica streams.

[NATS details](short-streaming-personalities-reference.md#4-nats-counts-votes)

## Kafka waits for the farthest

`acks=all` waits for every in-sync replica. That makes the most distant replica the price of every write.

| Replica set, producer in DFW | `acks=all` p50 |
|---|---|
| 3 brokers in DFW | 1.9 ms |
| DFW, DFW, IAD | 38.6 ms |
| DFW, IAD, SJC | 49–65 ms |

We then deleted the IAD broker from the lopsided set. Writes went from 26/s to about 1,100/s with zero errors. The topic was now quietly metro-local, and the producers were never told.

Kafka paid off elsewhere. One NetworkLoadBalancer fronting one broker per metro gave each metro its own public hostname. A client bootstrapped on the SJC name, learned all three brokers and produced to six partitions. It stops working once you want more than one broker per metro.

**On Datum:** Kafka suits a cluster that lives in one metro, where the ISR can be fast. Alert on ISR membership by metro, because `min.insync.replicas` counts replicas, not places.

[Kafka details](short-streaming-personalities-reference.md#5-kafka-waits-for-the-farthest)

## S2 has one owner

S2 Lite is a log per entity over plain HTTP, made durable by an object store, with one writer process per bucket path. It does not replicate between servers. Ownership moves by fencing, and the bucket does the copying.

- **Latency:** sequential appends took about 51 ms from DFW, IAD and SJC alike. The default 50 ms flush tick dominates, so any store closer than about 50 ms is invisible.
- **Takeover:** three Lite Instances shared one path, with a supervisor on each. When we deleted the owner, the next-ranked metro took over. Writes stopped for about 23 s. A reader with a stall timeout and `Last-Event-ID` saw records 0 to 605 with no gaps and no duplicates.
- **Mirroring:** three workers raced to copy a DFW stream into SJC using `match_seq_num` appends. The result was 400 of 400 records, identical in sequence and body. The losers got a 412 and skipped ahead.

The trap: a writer and its local WAL lost together reopened the path healthy and empty, with no error.

**On Datum:** S2 on Datum is "one home metro per basin, with an ALB as the router". The bucket needs to live outside the Compute failure domain.

[S2 details](short-streaming-personalities-reference.md#6-s2-has-one-owner)

## How the personalities map to Datum

| | Counts | Datum placement that fits | What Datum's disk does to it |
|---|---|---|---|
| **NSQ** | Nothing. Each daemon is on its own | One daemon per metro beside its producers | Backlog lost on restart |
| **NATS** | A majority | Choose the majority's metros. Mirrors for the rest | Survives if replicated. Single replicas diverge silently |
| **Kafka** | Every in-sync replica | One cluster in one metro, or one broker per metro behind an NLB | Roll one broker at a time. All at once wipes the cluster |
| **S2** | One owner per path | A home metro per basin, with standby takeover | Needs an external bucket |

And the data that fit each, from our measurements:

| If you have | Start with |
|---|---|
| Orders, payments, ledger events | NATS with a cross-metro majority, or S2 with fencing takeover |
| High-volume telemetry | NATS local replicas plus mirrors, or Kafka in one metro |
| Background jobs | NATS queue groups per metro, or NSQ if losing backlog is acceptable |
| Per-entity streams (sessions, rooms, docs) | S2 with a home metro per basin |

The common lesson: before picking a queue for Datum, ask what it counts, and put that count where you want it to happen.

Metro loss here meant deleting a Workload, which is probably a graceful shutdown. Hard partitions were not tested.

[Lab commands, observed results and operator notes](short-streaming-personalities-reference.md) · [Visual summary](assets/metro-visual.html)
