#!/usr/bin/env python3
"""Build the four three-pane GIFs (10-13) into ../ from the recorded evidence under geo/ev, topo/ev and s2lab/ev.

Each one is a replay: panes are drawn from the logged numbers, the clock is compressed where noted on screen, and
command lines are typed for the viewer. Output text comes from the logs, not from a live run.
Usage: nice -n 19 python3 gifs.py [10 11 12 13]"""
import json, re, shutil, subprocess, sys
from pathlib import Path
from viz import *

OUT = HERE.parent
FR = HERE / "frames"
W, H, FPS = 1000, 562, 12
GX = (12, 12, 492, 352); RX = (504, 12, 988, 352); TX = (12, 364, 988, 550)
TERM_ROWS = 8

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def prog(a, t0, t1): return clamp((a - t0) / (t1 - t0))
def ev(rel): return json.loads(open(HERE / rel).read().splitlines()[0])

def term(c, a, script, title="Terminal"):
    """script: ('cmd', t, text, typing_seconds) | ('out', t, text, color) | ('note', t, text)"""
    rows = []
    for item in script:
        if item[0] == "cmd":
            _, t, text, dur = item
            if a < t: continue
            n = len(text) if a >= t + dur else int(len(text) * (a - t) / dur)
            rows.append(("$ " + text[:n], "#F6F5F1"))
        elif item[0] == "out":
            if a >= item[1]: rows.append((item[2], item[3]))
        else:
            if a >= item[1]: rows.append((item[2], "#9FA8B5"))
    terminal(c, TX, rows[-TERM_ROWS:], title)

def finish(name, frame_fn, total):
    shutil.rmtree(FR, ignore_errors=True); FR.mkdir()
    n = int(total * FPS)
    for i in range(n): frame_fn(min(i / FPS, total)).save(FR / f"f{i:04d}.png")
    out = OUT / name
    nice = ["nice", "-n", "19"]
    pal = FR / "pal.png"
    subprocess.run(nice + ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(FR / "f%04d.png"),
                           "-vf", "palettegen=max_colors=128:stats_mode=diff", str(pal)], check=True)
    subprocess.run(nice + ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(FR / "f%04d.png"),
                           "-i", str(pal), "-lavfi", "paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                           "-loop", "0", str(out)], check=True)
    frame_fn(total).save(out.with_suffix(".poster.png"))
    shutil.rmtree(FR, ignore_errors=True)
    print(name, n, "frames", out.stat().st_size // 1024, "KB")

def base(): return Cv(W, H)

# ============================================================== 10  NATS: where the majority sits
def gif10():
    A = ev("topo/ev/nl-pub-dfw.log")["result"]["seqAck"]["p50"]          # 0.74
    B = 0.5                                                              # topo/ev/ny-pub.log LOP
    C = json.loads(open(HERE / "topo/ev/ny-pub.log").read().split("\n")[-2])["ack"]   # 39.94
    layouts = [
        dict(t0=1.0, t1=5.4, name="3 in DFW, mirrors in IAD and SJC", ms=A, pipe="21k/s", loss=("writes fail, mirrors hold the data", "bad"),
             votes=[("DFW", 3)], mirrors=[("IAD", 3), ("SJC", 1)], rt=0.0,
             out='{"seqAck":{"n":300,"p50":0.74,"p90":0.94},"pipelinedPerSec":21118}'),
        dict(t0=5.4, t1=9.8, name="2 in DFW, 1 in SJC", ms=B, pipe="2.5k/s", loss=("read-only, 1 of 3 left", "warn"),
             votes=[("DFW", 2), ("SJC", 1)], mirrors=[], rt=0.0,
             out='LOP: {"ack":0.5,"p99":75.52,"pipe":2482,"leader":"ny-dfw0"}'),
        dict(t0=9.8, t1=14.2, name="IAD, IAD, DFW", ms=C, pipe="3.2k/s", loss=("keeps accepting writes", "ok"),
             votes=[("IAD", 2), ("DFW", 1)], mirrors=[], rt=0.78,
             out='{"ack":39.94,"p99":41.34,"pipe":3169,"peers":["ny-iad0*","ny-dfw0","ny-iad1"]}')]
    total = 16.5
    script = [("note", 0.2, "# writer in DFW, one stream per layout, sequential publishes"), ]
    for L in layouts:
        script += [("note", L["t0"] + 0.1, "# " + L["name"]), ("out", L["t0"] + 1.8, L["out"], "#E6F59B")]
    def frame(a):
        c = base()
        seg = next((L for L in layouts if L["t0"] <= a < L["t1"]), layouts[-1] if a >= layouts[-1]["t1"] else None)
        panel(c, GX, seg["name"] if seg else "Where the majority sits", "writer in DFW")
        P = metro_xy((GX[0] + 20, GX[1] + 50, GX[2] - 20, GX[3] - 30))
        for (m1, m2) in (("DFW", "IAD"), ("DFW", "SJC"), ("IAD", "SJC")): c.line([P[m1], P[m2]], PANEL_S, 3)
        for m, (x, y) in P.items():
            c.circle((x, y), 32, GREY_F, GREY, 1.5); c.text((x, y - 48), m, "sansb", 14, NAVY, "mm")
        if seg:
            for kind, lst in (("vote", seg["votes"]), ("mirror", seg["mirrors"])):
                for m, n in lst:
                    for k in range(n):
                        x, y = P[m]; dot(c, x + (k - (n - 1) / 2) * 22, y, 9, kind)
            # pulse: DFW -> nearest vote location in another metro (or local flash) at 1 s = 50 ms
            cycle = 1.5 if seg["rt"] else 1.0
            ph = ((a - seg["t0"]) % cycle) / cycle
            remote = [m for m, _ in seg["votes"] if m != "DFW"]
            tgt = None
            if seg["rt"]:
                tgt = "IAD" if "IAD" in dict(seg["votes"]) else None
            if tgt:
                p0, p1 = P["DFW"], P[tgt]
                q = ph * 2 if ph < .5 else (1 - ph) * 2
                x, y = p0[0] + (p1[0] - p0[0]) * q, p0[1] + (p1[1] - p0[1]) * q
                c.circle((x, y), 7, LIME, NAVY, 2)
            elif ph < .15:
                x, y = P["DFW"]; c.circle((x, y), 40, None, NAVY, 3)
            c.text((GX[0] + 16, GX[3] - 22), "pulses slowed: 1 s = 50 ms" if seg["rt"] else "local ack: sub-millisecond", "sans", 12, MUTED)
        panel(c, RX, "Ack p50, writer in DFW (ms)")
        x0, x1 = RX[0] + 16, RX[2] - 120
        for i, L in enumerate(layouts):
            y = 62 + i * 94
            done = a >= L["t0"] + 1.8
            c.text((RX[0] + 16, y), L["name"], "sansb", 13, NAVY if done else MUTED)
            if done:
                c.text((RX[2] - 16, y), "pipelined " + L["pipe"], "sans", 12, MUTED, "ra")
                w_ = max(4, (x1 - x0) * L["ms"] / 40.0 * prog(a, L["t0"] + 1.8, L["t0"] + 2.6))
                c.rr((x0, y + 22, x0 + w_, y + 44), 4, fill=NAVY if L["ms"] < 5 else PINK_S)
                c.text((x0 + w_ + 10, y + 33), f"{L['ms']:g} ms", "monob", 15, NAVY, "lm")
            if a >= L["t1"] - 1.4 and seg:
                txt, k = L["loss"]
                f_, s_, t_ = {"bad": (PINK, PINK_S, PINK_T), "warn": (AMBER, AMBER_S, AMBER_T), "ok": (LIME, LIME_S, LIME_T)}[k]
                c.chip((x0, y + 52), "DFW lost: " + txt, f_, s_, t_, "sansb", 11, pad=8, h=20)
        term(c, a, script)
        return c.out()
    finish("10-nats-majority.gif", frame, total)

# ============================================================== 11  one restart, two outcomes
def gif11():
    total = 17.5
    nats_before = ev("geo/ev/nats-r3-restart.log")["result"]
    lines = open(HERE / "geo/ev/nats-r3-restart.log").read().split("\n\n")
    nats_after = json.loads(lines[1])["result"]; nats_later = json.loads(lines[2])["result"]
    script = [("cmd", 0.4, "datumctl compute restart g-nsq-sjc", 1.6),
              ("note", 6.9, "# then read the SJC daemon's topic stats from a probe in DFW"),
              ("out", 7.6, '{"metro":"dfw","result":"topic absent"}', "#F6B6B6"),
              ("cmd", 8.4, "datumctl compute restart g-natsx-sjc      # the stream leader", 1.8),
              ("note", 13.3, "# stream info from the same probe"),
              ("out", 14.0, f'msgs {nats_after["msgs"]} first {nats_after["first"]} last {nats_after["last"]} leader {nats_after["leader"]}', "#E6F59B"),
              ("out", 14.4, "replicas " + " ".join(nats_after["replicas"]), "#E6F59B"),
              ("out", 15.6, f'later: msgs {nats_later["msgs"]} (new writes) leader {nats_later["leader"]}', "#C9CED6")]
    def tile(c, cx, cy, state, label, sub=None):
        instance(c, cx, cy, 50, state, label, sub, 13)
    def frame(a):
        c = base()
        panel(c, GX, "Restart g-nsq-sjc, then g-natsx-sjc")
        # NSQ row
        c.text((GX[0] + 16, 60), "NSQ · one daemon in SJC", "sansb", 14)
        nsq_st = "ok" if a < 4.6 or a > 7.0 else "warn"
        tile(c, 120, 110, nsq_st, "g-nsq-sjc", "restarting…" if nsq_st == "warn" else None)
        if a < 4.6: c.chip((200, 100), "channel depth 500", LIME, LIME_S, NAVY, "monob", 13)
        elif a > 7.0: c.chip((200, 100), "topic absent", PINK, PINK_S, PINK_T, "monob", 13)
        c.line([(GX[0] + 12, 190), (GX[2] - 12, 190)], PANEL_S, 1.5)
        # NATS row
        c.text((GX[0] + 16, 202), "NATS · R3 stream, one replica per metro", "sansb", 14)
        r1 = a >= 10.2 and a < 12.4
        leader = "SJC" if a < 11.4 else "DFW"
        for i, m in enumerate(("DFW", "IAD", "SJC")):
            cx = 100 + i * 150
            st = "warn" if (m == "SJC" and r1) else "ok"
            tile(c, cx, 268, st, "x-" + m.lower(), "restarting…" if st == "warn" else ("leader" if m == leader else "follower"))
            if m == leader: c.chip((cx - 26, 226), "leader", NAVY, NAVY, CREAM, "sansb", 11, pad=8, h=18)
        msgs = 1250 if a < 15.6 else 1255
        c.chip((GX[2] - 138, 198), f"{msgs:,} msgs", LIME, LIME_S, NAVY, "monob", 14)
        panel(c, RX, "Recorded results")
        y = 52
        items = [(0.4, "NSQ  before restart", "channel depth 500", LIME_T),
                 (7.6, "NSQ  after restart", "topic absent: backlog gone", PINK_T),
                 (8.4, "NATS before restart", f"leader {nats_before['leader']} · {nats_before['msgs']:,} msgs", LIME_T),
                 (14.0, "NATS after restart", f"leader {nats_after['leader']} · {nats_after['msgs']:,} msgs, all kept", LIME_T),
                 (15.6, "NATS later", f"{nats_later['msgs']:,} msgs, new writes accepted", LIME_T)]
        for t, k, v, col in items:
            if a >= t:
                c.text((RX[0] + 16, y), k, "sansb", 13); c.text((RX[0] + 16, y + 20), v, "mono", 13, col)
                y += 52
        term(c, a, script)
        return c.out()
    finish("11-same-restart.gif", frame, total)

# ============================================================== 12  S2 takeover
def gif12():
    rows = []
    for l in open(HERE / "s2lab/ev/failover3-writer.log"):
        p = l.split()
        if len(p) >= 7: rows.append((int(p[0]) / 1000, p[2], p[3], p[4], p[5], p[6]))
    t_del = int(open(HERE / "s2lab/ev/failover3.marks").read().split()[-1]) / 1000
    rel = [(t - t_del, st, at, via, seq, ms) for t, st, at, via, seq, ms in rows]
    gap_end = next(r[0] for r in rel if r[1] == "200" and r[2] == "iad")
    first_503 = next(r[0] for r in rel if r[1] != "200")
    last_ok_dfw = max(r[0] for r in rel if r[1] == "200" and r[2] == "dfw")
    # real -> anim piecewise: [-8, 0] -> 2 s, [0, gap_end] -> 8 s, [gap_end, gap_end+6] -> 2.5 s
    T0 = 2.5
    BP = [(-8.0, T0), (0.0, T0 + 2.0), (gap_end, T0 + 10.0), (gap_end + 6.0, T0 + 12.5)]
    total = BP[-1][1] + 3.0
    def to_real(a):
        if a <= BP[0][1]: return BP[0][0] - 1
        for (r0, a0), (r1, a1) in zip(BP, BP[1:]):
            if a <= a1: return r0 + (r1 - r0) * (a - a0) / (a1 - a0)
        return BP[-1][0]
    script = [("cmd", 0.3, "datumctl delete workload g-s2ha-dfw       # the owner", 1.8)]
    shown = [r for r in rel if BP[0][0] <= r[0] <= BP[-1][0]]
    for r in shown:
        # compress the 503 run to a few visible lines: keep every 6th
        pass
    def frame(a):
        c = base(); r = to_real(a)
        panel(c, GX, "Owner delete: IAD promotes", "bucket path: one owner")
        xs = {"DFW": 110, "IAD": 246, "SJC": 382}
        owner = "DFW" if r < 0 else ("IAD" if r >= gap_end else None)
        for m, x in xs.items():
            st = "dash"; sub = "standby"
            if m == "DFW": st, sub = ("ok", "owner") if r < 0 else ("bad", "deleted")
            if m == "IAD":
                if r >= gap_end: st, sub = "ok", "owner"
                elif r >= 0: st, sub = "warn", "waiting %d s" % max(0, round(20 - r)) if r < 20 else "opening path"
                else: sub = "standby · rank 1"
            if m == "SJC": sub = "standby · rank 2"
            instance(c, x, 120, 60, st, m, sub, 14)
        c.rr((40, 250, 460, 320), 12, fill=PANEL, outline=NAVY, w=2)
        c.text((250, 272), "object-store bucket path", "sansb", 14, NAVY, "mm")
        who = {"DFW": "DFW", "IAD": "IAD"}.get(owner)
        c.text((250, 296), ("owner: %s" % who) if who else "no owner", "mono", 13, INK2 if who else PINK_T, "mm")
        if owner: c.line([(xs[owner], 196), (xs[owner], 250)], NAVY, 3)
        if r >= gap_end - 0.3 and r < gap_end + 2: c.chip((250, 212), "newest opener fences", LIME, LIME_S, NAVY, "sansb", 12, anchor="m", h=22)
        # right pane: one tick per request
        panel(c, RX, "Every write request", "t = %5.1f s" % max(r, -8))
        vis = [x for x in rel if x[0] <= r and x[0] >= -8]
        # strip of ticks, scrolling window of 60
        n_show = 64
        last = vis[-n_show:]
        for i, (t, st, at, via, seq, ms) in enumerate(last):
            x = RX[0] + 18 + i * 7.0
            col = {"200": LIME_S, "503": PINK_S, "502": AMBER_S}.get(st, GREY)
            c.rr((x, 70, x + 5, 110), 1, fill=col)
        c.text((RX[0] + 16, 124), "200 ok", "sans", 12, LIME_T); c.text((RX[0] + 100, 124), "503 no owner", "sans", 12, PINK_T)
        n200d = sum(1 for x in vis if x[1] == "200" and x[2] == "dfw"); n5 = sum(1 for x in vis if x[1] != "200"); n200i = sum(1 for x in vis if x[1] == "200" and x[2] == "iad")
        for i, (lab, v, col) in enumerate((("200 via DFW", n200d, LIME_T), ("502/503 no owner", n5, PINK_T), ("200 via IAD", n200i, LIME_T))):
            c.text((RX[0] + 16, 160 + i * 30), lab, "sans", 14, NAVY); c.text((RX[2] - 20, 160 + i * 30), str(v), "monob", 16, col, "ra")
        outage = gap_end - last_ok_dfw          # last 200 via DFW to first 200 via IAD
        if r >= last_ok_dfw and r < gap_end:
            c.chip((RX[0] + 16, 262), "write outage %4.1f s" % (r - last_ok_dfw), PINK, PINK_S, PINK_T, "monob", 13)
        elif r >= gap_end:
            c.chip((RX[0] + 16, 262), "write outage %.0f s" % outage, AMBER, AMBER_S, AMBER_T, "monob", 13)
        if a > BP[-1][1] - 0.5: c.text((RX[0] + 16, 304), "reader: seq 0 to 605, no gaps, no duplicates", "sansb", 13, LIME_T)
        c.text((RX[0] + 16, 326), "clock compressed: the %.0f s gap is shown in 8 s" % (gap_end - last_ok_dfw), "sans", 11, MUTED)
        # terminal: command + the writer's own log lines
        tl = [("cmd", 0.3, "datumctl delete workload g-s2ha-dfw       # the owner", 1.8)]
        tail = [x for x in rel if -8 <= x[0] <= r][-6:]
        tl2 = [((f"200 owner {x[2]} seq {x[4]:>3s} {x[5]}" if x[1] == "200" else f"{x[1]} no owner         {x[5]}"), {"200": "#E6F59B", "503": "#F6B6B6", "502": "#F6DFA6"}.get(x[1], "#F6F5F1")) for x in tail]
        rows_ = []
        if a >= 0.3: rows_.append(("$ " + tl[0][2][:int(len(tl[0][2]) * min(1, (a - 0.3) / 1.8))], "#F6F5F1"))
        rows_ += tl2
        terminal(c, TX, rows_[-TERM_ROWS:])
        return c.out()
    finish("12-s2-takeover.gif", frame, total)

# ============================================================== 13  Kafka: the far replica leaves
def gif13():
    d = ev("topo/ev/k-remote-replica-loss.log")["result"]
    per = [d["perSec"][str(i)] for i in range(1, len(d["perSec"]))]   # last second is partial
    cut = next(i for i, v in enumerate(per) if v > 100) + 1       # first second above 100/s
    T0 = 2.5; SPAN = 10.0
    total = T0 + SPAN + 3.5
    def sec(a): return clamp((a - T0) / SPAN) * len(per)
    def frame(a):
        c = base(); s = sec(a)
        after = s >= cut - 1
        panel(c, GX, "RF3 across DFW, DFW, IAD · acks=all", "producer in DFW")
        pos = {"b1": (110, 130), "b2": (246, 130), "b4": (382, 130)}
        names = {"b1": "DFW", "b2": "DFW", "b4": "IAD"}
        for k, (x, y) in pos.items():
            gone = k == "b4" and after
            instance(c, x, y, 58, "bad" if gone else "ok", names[k] + (" broker" if not gone else " deleted"), None, 13)
            c.chip((x - 28, y + 58), "in ISR" if not gone else "left ISR", LIME if not gone else PINK, LIME_S if not gone else PINK_S,
                   NAVY if not gone else PINK_T, "sansb", 11, pad=8, h=18)
        if not after: c.dash([(110, 190), (110, 215), (382, 215), (382, 190)], GREY, 2)
        c.text((250, 262), "ISR " + ("{DFW, DFW}" if after else "{DFW, DFW, IAD}"), "monob", 15, PINK_T if after else NAVY, "mm")
        c.text((250, 292), "the far replica leaves; no error reaches the producer" if after else "every write waits for the farthest ISR member", "sans", 12, MUTED, "mm")
        panel(c, RX, "Writes per second", "t = %2d s of %d" % (min(len(per), int(s) + 1), len(per)))
        cx0, cx1, cy0, cy1 = RX[0] + 54, RX[2] - 18, 80, 316
        c.line([(cx0, cy1), (cx1, cy1)], PANEL_S, 1.5); c.line([(cx0, cy0), (cx0, cy1)], PANEL_S, 1.5)
        for v in (0, 500, 1000):
            y = cy1 - (cy1 - cy0) * v / 1300; c.text((cx0 - 6, y), str(v), "mono", 11, MUTED, "rm"); c.line([(cx0, y), (cx1, y)], PANEL_S, 1)
        pts = []
        for i in range(min(len(per), int(s) + 1)):
            pts.append((cx0 + (cx1 - cx0) * i / (len(per) - 1), cy1 - (cy1 - cy0) * per[i] / 1300))
        if len(pts) > 1: c.line(pts, NAVY, 2.5)
        if pts: c.circle(pts[-1], 4, LIME, NAVY, 1.5)
        if after:
            x = cx0 + (cx1 - cx0) * (cut - 1) / (len(per) - 1)
            c.dash([(x, cy0), (x, cy1)], PINK_S, 2); c.text((x - 6, cy0 + 4), "IAD broker deleted", "sansb", 11, PINK_T, "ra")
        cur = per[min(len(per) - 1, int(s))]
        c.text((RX[0] + 16, 46), f"{cur:,} writes/s", "monob", 17, NAVY)
        script = [("cmd", 0.3, "datumctl delete workload t-k-iad3        # the IAD broker", 1.9)]
        rows_ = []
        t_ = s
        rows_.append(("$ " + script[0][2][:int(len(script[0][2]) * min(1, max(0, (a - 0.3) / 1.9)))], "#F6F5F1")) if a >= 0.3 else None
        if s >= 1: rows_.append(("# sequential produce, acks=all, min.insync.replicas=2", "#9FA8B5"))
        if s >= cut - 1: rows_.append(("ISR for partition 0 -> [1,2]   # was [1,2,4]", "#F6DFA6"))
        if a >= T0 + SPAN: rows_.append((f'ok {d["ok"]:,} fail {d["fail"]} maxAckGapMs {d["maxAckGapMs"]}', "#E6F59B"))
        rows_.append(("") ) if False else None
        terminal(c, TX, rows_[-TERM_ROWS:])
        c.text((RX[0] + 16, RX[3] - 12), "75 s of recorded data shown in 10 s", "sans", 11, MUTED, "lm")
        return c.out()
    finish("13-kafka-drop-iad.gif", frame, total)

if __name__ == "__main__":
    for k in (sys.argv[1:] or ["10", "11", "12", "13"]): globals()["gif" + k]()
