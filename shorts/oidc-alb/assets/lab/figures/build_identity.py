#!/usr/bin/env python3
"""Static figures for the identity sections.
  01-what-it-replaces.png   three jobs: what you run without the ALB, what the ALB does (results: data/10, 13)
  03-token-anatomy.png      GitHub Actions token vs Keycloak ID token, claim by claim (data/10, data/14)
  05-grafana-results.png    Grafana behind ALB login: alice, bob, forged header (data/13, data/grafana/)
  06-origin-lockdown.png    direct workload URL vs ALB hostname (data/11, data/grafana/direct-admin.png)
Usage (from assets/lab): python3 figures/build_identity.py OUTDIR"""
import json, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
import build_figs
from build_figs import Canvas, F, SANS, SANSB, MONO, NAVY, LIME, LIME_S, PINK, PINK_S, GREY, MUTED, PANEL, PANEL_S, GREEN, RED, CREAM, S

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
build_figs.OUT = OUT
D = Path(__file__).resolve().parent.parent / "data"
BLUE, BLUE_S = "#DCE8F5", "#4F6D8F"


def wrap(c, text, font, maxw):
    out, line = [], ""
    for w in text.split():
        t = (line + " " + w).strip()
        if c.tw(t, font) > maxw and line:
            out.append(line)
            line = w
        else:
            line = t
    return out + ([line] if line else [])


def para(c, x, y, text, font, maxw, fill=NAVY, lh=18):
    for ln in wrap(c, text, font, maxw):
        c.text((x, y), ln, font, fill)
        y += lh
    return y


def chip(c, x, y, label, fill, stroke, f=None):
    f = f or F(SANSB, 11)
    w = c.tw(label, f) + 14
    c.rect((x, y, x + w, y + 18), fill, stroke, r=5)
    c.text((x + w / 2, y + 9), label, f, NAVY, "mm")
    return x + w + 6


def shot(path, box, width):
    im = Image.open(path).convert("RGB").crop(box)
    h = int(im.height * width / im.width)
    return im.resize((width * S, h * S), Image.LANCZOS), h


# ---------------------------------------------------------------------------
def fig_replaces():
    c = Canvas(1000, 584)
    c.text((24, 20), "What the ALB takes over", F(SANSB, 21))
    c.text((24, 50), "Left: a common setup without it. Right: what the lab ran, and the measured result.", F(SANS, 14), MUTED)
    cols = (24, 250, 610)
    c.text((cols[0], 86), "JOB", F(SANSB, 11), GREY)
    c.text((cols[1], 86), "WITHOUT THE ALB YOU RUN", F(SANSB, 11), GREY)
    c.text((cols[2], 86), "WITH THE ALB", F(SANSB, 11), GREY)
    rows = [
        ("Deploy from CI", "GitHub Actions or Forgejo calls a deploy hook",
         ["An API key in the repository's secrets", "Rotation, and cleanup when it leaks",
          "Key check code in the hook", "The key works from any branch"],
         ["Job gets a 5-minute token from its CI", "Rule: only the main branch",
          "Hook reads x-repo, x-ref, x-sha"],
         [("+", "main: 202 deploy started"), ("!", "branch, pull request: 403")]),
        ("Sign-in for an internal tool", "Grafana, an admin panel, a staging site",
         ["oauth2-proxy (or similar) per tool", "Its cookie secret and client secret",
          "Or one shared basic-auth password"],
         ["ALB sends users to Keycloak to sign in", "Rule: group staff only",
          "Tool reads X-WEBAUTH-USER"],
         [("+", "alice (staff): Grafana as alice"), ("!", "bob (dev): 403")]),
        ("Your own API", "Service you write and run",
         ["A JWT library and key download", "Login redirect and session code",
          "Code that trusts or strips identity headers"],
         ["ALB checks the token on every request", "Claims arrive as headers",
          "Route to a backend by claim"],
         [("+", "forged headers replaced"), ("+", "plan=pro routed to origin B")]),
    ]
    y = 104
    for job, ex, before, after, res in rows:
        h = 140
        c.rect((24, y, 976, y + h), PANEL, PANEL_S, r=10)
        c.text((cols[0] + 14, y + 16), job, F(SANSB, 15))
        para(c, cols[0] + 14, y + 40, ex, F(SANS, 12), 190, MUTED, 16)
        c.rect((cols[1] - 6, y + 10, cols[2] - 20, y + h - 10), "#FBEFF0", None, r=8)
        yy = y + 20
        for b in before:
            c.text((cols[1] + 6, yy), "·  " + b, F(SANS, 13), NAVY)
            yy += 24
        c.text((cols[2] - 12, y + h / 2), "→", F(SANSB, 18), GREY, "mm")
        c.rect((cols[2] - 2, y + 10, 966, y + h - 10), "#F4F9DC", None, r=8)
        yy = y + 20
        for a in after:
            c.text((cols[2] + 10, yy), "·  " + a, F(SANS, 13), NAVY)
            yy += 24
        xx = cols[2] + 10
        for kind, t in res:
            xx = chip(c, xx, y + h - 34, t, LIME if kind == "+" else PINK, LIME_S if kind == "+" else PINK_S)
        y += h + 10
    c.text((24, 560), "Left column: typical patterns, not measured. Right column: data/10-deploy-hook-github.txt, "
           "13-grafana-sso.txt, 08-one-hostname.txt", F(MONO, 11), GREY)
    c.save("01-what-it-replaces.png")


# ---------------------------------------------------------------------------
def fig_anatomy():
    kc = json.load(open(D / "14-keycloak-claims.json"))["id_token"]
    gh = {}
    txt = open(D / "10-deploy-hook-github.txt").read().split("################")[1]
    js = txt[txt.index("{"): txt.index("}") + 1]
    gh = json.loads(js)
    VER, RULE, HDR = (LIME, LIME_S, "verify"), (PINK, PINK_S, "rule"), (BLUE, BLUE_S, "header")
    left = [("iss", gh["iss"], VER, "who signed it"),
            ("aud", gh["aud"], VER, "who it is for"),
            ("exp", f'iat + {gh["exp"] - gh["iat"]} s', VER, "valid until"),
            ("sub", gh["sub"].replace("<owner-id>", "<id>").replace("<repo-id>", "<id>"), RULE, "who it is about"),
            ("repository", gh["repository"], HDR, "-> x-repo"),
            ("ref", gh["ref"], HDR, "-> x-ref"),
            ("sha", gh["sha"][:12] + "...", HDR, "-> x-sha"),
            ("actor", gh["actor"], HDR, "-> x-actor"),
            ("event_name", gh["event_name"], None, "not used here"),
            ("runner_environment", gh["runner_environment"], None, "not used here")]
    right = [("iss", kc["iss"], VER, "who signed it"),
             ("aud", kc["aud"], VER, "who it is for"),
             ("exp", f'iat + {kc["exp"] - kc["iat"]} s', VER, "valid until"),
             ("sub", kc["sub"], None, "stable user ID"),
             ("groups", json.dumps(kc["groups"]), RULE, "rule: staff"),
             ("preferred_username", kc["preferred_username"], HDR, "-> X-WEBAUTH-USER"),
             ("email", kc["email"], HDR, "-> X-WEBAUTH-EMAIL"),
             ("name", kc["name"], HDR, "-> X-WEBAUTH-NAME"),
             ("plan", kc["plan"], None, "custom claim"),
             ("email_verified", str(kc["email_verified"]).lower(), None, "not used here")]
    c = Canvas(1000, 590)
    c.text((24, 20), "What is inside a token", F(SANSB, 21))
    c.text((24, 50), "A JWT is three parts: header . claims . signature. These are the claims, decoded. "
           "The signature covers all of them.", F(SANS, 14), MUTED)
    xx = 24
    for fill, stroke, lab, t in ((LIME, LIME_S, "verify", "ALB checks it"), (PINK, PINK_S, "rule", "authorization rule"),
                                 (BLUE, BLUE_S, "header", "copied into a request header")):
        xx = chip(c, xx, 78, lab, fill, stroke)
        c.text((xx, 87), t, F(SANS, 12), MUTED, "lm")
        xx += c.tw(t, F(SANS, 12)) + 22
    for x0, title, sub, rows in ((24, "GitHub Actions job token", "lab run 48925761479, main branch", left),
                                 (512, "Keycloak ID token", "user alice, realm lab", right)):
        c.rect((x0, 112, x0 + 464, 548), PANEL, PANEL_S, r=10)
        c.text((x0 + 16, 128), title, F(SANSB, 16))
        c.text((x0 + 16, 150), sub, F(SANS, 12), MUTED)
        y = 178
        for k, v, tag, note in rows:
            fk, fv = F(MONO, 12), F(MONO, 11)
            c.text((x0 + 16, y), k, fk, NAVY)
            vv = v if c.tw(v, fv) < 432 else v[:62] + "..."
            c.text((x0 + 16, y + 17), vv, fv, MUTED)
            if tag:
                f = F(SANSB, 10)
                w = c.tw(note, f) + 12
                c.rect((x0 + 448 - w, y + 1, x0 + 448, y + 17), tag[0], tag[1], r=4)
                c.text((x0 + 448 - w / 2, y + 9), note, f, NAVY, "mm")
            else:
                c.text((x0 + 448, y + 9), note, F(SANS, 10), GREY, "rm")
            y += 36
    c.text((24, 566), "Values: data/10-deploy-hook-github.txt, data/14-keycloak-claims.json. "
           "Owner name and IDs replaced with placeholders.", F(MONO, 11), GREY)
    c.save("03-token-anatomy.png")


# ---------------------------------------------------------------------------
def fig_grafana():
    c = Canvas(1000, 520)
    c.text((24, 20), "Grafana behind the ALB login", F(SANSB, 21))
    c.text((24, 50), "Grafana in auth proxy mode: it trusts one header and has no login of its own. "
           "Headless Chromium, 2026-12-12.", F(SANS, 14), MUTED)
    im, h = shot(D / "grafana" / "alice-03-profile.png", (0, 0, 1900, 1240), 560)
    c.rect((24, 84, 24 + 568, 84 + h + 8), PANEL, PANEL_S, r=6)
    c.im.paste(im, (28 * S, 88 * S))
    c.text((24, 84 + h + 22), "alice, group staff: Grafana /profile. Name, email and username are "
           "\"Synced via Auth Proxy\" from the token.", F(SANS, 12), NAVY)
    cards = [
        ("alice", "groups [staff]", LIME, LIME_S, "200 Grafana as alice",
         ['/api/user  "login": "alice"', '"isGrafanaAdmin": false']),
        ("alice + forged header", "sent X-WEBAUTH-USER: admin", LIME, LIME_S, "header replaced",
         ['/api/user  "login": "alice"', "the ALB wrote alice over admin"]),
        ("bob", "groups [dev]", PINK, PINK_S, "403",
         ["RBAC: access denied", "Grafana never saw the request"]),
    ]
    x0, w, y = 612, 364, 84
    for who, sub, bf, bs, badge, lines in cards:
        c.rect((x0, y, x0 + w, y + 112), PANEL, PANEL_S, r=10)
        c.text((x0 + 14, y + 14), who, F(SANSB, 15))
        c.text((x0 + 14, y + 36), sub, F(SANS, 12), MUTED)
        c.badge(x0 + w - 12, y + 10, badge, bf, bs)
        yy = y + 62
        for ln in lines:
            c.text((x0 + 14, yy), ln, F(MONO, 12), NAVY)
            yy += 19
        y += 124
    c.text((24, 496), "Data: assets/lab/data/13-grafana-sso.txt, data/grafana/. Policy: manifests/securitypolicy-tools.yaml",
           F(MONO, 11), GREY)
    c.save("05-grafana-results.png")


# ---------------------------------------------------------------------------
def fig_lockdown():
    c = Canvas(1000, 540)
    c.text((24, 20), "Lock the origin: the ALB only protects the path through it", F(SANSB, 21))
    c.text((24, 50), "datumctl compute deploy --http-port also publishes the workload on its own URL. "
           "That URL has no SecurityPolicy.", F(SANS, 14), MUTED)
    top, bot = 84, 456
    # left: direct URL
    c.rect((24, top, 488, bot), PANEL, PANEL_S, r=10)
    c.text((40, 100), "Workload's own URL", F(SANSB, 16))
    c.badge(472, 94, "admin", PINK, PINK_S)
    c.text((40, 128), "X-WEBAUTH-USER: admin, no sign-in", F(MONO, 12), RED)
    im, h = shot(D / "grafana" / "direct-admin.png", (620, 60, 2560, 780), 432)
    c.rect((38, 150, 474, 154 + h), NAVY, None, r=4)
    c.im.paste(im, (40 * S, 152 * S))
    y = 168 + h
    c.text((40, y), "Grafana > Administration > Users, as admin", F(SANS, 12), MUTED)
    c.text((40, y + 22), '"login": "admin", "isGrafanaAdmin": true', F(MONO, 12), RED)
    c.line([(40, y + 48), (472, y + 48)], PANEL_S)
    c.text((40, y + 60), "Deploy hook's own URL, forged x-repo, no token:", F(SANS, 12), NAVY)
    c.text((40, y + 80), '202 {"deploying": "someone/else@0000000"}', F(MONO, 12), RED)
    # right: ALB hostname
    c.rect((512, top, 976, bot), PANEL, PANEL_S, r=10)
    c.text((528, 100), "ALB hostname", F(SANSB, 16))
    c.badge(960, 94, "alice", LIME, LIME_S)
    c.text((528, 128), "the same kinds of request, through the policy", F(SANS, 12), MUTED)
    steps = [("Grafana, no cookie", "302 to Keycloak"), ("alice + X-WEBAUTH-USER: admin", '"login": "alice"'),
             ("deploy hook, no token", "401 Jwt is missing")]
    y = 148
    for a, b in steps:
        c.rect((528, y, 960, y + 46), "#F4F9DC", None, r=8)
        c.text((542, y + 14), a, F(MONO, 12), NAVY)
        c.text((542, y + 32), "-> " + b, F(MONO, 12), GREEN)
        y += 54
    c.text((528, y + 8), "Fix: delete the HTTPProxy that compute deploy made", F(SANSB, 13))
    c.text((528, y + 30), "$ datumctl delete httpproxy <workload>", F(MONO, 12), NAVY)
    c.text((528, y + 54), "workload URL  -> no response", F(MONO, 12), GREEN)
    c.text((528, y + 72), "ALB hostname  -> unchanged", F(MONO, 12), GREEN)
    c.text((528, y + 96), "A later deploy without --http-port did not", F(SANS, 12), MUTED)
    c.text((528, y + 113), "publish it again.", F(SANS, 12), MUTED)
    c.text((24, 474), "datumctl compute instances listed only a private IPv6 address for each workload (fd20::/48 in the lab).",
           F(SANS, 12), MUTED)
    c.text((24, 512), "Data: assets/lab/data/11-origin-lockdown.txt, 13-grafana-sso.txt", F(MONO, 11), GREY)
    c.save("06-origin-lockdown.png")


if __name__ == "__main__":
    fig_replaces()
    fig_anatomy()
    fig_grafana()
    fig_lockdown()
