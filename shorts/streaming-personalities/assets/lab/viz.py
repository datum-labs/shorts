"""Shared drawing helpers for the streaming-personalities figures and GIFs.

Pillow only. Everything is drawn at 2x and downsampled. Palette and look follow the
datumctl-podman-docker short (cream ground, navy ink, lime = healthy/chosen, pink = loss,
amber = warning). Needs ./fonts with JetBrainsMono-{Regular,Bold}.ttf and DejaVuSans{,-Bold}.ttf.
"""
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FD = Path(os.environ.get("FONT_DIR", HERE / "fonts"))
S = 2

CREAM, NAVY, LIME, LIME_S = "#F6F5F1", "#0C1D31", "#E6F59B", "#7C8A2E"
GREY, GREY_F = "#8A8E99", "#E4E4E1"
AMBER, AMBER_S = "#F6DFA6", "#B3862A"
PINK, PINK_S = "#EBCFD2", "#B5605E"
PANEL, PANEL_S = "#FFFFFF", "#D6D5CE"
MUTED, INK2 = "#5A6372", "#2F3F48"
LIME_T, AMBER_T, PINK_T = "#55621B", "#8A6A1C", "#8A2F2C"

_fc = {}
def font(name, size):
    k = (name, size)
    if k not in _fc:
        f = {"mono": "JetBrainsMono-Regular.ttf", "monob": "JetBrainsMono-Bold.ttf",
             "sans": "DejaVuSans.ttf", "sansb": "DejaVuSans-Bold.ttf"}[name]
        _fc[k] = ImageFont.truetype(str(FD / f), int(size * S))
    return _fc[k]

class Cv:
    def __init__(s, w, h, bg=CREAM):
        s.w, s.h = w, h
        s.im = Image.new("RGB", (w * S, h * S), bg)
        s.d = ImageDraw.Draw(s.im)
    def rr(s, box, r=8, fill=None, outline=None, w=1.5):
        s.d.rounded_rectangle([v * S for v in box], r * S, fill=fill, outline=outline, width=max(1, int(w * S)))
    def text(s, xy, t, f="sans", size=14, fill=NAVY, anchor="la"):
        s.d.text((xy[0] * S, xy[1] * S), t, font=font(f, size), fill=fill, anchor=anchor)
    def tw(s, t, f="sans", size=14):
        return s.d.textlength(t, font=font(f, size)) / S
    def line(s, pts, fill=NAVY, w=2):
        s.d.line([(x * S, y * S) for x, y in pts], fill=fill, width=max(1, int(w * S)), joint="curve")
    def dash(s, pts, fill=GREY, w=2, on=6, off=5):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5
            k = 0
            while k * (on + off) < L:
                a, b = k * (on + off), min(k * (on + off) + on, L)
                s.line([(x0 + (x1 - x0) * a / L, y0 + (y1 - y0) * a / L),
                        (x0 + (x1 - x0) * b / L, y0 + (y1 - y0) * b / L)], fill, w)
                k += 1
    def circle(s, c, r, fill=None, outline=None, w=1.5):
        s.d.ellipse(((c[0] - r) * S, (c[1] - r) * S, (c[0] + r) * S, (c[1] + r) * S),
                    fill=fill, outline=outline, width=max(1, int(w * S)))
    def poly(s, pts, fill):
        s.d.polygon([(x * S, y * S) for x, y in pts], fill=fill)
    def arrow(s, p0, p1, fill=INK2, w=2, dashed=False, head=9):
        (x0, y0), (x1, y1) = p0, p1
        L = max(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5, 1)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        bx, by = x1 - ux * head, y1 - uy * head
        (s.dash if dashed else s.line)([(x0, y0), (bx, by)], fill, w)
        s.poly([(x1, y1), (bx - uy * head * .45, by + ux * head * .45), (bx + uy * head * .45, by - ux * head * .45)], fill)
    def chip(s, xy, t, fill=LIME, stroke=LIME_S, color=NAVY, f="sansb", size=13, pad=10, anchor="l", h=24):
        w = s.tw(t, f, size) + 2 * pad
        x, y = xy
        x0 = x if anchor == "l" else (x - w / 2 if anchor == "m" else x - w)
        s.rr((x0, y, x0 + w, y + h), h / 2, fill=fill, outline=stroke, w=1.5)
        s.text((x0 + w / 2, y + h / 2), t, f, size, color, "mm")
        return x0, w
    def wrap(s, xy, t, f="sans", size=14, fill=NAVY, width=200, lh=None, anchor="l"):
        lh = lh or size * 1.35
        words, lines, cur = t.split(), [], ""
        for w_ in words:
            if s.tw((cur + " " + w_).strip(), f, size) <= width: cur = (cur + " " + w_).strip()
            else: lines.append(cur); cur = w_
        lines.append(cur)
        for i, ln in enumerate(lines):
            s.text((xy[0], xy[1] + i * lh), ln, f, size, fill, {"l": "la", "m": "ma", "r": "ra"}[anchor])
        return len(lines) * lh
    def out(s, scale=1.0):
        return s.im.resize((int(s.w * scale), int(s.h * scale)), Image.LANCZOS)
    def save(s, path):
        s.im.save(path, optimize=True)

# ---- shared glyphs ----
def instance(c, cx, cy, size=54, state="ok", label=None, sub=None, lab_size=15):
    fill, stroke, ink = {"ok": (LIME, LIME_S, NAVY), "off": (GREY_F, GREY, GREY),
                         "bad": (PINK, PINK_S, PINK_T), "warn": (AMBER, AMBER_S, NAVY),
                         "dash": (PANEL, GREY, GREY)}[state]
    x0, y0 = cx - size / 2, cy - size / 2
    c.rr((x0, y0, x0 + size, y0 + size), 11, fill=fill, outline=stroke, w=2)
    u = size / 54
    ix, iy = cx - 14 * u, cy - 10 * u
    c.rr((ix, iy + 6 * u, ix + 28 * u, iy + 34 * u), 3, outline=ink, w=2.6)
    c.rr((ix + 7 * u, iy + 14 * u, ix + 15 * u, iy + 22 * u), 1, outline=ink, w=1.8)
    c.rr((ix + 15 * u, iy + 8 * u, ix + 23 * u, iy + 16 * u), 1, outline=ink, w=1.8)
    if label: c.text((cx, cy + size / 2 + 14), label, "sansb", lab_size, NAVY, "mm")
    if sub: c.text((cx, cy + size / 2 + 33), sub, "sans", lab_size - 2, MUTED, "mm")

def dot(c, cx, cy, r=8, kind="vote", ghost=False):
    """replica marker: vote = lime filled, mirror = hollow navy, lost = pink with cross"""
    if kind == "vote": c.circle((cx, cy), r, LIME, NAVY, 2)
    elif kind == "mirror": c.circle((cx, cy), r, PANEL, GREY, 2)
    elif kind == "lost":
        c.circle((cx, cy), r, PINK, PINK_S, 2)
        c.line([(cx - r * .5, cy - r * .5), (cx + r * .5, cy + r * .5)], PINK_T, 2)
        c.line([(cx - r * .5, cy + r * .5), (cx + r * .5, cy - r * .5)], PINK_T, 2)

def terminal(c, box, lines, title="Terminal", size=13, lh=19):
    c.rr(box, 10, fill=NAVY)
    c.text((box[0] + 14, box[1] + 8), title, "sansb", 12, "#9FA8B5")
    y = box[1] + 30
    for t, col in lines:
        c.text((box[0] + 14, y), t, "mono", size, col)
        y += lh

def panel(c, box, title, right=None):
    c.rr(box, 10, fill=PANEL, outline=PANEL_S, w=1.5)
    c.text((box[0] + 14, box[1] + 11), title, "sansb", 15)
    if right: c.text((box[2] - 14, box[1] + 12), right, "mono", 13, MUTED, "ra")

# metro triangle layout (west on the left): returns {name: (x, y)} inside a box
def metro_xy(box):
    x0, y0, x1, y1 = box
    return {"SJC": (x0 + (x1 - x0) * .14, y0 + (y1 - y0) * .22),
            "IAD": (x0 + (x1 - x0) * .86, y0 + (y1 - y0) * .22),
            "DFW": (x0 + (x1 - x0) * .50, y0 + (y1 - y0) * .80)}
RTT = {("DFW", "IAD"): "39 ms", ("DFW", "SJC"): "44 ms", ("IAD", "SJC"): "63 ms"}
