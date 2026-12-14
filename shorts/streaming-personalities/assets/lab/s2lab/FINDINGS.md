# S2 deep dive · 25 November 2026

S2 Lite 0.50.0 (musl release binary and `ghcr.io/s2-streamstore/s2:latest`), rclone 1.76.0 `serve s3` as the object store. Research reference: [../research/s2.md](../research/s2.md). Evidence: [ev/](ev/).

## Personality in one line
A log per entity, addressed over plain HTTP, made durable by object storage, with exactly one writer process per bucket path. S2 does not replicate between servers. Ownership moves by fencing, and data moves through the bucket.

## Data model, exercised ([tour.cjs](tour.cjs) → [ev/tour.txt](ev/tour.txt))
- Basins are namespaces with stream defaults: auto-create on append/read, retention, delete-on-empty. Basin names need 8–48 characters; a 4-character name returned 400.
- Streams are created implicitly on first append, are hierarchical by naming convention only, and list by prefix. A `/` in a stream name has to be `%2F` in the URL path: the raw path returned 404 (#635).
- An append is one atomic batch of ≤1000 records and ≤1 MiB. 1001 records or a 1.1 MiB record returned 422. The ack carries start, end and tail.
- `match_seq_num` gives optimistic concurrency. A stale value returned `412 {"seq_num_mismatch":4}`.
- Fencing tokens are **cooperative**.
  - A `fence` command record is an ordinary sequenced record that readers see.
  - An append with the wrong token returned 412.
  - An append with **no token still succeeded**.
  - Writer B took over by fencing to `writerB` while presenting `writerA`. Writer A then got 412.
- Trim is a command record with an 8-byte big-endian seq; reads then started at 3. Retention plus delete-on-empty is lazy: the stream was still listed 4 s after expiry.
- Reads start from a seq_num, a timestamp or a `tail_offset`.
  - A long poll with `wait=5` woke 1.5 s in, when the record arrived.
  - Reading beyond the tail returned 416 unless `clamp=true`.
- Client timestamps are clamped: one in the future was capped to arrival time, one in the past was raised to the stream's max.
- 50 concurrent single appends were acknowledged with 5 order inversions. Ordering between concurrent requests isn't guaranteed; use an append session or one writer.

## Lite at scale ([many.cjs](many.cjs) → [ev/many-streams.log](ev/many-streams.log))
| Streams | RSS |
|---|---|
| 1k | 44 MB |
| 5k | 85 MB |
| 20k | 237 MB |
| 20k after 70 s idle | 118 MB (streamers went dormant) |

- About 800 streams/s were created through 64 concurrent auto-create appends. The local-root store held 17 MB.
- Stream-per-entity is cheap on one node.

## Ack latency = f(store RTT, flush interval) ([bench.cjs](bench.cjs), [delay.cjs](delay.cjs) → [ev/flush-vs-rtt.log](ev/flush-vs-rtt.log))
Sequential append p50 (ms), with a TCP delay proxy in front of the S3 store:

| store RTT | flush 50 ms (default) | flush 10 ms |
|---|---|---|
| 0 | 51 | 11 |
| 20 | 51 | 36 |
| 50 | 107 | 67 |
| 100 | 157 | 117 |
| 200 | 257 | 217 |

- At the default flush, any store under ~50 ms RTT is invisible. That is why DFW, IAD and SJC writers all measured ~51 ms against a DFW store.
- Throughput with 32 concurrent single-record appends: ~600/s at ≤20 ms, 291/s at 50 ms, 79/s at 200 ms.
- Split WAL (local WAL, remote main store):

| Main store RTT | WAL | Flush | p50 ack |
|---|---|---|---|
| 200 ms | local S3 | 10 ms | 11 ms |
| 200 ms | local S3 | 50 ms | 51 ms |
| 200 ms | local filesystem | default | 6 ms |

  Main-store distance disappears from the write path.
- **The trap ([ev/wal-loss.txt](ev/wal-loss.txt)).**
  - Setup: 20 records acked with a split WAL. Main store held 6 objects, WAL store 23.
  - Then the writer and its WAL store were lost together, as in a lost metro.
  - Reopening the same path with a fresh WAL store came up **healthy and empty**: no basin, no records, no error.
  - Small writes live only in the WAL until a memtable flush. A metro-local WAL makes that metro's disk the durability boundary.

## Two Lite servers, one path ([ev/fencing.txt](ev/fencing.txt))
- **Newest opener wins.**
  - B opened the path ~2 s after A and fenced A.
  - B served A's acked records and continued the sequence.
  - A stayed running but returned 500 `detected newer DB client` for writes **and reads**. Its `/health` returned 503.
- **Restarting A took ownership back.** B became the 503 zombie. History stayed linear throughout, with no interleaved writes, but naive restart loops would flap ownership.

## Datum: self-promoting standby across metros ([s2ha.cjs](s2ha.cjs), [sup.sh](sup.sh), [router.js](router.js))
- **Workloads:** one per metro (`g-s2ha-{dfw,iad,sjc}`). Each runs:
  - an Alpine supervisor that downloads the musl `s2` binary (the image is distroless; Compute has internet egress);
  - a Node router.
- **Supervisor rule:**
  - Stay standby while any peer's `/health` returns 200.
  - Otherwise wait `rank × 20 s` (DFW 0, IAD 1, SJC 2), re-check, then open the shared path.
  - Step down after 3 failed local health checks.
- **Router:** probes all three `/health` endpoints every 500 ms and proxies to the 200 one. It adds `x-s2-owner` and `x-router` headers and requires the lab token.
- **Front door:** one NetworkService selecting all three workloads, behind one anycast ALB. From the sandbox it always lands on the SJC router.
- **Bootstrap bug found and fixed.**
  - DFW needed >6 s to become healthy, so IAD's 6 s backoff promoted it too and fenced DFW.
  - busybox `wget` hides the 503, so DFW never stepped down.
  - The router still found the single real owner.

| Run | Event | Write outage through the ALB | Records |
|---|---|---|---|
| 1 | delete owner DFW → IAD promotes | ~23 s (20 s rank backoff + ~2 s open); the in-flight request hung 5 s; router answered 503 "no owner" | seq 39 → 40, no gap |
| 2 | DFW redeployed | none; DFW stayed standby (no flap) | — |
| 2 | delete owner IAD → DFW promotes (rank 0) | 7 requests ≈ 2.6 s | continuous |
| 2 | SSE reader during the same failover | **reader silently stalled**: no bytes, no error, no disconnect for 90 s. The deleted instance blackholed the router→owner socket | last record seq 274 |
| 3 | delete owner DFW → IAD promotes, reader with 8 s stall timeout + `Last-Event-ID` | 52 requests ≈ 25 s | reader 0–605, no gaps, no duplicates; matches writer's last ack 605 |

Evidence: [ev/failover1.log](ev/failover1.log), [ev/failover2-*](ev/), [ev/failover3-*](ev/)

- The bucket (rclone on the DFW S3 instance) is the single point of failure; this test kept it alive. A real deployment needs an object store outside the Compute failure domain.
- Failover time is a dial: rank backoff versus the risk of two promoters fencing each other during slow startups. Fencing makes the double-promotion safe, just noisy.

## Datum: basins sharded by home metro ([home-proxy.json](home-proxy.json) → [ev/s2-home-routing.log](ev/s2-home-routing.log))
- One ALB hostname has three rules. Each matches `s2-basin` by regex `^dfw-|^iad-|^sjc-` **and** an exact `x-lab-token`, and routes to that metro's Lite owner (all three on the DFW store, separate paths).
- Each home held only its basins.
- Append from the sandbox (SJC edge): SJC home 125 ms, DFW 176 ms, IAD 275 ms.
- Requests without the token or for an unrouted basin returned 404 at the edge.
- This is S2's sharding unit on Datum: namespace → home metro, with the ALB as the router. Combine it with the standby pattern per home path for takeover.

## SSE through the ALB (round 2, geo lab)
- An SSE tail through the anycast ALB survived 150 s idle, with server pings about every 3 s.
- Append-to-event latency was ~220 ms from outside. [../geo/ev/s2-sse-alb.log](../geo/ev/s2-sse-alb.log)
