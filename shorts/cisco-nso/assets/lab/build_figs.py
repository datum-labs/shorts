#!/usr/bin/env python3
"""Editable source for two static figures:
  05-near-and-far.png   TCP connect times from NSO to each device (data/06-tcp-rtt.txt)
  06-time-to-ready.png  one timed run from datumctl apply to a synced device (data/13-apply-to-ready.json)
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
d.text((24 * S, 14 * S), "From datumctl apply to NSO syncing a device (one run)", font=F(SANSB, 17), fill=NAVY)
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
