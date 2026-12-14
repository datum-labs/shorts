---
title: "Technical reference: identity at the edge with the Datum ALB"
author: Daniel Lotterman
date: Dec 2026
short file: https://github.com/datum-labs/shorts/blob/main/shorts/oidc-alb/short-oidc-alb.md
---

# Technical reference: identity at the edge with the Datum ALB

Companion to the short [Identity at the edge with the Datum ALB](short-oidc-alb.md).

Tags:

| Tag | Meaning |
|---|---|
| **[V]** | Verified in the lab, 11–12 Dec 2026. Each one names its file in [`assets/lab/data/`](assets/lab/data/) |
| **[D]** | Documentation: Envoy Gateway, GitHub, Forgejo, Keycloak, Grafana, oauth2-proxy, and the published Datum ALB authentication pages (see §16) |
| **[C]** | `datumctl explain` or `datumctl … --help` output |
| **[?]** | Open (§15) |

SecurityPolicy on Datum is Envoy Gateway's `gateway.envoyproxy.io/v1alpha1` API, and Compute is in preview. Check both again before you rely on anything here.

Contents

1. [Mental model](#1-mental-model)
2. [SecurityPolicy fields used](#2-securitypolicy-fields-used)
3. [Before you start](#3-before-you-start)
4. [Recipe: deploy hook called from GitHub Actions](#4-recipe-deploy-hook-called-from-github-actions)
5. [Recipe: Grafana behind the ALB sign-in](#5-recipe-grafana-behind-the-alb-sign-in)
6. [Lock the origin](#6-lock-the-origin)
7. [Recipe: Forgejo Actions with Forgejo on Datum](#7-recipe-forgejo-actions-with-forgejo-on-datum)
8. [Recipe: one hostname, route on claims](#8-recipe-one-hostname-route-on-claims)
9. [Tokens, cookies and lifetimes](#9-tokens-cookies-and-lifetimes)
10. [Authorization rule matching](#10-authorization-rule-matching)
11. [Issuers compared](#11-issuers-compared)
12. [Errors and their causes](#12-errors-and-their-causes)
13. [Experiments and transcripts](#13-experiments-and-transcripts)
14. [Teardown and lab inventory](#14-teardown-and-lab-inventory)
15. [Limits and open questions](#15-limits-and-open-questions)
16. [Sources](#16-sources)

---

## 1. Mental model

**Docs:** [Envoy Gateway OIDC](https://gateway.envoyproxy.io/docs/tasks/security/oidc/) · [JWT authentication](https://gateway.envoyproxy.io/docs/tasks/security/jwt-authentication/) · [JWT claim authorization](https://gateway.envoyproxy.io/docs/tasks/security/jwt-claim-authorization/) · [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html)

| Role | In OIDC terms | In this lab |
|---|---|---|
| Signs tokens | Issuer, identity provider (IdP) | GitHub Actions, Forgejo Actions, Keycloak 26.8.2 |
| Gets a token for itself | Client (workload) or user agent (person) | CI job; browser |
| Redirects the browser to the IdP, trades the code for tokens, holds the client secret | Relying party (confidential client) | Datum ALB `SecurityPolicy.oidc` |
| Checks every request | Resource server | Datum ALB `SecurityPolicy.jwt` + `authorization` |
| Serves the request | Origin | Deploy hook, Grafana, echo servers on Datum Compute |

| Token | Who it is about | Where it travels | Used here for |
|---|---|---|---|
| CI job token | A workflow run (repo, ref, event) | `Authorization: Bearer` from the job | Deploy hook, CI routes [V] |
| ID token | The signed-in person | `id-token` cookie set by the ALB | Rule on `groups`; identity headers [V] |
| Access token | The person, for an API (`aud` = API) | `AccessToken-<hash>` cookie; Bearer to the origin with `forwardAccessToken` | Not checked by the ALB in this lab |
| Refresh token | The session | `RefreshToken-<hash>` cookie, kept at the ALB side | Silent renewal at expiry (§9) [V] |

Order inside the ALB, per request [D][V]: OIDC login if there is no session (and no Bearer token with `passThroughAuthHeader`) → JWT check (signature, `iss`, `aud`, `exp`) → remove configured claim headers sent by the client and write them from the token → re-select the route if `recomputeRoute` → authorization rules → origin.

## 2. SecurityPolicy fields used

**Docs:** [Envoy Gateway API extension types](https://gateway.envoyproxy.io/docs/api/extension_types/) · Datum: [ALB authentication](https://www.datum.net/docs/alb/authentication/overview), [OIDC with Google](https://www.datum.net/docs/alb/authentication/oidc-google), [OIDC with Auth0](https://www.datum.net/docs/alb/authentication/oidc-auth0), [HTTPProxy](https://www.datum.net/docs/alb/httpproxy/overview)

| Field | Effect | Tag |
|---|---|---|
| `targetRefs: [{kind: HTTPRoute, name: N}]` | Attaches to the route that the HTTPProxy named `N` creates | [V] |
| `oidc.provider.issuer` | Discovery at `<issuer>/.well-known/openid-configuration` | [V] |
| `oidc.clientID`, `oidc.clientSecret.name` | Client in the IdP; Secret key `client-secret` | [V] |
| `oidc.redirectURL` | Must equal a redirect URI registered in the IdP | [V] |
| `oidc.scopes` | `[openid, email, profile]` in the lab | [V] |
| `oidc.cookieNames.idToken` | Gives the ID token cookie a fixed name (`id-token`) so a `jwt` provider can read it | [V] |
| `oidc.forwardAccessToken` | Access token sent to the origin as `Authorization: Bearer` | [V] |
| `oidc.passThroughAuthHeader` | A request with `Authorization: Bearer` skips the login redirect and goes to `jwt` | [V] |
| `oidc.logoutPath` | `/logout` | [D] |
| `jwt.providers[].issuer`, `audiences` | Token must match both; wrong `aud` → 403 | [V] |
| `jwt.providers[].remoteJWKS.uri` | Keys fetched and cached by the ALB | [V] |
| `jwt.providers[].localJWKS {type: Inline, inline}` | Keys pasted into the policy | [V] |
| `jwt.providers[].extractFrom.cookies` | Read the token from a cookie instead of `Authorization` | [V] |
| `jwt.providers[].claimToHeaders` | Claim → request header; client copies removed. String and number claims only | [V][D] |
| `jwt.providers[].recomputeRoute` | Re-select the route after headers are written. Needed only to route on a claim | [V] |
| `jwt.optional` | Requests without a token pass (§15) | [V] |
| `authorization.defaultAction: Deny` + `rules[].principal.jwt.claims` | Allow on exact claim values (§10) | [V] |

Limits from the schema and docs: at most 5 `claimToHeaders` per provider [C]; one SecurityPolicy per route, a second is `Conflicted` [D]; `extAuth` is rejected on Datum [D].

## 3. Before you start

| Need | Used in the lab |
|---|---|
| `datumctl` signed in, a project | compute plugin (`datumctl compute`), alb plugin for `alb logs` |
| A Datum network | `oidc-lab-net`, created by the first `compute deploy --network` |
| GitHub repository with Actions | public repo, hosted `ubuntu-latest` runners |
| An IdP reachable over HTTPS from the internet | Keycloak 26.8.2 on a GCP e2-medium VM, Caddy for TLS on `<ip>.sslip.io` |
| Browser automation (optional) | `mcr.microsoft.com/playwright/python:v1.49.0-jammy` |
| Unique prefix for every resource | `oidc-lab-` |

Run `datumctl` from a scratch directory: `compute deploy` writes `workload.yaml` to the current directory, including literal `--env` values such as an admin password [V].

## 4. Recipe: deploy hook called from GitHub Actions

**Docs:** [GitHub: OpenID Connect](https://docs.github.com/en/actions/concepts/security/openid-connect) · [GitHub: OIDC reference](https://docs.github.com/en/actions/reference/security/oidc) · Datum: [GitHub Actions with datumctl](https://www.datum.net/docs/datumctl/cicd/github-actions) (for calling Datum's API, which uses a service account key) · [Compute and ALB](https://www.datum.net/docs/compute/compute-and-alb)

Files: [`scripts/deploy-hook/hook.py`](assets/lab/scripts/deploy-hook/hook.py), [`manifests/httpproxy-deploy.yaml`](assets/lab/manifests/httpproxy-deploy.yaml), [`manifests/securitypolicy-deploy.yaml`](assets/lab/manifests/securitypolicy-deploy.yaml) (the `sub`-only starting point), [`manifests/securitypolicy-deploy-hardened.yaml`](assets/lab/manifests/securitypolicy-deploy-hardened.yaml) (use this one), [`scripts/github/deploy.yml`](assets/lab/scripts/github/deploy.yml).

**1. The app.** `hook.py` reads `x-repo`, `x-ref`, `x-sha` and returns 202. It binds `::`: Datum networks are IPv6, and binding `0.0.0.0` gives the edge `503 … Connection_refused` [V] (see [How debugging a 503 turned into an IPv6 crash course](https://www.datum.net/blog/ipv6-crash-course)).

```bash
# ConfigMap from a manifest (datumctl create configmap has no --from-file) [V]
python3 -c 'import json;print(json.dumps({"apiVersion":"v1","kind":"ConfigMap","metadata":{"name":"oidc-lab-hook"},"data":{"hook.py":open("hook.py").read()}}))' > cm.json
datumctl apply -f cm.json
datumctl compute deploy oidc-lab-hook --image=docker.io/library/python:3.13-alpine --location=us-east-1 \
  --http-port=8080 --runtime-class=general-purpose --network oidc-lab-net --configmap oidc-lab-hook:/app --yes
# add the command to the saved workload.yaml, then:
#   containers: [{name: app, image: ..., command: ["python3", "-u", "/app/hook.py"], ...}]
datumctl compute deploy -f workload.yaml --yes
```

**2. The route and policy.** Edit the `sub` value to your repository (copy it from a token's claims, step 4), then:

```bash
datumctl apply -f httpproxy-deploy.yaml
datumctl get httpproxy oidc-lab-deploy -o jsonpath='{.status.hostnames[0]}'   # <deploy-host>
datumctl apply -f securitypolicy-deploy-hardened.yaml   # the lab started from securitypolicy-deploy.yaml (sub only), which lets pull_request_target and environment jobs through
curl -s -X POST https://<deploy-host>/ -w ' %{http_code}\n'                    # Jwt is missing 401
```

**3. Remove the workload's own URL** (§6): `datumctl delete httpproxy oidc-lab-hook`.

**4. The workflow.** Set `HOOK` in `deploy.yml` to `https://<deploy-host>/` and push it to `main`. The workflow prints the decoded claims, never the token, and makes four calls.

Expected output [V] ([10-deploy-hook-github.txt](assets/lab/data/10-deploy-hook-github.txt), runs 48925761479, 48925882022, 48925885297):

| Run | `sub` | no token | default `aud` | `aud: deploy-hook` | + forged headers |
|---|---|---|---|---|---|
| push `main` | `…:ref:refs/heads/main` | 401 `Jwt is missing` | 403 `Audiences in Jwt are not allowed` | 202 | 202, real values |
| push branch | `…:ref:refs/heads/oidc-lab-feature` | 401 | 403 | 403 `RBAC: access denied` | 403 |
| pull request | `…:pull_request` | 401 | 403 | 403 `RBAC: access denied` | 403 |

```text
== token for deploy-hook + forged headers  2026-12-12T03:33:25Z
HTTP 202
{"deploying": "<owner>/oidc-lab-gha@aaa6806", "ref": "refs/heads/main"}
```

The four calls finished within 1 s of the token being issued. `sub` for repositories created after GitHub's immutable-subject change includes owner and repository IDs: `repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main` [V][D].

Variations that ran [V] ([03-github-run.txt](assets/lab/data/03-github-run.txt)): `environment:` jobs get `sub` `…:environment:<name>` and an `environment` claim, which can be copied to a header and routed on (`environment: pro` → origin B).

**Rule strength** [V] ([20-claim-and-rules.txt](assets/lab/data/20-claim-and-rules.txt), self-minted tokens with GitHub's claim shapes) [D] ([GitHub OIDC reference](https://docs.github.com/en/actions/reference/security/oidc), events table):

| Token from | `sub` | `sub`-only rule | Rule with extra claims |
|---|---|---|---|
| PR or branch job naming `environment: pro` | `…:environment:pro` (no branch, no `pull_request`) | 200 | 403 with `ref = refs/heads/main` |
| `pull_request_target` job (`GITHUB_REF` = base branch) | `…:ref:refs/heads/main` | 200 | 403 with `job_workflow_ref` = `deploy.yml@refs/heads/main` and `event_name` in `[push, workflow_dispatch]` |
| deploy workflow, push to `main` | `…:ref:refs/heads/main` | 200 | 200 |

Hardened policy: [`manifests/securitypolicy-deploy-hardened.yaml`](assets/lab/manifests/securitypolicy-deploy-hardened.yaml). The audience is chosen by the caller, so it is not an access control; the `authorization` rule is. GitHub-side controls: protected `main`, environment deployment branches, `id-token: write` on the deploy job only. The ALB also serves plain HTTP and accepted a valid token there (200) [V]; use `https://` in `HOOK`.

## 5. Recipe: Grafana behind the ALB sign-in

**Docs:** [Grafana auth proxy](https://grafana.com/docs/grafana/latest/setup-grafana/configure-access/configure-authentication/auth-proxy/) · [Keycloak server administration](https://www.keycloak.org/docs/latest/server_admin/) · [RFC 7636 (PKCE)](https://www.rfc-editor.org/rfc/rfc7636)

Files: [`scripts/keycloak/build_realm.py`](assets/lab/scripts/keycloak/build_realm.py), [`manifests/workload-grafana.yaml`](assets/lab/manifests/workload-grafana.yaml), [`manifests/httpproxy-tools.yaml`](assets/lab/manifests/httpproxy-tools.yaml), [`manifests/securitypolicy-tools.yaml`](assets/lab/manifests/securitypolicy-tools.yaml), [`scripts/browser/grafana_run.py`](assets/lab/scripts/browser/grafana_run.py).

Order matters: the route's hostname goes into the Keycloak client, and Keycloak must answer before the policy is applied (§12).

1. `datumctl apply -f httpproxy-tools.yaml`; read `<tools-host>` from `.status.hostnames[0]`.
2. Build the realm with `redirectUris: ["https://<tools-host>/oauth2/callback"]`. Lab realm: client `oidc-lab-alb` (confidential, standard flow), users alice (group `staff`) and bob (group `dev`), `accessTokenLifespan: 300`, a group membership mapper with `full.path: "false"`.
3. Start Keycloak and wait for `https://<idp-host>/realms/lab/.well-known/openid-configuration` to return 200.
4. Deploy Grafana: `datumctl compute deploy -f workload-grafana.yaml` (set your own `GF_SECURITY_ADMIN_PASSWORD`).
5. Create the Secret `oidc-lab-tools-secret` with key `client-secret` ([`manifests/secret-example.yaml`](assets/lab/manifests/secret-example.yaml)), then apply `securitypolicy-tools.yaml`.
6. Delete Grafana's own URL: `datumctl delete httpproxy oidc-lab-grafana` (§6).
7. Check: `curl -s -o /dev/null -w '%{http_code}' https://<tools-host>/` → `302`.

Matching values across the three systems:

| Value | Keycloak | Datum | Grafana |
|---|---|---|---|
| Client ID | `clientId` | `oidc.clientID`, and `jwt…audiences` (ID token `aud` = client ID [V]) | — |
| Redirect URI | `redirectUris` | `oidc.redirectURL` | — |
| Client secret | `secret` | Secret key `client-secret` | — |
| Group name | group `staff`, mapper `full.path: "false"` | rule `groups` `StringArray` `[staff]` | — |
| User header | claim `preferred_username` | `claimToHeaders` → `x-webauth-user` | `GF_AUTH_PROXY_HEADER_NAME=X-WEBAUTH-USER` |

`full.path` measured on Keycloak 26.8.2 [V] ([16-keycloak-group-path.txt](assets/lab/data/16-keycloak-group-path.txt)): `"false"` → `["staff"]`, `"true"` → `["/staff"]`.

Expected results [V] ([13-grafana-sso.txt](assets/lab/data/13-grafana-sso.txt), [12-browser-login-chain.json](assets/lab/data/12-browser-login-chain.json)):

| Request | Result |
|---|---|
| alice | Grafana as alice; `/api/user` `"login": "alice"`, `"isGrafanaAdmin": false` |
| alice + `X-WEBAUTH-USER: admin` | `"login": "alice"` |
| bob | 403 `RBAC: access denied`; Grafana never sees the request |

The twelve steps of the sign-in, with the wire values from the lab capture [V] (the animation is in the Short):

| Step | What happens | On the wire (lab capture) |
|---|---|---|
| 1 | Alice opens Grafana's address. | `GET https://<tools-host>/`, no cookie |
| 2 | The ALB redirects to Keycloak with a one-time challenge and keeps the matching secret in a 10-minute cookie. | `302` to `/protocol/openid-connect/auth?client_id=oidc-lab-alb&response_type=code&code_challenge=<43 chars>&code_challenge_method=S256&state=<210 chars>`, `Set-Cookie: CodeVerifier, OauthNonce` (Max-Age 600) |
| 3 | Alice signs in on Keycloak's page. Only Keycloak sees the password. | `POST https://<idp-host>/realms/lab/login-actions/authenticate` |
| 4 | Keycloak redirects back with a short-lived code. | `302` to `/oauth2/callback?code=<98 chars>&state=<210 chars>` |
| 5 | The browser delivers the code to the ALB. | `GET /oauth2/callback?code=...` |
| 6 | The ALB trades the code for tokens, server to server, with its client secret and the verifier. | `POST .../openid-connect/token`. The browser does not see this call. |
| 7 | Keycloak returns an ID token, an access token and a refresh token. | ID token: `aud: oidc-lab-alb`, `preferred_username: alice`, `groups: [staff]`, `exp = iat + 300 s` |
| 8 | The ALB stores the tokens in cookies and redirects to `/`. | `id-token`, `AccessToken`, `OauthHMAC`, `OauthExpires` (300 s), `RefreshToken` (1800 s). Secure, HttpOnly, values encrypted (`gcm…`) |
| 9 | Every later request carries the cookies. | `GET /` |
| 10 | The ALB checks the ID token and the group rule. | bob (`groups: [dev]`): `403 RBAC: access denied` |
| 11 | The ALB writes Alice's identity into Grafana's headers and replaces any copy the browser sent. | `X-WEBAUTH-USER: alice`, `X-WEBAUTH-EMAIL`, `X-WEBAUTH-NAME` |
| 12 | Grafana signs Alice in. | `/api/user`: `"login": "alice"`, `"isGrafanaAdmin": false` |

The redirect chain for alice, top-level navigations only [V]:

| # | Request | Status | Set-Cookie (names, Max-Age) |
|---|---|---|---|
| 1 | `GET https://<tools-host>/` | 302 → `<idp-host>/…/auth?client_id=oidc-lab-alb&code_challenge=<43>&code_challenge_method=S256&redirect_uri=…/oauth2/callback&response_type=code&scope=openid email profile&state=<210>` | `OauthNonce-<hash>`, `CodeVerifier-<hash>` (600) |
| 2 | `GET <idp-host>/…/auth?…` | 200 (login page) | Keycloak session cookies |
| 3 | `POST <idp-host>/…/login-actions/authenticate` | 302 → `/oauth2/callback?state=…&session_state=…&iss=…&code=<98>` | `KEYCLOAK_IDENTITY`, `KEYCLOAK_SESSION` |
| 4 | `GET <tools-host>/oauth2/callback?…` | 302 → `/` | `id-token`, `AccessToken-<hash>`, `OauthHMAC-<hash>`, `OauthExpires-<hash>` (300); `RefreshToken-<hash>` (1800); nonce and verifier cookies expired |
| 5 | `GET <tools-host>/` | 200 | — |

Keycloak's `pkce.code.challenge.method` was empty (not required) in the lab realm. The ALB sent an S256 challenge anyway [V].

Browser automation note: headless Chromium needs `locale='en-US'` on the context. Without it, Grafana's frontend throws `Incorrect locale information provided` and shows "Grafana has failed to load its application files" [V].

### 5.1 First binding, seen from the IdP

Separate run, 2026-12-12 15:57–16:14 UTC [V] ([19-first-binding.txt](assets/lab/data/19-first-binding.txt)). Keycloak 26.8.2 behind Caddy 2 on a GCP VM; Caddy's JSON access log streamed over the VM serial port. Backend: a Caddy site that echoes `x-webauth-user`. Files: [`manifests/httpproxy-bind.yaml`](assets/lab/manifests/httpproxy-bind.yaml), [`manifests/securitypolicy-bind.yaml`](assets/lab/manifests/securitypolicy-bind.yaml) (same spec as `securitypolicy-tools.yaml`), [`scripts/binding/`](assets/lab/scripts/binding/). Figure: [14-binding-flow.gif](assets/14-binding-flow.gif).

The eleven steps of the first binding, with what Keycloak logged at each (the animation is in the Short):

| Step | What happens | Seen in the IdP log (lab, 2026-12-12) |
|---|---|---|
| 1 | Create the HTTPProxy. Datum assigns the hostname that the redirect URI needs. | `status.hostnames[0]` = `<tools-host>` |
| 2–3 | Register the ALB in the IdP as a confidential client and copy its secret. | `redirectUris: ["https://<tools-host>/oauth2/callback"]` |
| 4 | Apply a [Secret](https://www.datum.net/docs/operations/secrets) with the client secret, then the SecurityPolicy. | t = 0 |
| 5–6 | Each Datum edge location fetches the discovery document. | 16 `GET /realms/lab/.well-known/openid-configuration` from 8 addresses, t+1 to t+3 s, `User-Agent: Go-http-client/1.1` |
| 7 | The policy reports Accepted. The edge enforces it a few seconds later ([status is not serving](https://www.datum.net/docs/alb/troubleshooting)). | Accepted at t+7 s. A probe got 200, then 401, then from t+18 s `302` to Keycloak |
| 8 | The first user is redirected and signs in. | `GET .../openid-connect/auth`, `POST .../login-actions/authenticate` from the browser |
| 9 | The location that served the browser exchanges the code for tokens. | `POST .../openid-connect/token` 0.4 s later, `Authorization: <present>`, no user agent |
| 10 | The same location fetches the signing keys to check the ID token. | `GET .../openid-connect/certs` 80 ms later, `User-Agent: Go-browser` |
| 11 | The app gets the user. | backend received `x-webauth-user=alice` |

| Request to the IdP | From | When (t = policy apply) | Details |
|---|---|---|---|
| `GET <issuer>/.well-known/openid-configuration` | every edge location; 8 addresses at apply, 9 overall | t+1.2 to t+2.8 s (16 requests), then bursts: 296 in 16 min, no fixed interval | `User-Agent: Go-http-client/1.1`, before status showed Accepted (t+7 s) |
| `POST <token_endpoint>` | only the location serving the browser | 0.4 s after the browser's credential POST | `Authorization` present (client_secret_basic), `Content-Type: application/x-www-form-urlencoded`, no user agent, `X-Forwarded-For` an internal 10.x address |
| `GET <jwks_uri>` | same location | 80 ms after the token response | `User-Agent: Go-browser`. Not fetched at apply. Fetched again on the first sign-in after a policy change |

Status and enforcement, probe without a cookie every 5 s [V]: `t+1 s` status empty, 200; `t+7 s` Accepted, 200; `t+12 s` Accepted, 401; `t+18 s` Accepted, 302 to `authorization_endpoint`. Enforcement lags status by up to ~11 s.

Failure injections on the same policy [V]:

| Change | Took effect | Browser result | IdP log |
|---|---|---|---|
| Secret value replaced with a wrong one, policy unchanged | ≤ 60 s | `401` at `/oauth2/callback`, body `OAuth flow failed.` | `POST /token` 401 |
| `redirectURL` path changed to one not registered in Keycloak | ≤ 30 s | Keycloak error page `Invalid parameter: redirect_uri` | `GET /auth` 400; no token request |
| Original Secret and policy restored | ≤ 25 s | signed in, backend got `x-webauth-user=alice` | token 200, JWKS fetched again |

Implications: the IdP must accept requests from Datum edge addresses (they are not your users' addresses, and there were 9 in one test); its discovery URL must answer at apply time (§12); `Invalid` is not retried until the spec changes [V].

## 6. Lock the origin

`compute deploy --http-port` creates the workload's network service and an HTTPProxy of the same name with a public `*.datumproxy.net` URL [V][C]. That URL has no SecurityPolicy, so it bypasses everything above.

Datum's [Compute and ALB](https://www.datum.net/docs/compute/compute-and-alb) docs remove it with `datumctl compute deploy --no-http`, and note that `datumctl delete workload` leaves it in place [D]. The lab deleted the HTTPProxy instead; `--no-http` with a second route on the same service was not tested [?].

| Request | Workload's own URL | ALB hostname |
|---|---|---|
| Grafana `/api/user`, no header | 401 | 302 to Keycloak |
| Grafana `/api/user`, `X-WEBAUTH-USER: admin` | 200 `"login": "admin"`, `"isGrafanaAdmin": true` | 302 to Keycloak |
| Deploy hook, forged `x-repo`, no token | 202 `"deploying": "someone/else@0000000"` | 401 `Jwt is missing` |

Fix [V] ([11-origin-lockdown.txt](assets/lab/data/11-origin-lockdown.txt)):

```bash
datumctl delete httpproxy oidc-lab-grafana    # the network service stays; the ALB route keeps working
curl -sS https://<grafana-direct-host>/api/user
# curl: (35) OpenSSL SSL_connect: SSL_ERROR_SYSCALL in connection to <grafana-direct-host>:443
```

A later `compute deploy` without `--http-port` kept the URL unpublished and printed `Port 3000 has no Datum-managed URL` [V]. A deploy with `--http-port` publishes it again under a new hostname [V].

`datumctl compute instances` listed only a private IPv6 address per instance (`fd20:0:77::…`) [V]. Other workloads on the same Datum network can reach that address (Compute reference §16.3). In this lab nothing else ran on that network, so in-network forging was not tested [?]. If untrusted workloads share the network, give the origin its own network, or have the app verify a forwarded token instead of trusting headers.

## 7. Recipe: Forgejo Actions with Forgejo on Datum

**Docs:** [Forgejo Actions reference](https://forgejo.org/docs/latest/user/actions/reference/)

Files: [`scripts/forgejo/`](assets/lab/scripts/forgejo/) (`call.yml`, `call-web.yml`, `call.sh`, `runner.Containerfile`), [`manifests/securitypolicy-ci.yaml`](assets/lab/manifests/securitypolicy-ci.yaml), [`manifests/securitypolicy-ci-remote-jwks.yaml`](assets/lab/manifests/securitypolicy-ci-remote-jwks.yaml).

1. `datumctl compute deploy <prefix>-forgejo --image=code.forgejo.org/forgejo/forgejo:15-rootless --http-port=3000 …`, with `FORGEJO__server__ROOT_URL` set to its URL. Forgejo 15.0.13 [V].
2. Runner: forgejo-runner v13.3.0 in Podman (`runner.Containerfile`). v6.4.0 did not put `ACTIONS_ID_TOKEN_REQUEST_URL`/`_TOKEN` into the job [V].
3. Workflow: `enable-openid-connect: true` on the job [D][V]. The token request is the same `curl … &audience=<aud>` as GitHub.
4. Policy: issuer `https://<forgejo-host>/api/actions`. `remoteJWKS` to `https://<forgejo-host>/api/actions/.well-known/keys` failed with `401 Jwks remote fetch is failed` while the same URL returned 200 from a workstation [V] ([05-forgejo-jwks.txt](assets/lab/data/05-forgejo-jwks.txt)). Paste the keys instead:

```bash
curl -s https://<forgejo-host>/api/actions/.well-known/keys   # paste the JSON into localJWKS.inline
```

```yaml
- name: fj
  issuer: https://<forgejo-host>/api/actions
  audiences: [oidc-lab-api]
  localJWKS: {type: Inline, inline: '{"keys":[{"kty":"RSA","alg":"RS256","kid":"...","n":"...","e":"AQAB","use":"sig"}]}'}
```

Expected [V] ([04-forgejo-run.txt](assets/lab/data/04-forgejo-run.txt)): default `aud` (`https://<forgejo-host>/<owner>`) → 403; `aud: oidc-lab-api` on `main` → 200; branch `test` and pull request → 403 `RBAC: access denied`. Token lifetime 3600 s. When Forgejo rotates its key, the policy must be edited [?] (rotation not exercised).

## 8. Recipe: one hostname, route on claims

Files: [`manifests/httpproxy-one-hostname.yaml`](assets/lab/manifests/httpproxy-one-hostname.yaml), [`manifests/securitypolicy-one-hostname.yaml`](assets/lab/manifests/securitypolicy-one-hostname.yaml), [`manifests/httpproxy.yaml`](assets/lab/manifests/httpproxy.yaml), [`manifests/securitypolicy-ci.yaml`](assets/lab/manifests/securitypolicy-ci.yaml). Origins: two `docker.io/mendhak/http-https-echo` workloads, `--http-port=8080`.

- Routing on a claim: `claimToHeaders` writes `x-plan`, `recomputeRoute: true` re-selects the route, and an HTTPProxy rule with `headers: [{name: x-plan, value: pro, type: Exact}]` goes first [V].
- Mixed callers: `oidc.passThroughAuthHeader: true` plus providers `kc` (cookie `id-token`), `gha`, `fj` [V].

Expected [V] ([08-one-hostname.txt](assets/lab/data/08-one-hostname.txt)):

| Request | Result |
|---|---|
| no token | 302 to Keycloak |
| `Authorization: Bearer not.a.jwt` | 401 |
| Forgejo token, `workflow_dispatch` | 200, origin B |
| GitHub token, allowed branch | 200, origin A |
| browser alice (`plan: pro`) | 200, origin B, `x-plan: pro` |
| browser bob with `x-plan: pro` sent | 200, origin A, `x-plan: free` |

With `forwardAccessToken: true` the echo origin saw `authorization: Bearer …` for browser requests [V].

## 9. Tokens, cookies and lifetimes

| Item | Value | Tag |
|---|---|---|
| GitHub job token | `exp - iat` = 300 s | [V] |
| GitHub token after `exp` | 200 at +55 s, 401 `Jwt is expired` at +65 s | [V] [07](assets/lab/data/07-lifetimes.txt) |
| Clock skew | 60 s, not configurable | [D] [Datum ALB authentication](https://www.datum.net/docs/alb/authentication/overview); consistent with the line above |
| Forgejo job token | 3600 s | [V] |
| Keycloak tokens | `expires_in` 300, `refresh_expires_in` 1800 (realm `accessTokenLifespan` 300, `ssoSessionIdleTimeout` 1800) | [V] [14](assets/lab/data/14-keycloak-claims.json) |
| ALB token cookies | `id-token`, `AccessToken-<hash>`, `OauthHMAC-<hash>`, `OauthExpires-<hash>`: Max-Age 300; `RefreshToken-<hash>`: 1800; all `Secure`, `HttpOnly` | [V] [12](assets/lab/data/12-browser-login-chain.json) |
| Login-state cookies | `OauthNonce-<hash>`, `CodeVerifier-<hash>`: Max-Age 600, expired after the callback | [V] |
| Cookie values | Begin with `gcm`: encrypted, not a readable JWT | [V] |
| Cookies reaching the origin | `id-token` and `AccessToken` yes; `RefreshToken` and `OauthHMAC` no | [V] |
| Renewal | alice, not disabled: new token cookies at ~300 s, status 200, no login page | [V] [07](assets/lab/data/07-lifetimes.txt) |
| Disabled user | bob, disabled 26 s after sign-in: 200 until the token expired, then 302 to sign-in at ~312 s | [V] |

Decode a token's claims without printing the token (as in `deploy.yml`):

```bash
echo "$TOKEN" | cut -d. -f2 | tr '_-' '/+' | base64 -d 2>/dev/null | jq -S .
```

## 10. Authorization rule matching

[V] ([17-claim-rules.txt](assets/lab/data/17-claim-rules.txt), self-minted tokens; [13-grafana-sso.txt](assets/lab/data/13-grafana-sso.txt), Keycloak)

| Rule | Claim in the token | Result |
|---|---|---|
| `sub` exact value | string | match |
| `groups` `[staff]`, no `valueType` | array containing `staff` | 403 |
| `groups` `valueType: StringArray` `[staff]` | array containing `staff` | match |
| `org.tier` `[gold]` | `{"org": {"tier": "gold"}}` | match (dotted path) |
| `beta` `["true"]` | boolean `true` | 403 |
| `sub` `["*"]`, `["tes*"]` | `tester` | 403 (no wildcards) |
| two or three claims in one rule | all match / one differs | match / 403: claims are ANDed ([20](assets/lab/data/20-claim-and-rules.txt)) |

Envoy Gateway also documents `scopes` on the JWT principal and a `cel` expression on rules [D]; neither was tested on Datum [?].

## 11. Issuers compared

|  | GitHub Actions | Forgejo Actions 15 | Keycloak 26 (person) |
|---|---|---|---|
| Issuer | `https://token.actions.githubusercontent.com` | `https://<host>/api/actions` | `https://<host>/realms/<realm>` |
| JWKS | `/.well-known/jwks` | `/api/actions/.well-known/keys` | `/protocol/openid-connect/certs` |
| Enable | `permissions: id-token: write` | `enable-openid-connect: true` | client in the realm |
| Default `aud` | `https://github.com/<owner>` | `https://<host>/<owner>` | client ID |
| Set `aud` | `&audience=` on the request URL | same | audience mapper (access token) |
| Lifetime | 300 s | 3600 s | realm setting (300 s here) |
| `sub` | `repo:<owner>@<id>/<repo>@<id>:ref:…`, `:environment:…`, `:pull_request` | `repo:<owner>/<repo>:ref:…`, `:pull_request` | user UUID |
| Useful claims | `repository`, `ref`, `sha`, `actor`, `event_name`, `environment`, `job_workflow_ref` | `repository`, `ref`, `event_name`, `workflow_ref` | `preferred_username`, `email`, `groups`, custom (`plan`) |
| Remote JWKS from Datum | works | 401 when served through a Datum ALB | works (GCP VM) |

All values [V] from the lab tokens ([10](assets/lab/data/10-deploy-hook-github.txt), [04](assets/lab/data/04-forgejo-run.txt), [14](assets/lab/data/14-keycloak-claims.json)).

## 12. Errors and their causes

| Message or symptom | Cause | Fix |
|---|---|---|
| `401 Jwt is missing` | No token on a `jwt` route [V] | Send `Authorization: Bearer` |
| `403 Audiences in Jwt are not allowed` | Token `aud` not in `audiences` [V] | Request the token with `&audience=<value>` |
| `403 RBAC: access denied` | Valid token, no rule matched [V] | Compare the decoded claim with the rule; exact strings, `StringArray` for arrays |
| `401 Jwt is expired` | More than ~60 s past `exp` [V] | New token |
| `401 Jwks remote fetch is failed` | JWKS URL on a Datum ALB hostname (seen with Forgejo) [V] | `localJWKS` |
| `401 OAuth flow failed.` at `/oauth2/callback` after a good password | Client secret in the Datum Secret does not match the IdP; IdP logs `POST /token` 401 [V] [19](assets/lab/data/19-first-binding.txt) | Fix the Secret; took effect within 60 s without a policy change |
| IdP page `Invalid parameter: redirect_uri` | `oidc.redirectURL` not registered in the IdP client [V] [19](assets/lab/data/19-first-binding.txt) | Register the exact URL |
| `401` for `Bearer not.a.jwt` on an OIDC route | `passThroughAuthHeader` sends any Bearer to `jwt` [V] | Expected |
| SecurityPolicy `Invalid`, "policy configuration is invalid"; route 401 | Applied while the OIDC issuer was unreachable. An annotation change did not clear it [V] [15](assets/lab/data/15-policy-invalid.txt) | Change the spec after the IdP answers |
| `503 upstream_reset_before_response_started{remote_connection_failure\|delayed_connect_error:_Connection_refused}` | App bound to `0.0.0.0` on an IPv6 network [V] ([blog](https://www.datum.net/blog/ipv6-crash-course)) | Bind `::` |
| `503`, Envoy flag `UF`, only from GitHub-hosted runners to one origin | Unknown [V][?] [90](assets/lab/data/90-known-issue-503-uf.txt) | Same origin answered from elsewhere; open |
| No `ACTIONS_ID_TOKEN_REQUEST_URL` in a Forgejo job | forgejo-runner v6.4.0 [V] | v13.3.0 |
| Grafana "failed to load its application files" in headless Chromium | No browser locale [V] | `locale='en-US'` |
| `error: unknown flag: --from-file` | `datumctl create configmap` [V] | Apply a ConfigMap manifest |
| `workload name and --image are required`; `--location is required` | Flag redeploy of an existing workload [V] | Pass `--image` and `--location` again, or `-f` |
| Forged identity header accepted | Request reached the workload's own URL [V] | §6 |

## 13. Experiments and transcripts

Dates are UTC. Every Datum, GCP and GitHub resource listed was deleted afterwards (§14). Single runs unless stated.

| File | What | When |
|---|---|---|
| [03-github-run.txt](assets/lab/data/03-github-run.txt) | GitHub jobs: audience, branch, environment, forged headers, PR, routing | 2026-12-11/12 |
| [04-forgejo-run.txt](assets/lab/data/04-forgejo-run.txt) | Forgejo jobs on `main`, branch, PR with `localJWKS` | 2026-12-11 |
| [05-forgejo-jwks.txt](assets/lab/data/05-forgejo-jwks.txt) | `remoteJWKS` 401 vs `localJWKS` 200 | 2026-12-11 |
| [07-lifetimes.txt](assets/lab/data/07-lifetimes.txt) | Expiry boundary, renewal, disabled user | 2026-12-11 |
| [08-one-hostname.txt](assets/lab/data/08-one-hostname.txt) | One policy for browser, GitHub, Forgejo | 2026-12-12 |
| [browser/](assets/lab/data/browser/) | Echo bodies (alice, bob, bob forged), Keycloak page | 2026-12-12 |
| [10-deploy-hook-github.txt](assets/lab/data/10-deploy-hook-github.txt) | Deploy hook: claims and four calls per run | 2026-12-12 03:33 |
| [11-origin-lockdown.txt](assets/lab/data/11-origin-lockdown.txt) | Direct URL vs ALB, delete, redeploy | 2026-12-12 03:42–03:51 |
| [12-browser-login-chain.json](assets/lab/data/12-browser-login-chain.json) | Redirect chain, cookie names and attributes | 2026-12-12 03:49 |
| [13-grafana-sso.txt](assets/lab/data/13-grafana-sso.txt) | alice, alice forged, bob | 2026-12-12 03:49 |
| [grafana/](assets/lab/data/grafana/) | Screenshots: Keycloak, alice profile, bob 403, admin via direct URL | 2026-12-12 |
| [14-keycloak-claims.json](assets/lab/data/14-keycloak-claims.json) | Keycloak ID and access token claims (no tokens) | 2026-12-12 |
| [15-policy-invalid.txt](assets/lab/data/15-policy-invalid.txt) | Policy applied before the IdP was up | 2026-12-12 |
| [19-first-binding.txt](assets/lab/data/19-first-binding.txt) | First binding from the IdP access log: discovery, token, JWKS; wrong secret; unregistered redirect URI | 2026-12-12 15:57–16:14 |
| [16-keycloak-group-path.txt](assets/lab/data/16-keycloak-group-path.txt) | `full.path` false vs true | 2026-12-12 05:15 |
| [17-claim-rules.txt](assets/lab/data/17-claim-rules.txt) | Exact, array, dotted, boolean, wildcard rules | 2026-12-11 |
| [18-jwt-optional.txt](assets/lab/data/18-jwt-optional.txt) | `jwt.optional` with a forged routing header | 2026-12-11 |
| [20-claim-and-rules.txt](assets/lab/data/20-claim-and-rules.txt) | Multi-claim rules vs `sub`-only, GitHub-shaped tokens; plain HTTP | 2026-12-14 18:10 |
| [90-known-issue-503-uf.txt](assets/lab/data/90-known-issue-503-uf.txt) | 503 `UF` from GitHub runners | 2026-12-12 |

Figures are rebuilt from these files; see [`assets/lab/README.md`](assets/lab/README.md).

## 14. Teardown and lab inventory

```bash
datumctl delete securitypolicy <prefix>-tools <prefix>-deploy
datumctl delete httpproxy <prefix>-tools <prefix>-deploy
datumctl delete workload <prefix>-grafana <prefix>-hook
datumctl delete configmap <prefix>-hook
datumctl delete secret <prefix>-tools-secret
datumctl delete network <prefix>-net
```

Final state of this lab: all workloads, HTTPProxies, SecurityPolicies, ConfigMaps and the network deleted. GCP VM, static IP and firewall rule deleted. GitHub test branch and PR #3 closed and deleted; `deploy.yml` remains on the lab repository's `main`. First-binding run (§5.1): SecurityPolicy, HTTPProxy, GCP VM, static IP and firewall rule deleted. Four Secrets remained in `Terminating`, held by the finalizer `gateway.networking.datumapis.com/gateway-resource-replicator`, one of them for more than 20 hours [V][?].

## 15. Limits and open questions

- **Revocation is expiry.** The Envoy Gateway OIDC settings have no back-channel logout option [D]. A disabled user keeps access until the token expires; a 300 s token gave about 5 minutes [V].
- **`jwt.optional: true` disables the check for requests without a token.** A forged `x-plan: pro` with no token still selected origin B, although the origin did not see the header [V] ([18](assets/lab/data/18-jwt-optional.txt)).
- **The `oidc` block alone has no claim-to-header setting.** Routing and identity headers need a `jwt` provider on the `id-token` cookie [V]. Envoy Gateway issue [#5414](https://github.com/envoyproxy/gateway/issues/5414) ("Validate ID Token when OIDC is set") is open [D].
- **`forwardIDToken`** is reported to have no effect in Envoy Gateway 1.8 ([#9082](https://github.com/envoyproxy/gateway/issues/9082), user report) [D]. Not tested here [?].
- **Workload's own URL** bypasses the policy (§6). Same-network workloads: untested [?].
- **JWKS served through a Datum ALB hostname:** one issuer (Forgejo) failed with `remoteJWKS`; `localJWKS` worked and must be edited at key rotation [V]. Whether any JWKS URL on a Datum ALB hostname fails was not tested (a second issuer, or a static `/.well-known/keys` endpoint) [?].
- **503 `UF` from GitHub runners** to one origin: cause not found [V][?].
- **Stuck Secret finalizers** after the route and policy were deleted [V][?].
- **`scopes` and `cel` authorization, `extractFrom.params`, logout** were not exercised [?].
- **WAF runs before authentication** [D]. Not combined here.
- **Plain HTTP:** the ALB answered `http://` and accepted a valid bearer token (200) [V] ([20](assets/lab/data/20-claim-and-rules.txt)).
- **Three places where the lab's result does not match what Datum's docs say** [D][V]. They may be differences in setup, not errors in the docs. Each is an open question for the docs team: either the docs change or this reference learns the reason:
  - The [Auth0 guide](https://www.datum.net/docs/alb/authentication/oidc-auth0) says a `jwt` block next to `oidc` causes `500`. The lab ran the pair with Keycloak without errors (§5, §8). Not tested with Auth0.
  - The [authentication overview](https://www.datum.net/docs/alb/authentication/overview) asks for the `networking.datumapis.com/gateway-sync` label on the Secret and lists `500` without it. The lab's Secrets had no label and sign-in worked. The label may matter on another path; the example manifest carries it.
  - [ALB as your HTTP proxy](https://www.datum.net/docs/guides/alb-as-httpd) says the ALB checks that a user signed in but not who. The lab's group rule returned `403` for bob (§5). The guide may describe a setup without a `jwt` provider.

## 16. Sources

- Envoy Gateway: [OIDC task](https://gateway.envoyproxy.io/docs/tasks/security/oidc/), [JWT authentication](https://gateway.envoyproxy.io/docs/tasks/security/jwt-authentication/), [JWT claim authorization](https://gateway.envoyproxy.io/docs/tasks/security/jwt-claim-authorization/), [API extension types](https://gateway.envoyproxy.io/docs/api/extension_types/), issues [#5414](https://github.com/envoyproxy/gateway/issues/5414), [#9082](https://github.com/envoyproxy/gateway/issues/9082)
- Datum docs: [ALB overview](https://www.datum.net/docs/alb/overview), [ALB authentication](https://www.datum.net/docs/alb/authentication/overview), [OIDC with Google](https://www.datum.net/docs/alb/authentication/oidc-google), [OIDC with Auth0](https://www.datum.net/docs/alb/authentication/oidc-auth0), [HTTPProxy](https://www.datum.net/docs/alb/httpproxy/overview), [HTTPS redirect](https://www.datum.net/docs/alb/httpproxy/https-redirect), [ALB limitations](https://www.datum.net/docs/alb/limitations-and-roadmap), [ALB troubleshooting](https://www.datum.net/docs/alb/troubleshooting), [Compute and ALB](https://www.datum.net/docs/compute/compute-and-alb), [Secrets](https://www.datum.net/docs/operations/secrets), [Locations](https://www.datum.net/docs/locations), [Envoy on Datum](https://www.datum.net/docs/platform/envoy), [ALB as your HTTP proxy](https://www.datum.net/docs/guides/alb-as-httpd), [GitHub Actions with datumctl](https://www.datum.net/docs/datumctl/cicd/github-actions)
- Datum blog: [How debugging a 503 turned into an IPv6 crash course](https://www.datum.net/blog/ipv6-crash-course); [Compute reference](../datumctl-podman-docker/short-datumctl-podman-docker-reference.md) (IPv6, networks)
- GitHub: [OpenID Connect](https://docs.github.com/en/actions/concepts/security/openid-connect), [OIDC reference](https://docs.github.com/en/actions/reference/security/oidc)
- Forgejo: [Actions reference](https://forgejo.org/docs/latest/user/actions/reference/) (`enable-openid-connect`)
- Keycloak: [Server administration guide](https://www.keycloak.org/docs/latest/server_admin/)
- Grafana: [Auth proxy](https://grafana.com/docs/grafana/latest/setup-grafana/configure-access/configure-authentication/auth-proxy/) (also documents an IP `whitelist` for the proxy)
- oauth2-proxy: [Configuration overview](https://oauth2-proxy.github.io/oauth2-proxy/configuration/overview) (`--skip-jwt-bearer-tokens`, `--extra-jwt-issuers`, `--allowed-group`)
- Specifications: [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html), [RFC 7636 PKCE](https://www.rfc-editor.org/rfc/rfc7636)
