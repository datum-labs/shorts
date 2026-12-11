#!/usr/bin/env python3
"""Editable source for two figures that Mermaid can't lay out the way we want:
  01-build-vs-get.png   typical self-hosted setup (dashed, illustrative) vs what we ran (solid, measured)
  04-address-strip.png  how a LAN device's IPv4 address becomes a Datum-network IPv6 address (per the Connect docs)
Usage: python3 build_figs.py   (Pillow + Liberation fonts)"""
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
OUT = Path(__file__).resolve().parent.parent
S = 2
NAVY, LIME, LIME_S, CREAM, GREY, MUTED, PINK, PINK_S = "#0C1D31", "#E6F59B", "#7C8A2E", "#F6F5F1", "#8A8E99", "#5A6372", "#EBCFD2", "#B5605E"
def ff(name): return subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
SANS, SANSB, MONO = ff("Liberation Sans"), ff("Liberation Sans:bold"), ff("Liberation Mono")
def F(p, px): return ImageFont.truetype(p, px * S)

def dashed_rect(d, box, fill, outline, width=2, dash=7):
    x0, y0, x1, y1 = [v * S for v in box]
    d.rectangle((x0, y0, x1, y1), fill=fill)
    for (a, b, c, e) in ((x0, y0, x1, y0), (x0, y1, x1, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)):
        L = max(abs(c - a), abs(e - b)); n = int(L // (dash * S * 2)) + 1
        for i in range(n):
            s0, s1 = i * dash * 2 * S, min(L, i * dash * 2 * S + dash * S)
            if a == c: d.line((a, b + s0, a, b + s1), fill=outline, width=width)
            else: d.line((a + s0, b, a + s1, b), fill=outline, width=width)

def row(d, y, title, items, solid):
    d.text((24 * S, y * S), title, font=F(SANSB, 17), fill=NAVY if solid else MUTED)
    bw, bh, gap, x, y0 = 168, 74, 30, 24, y + 34
    for i, (text, kind) in enumerate(items):
        box = (x, y0, x + bw, y0 + bh)
        if solid:
            fill, line = {"navy": (NAVY, NAVY), "lime": (LIME, LIME_S), "cream": (CREAM, GREY)}[kind]
            d.rectangle([v * S for v in box], fill=fill, outline=line, width=2)
            col = CREAM if kind == "navy" else NAVY
        else:
            dashed_rect(d, box, "#FBFAF7", GREY); col = NAVY
        lines = text.split("\n")
        for j, t in enumerate(lines):
            w = d.textlength(t, font=F(SANS, 15))
            d.text(((x + bw / 2) * S - w / 2, (y0 + bh / 2 - 10 * len(lines) + j * 20) * S), t, font=F(SANS, 15), fill=col)
        if i < len(items) - 1:
            ax = x + bw + 4; ay = y0 + bh / 2
            d.line((ax * S, ay * S, (ax + gap - 10) * S, ay * S), fill="#2F3F48", width=2)
            d.polygon([((ax + gap - 4) * S, ay * S), ((ax + gap - 12) * S, (ay - 5) * S), ((ax + gap - 12) * S, (ay + 5) * S)], fill="#2F3F48")
        x += bw + gap

# ---- 01 ----
W, H = 1090, 330
im = Image.new("RGB", (W * S, H * S), "white"); d = ImageDraw.Draw(im)
row(d, 14, "Typical self-hosted setup (illustrative, not measured)",
    [("VPN or\nbastion", "x"), ("reverse proxy\n+ TLS certificate", "x"), ("NSO\nhost", "x"), ("firewall rules\n+ internal DNS", "x"), ("device", "x")], False)
row(d, 176, "What we ran on Datum (measured)",
    [("one HTTPS URL\n(HTTPProxy)", "navy"), ("NSO\nWorkload", "lime"), ("private name,\nsame network", "cream"), ("device\nWorkload", "cream")], True)
im.resize((W, H), Image.LANCZOS).save(OUT / "01-build-vs-get.png")

# ---- 04: 192.168.1.5 -> fd20:db8:4c::a:c0a8:105 (the Connect docs' own example) ----
W, H = 1000, 250
im = Image.new("RGB", (W * S, H * S), "white"); d = ImageDraw.Draw(im)
d.text((24 * S, 16 * S), "A LAN device's IPv4 address, inside an IPv6 address (per the Connect docs, not yet run)", font=F(SANSB, 17), fill=NAVY)
f = F(MONO, 30)
pre, v4 = "fd20:db8:4c::a:", "c0a8:0105"
w_pre, w_v4 = d.textlength(pre, font=f) / S, d.textlength(v4, font=f) / S
x0 = 24
d.rectangle((x0 * S, 62 * S, (x0 + w_pre + 16) * S, 114 * S), fill=CREAM, outline=GREY, width=2)
d.text(((x0 + 8) * S, 68 * S), pre, font=f, fill=NAVY)
x1 = x0 + w_pre + 16
d.rectangle((x1 * S, 62 * S, (x1 + w_v4 + 16) * S, 114 * S), fill=LIME, outline=LIME_S, width=2)
d.text(((x1 + 8) * S, 68 * S), v4, font=f, fill=NAVY)
d.text((x0 * S, 124 * S), "prefix Datum assigns", font=F(SANS, 15), fill=MUTED)
d.text((x1 * S, 124 * S), "the device's IPv4, in the last 32 bits", font=F(SANS, 15), fill=MUTED)
d.text((x1 * S, 152 * S), "192 . 168 .  1 .  5   (decimal)", font=F(MONO, 16), fill=NAVY)
d.text((x1 * S, 176 * S), " c0 .  a8 . 01 . 05   (hex)", font=F(MONO, 16), fill=NAVY)
d.text((x0 * S, 214 * S), "NSO's device entry takes the whole address: fd20:db8:4c::a:c0a8:105", font=F(SANSB, 15), fill=NAVY)
im.resize((W, H), Image.LANCZOS).save(OUT / "04-address-strip.png")

# ---- 05: dot plot of the 10 TCP connect samples per location (data/06-tcp-rtt.txt) ----
import re
txt = open(OUT / "lab" / "data" / "06-tcp-rtt.txt").read().splitlines()
series = []
for line, name in zip(txt, ["same location\nus-east-1 → us-east-1", "other location\nus-east-1 → us-west-1"]):
    series.append((name, [int(v) for v in re.search(r"samples\(ms\)=([\d ]+) median", line).group(1).split()],
                   int(re.search(r"median=(\d+)", line).group(1))))
W, H = 1000, 350
im = Image.new("RGB", (W * S, H * S), "white"); d = ImageDraw.Draw(im)
d.text((24 * S, 14 * S), "TCP connect time from NSO to the device, 10 samples each", font=F(SANSB, 17), fill=NAVY)
X0, X1, MAXMS = 250, 960, 80
px = lambda ms: X0 + (X1 - X0) * ms / MAXMS
for t in range(0, MAXMS + 1, 10):
    d.line((px(t) * S, 52 * S, px(t) * S, 300 * S), fill="#E4E4E1", width=2)
    d.text((px(t) * S - 8 * S, 306 * S), str(t), font=F(SANS, 13), fill=MUTED)
d.text((X1 * S - 60 * S, 326 * S), "milliseconds", font=F(SANS, 13), fill=MUTED)
for k, (name, vals, med) in enumerate(series):
    cy = 150 + k * 115
    for j, ln in enumerate(name.split("\n")): d.text((24 * S, (cy - 22 + j * 20) * S), ln, font=F(SANSB if j == 0 else SANS, 15), fill=NAVY if j == 0 else MUTED)
    stack = {}
    for v in vals:
        n = stack.get(v, 0); stack[v] = n + 1
        x, y = px(v), cy - n * 10
        d.ellipse(((x - 5) * S, (y - 5) * S, (x + 5) * S, (y + 5) * S), fill=LIME if k == 0 else NAVY, outline=LIME_S if k == 0 else NAVY, width=2)
    d.line((px(med) * S, (cy - 80) * S, px(med) * S, (cy + 14) * S), fill=PINK_S, width=3)
    lab = f"median {med} ms"; lw = d.textlength(lab, font=F(SANSB, 14)) / S
    d.text(((px(med) - lw - 10 if med > 50 else px(med) + 10) * S, (cy + 4) * S), lab, font=F(SANSB, 14), fill=PINK_S)
im.resize((W, H), Image.LANCZOS).save(OUT / "05-near-and-far.png")

# ---- 06: apply-to-ready timeline (data/13-apply-to-ready.json) ----
import json
ev = json.load(open(OUT / "lab" / "data" / "13-apply-to-ready.json"))
t0 = ev["apply_start"]; r = lambda k: ev[k] - t0
marks = [("apply returned", r("apply_returned"), 2, NAVY), ("public URL assigned", r("proxy_hostname_assigned"), 1, NAVY),
         ("Workload Available", r("workload_available_1of1"), 0, NAVY), ("NSO answers HTTPS 200", r("first_200"), 0, LIME_S),
         ("device synced", r("first_200") + ev["device_script_s"], 2, LIME_S)]
W, H = 1000, 300
im = Image.new("RGB", (W * S, H * S), "white"); d = ImageDraw.Draw(im)
d.text((24 * S, 14 * S), "From datumctl apply to NSO syncing a device (one cold run)", font=F(SANSB, 17), fill=NAVY)
X0, X1, MAXS, AY = 40, 960, 80, 190
px = lambda t: X0 + (X1 - X0) * t / MAXS
d.line((X0 * S, AY * S, X1 * S, AY * S), fill="#2F3F48", width=2)
d.rectangle((px(r("workload_available_1of1")) * S, (AY - 14) * S, px(r("first_200")) * S, (AY + 14) * S), fill=LIME, outline=LIME_S, width=2)
lab = "NSO starts inside the Instance"; lw = d.textlength(lab, font=F(SANS, 14)) / S
d.text((((px(r("workload_available_1of1")) + px(r("first_200"))) / 2 - lw / 2) * S, (AY - 9) * S), lab, font=F(SANS, 14), fill=NAVY)
for t in range(0, MAXS + 1, 10):
    d.line((px(t) * S, (AY + 14) * S, px(t) * S, (AY + 22) * S), fill="#2F3F48", width=2)
    d.text((px(t) * S - 8 * S, (AY + 26) * S), f"{t}", font=F(SANS, 13), fill=MUTED)
d.text((X1 * S - 50 * S, (AY + 46) * S), "seconds", font=F(SANS, 13), fill=MUTED)
for name, t, row, col in marks:
    y = AY - 34 - row * 34
    d.line((px(t) * S, y * S, px(t) * S, AY * S), fill=col, width=2)
    d.ellipse(((px(t) - 5) * S, (AY - 5) * S, (px(t) + 5) * S, (AY + 5) * S), fill=col)
    txt = f"{name}  {t:.1f} s"; tw = d.textlength(txt, font=F(SANSB, 14)) / S
    x = min(px(t) + 6, X1 - tw)
    d.text((x * S, (y - 20) * S), txt, font=F(SANSB, 14), fill=NAVY)
im.resize((W, H), Image.LANCZOS).save(OUT / "06-time-to-ready.png")
print("ok")
