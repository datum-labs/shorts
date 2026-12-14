#!/usr/bin/env python3
"""Step-by-step flow animations (GIF) and their posters (PNG).
  10-ci-flow.gif / 10-ci-flow.png            GitHub Actions job -> deploy hook (data/10-deploy-hook-github.txt)
  11-browser-flow.gif / 11-browser-flow.png  Browser login -> Grafana (data/12-browser-login-chain.json, 13-grafana-sso.txt)
Usage (from assets/lab): python3 figures/build_flows.py OUTDIR
Each step's wire text is copied from the captures, with secrets shown as <N chars>."""
import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
import build_figs
from build_figs import Canvas, F, SANS, SANSB, MONO, NAVY, LIME, LIME_S, PINK, PINK_S, GREY, MUTED, PANEL, PANEL_S, GREEN, RED, CREAM, S

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
build_figs.OUT = OUT
W = 1000
ROW = 36
TOP = 150          # first step row
PAST = "#A9ADB5"


def wrap(c, text, font, maxw):
    out, line = [], ""
    for word in text.split():
        t = (line + " " + word).strip()
        if c.tw(t, font) > maxw and line:
            out.append(line)
            line = word
        else:
            line = t
    if line:
        out.append(line)
    return out


def dashed(c, x0, y0, x1, y1, fill, width=1, dash=6, gap=5):
    if x0 == x1:
        y = y0
        while y < y1:
            c.line([(x0, y), (x0, min(y + dash, y1))], fill, width)
            y += dash + gap
    else:
        step = 1 if x1 > x0 else -1
        x = x0
        while (x - x1) * step < 0:
            xe = x + step * dash
            if (xe - x1) * step > 0:
                xe = x1
            c.line([(x, y0), (xe, y0)], fill, width)
            x += step * (dash + gap)


def arrowhead(c, x, y, direction, fill, size=7):
    d = c.d
    pts = [(x, y), (x - direction * size, y - size * 0.6), (x - direction * size, y + size * 0.6)]
    d.polygon([(px * S, py * S) for px, py in pts], fill=fill)


def num(c, x, y, n, fill, txt=CREAM):
    r = 10
    c.d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=fill)
    c.text((x, y + 0.5), str(n), F(SANSB, 11), txt, "mm")


class Flow:
    def __init__(self, title, subtitle, actors, steps, panel_h=178, footer="", phases=(), phase_at="top"):
        self.phase_at = phase_at
        self.title, self.subtitle, self.actors, self.steps = title, subtitle, actors, steps
        self.phases = phases
        self.panel_h, self.footer = panel_h, footer
        n = len(actors)
        margin = 95
        self.xs = [margin + i * (W - 2 * margin) / (n - 1) for i in range(n)]
        self.lane_bottom = TOP + ROW * len(steps) + 6
        self.H = self.lane_bottom + 16 + panel_h + 30

    # ---- drawing -------------------------------------------------------
    def base(self, panel=True):
        c = Canvas(W, self.H if panel else self.lane_bottom + 44)
        c.text((24, 20), self.title, F(SANSB, 21))
        c.text((24, 50), self.subtitle, F(SANS, 14), MUTED)
        for (name, sub), x in zip(self.actors, self.xs):
            c.rect((x - 82, 80, x + 82, 126), PANEL, PANEL_S, r=8)
            c.text((x, 97), name, F(SANSB, 14), NAVY, "mm")
            c.text((x, 114), sub, F(SANS, 11), MUTED, "mm")
        for k, (a, b, label) in enumerate(self.phases):
            y0, y1 = TOP + a * ROW + 2, TOP + (b + 1) * ROW - 2
            c.rect((14, y0, W - 14, y1), "#EDECE5", None, r=6)
        for x in self.xs:
            dashed(c, x, 128, x, self.lane_bottom, PANEL_S, 1)
        for a, b, label in self.phases:
            y0 = TOP + a * ROW + 2 if self.phase_at == "top" else TOP + (b + 1) * ROW - 24
            f = F(SANSB, 11)
            w = c.tw(label, f)
            c.rect((W - 30 - w, y0 + 3, W - 18, y0 + 19), "#E2E1D8", None, r=4)
            c.text((W - 24, y0 + 11), label, f, MUTED, "rm")
        return c

    def draw_step(self, c, i, state):
        """state: 'past', 'now' or 'all' (poster)."""
        st = self.steps[i]
        y = TOP + i * ROW + ROW / 2
        col = {"past": PAST, "now": NAVY, "all": NAVY}[state]
        lab_col = {"past": MUTED, "now": NAVY, "all": NAVY}[state]
        lab_font = F(SANSB if state == "now" else SANS, 12)
        if st["kind"] == "note":
            x = self.xs[st["at"]]
            label = st["label"]
            w = c.tw(label, lab_font) + 26
            fill = LIME if state == "now" else PANEL
            stroke = LIME_S if state == "now" else (PANEL_S if state == "past" else LIME_S)
            c.rect((x - w / 2, y - 12, x + w / 2, y + 12), fill, stroke, r=6)
            c.text((x, y), label, lab_font, lab_col, "mm")
            num(c, x - w / 2 - 14, y, i + 1, col if state != "past" else PAST)
            return
        a, b = self.xs[st["from"]], self.xs[st["to"]]
        d = 1 if b > a else -1
        width = 2.5 if state == "now" else 1.3
        if st["kind"] == "reply":
            dashed(c, a, y + 6, b - d * 7, y + 6, col, width)
        else:
            c.line([(a, y + 6), (b - d * 7, y + 6)], col, width)
        arrowhead(c, b, y + 6, d, col, 8 if state == "now" else 7)
        label = st["label"]
        mid = (a + b) / 2
        tw = c.tw(label, lab_font)
        if state == "now":
            c.rect((mid - tw / 2 - 8, y - 15, mid + tw / 2 + 8, y + 2), LIME, None, r=4)
        c.text((mid, y - 6), label, lab_font, lab_col, "mm")
        num(c, a + d * 16, y - 6, i + 1, col if state != "past" else PAST)

    def panel(self, c, i, caption, wire):
        y0 = self.lane_bottom + 16
        c.rect((24, y0, W - 24, y0 + self.panel_h), PANEL, PANEL_S, r=10)
        tag = f"Step {i + 1} of {len(self.steps)}" if i is not None else "Overview"
        c.badge(24 + 18 + c.tw(tag, F(SANSB, 13)) + 20, y0 + 14, tag, LIME, LIME_S)
        f = F(SANS, 16)
        lines = wrap(c, caption, f, W - 2 * 24 - 40)
        yy = y0 + 54
        for ln in lines:
            c.text((44, yy), ln, f, NAVY)
            yy += 23
        yy += 6
        for ln in wire:
            colr = NAVY
            if ln.startswith("!"):
                ln, colr = ln[1:], RED
            elif ln.startswith("+"):
                ln, colr = ln[1:], GREEN
            elif ln.startswith("#"):
                ln, colr = ln[1:], MUTED
            c.text((44, yy), ln, F(MONO, 12), colr)
            yy += 18
        if self.footer:
            c.text((24, self.H - 22), self.footer, F(MONO, 11), GREY)

    # ---- outputs -------------------------------------------------------
    def frame(self, upto, caption, wire, tag_i):
        c = self.base()
        for j in range(upto + 1):
            self.draw_step(c, j, "now" if j == upto else "past")
        self.panel(c, tag_i, caption, wire)
        return c.im

    def gif(self, name, intro, outro, speed=1.0):
        frames, durs = [], []

        def add(im, ms):
            small = im.resize((W, im.height // S), Image.LANCZOS)
            frames.append(small.convert("P", palette=Image.ADAPTIVE, colors=128))
            durs.append(int(ms / speed))

        c = self.base()
        self.panel(c, None, intro[0], intro[1])
        add(c.im, 4500)
        for i, st in enumerate(self.steps):
            chars = len(st["caption"]) + sum(len(x) for x in st["wire"])
            add(self.frame(i, st["caption"], st["wire"], i), max(4200, 2200 + 28 * chars))
        c = self.base()
        for j in range(len(self.steps)):
            self.draw_step(c, j, "all")
        self.panel(c, None, outro[0], outro[1])
        add(c.im, 7000)
        frames[0].save(OUT / name, save_all=True, append_images=frames[1:], duration=durs, loop=0, optimize=True, disposal=1)
        print("wrote", OUT / name, f"{len(frames)} frames, {sum(durs) / 1000:.0f} s")

    def poster(self, name):
        c = self.base(panel=False)
        for j in range(len(self.steps)):
            self.draw_step(c, j, "all")
        c.text((24, c.h - 24), self.footer, F(MONO, 11), GREY)
        c.save(name)


# --------------------------------------------------------------------------
CI = Flow(
    "A CI job calls a deploy hook, with no stored key",
    "GitHub Actions job -> Datum ALB -> deploy hook. Values from lab run 48925761479, 2026-12-12.",
    [("CI job", "GitHub Actions"), ("GitHub", "token issuer"), ("Datum ALB", "SecurityPolicy"), ("Deploy hook", "your app")],
    [
        dict(kind="msg", **{"from": 0, "to": 1}, label="token for audience deploy-hook",
             caption="The job asks GitHub for an identity token and names who the token is for: the deploy hook. "
                     "GitHub gives each job a one-time request credential for this.",
             wire=["GET $ACTIONS_ID_TOKEN_REQUEST_URL&audience=deploy-hook",
                   "#needs  permissions: id-token: write  in the workflow"]),
        dict(kind="reply", **{"from": 1, "to": 0}, label="signed token, valid 5 min",
             caption="GitHub signs a token that states facts about this run: repository, branch, commit. "
                     "Only GitHub holds the private key, so the job cannot change them.",
             wire=["iss  https://token.actions.githubusercontent.com    aud  deploy-hook",
                   "sub  repo:<owner>@<owner-id>/oidc-lab-gha@<repo-id>:ref:refs/heads/main",
                   "ref  refs/heads/main   sha  aaa6806...   exp  iat + 300 s"]),
        dict(kind="msg", **{"from": 0, "to": 2}, label="POST /   Authorization: Bearer <token>",
             caption="The job calls the hook's hostname with the token. No API key is stored in the repository or in Datum.",
             wire=['curl -X POST -H "Authorization: Bearer $TOKEN" https://<deploy-host>/']),
        dict(kind="reply", **{"from": 2, "to": 1}, label="fetch GitHub's public keys (JWKS)",
             caption="The ALB downloads GitHub's public signing keys from a fixed URL and caches them.",
             wire=["GET https://token.actions.githubusercontent.com/.well-known/jwks"]),
        dict(kind="note", at=2, label="check signature, issuer, audience, expiry",
             caption="The ALB checks the token. A missing, forged or expired token stops here, "
                     "and so does a token made for another audience.",
             wire=["!no token          -> 401 Jwt is missing",
                   "!default audience  -> 403 Audiences in Jwt are not allowed"]),
        dict(kind="note", at=2, label="rule: sub must be the main branch",
             caption="An authorization rule compares exact claim values. "
                     "A token from a feature branch or a pull request is valid, but it is not allowed.",
             wire=["+sub = repo:<owner>@<owner-id>/oidc-lab-gha@<repo-id>:ref:refs/heads/main -> allowed",
                   "!sub = ...:ref:refs/heads/oidc-lab-feature  -> 403 RBAC: access denied",
                   "!sub = ...:pull_request                     -> 403 RBAC: access denied"]),
        dict(kind="note", at=2, label="write x-repo, x-ref, x-sha from the token",
             caption="The ALB copies claims into request headers. Headers with those names sent by the caller are replaced.",
             wire=["!caller sent  x-repo: someone/else   x-sha: 0000000000",
                   "+hook gets    x-repo: <owner>/oidc-lab-gha   x-sha: aaa6806..."]),
        dict(kind="msg", **{"from": 2, "to": 3}, label="POST /   x-repo  x-ref  x-sha  x-actor",
             caption="The hook reads three headers and starts the deploy. It has no token, key or JWT code of its own.",
             wire=['+202 {"deploying": "<owner>/oidc-lab-gha@aaa6806", "ref": "refs/heads/main"}']),
    ],
    panel_h=170,
    phases=[(0, 1, "GitHub issues a token"), (2, 6, "the ALB checks it"), (7, 7, "the app")],
    footer="Data: assets/lab/data/10-deploy-hook-github.txt   Policy: manifests/securitypolicy-deploy.yaml",
)

BROWSER = Flow(
    "A person signs in to Grafana through the ALB",
    "OIDC authorization code flow with PKCE. Headless Chromium, lab capture 2026-12-12.",
    [("Browser", "alice"), ("Datum ALB", "SecurityPolicy"), ("Keycloak", "identity provider"), ("Grafana", "auth proxy mode")],
    [
        dict(kind="msg", **{"from": 0, "to": 1}, label="GET /   (no cookie)",
             caption="Alice opens Grafana's address. Her browser has no session cookie yet.",
             wire=["GET https://<tools-host>/"]),
        dict(kind="reply", **{"from": 1, "to": 0}, label="302 to Keycloak + challenge",
             caption="The ALB sends the browser to Keycloak. It adds a one-time challenge, and keeps the secret that "
                     "matches it in a cookie that lasts 10 minutes.",
             wire=["Location: https://<idp-host>/realms/lab/protocol/openid-connect/auth",
                   "  ?client_id=oidc-lab-alb&response_type=code&scope=openid email profile",
                   "  &code_challenge=<43 chars>&code_challenge_method=S256&state=<210 chars>",
                   "#Set-Cookie: CodeVerifier, OauthNonce   Max-Age=600  Secure  HttpOnly"]),
        dict(kind="msg", **{"from": 0, "to": 2}, label="sign in: username + password",
             caption="Alice signs in on Keycloak's own page. Her password goes to Keycloak only. "
                     "The ALB and Grafana never see it.",
             wire=["POST https://<idp-host>/realms/lab/login-actions/authenticate"]),
        dict(kind="reply", **{"from": 2, "to": 0}, label="302 back to the ALB with a one-time code",
             caption="Keycloak sends the browser back to the ALB's callback address with a short-lived code. "
                     "On its own the code is not enough to get a token.",
             wire=["Location: https://<tools-host>/oauth2/callback?code=<98 chars>&state=<210 chars>"]),
        dict(kind="msg", **{"from": 0, "to": 1}, label="GET /oauth2/callback?code=...",
             caption="The browser follows the redirect and delivers the code to the ALB.",
             wire=["GET https://<tools-host>/oauth2/callback?code=<98 chars>&state=<210 chars>"]),
        dict(kind="msg", **{"from": 1, "to": 2}, label="code + client secret + verifier",
             caption="Server to server, the ALB trades the code for tokens. It proves who it is with the client secret, "
                     "and the verifier proves it started step 2. The browser does not see this call.",
             wire=["POST https://<idp-host>/realms/lab/protocol/openid-connect/token",
                   "#grant_type=authorization_code. Not in the browser capture: the result is step 8's cookies."]),
        dict(kind="reply", **{"from": 2, "to": 1}, label="ID token, access token, refresh token",
             caption="Keycloak returns an ID token (who signed in), an access token and a refresh token.",
             wire=["ID token: iss <idp-host>/realms/lab  aud oidc-lab-alb  preferred_username alice",
                   "          groups [staff]  email alice@oidc-lab.invalid  exp iat + 300 s"]),
        dict(kind="reply", **{"from": 1, "to": 0}, label="302 to /  + encrypted cookies",
             caption="The ALB stores the tokens in cookies and sends Alice back to the page she asked for. "
                     "The values are encrypted, and HttpOnly keeps them away from page scripts.",
             wire=["Set-Cookie: id-token, AccessToken, OauthHMAC, OauthExpires  Max-Age=300",
                   "Set-Cookie: RefreshToken  Max-Age=1800     all Secure, HttpOnly",
                   "#values start with gcm (encrypted), not with eyJ (a readable JWT)"]),
        dict(kind="msg", **{"from": 0, "to": 1}, label="GET /   + cookies",
             caption="From now on every request from the browser carries the cookies.",
             wire=["GET https://<tools-host>/"]),
        dict(kind="note", at=1, label="check ID token, rule: groups has staff",
             caption="On every request the ALB checks the ID token's signature and expiry against Keycloak's public keys, "
                     "then the group rule. bob is not in staff and stops here.",
             wire=["+alice  groups [staff] -> allowed",
                   "!bob    groups [dev]   -> 403 RBAC: access denied"]),
        dict(kind="msg", **{"from": 1, "to": 3}, label="GET /   X-WEBAUTH-USER: alice",
             caption="The ALB writes alice's name, email and display name from the token into the headers Grafana's auth proxy mode reads. "
                     "A copy sent by the browser is replaced.",
             wire=["X-WEBAUTH-USER: alice   X-WEBAUTH-EMAIL: alice@oidc-lab.invalid",
                   "!browser sent X-WEBAUTH-USER: admin  ->  Grafana still saw alice"]),
        dict(kind="reply", **{"from": 3, "to": 0}, label="Grafana, signed in as alice",
             caption="Grafana creates or updates the user alice and shows her page. "
                     "Grafana has no login form, no OAuth settings and no client secret.",
             wire=['+/api/user  {"login": "alice", "email": "alice@oidc-lab.invalid", "isGrafanaAdmin": false}']),
    ],
    panel_h=188,
    phases=[(0, 7, "once per session"), (8, 11, "every request")],
    footer="Data: assets/lab/data/12-browser-login-chain.json, 13-grafana-sso.txt   Policy: manifests/securitypolicy-tools.yaml",
)

if __name__ == "__main__":
    CI.gif("10-ci-flow.gif",
           ("Four parties. The job proves who it is with a token GitHub signs for this one run. "
            "The ALB checks it before the hook sees the request.",
            ["#Watch one request, step by step. Each step stays on screen for a few seconds."]),
           ("In the lab, all four calls finished within one second of the token being issued. The hook never handled a secret.",
            ["+main branch -> 202 deploy started", "!feature branch, pull request -> 403 RBAC: access denied",
             "!no token -> 401   wrong audience -> 403"]),
           speed=3.0)
    CI.poster("10-ci-flow.png")
    BROWSER.gif("11-browser-flow.gif",
                ("Four parties. Keycloak knows the users. The ALB sends the browser to Keycloak to sign in, keeps the session, and checks every request. "
                 "Grafana only reads a header.",
                 ["#Watch one sign-in, step by step. Each step stays on screen for a few seconds."]),
                ("Steps 1 to 8 happen once per session. Steps 9 to 12 happen on every request.",
                 ["+alice (staff) -> Grafana as alice", "!bob (dev) -> 403 RBAC: access denied",
                  "!forged X-WEBAUTH-USER: admin -> replaced, still alice"]),
                speed=3.0)
    BROWSER.poster("11-browser-flow.png")
