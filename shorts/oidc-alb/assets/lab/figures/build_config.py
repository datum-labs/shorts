#!/usr/bin/env python3
"""Config maps: which line in which file drives each step of the flow figures.
  12-ci-config.png       scripts/github/deploy.yml, manifests/httpproxy-deploy.yaml,
                         manifests/securitypolicy-deploy.yaml, scripts/deploy-hook/hook.py
  13-browser-config.png  scripts/keycloak/build_realm.py (client), manifests/securitypolicy-tools.yaml,
                         manifests/workload-grafana.yaml
Lines are copied from those files (trimmed). Same letter = same value, which must match.
Usage (from assets/lab): python3 figures/build_config.py OUTDIR"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import build_figs
from build_figs import Canvas, F, SANS, SANSB, MONO, NAVY, MUTED, GREY, PANEL, PANEL_S

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
build_figs.OUT = OUT
TAG = {  # letter: (fill, stroke)
    "A": ("#E6F59B", "#7C8A2E"), "B": ("#DCE8F5", "#4F6D8F"), "C": ("#EBCFD2", "#B5605E"),
    "D": ("#F7E3B5", "#A87B1E"), "E": ("#E3DDF3", "#6A5A9C"), "F": ("#D3EEE8", "#2F7F6F"),
}
LH = 19


def tag(c, x, y, letter):
    fill, stroke = TAG[letter]
    c.rect((x, y - 9, x + 20, y + 9), fill, stroke, r=5)
    c.text((x + 10, y), letter, F(SANSB, 11), NAVY, "mm")


def panel(c, x0, y0, w, title, where, lines):
    h = 54 + LH * len(lines) + 8
    c.rect((x0, y0, x0 + w, y0 + h), PANEL, PANEL_S, r=10)
    c.text((x0 + 14, y0 + 12), title, F(SANSB, 14))
    c.text((x0 + 14, y0 + 32), where, F(SANS, 11), MUTED)
    y = y0 + 58
    for item in lines:
        text, letter = (item, None) if isinstance(item, str) else item
        if letter:
            fill, stroke = TAG[letter]
            c.rect((x0 + 8, y - 9, x0 + w - 34, y + 9), fill, None, r=3)
            tag(c, x0 + w - 28, y, letter)
        col = MUTED if text.lstrip().startswith("#") else NAVY
        c.text((x0 + 14, y), text, F(MONO, 11.5), col, "lm")
        y += LH
    return y0 + h


def legend(c, y, rows):
    for letter, head, body in rows:
        tag(c, 24, y + 8, letter)
        c.text((54, y), head, F(SANSB, 13))
        c.text((54 + c.tw(head, F(SANSB, 13)) + 8, y + 1), body, F(SANS, 12.5), NAVY)
        y += 24
    return y


def fig_ci():
    c = Canvas(1000, 744)
    c.text((24, 20), "Where each step of the CI flow is configured", F(SANSB, 21))
    c.text((24, 50), "Four files. A shared letter marks a value that must match in both places. "
           "Step numbers refer to the CI flow figure.", F(SANS, 14), MUTED)
    L, R, Wd = 24, 512, 464
    y1 = panel(c, L, 80, Wd, ".github/workflows/deploy.yml", "GitHub repository: steps 1 and 3", [
        "permissions:",
        "  id-token: write      # lets the job request a token",
        "env:",
        ("  HOOK: https://<deploy-host>/", "B"),
        "...",
        'TOKEN=$(curl -s -H "Authorization: bearer \\',
        '  $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \\',
        ('  "$ACTIONS_ID_TOKEN_REQUEST_URL&audience=deploy-hook" \\', "A"),
        "  | jq -r .value)",
        "...",
        'curl -X POST -H "Authorization: Bearer $TOKEN" "$HOOK"',
    ])
    panel(c, L, y1 + 12, Wd, "scripts/deploy-hook/hook.py", "your app, workload oidc-lab-hook: step 8", [
        ('repo = self.headers.get("x-repo")', "D"),
        ('ref = self.headers.get("x-ref")', "D"),
        ('sha = self.headers.get("x-sha")', "D"),
        ('Server(("::", 8080), Hook)   # IPv6, port 8080', "E"),
    ])
    y2 = panel(c, R, 80, Wd, "HTTPProxy oidc-lab-deploy", "Datum: the hostname and where it sends traffic", [
        ("metadata: {name: oidc-lab-deploy}", "B"),
        ("# status.hostnames: [<deploy-host>]", "B"),
        "backends:",
        ("- networkService: {name: oidc-lab-hook, port: http}", "E"),
    ])
    panel(c, R, y2 + 12, Wd, "SecurityPolicy oidc-lab-deploy", "Datum: steps 4 to 7", [
        "targetRefs:",
        ("- {kind: HTTPRoute, name: oidc-lab-deploy}", "B"),
        "jwt:",
        "  providers:",
        "  - issuer: https://token.actions.githubusercontent.com",
        ("    audiences: [deploy-hook]", "A"),
        "    remoteJWKS: {uri: .../.well-known/jwks}",
        "    claimToHeaders:",
        ("    - {claim: repository, header: x-repo}", "D"),
        ("    - {claim: ref, header: x-ref}", "D"),
        ("    - {claim: sha, header: x-sha}", "D"),
        "    - {claim: actor, header: x-actor}",
        "authorization: {defaultAction: Deny, rules: [...]}",
        ("  sub: repo:<owner>@<id>/oidc-lab-gha@<id>:", "C"),
        ("       ref:refs/heads/main", "C"),
    ])
    legend(c, 582, [
        ("A", "audience", "The job asks for it, the policy requires it. Mismatch: 403 (steps 1, 5)."),
        ("B", "hostname", "The job calls the HTTPProxy's hostname; the policy attaches to its route by name (step 3)."),
        ("C", "sub", "GitHub builds it from repository and branch; only this exact value is allowed (step 6)."),
        ("D", "header names", "The policy writes them from claims, the hook reads them (steps 7, 8)."),
        ("E", "backend", "The route sends to the workload's service; the app listens on [::]:8080 (step 8)."),
    ])
    c.text((24, 718), "Sources: assets/lab/scripts/github/deploy.yml, scripts/deploy-hook/hook.py, "
           "manifests/httpproxy-deploy.yaml, manifests/securitypolicy-deploy.yaml", F(MONO, 10.5), GREY)
    c.save("12-ci-config.png")


def fig_browser():
    c = Canvas(1000, 770)
    c.text((24, 20), "Where each step of the sign-in flow is configured", F(SANSB, 21))
    c.text((24, 50), "Keycloak, Datum and Grafana. A shared letter marks a value that must match. "
           "Step numbers refer to the sign-in flow figure.", F(SANS, 14), MUTED)
    L, R, Wd = 24, 512, 464
    y1 = panel(c, L, 80, Wd, "Keycloak: realm lab, client oidc-lab-alb", "identity provider: steps 2 to 7", [
        ('"accessTokenLifespan": 300,', "F"),
        ('"ssoSessionIdleTimeout": 1800,', "F"),
        '"clients": [{',
        ('  "clientId": "oidc-lab-alb",', "A"),
        '  "publicClient": false,',
        ('  "secret": "<client secret>",', "C"),
        '  "standardFlowEnabled": true,',
        ('  "redirectUris": [', "B"),
        ('    "https://<tools-host>/oauth2/callback"],', "B"),
        '  "protocolMappers": [{ group membership:',
        ('    "claim.name": "groups",', "D"),
        ('    "full.path": "false" }]   # staff, not /staff', "D"),
        "}]",
    ])
    panel(c, L, y1 + 12, Wd, "Grafana workload environment", "your tool: steps 11 and 12", [
        "GF_AUTH_PROXY_ENABLED=true",
        ("GF_AUTH_PROXY_HEADER_NAME=X-WEBAUTH-USER", "E"),
        "GF_AUTH_PROXY_HEADER_PROPERTY=username",
        "GF_AUTH_PROXY_AUTO_SIGN_UP=true",
        "GF_AUTH_DISABLE_LOGIN_FORM=true",
    ])
    panel(c, R, 80, Wd, "Secret + SecurityPolicy oidc-lab-tools", "Datum: steps 2, 5, 6, 8, 10, 11", [
        "# Secret oidc-lab-tools-secret",
        ("stringData: {client-secret: <client secret>}", "C"),
        "oidc:",
        "  provider: {issuer: https://<idp-host>/realms/lab}",
        ("  clientID: oidc-lab-alb", "A"),
        ("  clientSecret: {name: oidc-lab-tools-secret}", "C"),
        ("  redirectURL: https://<tools-host>/oauth2/callback", "B"),
        "  cookieNames: {idToken: id-token}",
        "jwt:",
        "  providers:",
        "  - name: kc",
        ("    audiences: [oidc-lab-alb]", "A"),
        "    extractFrom: {cookies: [id-token]}",
        "    claimToHeaders:",
        ("    - {claim: preferred_username,", "E"),
        ("       header: x-webauth-user}", "E"),
        "authorization: {defaultAction: Deny, rules: [...]}",
        ("  groups (StringArray): [staff]", "D"),
    ])
    legend(c, 582, [
        ("A", "client ID", "Registered in Keycloak, sent in step 2. The ID token's aud is this value, so the jwt provider expects it."),
        ("B", "redirect URI", "Must match exactly. Keycloak sends the code there in step 4."),
        ("C", "client secret", "Same value in Keycloak and the Datum Secret. Used only in step 6, server to server."),
        ("D", "groups", "full.path false makes the claim staff, not /staff. The rule compares exact strings (step 10)."),
        ("E", "header name", "The policy writes it from the token; Grafana reads it (step 11)."),
        ("F", "lifetimes", "Measured cookie Max-Age: 300 s for the tokens, 1800 s for the refresh token (step 8)."),
    ])
    c.text((24, 744), "Sources: assets/lab/scripts/keycloak/build_realm.py, manifests/securitypolicy-tools.yaml, "
           "manifests/workload-grafana.yaml", F(MONO, 10.5), GREY)
    c.save("13-browser-config.png")


if __name__ == "__main__":
    fig_ci()
    fig_browser()
