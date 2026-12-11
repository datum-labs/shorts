#!/usr/bin/env python3
"""Build 10-run-drift.gif: DEVICE + NSO API + NSO LOG panels on one timeline.

Reads data/12-drift-capture.json (scripts/capture_drift.py: a real run). Typed commands, responses and
NSO log lines are all from that run; waits are trimmed (the real device step took 7.5 s because of
`datumctl compute exec`). Pillow draws frames at 2x, ffmpeg builds the GIF.
Needs: python3 + Pillow, ffmpeg, Liberation Mono / Liberation Sans fonts.
Usage: python3 build_drift.py
"""
import json, re, subprocess, shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
cap = json.load(open(HERE / "data" / "12-drift-capture.json"))
FRAMES = HERE / "frames"
W, H, S, FPS = 1000, 440, 2, 12
CREAM, NAVY, LIME, LIME_S = "#F6F5F1", "#0C1D31", "#E6F59B", "#7C8A2E"
PINK, PINK_S = "#EBCFD2", "#B5605E"
PANEL, PANEL_S, MUTED, GREY = "#FFFFFF", "#D6D5CE", "#5A6372", "#8A8E99"
GREEN, RED = "#2E7D32", "#B3261E"
MONO = "/usr/share/fonts/liberation-mono-fonts/LiberationMono-Regular.ttf"
SANS = "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf"
def font(p, px): return ImageFont.truetype(p, px * S)
def find(name):
    r = subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
    return r
MONO, SANS = find("Liberation Mono"), find("Liberation Sans:bold")
F_M, F_S, F_T, F_H = font(MONO, 11), font(MONO, 10), font(SANS, 15), font(SANS, 11)
F_D = font(MONO, 10)

steps = {s["label"]: s for s in cap["steps"] if s["panel"] != "cleanup"}
logs = cap["logs"]

# ---------- NSO log lines, grouped by trace-id (one trace = one RESTCONF call) ----------
traces = {}
for l in logs:
    m = re.search(r"trace-id=(\w{8})", l["text"])
    if not m: continue
    tr = traces.setdefault(m.group(1), dict(t=l["t"], action=None, lines=[]))
    b = l["text"]
    m2 = re.search(r"RESTCONF: request with http: POST \S*/(check-sync|sync-from|compare-config) HTTP", b)
    if m2: tr["action"] = m2.group(1); tr["lines"].append(("req", f"audit  POST …/{m2.group(1)}"))
    m2 = re.search(r"action=/devices/device\[name='[^']+'\]/(\S+) running action: ok \(([\d.]+) s\)", b)
    if m2: tr["lines"].append(("ok", f"progress {m2.group(1)}: ok ({m2.group(2)} s)"))
    m2 = re.search(r"RESTCONF: response with http: HTTP/1.1 \S+ (\d+) duration (\d+) us", b)
    if m2: tr["lines"].append(("resp", f"audit  {m2.group(1)} in {int(m2.group(2))/1000:.0f} ms  trace {m.group(1)}…"))
ACTION = {"baseline check": "check-sync", "detect": "check-sync", "explain": "compare-config",
          "recover": "sync-from", "verify": "check-sync"}
used = set()
def log_lines(step):
    act = ACTION[[k for k, v in steps.items() if v is step][0]]
    cands = [(abs(tr["t"] - step["t0"]), k) for k, tr in traces.items() if tr["action"] == act and k not in used]
    if not cands: return []
    k = min(cands)[1]; used.add(k)
    return sorted(traces[k]["lines"], key=lambda x: ["req", "ok", "resp"].index(x[0]))

def one(s):  # response summary
    return re.sub(r"\s+", " ", s).strip()

# ---------- schedule: (t_start, panel, text, color, cps) ----------
items, chips = [], [(0.0, "in-sync")]
def add(t, panel, text, color=NAVY, cps=0): items.append((t, panel, text, color, cps))
def api(t, label, cmd, resp_lines, state=None):
    s = steps[label]
    add(t, "nso", f"$ POST …/{cmd}", MUTED, 40)
    tr = t + len(cmd) / 40 + 0.5
    for i, (txt, col) in enumerate(resp_lines): add(tr + 0.25 * i, "nso", txt, col)
    if state: chips.append((tr, state))
    ll = log_lines(s)
    for i, (k, txt) in enumerate(ll): add(t + 0.35 + 0.28 * i, "log", txt, {"req": MUTED, "ok": GREEN, "resp": NAVY}[k])
    return tr + 0.25 * len(resp_lines)

t = api(0.9, "baseline check", "check-sync", [('"result": "in-sync"', GREEN)], "in-sync")
# --- device ---
t = 3.3
add(t - 0.2, "dev", "# out-of-band change, NSO not told", MUTED)
for prompt, cmd in [("ios0>", "enable"), ("ios0#", "configure terminal"), ("ios0(config)#", "hostname core-sw-07"),
                    ("core-sw-07(config)#", "snmp-server community lab-ro RO"), ("core-sw-07(config)#", "end")]:
    add(t, "dev", f"{prompt} {cmd}", NAVY, 30)
    t += max(0.6, len(cmd) / 30 + 0.25)
t_dev_end = t
t = api(t_dev_end + 0.5, "detect", "check-sync", [('"result": "out-of-sync"', RED)], "out-of-sync")
diff = [l for l in json.loads(steps["explain"]["out"])["tailf-ncs:output"]["diff"].split("\n") if l.strip()]
diff_lines = []
for l in diff:
    st = l.strip()
    col = GREEN if st.startswith("+") else RED if st.startswith("-") else MUTED
    diff_lines.append((l.rstrip(), col))
t = api(t + 1.0, "explain", "compare-config", diff_lines)
t = api(t + 1.2, "recover", "sync-from", [('"result": true', GREEN)])
t = api(t + 0.8, "verify", "check-sync", [('"result": "in-sync"', GREEN)], "in-sync")
TOTAL = t + 2.0

# ---------- drawing ----------
def lines_visible(panel, now):
    out = []
    for (ts, p, text, col, cps) in items:
        if p != panel or now < ts: continue
        n = len(text) if cps == 0 else min(len(text), int((now - ts) * cps) + 1)
        out.append((text[:n], col))
    return out

def chip_state(now):
    st = chips[0][1]
    for (ts, s) in chips:
        if now >= ts: st = s
    return st

PANELS = [("dev", "DEVICE  ·  cnso-lab-ios, us-east-1", 20, 340), ("nso", "NSO  ·  RESTCONF over public HTTPS", 372, 270), ("log", "NSO LOG  ·  datumctl telemetry logs", 654, 326)]
PT, PH = 62, 340
def frame(now):
    im = Image.new("RGB", (W * S, H * S), CREAM); d = ImageDraw.Draw(im)
    d.text((20 * S, 18 * S), "A change made on the device, found by check-sync", font=F_T, fill=NAVY)
    st = chip_state(now); ok = st == "in-sync"
    d.rounded_rectangle((760 * S, 14 * S, 980 * S, 42 * S), 8 * S, fill=LIME if ok else PINK, outline=LIME_S if ok else PINK_S, width=2)
    d.text((772 * S, 20 * S), f"device ios0:  {st}", font=F_H, fill=NAVY)
    for key, title, x, PW_ in PANELS:
        d.rounded_rectangle((x * S, PT * S, (x + PW_) * S, (PT + PH) * S), 8 * S, fill=PANEL, outline=PANEL_S, width=2)
        d.text(((x + 10) * S, (PT + 8) * S), title, font=F_H, fill=MUTED)
        d.line(((x + 10) * S, (PT + 28) * S, (x + PW_ - 10) * S, (PT + 28) * S), fill=PANEL_S, width=2)
        fnt = {"log": F_S, "dev": F_D}.get(key, F_M)
        lh = 14 if key == "log" else 15
        maxc = {"log": 52, "dev": 54, "nso": 38}[key]
        rows = []
        for text, col in lines_visible(key, now):
            while len(text) > maxc: rows.append((text[:maxc], col)); text = "  " + text[maxc:]
            rows.append((text, col))
        cap_n = (PH - 44) // lh
        for i, (text, col) in enumerate(rows[-cap_n:]):
            d.text(((x + 10) * S, (PT + 38 + i * lh) * S), text, font=fnt, fill=col)
    d.text((20 * S, 420 * S), "Lab capture 2026-12-11. Waits between steps trimmed.", font=F_S, fill=GREY)
    return im.resize((W, H), Image.LANCZOS)

shutil.rmtree(FRAMES, ignore_errors=True); FRAMES.mkdir()
n = int(TOTAL * FPS)
for i in range(n): frame(i / FPS).save(FRAMES / f"f{i:04d}.png")
# poster: the moment the diff is on screen
t_diff = min(ts for (ts, p, text, c, cps) in items if p == "nso" and re.match(r"\+\s+hostname", text.strip()))
frame(t_diff + 1.2).save(HERE.parent / "10-run-drift-poster.png")
out = HERE.parent / "10-run-drift.gif"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(FRAMES / "f%04d.png"),
                "-vf", "split[a][b];[a]palettegen=max_colors=48[p];[b][p]paletteuse=dither=bayer:bayer_scale=4", str(out)], check=True)
shutil.rmtree(FRAMES)
print(out, out.stat().st_size // 1024, "KiB,", n, "frames,", round(TOTAL, 1), "s")
