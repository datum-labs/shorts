#!/usr/bin/env python3
"""Draw the static figures 01-09 into ../ (PNG). Numbers come from the lab evidence named in each docstring.
Usage: nice -n 19 python3 figures.py [01 02 ...]"""
import sys
from pathlib import Path
from viz import *

OUT = HERE.parent

def card(c, x0, y0, x1, y1, title, ink=NAVY):
    c.rr((x0, y0, x1, y1), 12, fill=PANEL, outline=PANEL_S, w=1.5)
    c.text((x0 + 16, y0 + 14), title, "sansb", 15, ink)

# ---------------------------------------------------------------- 01
def fig01():
    """What each system counts. Replica glyphs: filled = counted, hollow = not counted."""
    c = Cv(900, 330)
    cols = [("NSQ", "counts nothing", "each daemon stands alone", [("vote", 0), ("vote", 1), ("vote", 2)], "apart"),
            ("NATS", "counts a majority", "2 of 3 replicas acknowledge", [("vote", 0), ("vote", 1), ("mirror", 2)], "link"),
            ("Kafka", "counts every in-sync replica", "the slowest ISR member sets the ack", [("vote", 0), ("vote", 1), ("vote", 2)], "link"),
            ("S2", "counts one owner", "one writer per bucket path", [("vote", 0), ("mirror", 1), ("mirror", 2)], "star")]
    W_, G = 200, 20
    for i, (name, what, sub, dots, mode) in enumerate(cols):
        x0 = 20 + i * (W_ + G)
        card(c, x0, 20, x0 + W_, 270, name)
        cx = x0 + W_ / 2
        pts = [(cx - 52, 112), (cx, 112), (cx + 52, 112)]
        if mode == "link": c.line([pts[0], pts[2]], NAVY, 2.5)
        if mode == "star": c.dash([pts[0], pts[1], pts[2]], GREY, 2)
        if mode == "apart":
            for a, b in ((0, 1), (1, 2)):
                c.text(((pts[a][0] + pts[b][0]) / 2, 112), "×", "sansb", 15, GREY, "mm")
        for (kind, k), p in zip(dots, pts): dot(c, p[0], p[1], 15, kind)
        c.wrap((cx, 156), what, "sansb", 17, NAVY, W_ - 28, anchor="m")
        c.wrap((cx, 214), sub, "sans", 13, MUTED, W_ - 30, anchor="m")
    c.text((450, 296), "What does it count, and where on Datum does that count happen?", "sansb", 17, NAVY, "mm")
    c.save(OUT / "01-four-counts.png")

# ---------------------------------------------------------------- 02
def fig02():
    """Metros and round trips: geo/ev/rtt.jsonl (TCP connect p50)."""
    c = Cv(900, 450)
    box = (60, 120, 840, 360)
    P = metro_xy(box)
    P["DFW"] = (450, 318); P["SJC"] = (170, 190); P["IAD"] = (730, 190)
    for (a, b), t in RTT.items():
        pa, pb = P[a], P[b]
        c.line([pa, pb], INK2, 2.5)
        mx, my = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
        c.chip((mx, my - 12), t, PANEL, PANEL_S, NAVY, "monob", 14, anchor="m")
    for m, nm in (("SJC", "us-west-1"), ("DFW", "us-central-1"), ("IAD", "us-east-1")):
        x, y = P[m]
        instance(c, x, y, 62, "ok", m, nm)
    c.rr((300, 26, 600, 66), 20, fill=NAVY)
    c.text((450, 46), "client", "sansb", 15, CREAM, "mm")
    c.arrow((450, 68), (450, 104), INK2, 2.5)
    c.text((466, 86), "public URL: anycast ALB, nearest ready metro", "sans", 13, NAVY, "lm")
    c.text((450, 430), "0.3–0.7 ms inside a metro. An NLB gives each location its own public IPv6.", "sans", 13, MUTED, "mm")
    c.save(OUT / "02-metros.png")

# ---------------------------------------------------------------- 03
def fig03():
    """NSQ: five bytes sent to DFW, IAD never hears of the topic. geo/ev/nsq-*.log"""
    c = Cv(900, 360)
    instance(c, 100, 150, 62, "dash", "probe", "in Ashburn")
    # Dallas
    instance(c, 480, 85, 62, "ok", None)
    c.text((530, 70), "nsqd in Dallas", "sansb", 15, NAVY, "lm")
    c.chip((530, 90), "topic postcard · depth 1", LIME, LIME_S, NAVY, "mono", 13)
    instance(c, 480, 215, 62, "off", None)
    c.text((530, 200), "nsqd in Ashburn", "sansb", 15, NAVY, "lm")
    c.chip((530, 220), "topics: []", GREY_F, GREY, MUTED, "mono", 13)
    c.arrow((135, 140), (440, 92), INK2, 2.5)
    c.text((260, 95), "POST hello over the gVPC", "sans", 13, NAVY, "mm")
    c.arrow((135, 160), (440, 210), INK2, 2.5, dashed=True)
    c.text((260, 205), "read /stats", "sans", 13, MUTED, "mm")
    c.rr((190, 290, 730, 326), 18, fill=PANEL, outline=PANEL_S)
    c.text((460, 308), "nsqlookupd tells consumers where to look. It does not move messages.", "sans", 13, NAVY, "mm")
    c.save(OUT / "03-nsq-neighbour.png")

# ---------------------------------------------------------------- 04
def fig04():
    """NATS majority: ack p50 and loss behaviour. topo/ev/nl-pub-dfw.log, ny-*.log, geo/ev/js-pub.log"""
    c = Cv(900, 490)
    layouts = [
        ("3 in DFW, mirrors elsewhere", {"DFW": ["vote"] * 3, "IAD": ["mirror"] * 3, "SJC": ["mirror"]}, "0.74 ms",
         "DFW lost: writes fail, mirrors hold the data", PINK, PINK_S, PINK_T),
        ("2 in DFW, 1 in SJC", {"DFW": ["vote"] * 2, "SJC": ["vote"]}, "0.5 ms",
         "DFW lost: read-only, 1 of 3 left", AMBER, AMBER_S, AMBER_T),
        ("IAD, IAD, DFW", {"IAD": ["vote"] * 2, "DFW": ["vote"]}, "40 ms",
         "DFW lost: keeps accepting writes", LIME, LIME_S, LIME_T)]
    W_ = 280
    for i, (title, place, ack, loss, f, s_, tc) in enumerate(layouts):
        x0 = 14 + i * (W_ + 14)
        card(c, x0, 14, x0 + W_, 474, title)
        P = {k: (x0 + v[0] * W_ / 400, 84 + v[1]) for k, v in
             {"SJC": (60, 40), "IAD": (340, 40), "DFW": (200, 190)}.items()}
        for a, b in (("DFW", "IAD"), ("DFW", "SJC"), ("IAD", "SJC")):
            c.line([P[a], P[b]], PANEL_S, 2.5)
        for m, (x, y) in P.items():
            c.circle((x, y), 30, GREY_F, GREY, 1.5)
            c.text((x, y - 44), m, "sansb", 14, NAVY, "mm")
            ds = place.get(m, [])
            for k, kind in enumerate(ds):
                dx = (k - (len(ds) - 1) / 2) * 20
                dot(c, x + dx, y, 8, kind)
        wx, wy = P["DFW"]
        c.text((wx, wy + 50), "writer in DFW", "sans", 12, MUTED, "mm")
        c.text((x0 + W_ / 2, 348), ack, "monob", 34, NAVY, "mm")
        c.text((x0 + W_ / 2, 380), "ack p50", "sans", 13, MUTED, "mm")
        c.rr((x0 + 16, 404, x0 + W_ - 16, 458), 10, fill=f, outline=s_)
        c.wrap((x0 + W_ / 2, 412), loss, "sansb", 13, tc, W_ - 56, anchor="m")
    c.save(OUT / "04-nats-majority.png")

# ---------------------------------------------------------------- 05
def fig05():
    """NATS trap: R1 + mirror after the origin restarts on an empty disk. geo/ev/js-after-restore.log"""
    c = Cv(900, 400)
    def col(x0, title, ord_, mir, ordstate, note):
        card(c, x0, 14, x0 + 420, 380, title)
        box = lambda y, name, cnt, st, extra="": (
            c.rr((x0 + 24, y, x0 + 396, y + 64), 10, fill={"ok": LIME, "bad": PINK, "warn": AMBER}[st],
                 outline={"ok": LIME_S, "bad": PINK_S, "warn": AMBER_S}[st], w=2),
            c.text((x0 + 40, y + 20), name, "sansb", 14), c.text((x0 + 40, y + 42), extra, "sans", 12, MUTED),
            c.text((x0 + 380, y + 32), cnt, "monob", 22, NAVY, "rm"))
        box(60, "ORD  · R1 on g-nats-dfw", ord_, ordstate, "the origin stream")
        box(142, "ORD_IAD  · mirror", mir, "ok" if "frozen" not in note else "warn", "lag: 0" )
        box(224, "ORD_SJC  · mirror", mir, "ok" if "frozen" not in note else "warn", "lag: 0")
        c.wrap((x0 + 210, 306), note, "sansb", 13, INK2, 360, anchor="m")
    col(14, "Before: publisher at seq 1,242", "1,242", "1,242", "ok", "Mirrors have every message.")
    col(466, "After: Instance recreated, empty disk", "0", "1,242", "bad",
        "Meta layer kept the assignment. ORD came back empty and new writes start at seq 1. Mirrors frozen at 1,242, lag 0, no error.")
    c.arrow((438, 190), (462, 190), INK2, 2.5, head=8)
    c.save(OUT / "05-nats-trap.png")

# ---------------------------------------------------------------- 06
def fig06():
    """Kafka acks=all p50, producer in DFW. topo/ev/k-lopsided-acks.log (1.9, 38.6), geo/ev/kafka-acks.log (49-65 range)."""
    c = Cv(900, 350)
    c.text((20, 20), "acks=all p50, producer in DFW", "sansb", 16)
    rows = [(["DFW", "DFW", "DFW"], 1.9, None, "1.9 ms"),
            (["DFW", "DFW", "IAD"], 38.6, None, "38.6 ms"),
            (["DFW", "IAD", "SJC"], 49, 65, "49–65 ms")]
    x_bar, scale = 300, 6.0
    for i, (reps, v, v2, lab) in enumerate(rows):
        y = 80 + i * 84
        c.rr((14, y - 30, 886, y + 38), 12, fill=PANEL, outline=PANEL_S)
        for k, m in enumerate(reps):
            far = m != "DFW"
            c.chip((30 + k * 84, y - 12), m, PINK if far else LIME, PINK_S if far else LIME_S, NAVY, "sansb", 13, anchor="l", h=26)
        c.text((x_bar - 14, y + 1), "", "sans")
        c.rr((x_bar, y - 12, x_bar + max(v * scale, 6), y + 14), 4, fill=NAVY if i == 0 else (PINK_S if i == 1 else PINK_S))
        if v2:
            c.rr((x_bar + v * scale, y - 12, x_bar + v2 * scale, y + 14), 4, fill=PINK, outline=PINK_S, w=1.5)
        c.text((x_bar + (v2 or v) * scale + 14, y + 1), lab, "monob", 17, NAVY, "lm")
    c.text((20, 322), "The farthest in-sync replica is the price of every write. Pink = a replica in another metro.", "sans", 13, MUTED)
    c.save(OUT / "06-kafka-farthest.png")

# ---------------------------------------------------------------- 07
def fig07():
    """Kafka behind one NLB. geo/ev/kafka-nlb-from-compute.log"""
    c = Cv(900, 420)
    c.rr((20, 150, 160, 210), 30, fill=NAVY)
    c.text((90, 180), "Kafka client", "sansb", 14, CREAM, "mm")
    c.text((90, 232), "bootstrap on the", "sans", 12, MUTED, "mm"); c.text((90, 250), "us-west-1 name", "sans", 12, MUTED, "mm")
    c.rr((190, 130, 340, 230), 14, fill=PANEL, outline=NAVY, w=2)
    c.text((265, 155), "one NLB", "sansb", 16, NAVY, "mm")
    c.text((265, 180), "listener 443", "mono", 13, INK2, "mm"); c.text((265, 200), "→ broker 9094", "mono", 13, INK2, "mm")
    c.arrow((162, 180), (188, 180), INK2, 2.5)
    for i, (loc, m) in enumerate((("us-central-1", "DFW"), ("us-east-1", "IAD"), ("us-west-1", "SJC"))):
        y = 60 + i * 120
        instance(c, 450, y, 56, "ok", None)
        c.text((490, y - 14), f"broker in {m}", "sansb", 14, NAVY, "lm")
        c.text((490, y + 8), f"{loc}.<label>.datumproxy.net:443", "mono", 12, INK2, "lm")
        hot = m == "SJC"
        c.arrow((342, 180), (408, y), NAVY if hot else GREY, 2.5 if hot else 2, dashed=not hot)
    c.chip((490, 346), "metadata lists all three · 6 partitions produced", LIME, LIME_S, NAVY, "sansb", 12)
    c.text((490, 392), "Past one broker per metro it needs a listener per broker.", "sans", 12, MUTED, "lm")
    c.save(OUT / "07-kafka-nlb.png")

# ---------------------------------------------------------------- 08
def fig08():
    """S2 Lite: one owner per bucket path, ranked standbys. s2lab/FINDINGS.md, ev/failover3-*.log"""
    c = Cv(900, 440)
    c.rr((290, 20, 610, 58), 19, fill=NAVY); c.text((450, 39), "ALB: routes to the healthy owner", "sansb", 13, CREAM, "mm")
    nodes = [("DFW", 190, "owner", "ok"), ("IAD", 450, "standby · rank 1", "dash"), ("SJC", 710, "standby · rank 2", "dash")]
    for m, x, role, st in nodes:
        instance(c, x, 160, 66, st)
        c.text((x + 44, 148), m, "sansb", 16, NAVY, "lm"); c.text((x + 44, 170), role, "sans", 13, MUTED, "lm")
        c.arrow((450 + (x - 450) * .25, 60), (x, 124), NAVY if st == "ok" else GREY, 2.5, dashed=st != "ok")
        if st != "ok": c.text((x + 44, 192), "waits rank × 20 s", "mono", 12, MUTED, "lm")
    c.rr((130, 300, 770, 372), 14, fill=PANEL, outline=NAVY, w=2)
    c.text((450, 322), "object-store bucket path", "sansb", 15, NAVY, "mm")
    c.text((450, 348), "the bucket does the copying; the newest opener fences the old writer", "sans", 13, INK2, "mm")
    c.line([(190, 194), (190, 300)], NAVY, 3)
    c.dash([(450, 194), (450, 300)], GREY, 2); c.dash([(710, 194), (710, 300)], GREY, 2)
    c.text((450, 410), "Needs a bucket outside the Compute failure domain: a writer and its WAL lost together reopened healthy but empty.", "sans", 13, MUTED, "mm")
    c.save(OUT / "08-s2-one-owner.png")

# ---------------------------------------------------------------- 09
def fig09():
    """Personality to placement. Summary of the short's own table."""
    c = Cv(900, 470)
    heads = [("", 20), ("Counts", 120), ("Datum placement that fits", 300), ("What the disk does to it", 600)]
    for h, x in heads: c.text((x, 18), h, "sansb", 14, MUTED)
    rows = [("NSQ", "nothing; each daemon alone", "one daemon per metro, beside its producers", "Backlog lost on restart", "bad"),
            ("NATS", "a majority", "choose the majority's metros; mirrors for the rest", "Survives if replicated. Single replicas diverge silently", "warn"),
            ("Kafka", "every in-sync replica", "one cluster in one metro, or one broker per metro behind an NLB", "Roll one broker at a time; all at once wipes the cluster", "warn"),
            ("S2", "one owner per path", "a home metro per basin, with standby takeover", "Needs an external bucket", "warn")]
    for i, (n, ct, pl, dk, st) in enumerate(rows):
        y = 46 + i * 104
        c.rr((14, y, 886, y + 94), 12, fill=PANEL, outline=PANEL_S)
        c.text((28, y + 47), n, "sansb", 20, NAVY, "lm")
        nl = lambda t, w: -(-int(c.tw(t, "sans", 14)) // w)
        c.wrap((120, y + 47 - 9.5 * nl(ct, 150)), ct, "sans", 14, NAVY, 160)
        c.wrap((300, y + 47 - 9.5 * nl(pl, 270)), pl, "sans", 14, NAVY, 280)
        f, s_, t = {"bad": (PINK, PINK_S, PINK_T), "warn": (AMBER, AMBER_S, AMBER_T)}[st]
        c.rr((600, y + 12, 874, y + 82), 10, fill=f, outline=s_)
        c.wrap((612, y + 47 - 9 * (-(-int(c.tw(dk, "sansb", 13)) // 240))), dk, "sansb", 13, t, 250)
    c.save(OUT / "09-personality-map.png")

if __name__ == "__main__":
    want = sys.argv[1:] or [f"{i:02d}" for i in range(1, 10)]
    for k in want:
        globals()["fig" + k]()
        print("fig", k)
