#!/usr/bin/env python3
"""Draw the two repackaging figures, in the palette of build_drift.py:

  03-repackage.png        the same flow, simple and large enough to read on a phone (used in the story)
  03-repackage-layers.png Cisco's bundle -> prepare.sh -> Cisco's image + NED -> each overlay layer -> Workloads (reference)
  04-stock-vs-repack.png  Cisco's image vs the repackaged image under the same Datum-like limits

Text in 04 is copied from data/14-stock-vs-repackaged.txt (a real local run); nothing is invented.
Needs: python3 + Pillow, Liberation Mono / Liberation Sans fonts (found with fc-match).
Usage: python3 build_repack.py
"""
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
S = 2
CREAM, NAVY, LIME, LIME_S = "#F6F5F1", "#0C1D31", "#E6F59B", "#7C8A2E"
PINK, PINK_S = "#EBCFD2", "#B5605E"
PANEL, PANEL_S, MUTED, GREY = "#FFFFFF", "#D6D5CE", "#5A6372", "#8A8E99"
GREEN, RED, SAND = "#2E7D32", "#B3261E", "#ECE9DF"


def find(name):
    return subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout


MONO, SANS, SANS_R = find("Liberation Mono"), find("Liberation Sans:bold"), find("Liberation Sans")
def font(p, px): return ImageFont.truetype(p, px * S)
F_T, F_H, F_B = font(SANS, 17), font(SANS, 12), font(SANS_R, 12)
F_M, F_S = font(MONO, 11), font(MONO, 10)


def canvas(w, h):
    im = Image.new("RGB", (w * S, h * S), CREAM)
    return im, ImageDraw.Draw(im)


def box(d, x, y, w, h, fill=PANEL, outline=PANEL_S, r=8):
    d.rounded_rectangle((x * S, y * S, (x + w) * S, (y + h) * S), r * S, fill=fill, outline=outline, width=2)


def text(d, x, y, s, f=F_B, fill=NAVY):
    d.text((x * S, y * S), s, font=f, fill=fill)


def arrow(d, x1, y1, x2, y2, col=NAVY):
    d.line((x1 * S, y1 * S, x2 * S, y2 * S), fill=col, width=3)
    # arrowhead pointing right or down
    if x2 > x1:
        d.polygon([(x2 * S, y2 * S), ((x2 - 8) * S, (y2 - 5) * S), ((x2 - 8) * S, (y2 + 5) * S)], fill=col)
    else:
        d.polygon([(x2 * S, y2 * S), ((x2 - 5) * S, (y2 - 8) * S), ((x2 + 5) * S, (y2 - 8) * S)], fill=col)


def save(im, w, h, name):
    p = OUT / name
    im.resize((w, h), Image.LANCZOS).save(p, optimize=True)
    print(p, p.stat().st_size // 1024, "KiB")


# ---------------------------------------------------------------- 03: the repackaging
W, H = 1000, 470
im, d = canvas(W, H)
text(d, 20, 16, "Repackaging Cisco's NSO image for Datum Compute", F_T)
text(d, 20, 40, "Cisco supplies the bundle under Cisco's terms. Nothing from it is published; the built image goes to a private registry.",
     F_B, MUTED)

# column 1: Cisco's bundle
box(d, 20, 78, 190, 112, SAND)
text(d, 32, 88, "FROM CISCO", F_H, MUTED)
text(d, 32, 110, "NSO free-trial bundle", F_H)
text(d, 32, 130, "one signed, self-extracting file", F_B, MUTED)
text(d, 32, 148, "about 864 MB", F_B, MUTED)
text(d, 32, 166, "image, NEDs, signatures", F_B, MUTED)
arrow(d, 210, 134, 282, 134)
text(d, 216, 116, "prepare.sh", F_S, MUTED)

# column 2: what comes out
box(d, 284, 78, 186, 52)
text(d, 296, 86, "Cisco's image", F_H)
text(d, 296, 106, "cisco-nso-prod:6.7", F_S, MUTED)
box(d, 284, 138, 186, 52)
text(d, 296, 146, "IOS NED", F_H)
text(d, 296, 166, "packages/cisco-ios-cli-6.114", F_S, MUTED)
text(d, 284, 198, "The installer script is not run.", F_B, MUTED)
arrow(d, 470, 134, 518, 134)
text(d, 478, 116, "build", F_S, MUTED)

# column 3: the layer stack
LX, LW = 520, 460
layers = [
    ("USER nso", None),
    ("chown netsim SSH host keys", "device role"),
    ("COPY netsim-run.sh  ->  /netsim/run.sh", "device role"),
    ("COPY packages/  ->  /nso/run/packages/", "no persistent disk"),
    ("RUN patch ncs.conf, remove sudo hook, chown", "IPv6 · no sudo · proxy"),
    ("ENV plain HTTP on 8080, Java heap 1 GiB", "proxy · 2 GiB"),
]
y = 78
text(d, LX, y - 2, "Containerfile overlay on Cisco's image", F_H, MUTED)
y += 20
for label, why in layers:
    box(d, LX, y, LW, 24, LIME, LIME_S, 5)
    text(d, LX + 10, y + 5, label, F_S)
    if why:
        tw = d.textlength(why, font=F_S) / S
        text(d, LX + LW - 10 - tw, y + 5, why, F_S, LIME_S)
    y += 28
box(d, LX, y, LW, 30, SAND, PANEL_S, 5)
text(d, LX + 10, y + 8, "FROM cisco-nso-prod:6.7   (Cisco's layers, unchanged)", F_S, MUTED)
y += 30
stack_bottom = y

# bottom: one image, controller and device roles
arrow(d, 750, stack_bottom + 4, 750, stack_bottom + 34)
msg = "push to a private registry, pin by digest"
text(d, 740 - d.textlength(msg, font=F_S) / S, stack_bottom + 12, msg, F_S, MUTED)
by = stack_bottom + 40
box(d, 20, by, 960, H - by - 18, PANEL)
text(d, 32, by + 10, "THE SAME IMAGE RUNS THE NSO CONTROLLER AND THE DEVICES", F_H, MUTED)
bw = 455
for i, (title, lines, fill, outline) in enumerate([
    ("NSO", ["default command (run-nso.sh)", "port 8080, public HTTPS URL through the proxy", "us-east-1"], LIME, LIME_S),
    ("Simulated IOS devices", ["command: /netsim/run.sh", "ports 10022 (SSH CLI), 12022 (NETCONF), no public URL", "us-east-1, us-central-1 and us-west-1"], PANEL, PANEL_S),
]):
    x = 32 + i * (bw + 26)
    box(d, x, by + 32, bw, 74, fill, outline, 6)
    text(d, x + 10, by + 40, title, F_H)
    for j, l in enumerate(lines):
        text(d, x + 10, by + 58 + j * 15, l, F_S, NAVY if j == 0 else MUTED)
save(im, W, H, "03-repackage-layers.png")

# ---------------------------------------------------------------- 04: stock vs repackaged
W, H = 1000, 400
im, d = canvas(W, H)
text(d, 20, 16, "Cisco's image and the repackaged image, under the same limits", F_T)
text(d, 20, 40, "Local Podman run: IPv6-only network, no privilege escalation, no volume, 2 GiB. Lab capture 2026-12-11.", F_B, MUTED)
PW, PT, PH = 470, 70, 300
panels = [
    ("Cisco's image, unchanged", PINK, PINK_S, [
        ("Taking ownership of all NSO directories for nso", MUTED),
        ("sudo: The \"no new privileges\" flag is set, which", RED),
        ("  prevents sudo from running as root.", RED),
        ("No CDB crypto_keys file found, generating one!", MUTED),
        ("/run-nso.sh: line 134: /nso/etc/ncs.crypto_keys:", RED),
        ("  Permission denied", RED),
        ("mkdir: cannot create directory '/nso/etc/ssl':", RED),
        ("  Permission denied", RED),
        ("  [...]", GREY),
        ("** {function_clause,[{confd_crypto,", RED),
        ("<CRIT> … ncs[19]: - Internal error: Supervision", RED),
        ("  terminated", RED),
        ("run-nso.sh: NSO exited during startup (exit code 19)", RED),
        ("  - exiting container", RED),
    ], "Exited (19) after 14 s"),
    ("Repackaged image", LIME, LIME_S, [
        ("$ ncs_cmd -c get_phase", MUTED),
        ("phase: 2 flags: 0x0", GREEN),
        ("", NAVY),
        ("$ grep ' 0A ' /proc/net/tcp6     # listening", MUTED),
        ("00000000000000000000000000000000:1F90", NAVY),
        ("  = [::]:8080", GREEN),
        ("", NAVY),
        ("# from a second container, over IPv6", MUTED),
        ("RESTCONF, right password: HTTP 200", GREEN),
        ("RESTCONF, wrong password: HTTP 401", GREEN),
    ], "NSO ready within 48 s of start"),
]
for i, (title, fill, outline, lines, status) in enumerate(panels):
    x = 20 + i * (PW + 20)
    box(d, x, PT, PW, PH)
    text(d, x + 10, PT + 8, title, F_H)
    sw = d.textlength(status, font=F_S) / S + 20
    box(d, x + PW - 10 - sw, PT + 5, sw, 22, fill, outline, 6)
    text(d, x + PW - sw, PT + 10, status, F_S)
    d.line(((x + 10) * S, (PT + 32) * S, (x + PW - 10) * S, (PT + 32) * S), fill=PANEL_S, width=2)
    for j, (l, col) in enumerate(lines):
        text(d, x + 10, PT + 42 + j * 18, l, F_S, col)
text(d, 20, 380, "Full output: assets/lab/data/14-stock-vs-repackaged.txt. Stack traces and key-generation progress cut.", F_S, GREY)
save(im, W, H, "04-stock-vs-repack.png")

# ---------------------------------------------------------------- 03: simple flow, phone-readable
W, H = 640, 585
im, d = canvas(W, H)
FT, FB, FS = font(SANS, 22), font(SANS, 17), font(SANS_R, 15)
d.text((24 * S, 18 * S), "Repackaging Cisco's NSO image", font=FT, fill=NAVY)

def card(x, y, w, h, title, sub, fill=PANEL, outline=PANEL_S):
    box(d, x, y, w, h, fill, outline, 10)
    d.text(((x + 14) * S, (y + 12) * S), title, font=FB, fill=NAVY)
    d.text(((x + 14) * S, (y + 38) * S), sub, font=FS, fill=MUTED)

def down(y1, y2, label):
    arrow(d, 168, y1, 168, y2)
    d.text((182 * S, (y1 + (y2 - y1) / 2 - 10) * S), label, font=FS, fill=MUTED)

card(24, 60, 592, 70, "Cisco's NSO bundle", "from Cisco, under Cisco's terms", SAND)
down(130, 178, "prepare.sh: check signatures, unpack")
card(24, 180, 288, 70, "Cisco's image", "unchanged layers")
card(328, 180, 288, 70, "IOS NED", "device driver")
down(250, 298, "Build with the Containerfile")
card(24, 300, 592, 70, "Repackaged image", "kept in a private registry", LIME, LIME_S)
down(370, 418, "datumctl apply")
card(24, 420, 288, 112, "NSO controller", "public HTTPS URL", LIME, LIME_S)
d.text((38 * S, 480 * S), "us-east-1", font=FS, fill=MUTED)
card(328, 420, 288, 112, "Simulated devices", "private network only")
d.text((342 * S, 480 * S), "us-east-1, us-central-1", font=FS, fill=MUTED)
d.text((342 * S, 502 * S), "us-west-1", font=FS, fill=MUTED)
d.text((24 * S, 555 * S), "Datum Compute · lab captures 11 and 14 Dec 2026", font=FS, fill=GREY)
save(im, W, H, "03-repackage.png")
