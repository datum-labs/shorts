#!/usr/bin/env python3
"""Static figures for the OIDC short (Pillow, Liberation + JetBrains Mono fonts).
  04-remote-vs-local-jwks.png  data/05-forgejo-jwks.txt
  07-lifetimes.png             data/07-lifetimes.txt
Usage (from assets/lab): python3 figures/build_figs.py OUTDIR
"""
import subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
S = 2
NAVY, LIME, LIME_S, CREAM = "#0C1D31", "#E6F59B", "#7C8A2E", "#F6F5F1"
PINK, PINK_S, GREY, MUTED, PANEL, PANEL_S = "#EBCFD2", "#B5605E", "#8A8E99", "#5A6372", "#FFFFFF", "#D6D5CE"
GREEN, RED = "#2E7D32", "#B3261E"


def ff(name):
    return subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout


SANS, SANSB, MONO = ff("Liberation Sans"), ff("Liberation Sans:bold"), ff("JetBrains Mono")


def F(p, px):
    return ImageFont.truetype(p, int(px * S))


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGB", (w * S, h * S), CREAM)
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, t, font, fill=NAVY, anchor="la"):
        self.d.text((xy[0] * S, xy[1] * S), t, font=font, fill=fill, anchor=anchor)

    def tw(self, t, font):
        return self.d.textlength(t, font=font) / S

    def rect(self, box, fill, outline=None, r=8, width=1):
        x0, y0, x1, y1 = box
        self.d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=r * S, fill=fill,
                                 outline=outline, width=width * S)

    def line(self, pts, fill, width=1):
        self.d.line([(x * S, y * S) for x, y in pts], fill=fill, width=int(width * S))

    def badge(self, x_right, y, label, fill, stroke):
        f = F(SANSB, 13)
        w = self.tw(label, f) + 20
        self.rect((x_right - w, y, x_right, y + 26), fill, stroke, r=7)
        self.text((x_right - w / 2, y + 13), label, f, NAVY, "mm")

    def save(self, name):
        self.im.save(OUT / name, optimize=True)
        print("wrote", OUT / name)


def code_block(c, x, y, lines, lh=19):
    """lines: list of (text, colour) tuples."""
    f = F(MONO, 12)
    for t, col in lines:
        c.text((x, y), t, f, col)
        y += lh
    return y


def fig_jwks():
    c = Canvas(1000, 470)
    c.text((24, 22), "Forgejo issuer behind a Datum ALB: remote vs local JWKS", F(SANSB, 21))
    c.text((24, 52), "Same Forgejo Actions token (aud oidc-lab-api) in both panels. Lab capture 2026-12-11.", F(SANS, 14), MUTED)
    panels = [
        (24, "remoteJWKS", "401  Jwks remote fetch is failed", PINK, PINK_S, [
            ("- name: fj", NAVY),
            ("  issuer: https://<forgejo>/api/actions", NAVY),
            ("  remoteJWKS:", RED),
            ("    uri: https://<forgejo>/api/actions/", RED),
            ("         .well-known/keys", RED),
            ("", NAVY),
            ("# from the Forgejo job", MUTED),
            ("$ curl -H \"Authorization: Bearer $T\" https://<alb>/", NAVY),
            ("401 Jwks remote fetch is failed", RED),
            ("", NAVY),
            ("# same JWKS URL from a workstation", MUTED),
            ("$ curl -w '%{http_code}' .../.well-known/keys", NAVY),
            ("200", GREEN),
        ]),
        (512, "localJWKS", "200  origin B", LIME, LIME_S, [
            ("- name: fj", NAVY),
            ("  issuer: https://<forgejo>/api/actions", NAVY),
            ("  localJWKS:", GREEN),
            ("    type: Inline", GREEN),
            ("    inline: '{\"keys\":[{\"kty\":\"RSA\",...}]}'", GREEN),
            ("", NAVY),
            ("# from the Forgejo job", MUTED),
            ("$ curl -H \"Authorization: Bearer $T\" https://<alb>/", NAVY),
            ("200  origin B", GREEN),
            ("x-fj-event: workflow_dispatch", NAVY),
            ("x-fj-repo:  labadmin/oidc-lab-forgejo", NAVY),
        ]),
    ]
    for x, title, badge, bf, bs, lines in panels:
        c.rect((x, 84, x + 464, 428), PANEL, PANEL_S, r=10)
        c.text((x + 16, 98), title, F(SANSB, 16))
        c.badge(x + 448, 94, badge, bf, bs)
        c.line([(x + 16, 130), (x + 448, 130)], PANEL_S)
        code_block(c, x + 16, 144, lines)
    c.text((24, 446), "Full output: assets/lab/data/05-forgejo-jwks.txt. GitHub's JWKS (remoteJWKS) worked in the same policy.",
           F(MONO, 11), GREY)
    c.save("04-remote-vs-local-jwks.png")


def fig_lifetimes():
    c = Canvas(1000, 400)
    c.text((24, 22), "How long a token keeps working", F(SANSB, 21))
    c.text((24, 52), "Seconds after the token was issued. Lab capture 2026-12-11.", F(SANS, 14), MUTED)
    x0, x1, tmax = 250, 940, 420  # axis pixels and seconds
    X = lambda s: x0 + (x1 - x0) * s / tmax
    # axis
    ya = 330
    c.line([(x0, ya), (x1, ya)], GREY)
    for s in range(0, tmax + 1, 60):
        c.line([(X(s), ya), (X(s), ya + 5)], GREY)
        c.text((X(s), ya + 9), f"{s} s", F(SANS, 11), MUTED, "ma")
    rows = [
        (100, "GitHub Actions token", "exp = iat + 300 s"),
        (180, "Browser login, user disabled", "Keycloak access token 300 s"),
        (260, "Forgejo Actions token", "exp = iat + 3600 s"),
    ]
    for y, t1, t2 in rows:
        c.text((24, y - 6), t1, F(SANSB, 14))
        c.text((24, y + 13), t2, F(SANS, 12), MUTED)
    h = 22
    # row 1: valid to 300, accepted to +55 (measured), 401 at +65
    y = 100
    c.rect((X(0), y - h / 2, X(300), y + h / 2), LIME, LIME_S, r=4)
    c.rect((X(300), y - h / 2, X(355), y + h / 2), "#F2F9CC", LIME_S, r=4)
    c.line([(X(300), y - 18), (X(300), y + 18)], NAVY, 2)
    c.text((X(300), y - 22), "exp", F(SANSB, 11), NAVY, "md")
    c.text((X(327), y), "200", F(SANSB, 11), GREEN, "mm")
    c.text((X(327), y + 24), "until exp + 55 s", F(SANS, 11), MUTED, "mm")
    c.line([(X(365), y - h / 2), (X(365), y + h / 2)], RED, 2)
    c.text((X(368), y), "401 at exp + 65 s", F(SANSB, 11), RED, "lm")
    c.text((X(150), y), "200", F(SANSB, 11), NAVY, "mm")
    # row 2: login 0, disabled 26 s, admitted until token expiry, 302 at 311.6 s
    y = 180
    c.rect((X(0), y - h / 2, X(25.9), y + h / 2), LIME, LIME_S, r=4)
    c.rect((X(25.9), y - h / 2, X(300), y + h / 2), PINK, PINK_S, r=4)
    c.line([(X(25.9), y - 18), (X(25.9), y + 18)], NAVY, 2)
    c.text((X(25.9), y - 22), "disabled at 26 s", F(SANSB, 11), NAVY, "ld")
    c.text((X(163), y), "still 200 to the origin", F(SANSB, 11), NAVY, "mm")
    c.line([(X(311.6), y - h / 2), (X(311.6), y + h / 2)], RED, 2)
    c.text((X(314), y), "302 to sign-in at 312 s", F(SANSB, 11), RED, "lm")
    # row 3: Forgejo 3600 s, off the axis
    y = 260
    c.rect((X(0), y - h / 2, x1 + 10, y + h / 2), LIME, LIME_S, r=4)
    for dx in (0, 8):
        c.line([(x1 - 30 + dx, y - h / 2 - 4), (x1 - 38 + dx, y + h / 2 + 4)], CREAM, 4)
    c.text((X(150), y), "200", F(SANSB, 11), NAVY, "mm")
    c.text((x1 - 50, y - 22), "valid to 3600 s", F(SANSB, 11), NAVY, "rd")
    c.text((24, 372), "Polls every 15 s in the browser test. Skew past exp measured with the GitHub token only. "
           "Data: assets/lab/data/07-lifetimes.txt", F(MONO, 11), GREY)
    c.save("07-lifetimes.png")


if __name__ == "__main__":
    fig_jwks()
    fig_lifetimes()
