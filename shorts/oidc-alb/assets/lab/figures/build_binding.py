#!/usr/bin/env python3
"""First binding of the ALB to an outside OIDC issuer, step by step.
  14-binding-flow.gif / 14-binding-flow.png
Values come from data/19-first-binding.txt (IdP access log + policy status, 2026-12-12).
Usage (from assets/lab): python3 figures/build_binding.py OUTDIR"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import build_flows
from build_flows import Flow

build_flows.OUT = build_flows.build_figs.OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")

BIND = Flow(
    "First binding: the ALB meets an outside identity provider",
    "From an empty policy to the first signed-in request. Times are from the lab's IdP access log, 2026-12-12.",
    [("You", "datumctl + IdP admin"), ("Browser", "first user"), ("Datum ALB", "edge locations"), ("Keycloak", "outside Datum")],
    [
        dict(kind="msg", **{"from": 0, "to": 2}, label="create HTTPProxy, read its hostname",
             caption="Create the HTTPProxy first. Datum assigns its hostname, and the IdP needs that hostname "
                     "for the redirect URI in the next step.",
             wire=["datumctl apply -f httpproxy-bind.yaml",
                   "datumctl get httpproxy oidc-lab-bind -o jsonpath='{.status.hostnames[0]}'",
                   "#<tools-host>"]),
        dict(kind="msg", **{"from": 0, "to": 3}, label="register client + redirect URI",
             caption="In the IdP, register the ALB as a confidential client. The redirect URI is the only "
                     "address Keycloak will send a sign-in code to.",
             wire=['clientId     oidc-lab-alb        publicClient  false',
                   'redirectUris ["https://<tools-host>/oauth2/callback"]']),
        dict(kind="reply", **{"from": 3, "to": 0}, label="client secret",
             caption="Keycloak issues a client secret. It is the ALB's password at the IdP and is used later "
                     "only on the server-to-server call in step 9.",
             wire=["#a 32-character value; keep it out of the repository"]),
        dict(kind="msg", **{"from": 0, "to": 2}, label="apply Secret + SecurityPolicy",
             caption="Store the secret in a Datum Secret and apply the policy. The policy names the issuer URL, "
                     "the client ID, the Secret and the redirect URI. It does not list the IdP's endpoints.",
             wire=["Secret oidc-lab-bind-secret   stringData: {client-secret: <secret>}",
                   "oidc: {provider: {issuer: https://<idp-host>/realms/lab}, clientID: oidc-lab-alb,",
                   "       clientSecret: {name: oidc-lab-bind-secret}, redirectURL: https://<tools-host>/oauth2/callback}",
                   "#t = 0 s"]),
        dict(kind="msg", **{"from": 2, "to": 3}, label="GET discovery document",
             caption="Within seconds every Datum edge location fetches the issuer's discovery document. "
                     "Keycloak logged 16 requests from 8 source addresses between t+1 s and t+3 s, before the policy reported Accepted.",
             wire=["GET /realms/lab/.well-known/openid-configuration   User-Agent: Go-http-client/1.1",
                   "#If this URL does not answer, the policy stays Invalid (data/15)."]),
        dict(kind="reply", **{"from": 3, "to": 2}, label="endpoints: authorize, token, keys",
             caption="The document tells the ALB where to send browsers, where to trade codes for tokens, "
                     "and where the public signing keys are.",
             wire=["authorization_endpoint  https://<idp-host>/realms/lab/protocol/openid-connect/auth",
                   "token_endpoint          https://<idp-host>/realms/lab/protocol/openid-connect/token",
                   "jwks_uri                https://<idp-host>/realms/lab/protocol/openid-connect/certs"]),
        dict(kind="note", at=2, label="Accepted, then enforced",
             caption="The policy reports Accepted at t+7 s, but the edge changes in stages. A probe without a cookie "
                     "still got 200 (open), then 401, and from t+18 s the 302 to Keycloak.",
             wire=["t+1 s   status []          probe 200",
                   "t+7 s   status [Accepted]  probe 200",
                   "t+12 s  status [Accepted]  probe 401",
                   "+t+18 s  status [Accepted]  probe 302 -> <idp-host>/realms/lab/protocol/openid-connect/auth"]),
        dict(kind="msg", **{"from": 1, "to": 3}, label="first user: redirected, signs in",
             caption="A browser without a session gets the 302 from step 7, signs in on Keycloak's page "
                     "and is sent back to the ALB's /oauth2/callback with a code (the full exchange is in the sign-in figure).",
             wire=["GET  https://<tools-host>/        -> 302 authorization_endpoint",
                   "POST <idp-host>/.../login-actions/authenticate -> 302 https://<tools-host>/oauth2/callback?code=..."]),
        dict(kind="msg", **{"from": 2, "to": 3}, label="POST token_endpoint + secret",
             caption="The edge location that served the browser trades the code for tokens, 0.4 s after the sign-in. "
                     "It sends the client secret in an Authorization: Basic header. No other location made this call.",
             wire=["POST /realms/lab/protocol/openid-connect/token   200   0.25 s",
                   "#Authorization: Basic <client id:secret>   Content-Type: application/x-www-form-urlencoded"]),
        dict(kind="msg", **{"from": 2, "to": 3}, label="GET jwks_uri (first time)",
             caption="80 ms later the same location fetches Keycloak's public keys to check the ID token. "
                     "Nothing fetched the keys before a token needed checking.",
             wire=["GET /realms/lab/protocol/openid-connect/certs   200   User-Agent: Go-browser",
                   "#keys: RS256 (sig), RSA-OAEP (enc)"]),
        dict(kind="reply", **{"from": 2, "to": 1}, label="signed in, app sees x-webauth-user",
             caption="The ALB sets its session cookies and forwards the request. The app behind it receives the "
                     "username in a header and never talks to Keycloak.",
             wire=["+app.<idp-host> got: x-webauth-user=alice"]),
        dict(kind="note", at=2, label="later: discovery re-read, keys cached",
             caption="Every location kept re-reading the discovery document in bursts while the policy existed. "
                     "Keys were fetched only by a location checking a token.",
             wire=["#discovery: 296 requests in 16 minutes, from all locations, in bursts",
                   "#keys: fetched again only after the policy changed"]),
    ],
    panel_h=188,
    phases=[(0, 3, "you, once"), (4, 6, "Datum binds, t+0 to 18 s"), (7, 10, "first sign-in"), (11, 11, "after")],
    phase_at="bottom",
    footer="Data: assets/lab/data/19-first-binding.txt   Policy: manifests/securitypolicy-bind.yaml",
)

if __name__ == "__main__":
    BIND.gif("14-binding-flow.gif",
             ("Four parties. You register the ALB at the IdP and apply a policy. Datum then finds the IdP's endpoints by itself, "
              "and the first sign-in makes the first token and key requests.",
              ["#Watch the first binding, step by step. Each step stays on screen for a few seconds."]),
             ("Steps 1 to 4 are yours. Steps 5 to 7 happened within 18 s of applying the policy. "
              "Steps 9 and 10 waited for the first user.",
              ["+discovery: every location, at apply and on later reconciles",
               "+token exchange and key fetch: only the location serving the user, on demand",
               "!discovery URL down at apply -> policy Invalid until the spec changes"]),
             speed=3.0)
    BIND.poster("14-binding-flow.png")
