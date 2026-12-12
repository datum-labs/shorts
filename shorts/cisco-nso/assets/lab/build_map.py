#!/usr/bin/env python3
"""Builds 08-map-steps.gif (and 08-map-steps-poster.png): the lab, one step at a time, on a US map.
  1. NSO runs in us-east-1 with a public HTTPS URL
  2. a device in the same location; NSO connects by private name (7 ms, data/06-tcp-rtt.txt)
  3. a device in us-west-1, same network (73 ms)
  4. check-sync on both: in-sync
Map: US states GeoJSON (US Census-derived, public domain), fetched once:
  https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json
Usage: python3 build_map.py PATH/TO/us-states.json   (Pillow, ffmpeg, Liberation fonts)"""
import json, math, shutil, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
FRAMES = HERE / "frames-map"
S, W, H, FPS = 2, 1000, 540, 10
NAVY, LIME, LIME_S, CREAM, GREY, MUTED, PINK, PINK_S = "#0C1D31", "#E6F59B", "#7C8A2E", "#F6F5F1", "#8A8E99", "#5A6372", "#EBCFD2", "#B5605E"
LAND, BORDER, BG, GREEN = "#ECEAE3", "#D3CFC4", "#FFFFFF", "#3E7B3A"
def ff(name): return subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
SANS, SANSB, MONO = ff("Liberation Sans"), ff("Liberation Sans:bold"), ff("Liberation Mono")
def F(p, px): return ImageFont.truetype(p, int(px * S))

# Albers equal-area conic for the lower 48
P1, P2, LAT0, LON0 = map(math.radians, (29.5, 45.5, 37.5, -96.0))
n = (math.sin(P1) + math.sin(P2)) / 2; C = math.cos(P1) ** 2 + 2 * n * math.sin(P1)
rho0 = math.sqrt(C - 2 * n * math.sin(LAT0)) / n
def albers(lon, lat):
    lon, lat = math.radians(lon), math.radians(lat)
    rho = math.sqrt(C - 2 * n * math.sin(lat)) / n; th = n * (lon - LON0)
    return rho * math.sin(th), rho0 - rho * math.cos(th)

states = [f for f in json.load(open(sys.argv[1]))["features"] if f["properties"]["name"] not in ("Alaska", "Hawaii", "Puerto Rico")]
rings = []
for f in states:
    g = f["geometry"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    for poly in polys: rings.append([albers(x, y) for x, y in poly[0]])
xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
MX0, MX1, MY0, MY1 = 215, 785, 70, 400                       # map box on the canvas (1x px)
k = min((MX1 - MX0) / (max(xs) - min(xs)), (MY1 - MY0) / (max(ys) - min(ys)))
ox = MX0 + ((MX1 - MX0) - k * (max(xs) - min(xs))) / 2; oy = MY0 + ((MY1 - MY0) - k * (max(ys) - min(ys))) / 2
def proj(x, y): return ox + (x - min(xs)) * k, oy + (max(ys) - y) * k
def geo(lon, lat): return proj(*albers(lon, lat))

base = Image.new("RGB", (W * S, H * S), BG); d = ImageDraw.Draw(base)
for r in rings: d.polygon([(x * S, y * S) for x, y in (proj(*p) for p in r)], fill=LAND, outline=BORDER)

EAST, WEST = geo(-77.49, 39.04), geo(-121.89, 37.34)          # Ashburn (us-east-1), San Jose (us-west-1)
# location panels: (x0, y0, x1, y1) at 1x
EP, WP = (800, 150, 985, 350), (15, 200, 200, 350)
NSO_BOX, DEV_E, DEV_W = (815, 185, 970, 235), (815, 270, 970, 315), (30, 265, 185, 310)

def rbox(d, b, fill, outline, w=2, r=8): d.rounded_rectangle([v * S for v in b], radius=r * S, fill=fill, outline=outline, width=w * S)
def ctext(d, b, lines, col=NAVY):
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    for j, (t, f) in enumerate(lines):
        w = d.textlength(t, font=f) / S
        d.text(((cx - w / 2) * S, (cy - 10 * len(lines) + j * 20 + 1) * S), t, font=f, fill=col)
def lerp(a, b, t): return a + (b - a) * t
def ease(t): t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
def blend(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]; b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(lerp(x, y, t)) for x, y in zip(a, b))
def pin(d, p, col, label, below=False):
    x, y = p; d.ellipse([(x - 6) * S, (y - 6) * S, (x + 6) * S, (y + 6) * S], fill=col, outline=BG, width=2 * S)
    f = F(SANSB, 13); w = d.textlength(label, font=f) / S
    d.text(((x - w / 2) * S, (y + (10 if below else -26)) * S), label, font=f, fill=NAVY)
def leader(d, a, b, col=GREY): d.line([a[0] * S, a[1] * S, b[0] * S, b[1] * S], fill=col, width=1 * S)
def partial_line(d, a, b, t, col, width=3, curve=0):
    pts = []
    for i in range(41):
        u = i / 40 * t; x = lerp(a[0], b[0], u); y = lerp(a[1], b[1], u) - curve * math.sin(math.pi * u)
        pts.append((x * S, y * S))
    if len(pts) > 1: d.line(pts, fill=col, width=width * S, joint="curve")
def chip(d, at, text, fill, col):
    f = F(SANSB, 13); w = d.textlength(text, font=f) / S
    b = (at[0] - w / 2 - 8, at[1] - 11, at[0] + w / 2 + 8, at[1] + 11)
    d.rounded_rectangle([v * S for v in b], radius=11 * S, fill=fill)
    d.text(((at[0] - w / 2) * S, (at[1] - 8) * S), text, font=f, fill=col)

STEPS = [
    "NSO runs as a Workload in us-east-1 and has a public HTTPS URL.",
    "A device starts in the same location. NSO connects to it by private name over SSH.",
    "A second device starts in us-west-1, on the same private network.",
    "NSO runs check-sync on both devices. Both are in sync.",
]
def frame(step, t):
    """step 0..3, t 0..1 progress of that step's entry animation."""
    im = base.copy(); d = ImageDraw.Draw(im)
    a = lambda s: 1.0 if step > s else (ease(t) if step == s else 0.0)
    # east location: NSO
    e = a(0)
    if e:
        pin(d, EAST, blend(BG, NAVY, e), "Ashburn", below=True)
        rbox(d, EP, blend(BG, "#FBFAF7", e), blend(BG, GREY, e), 1)
        d.text(((EP[0] + 10) * S, (EP[1] + 8) * S), "us-east-1", font=F(SANSB, 13), fill=blend(BG, MUTED, e))
        leader(d, (EAST[0] + 6, EAST[1]), (EP[0], (EP[1] + EP[3]) / 2), blend(BG, GREY, e))
        rbox(d, NSO_BOX, blend(BG, LIME, e), blend(BG, LIME_S, e))
        ctext(d, NSO_BOX, [("NSO", F(SANSB, 15)), ("Workload", F(SANS, 13))], blend(BG, NAVY, e))
        # public URL arrow from above
        top = (NSO_BOX[0] + NSO_BOX[2]) / 2
        partial_line(d, (top, 52), (top, NSO_BOX[1] - 4), e, blend(BG, NAVY, e), 2)
        lab = "HTTPS URL"; f = F(SANSB, 13); w = d.textlength(lab, font=f) / S
        d.text(((top - w / 2) * S, 32 * S), lab, font=f, fill=blend(BG, NAVY, e))
    e2 = a(1)
    if e2:
        rbox(d, DEV_E, blend(BG, CREAM, e2), blend(BG, GREY, e2))
        ctext(d, DEV_E, [("device ios0", F(SANSB, 14)), ("simulated Cisco IOS", F(SANS, 12))], blend(BG, NAVY, e2))
        x = 840
        partial_line(d, (x, NSO_BOX[3]), (x, DEV_E[1]), e2, blend(BG, NAVY, e2), 2)
        d.text(((x + 8) * S, (NSO_BOX[3] + 8) * S), "SSH  7 ms", font=F(SANSB, 13), fill=blend(BG, PINK_S, e2))
    e3 = a(2)
    if e3:
        pin(d, WEST, blend(BG, NAVY, e3), "San Jose", below=False)
        rbox(d, WP, blend(BG, "#FBFAF7", e3), blend(BG, GREY, e3), 1)
        d.text(((WP[0] + 10) * S, (WP[1] + 8) * S), "us-west-1", font=F(SANSB, 13), fill=blend(BG, MUTED, e3))
        leader(d, (WEST[0] - 6, WEST[1]), (WP[2], (WP[1] + WP[3]) / 2), blend(BG, GREY, e3))
        rbox(d, DEV_W, blend(BG, CREAM, e3), blend(BG, GREY, e3))
        ctext(d, DEV_W, [("device ioswest", F(SANSB, 14)), ("simulated Cisco IOS", F(SANS, 12))], blend(BG, NAVY, e3))
        # NSO → west device, arcing over the map
        partial_line(d, EAST, WEST, e3, blend(BG, NAVY, e3), 2, curve=70)
        if e3 > 0.6:
            mx, my = (EAST[0] + WEST[0]) / 2, (EAST[1] + WEST[1]) / 2 - 70
            lab = "SSH  73 ms"; f = F(SANSB, 13); w = d.textlength(lab, font=f) / S
            d.text(((mx - w / 2) * S, (my - 22) * S), lab, font=f, fill=blend(BG, PINK_S, (e3 - 0.6) / 0.4))
    e4 = a(3)
    if e4:
        for b in (DEV_E, DEV_W):
            chip(d, ((b[0] + b[2]) / 2, b[3] + 16), "in-sync", blend(BG, "#DCEBD6", e4), blend(BG, GREEN, e4))
    # caption bar
    d.rectangle([0, (H - 86) * S, W * S, H * S], fill="#FBFAF7")
    d.line([0, (H - 86) * S, W * S, (H - 86) * S], fill=BORDER, width=1 * S)
    for i in range(4):
        cx = 40 + i * 30; on = i <= step
        d.ellipse([(cx - 10) * S, (H - 63) * S, (cx + 10) * S, (H - 43) * S], fill=NAVY if on else BG, outline=NAVY, width=2 * S)
        f = F(SANSB, 12); w = d.textlength(str(i + 1), font=f) / S
        d.text(((cx - w / 2) * S, (H - 61) * S), str(i + 1), font=f, fill=BG if on else NAVY)
    d.text((170 * S, (H - 64) * S), STEPS[step], font=F(SANS, 18), fill=NAVY)
    d.text((170 * S, (H - 34) * S), "one Datum network · private IPv6 names · lab capture 2026-12-11", font=F(SANS, 12), fill=MUTED)
    return im.resize((W, H), Image.LANCZOS)

shutil.rmtree(FRAMES, ignore_errors=True); FRAMES.mkdir()
seq = []
for s in range(4):
    seq += [(s, i / 9) for i in range(10)]                       # 1 s entry
    seq += [(s, 1.0)] * (30 if s < 3 else 50)                     # hold 3 s, last 5 s
for i, (s, t) in enumerate(seq): frame(s, t).save(FRAMES / f"f{i:04d}.png")
frame(3, 1.0).save(OUT / "08-map-steps-poster.png")
out = OUT / "08-map-steps.gif"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(FRAMES / "f%04d.png"),
                "-vf", "split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=bayer:bayer_scale=4", str(out)], check=True)
shutil.rmtree(FRAMES)
print(out, out.stat().st_size // 1024, "KiB,", len(seq), "frames,", len(seq) / FPS, "s")
