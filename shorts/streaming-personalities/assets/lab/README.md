# Pub/sub across Datum metros: lab notes and evidence

Research companion to [Four queues, four personalities](../../short-streaming-personalities.md) and its [reference](../../short-streaming-personalities-reference.md). It covers NATS 2.15.3, Kafka 4.4.0, NSQ 1.3.0 and S2 Lite 0.50 on Datum Compute in DFW (us-central-1), IAD (us-east-1) and SJC (us-west-1), 24–26 November 2026.

Figures: the PNGs and GIFs in [assets/](..) are drawn by [figures.py](figures.py) and [gifs.py](gifs.py) from the evidence below.

## What is here

| Path | Contents |
|---|---|
| [research/](research/) | Desk research with citations: [kafka](research/kafka.md), [nats](research/nats.md), [nsq](research/nsq.md), [s2](research/s2.md), [datum](research/datum.md), [cost](research/cost.md) |
| [geo/FINDINGS.md](geo/FINDINGS.md) | Rounds 2–3: one deployment per product per metro. Covers queue locality, ack paths, follower fetching, Kafka over the NLB, NSQ locality and restarts, anycast placement |
| [s2lab/FINDINGS.md](s2lab/FINDINGS.md) | S2 data model tour, flush interval vs store RTT, split WAL loss, fencing, cross-metro takeover, home-metro routing |
| [topo/FINDINGS.md](topo/FINDINGS.md) | Round 4: in-metro quorum plus async copies, stretched and lopsided layouts, MirrorMaker 2, S2 mirror race |
| [figures.py](figures.py), [gifs.py](gifs.py), [viz.py](viz.py) | Static figures 01–09 and the three-pane GIFs 10–13. See *Figures and GIFs* below |
| `*/ev/` | Raw output for every claim, referenced from the findings |
| `*/lab.cjs`, `s2lab/s2ha.cjs` | Workload generators (`node lab.cjs deploy\|destroy [filter]`) |
| `geo/t/`, `topo/t/` | Test scripts executed by the in-metro agent |

Measured results, documented behavior and open hypotheses are labeled as such in each findings file.

## Rerun

Prerequisites: `datumctl` signed in, Node 22+, `jq`, and a project with Compute in the three US metros.

```sh
export DATUM_PROJECT=<your-project>
cd geo && node lab.cjs deploy            # per-metro NATS, NATS stretched, NSQ, Kafka, S2, client agents, edge
openssl rand -hex 12 > .token            # lab token checked by agent.js and the ALB rules
datumctl apply -f ctl-proxy.json          # token-gated control route to each metro's agent
echo https://<alb-host>.datumproxy.net > .url
npm i kafkajs@2.2.4 nats@2.29.3 nsqjs@0.12.1 esbuild@0.28.2
npx esbuild runner-src.cjs --bundle --platform=node --target=node22 --outfile=runner.cjs
./up.sh                                  # upload the runner to each metro's agent
./x.sh dfw t/rtt.js                      # run a test in DFW and print its JSON result
cd ../topo && node lab.cjs deploy        # round-4 topology workloads
```

`.token`, `.url` and `runner.cjs` are not committed. Hostnames of torn-down ALBs and NLBs are replaced with `<alb-host>` and `<nlb-label>`, and the lab token with `‹redacted›`.

Platform notes that shape the rerun:

- Workloads only run in the three US metros.
- `datumcloud-d1-micro-1` must be spelled with dashes.
- A ConfigMap volume of about 560 KB hangs the instance at "runtime starting", which is why the runner is uploaded over the ALB.
- `compute exec` needs a direct peer-to-peer path and fails behind an HTTP-only proxy.

## Figures and GIFs

Prerequisites: Python 3 with Pillow, `ffmpeg`, and a `fonts/` directory here with `JetBrainsMono-Regular.ttf`, `JetBrainsMono-Bold.ttf`, `DejaVuSans.ttf` and `DejaVuSans-Bold.ttf` (not committed; set `FONT_DIR` to use another path).

```sh
cd assets/lab
nice -n 19 python3 figures.py          # 01-09 PNGs, or: figures.py 04 05
nice -n 19 python3 gifs.py             # 10-13 GIFs, or: gifs.py 12
```

The GIFs are replays, not live captures. They read the recorded logs named below, draw the panes from those numbers and type the command lines for the viewer. Nothing is re-run against Datum.

| GIF | Reads | Notes |
|---|---|---|
| 10-nats-majority | `topo/ev/nl-pub-dfw.log`, `topo/ev/ny-pub.log` | The 0.5 ms figure is the `LOP` line of `ny-pub.log`. Pulses are slowed 20×. |
| 11-same-restart | `geo/ev/nats-r3-restart.log`, `geo/ev/nsq-restart-backlog.log`, `geo/FINDINGS.md` | The NSQ "depth 500" comes from FINDINGS, not from a log. |
| 12-s2-takeover | `s2lab/ev/failover3-writer.log`, `failover3.marks` | The clock is compressed in three stretches, and the frame says so. Outage is last 200 via DFW to first 200 via IAD (25 s). |
| 13-kafka-drop-iad | `topo/ev/k-remote-replica-loss.log` | The last, partial second is dropped. The delete marker sits where the rate first exceeds 100/s, so it is inferred, not logged. |

## Teardown

```sh
node geo/lab.cjs destroy && node topo/lab.cjs destroy
datumctl delete httpproxy g-ctl g-s2ha g-s2home
datumctl get workloads,networkservices,httpproxies,networkinterfaces   # expect nothing from the lab
```

State at commit time: every lab Workload, NetworkService, HTTPProxy and ConfigMap was deleted on 26 November 2026, and an inventory returned no remaining lab resources.
