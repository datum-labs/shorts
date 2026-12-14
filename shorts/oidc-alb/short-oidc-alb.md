---
title: Identity at the edge with the Datum ALB
author: Daniel Lotterman
date: Dec 2026
reference file: https://github.com/datum-labs/shorts/blob/main/shorts/oidc-alb/short-oidc-alb-reference.md
---

![OIDC + Datum](assets/00-oidc-plus-datum.svg)

*Datum ALB · Envoy Gateway SecurityPolicy · GitHub Actions, Forgejo 15, Keycloak 26, Grafana 12 · captured 11–12 Dec 2026*

CI jobs and people already have identities. GitHub and Forgejo issue a signed token to every job. An identity provider such as Keycloak, Okta or Google issues one to every user. A [Datum ALB](https://www.datum.net/docs/alb/overview) checks those tokens before a request reaches your service:

- deploy endpoints need no API keys;
- internal tools need no login proxy;
- your apps read who the caller is from headers they can trust.

![Three rows. Deploy from CI: without the ALB, an API key in repository secrets, rotation, key check code, and a key that works from any branch; with the ALB, a 5-minute token from the CI system, a rule allowing only the main branch, and a hook that reads x-repo, x-ref and x-sha; measured: main 202, branch and pull request 403. Sign-in for an internal tool: without, oauth2-proxy per tool with its secrets, or a shared basic-auth password; with, the ALB sends users to Keycloak to sign in, a rule allows group staff, and the tool reads X-WEBAUTH-USER; measured: alice in staff reaches Grafana as alice, bob in dev gets 403. Your own API: without, a JWT library, login and session code, and header handling; with, the ALB checks every request, claims arrive as headers, and routing can use claims; measured: forged headers replaced, plan=pro routed to origin B](assets/01-what-it-replaces.png)

## Terms

- **HTTPProxy**: the Datum resource that creates an ALB hostname and its routes ([docs](https://www.datum.net/docs/alb/httpproxy/overview)). Datum creates an HTTPRoute of the same name, and a SecurityPolicy attaches to that route.
- **SecurityPolicy**: the Envoy Gateway resource that adds sign-in and token checks to a route ([Datum ALB authentication](https://www.datum.net/docs/alb/authentication/overview)).
- **Identity provider (IdP), or issuer**: the system that signs tokens. In this lab: GitHub Actions, Forgejo Actions, Keycloak.
- **Token (JWT)**: a signed list of claims. Anyone with the issuer's public key can check that it is genuine. Nobody can change it without the private key.
- **Claim**: one field in a token, such as `sub` (who it is about), `aud` (who it is for) or `exp` (when it expires).
- **JWKS**: the issuer's public keys, published at a fixed URL.
- **OIDC login**: the browser flow that gets a person's tokens from the IdP. In this lab the Datum ALB starts it: it redirects the browser to Keycloak's sign-in page and receives the tokens back at its own `/oauth2/callback` address.

## What is inside a token

![Two panels of decoded claims. GitHub Actions job token from lab run 48925761479: iss token.actions.githubusercontent.com, aud deploy-hook, exp iat plus 300 s (checked by the ALB); sub repo owner and repo with IDs, ref refs/heads/main (used by the authorization rule); repository, ref, sha, actor (copied into x-repo, x-ref, x-sha, x-actor headers); event_name and runner_environment unused. Keycloak ID token for alice: iss the realm URL, aud oidc-lab-alb, exp iat plus 300 s (checked); groups staff (rule); preferred_username, email, name (copied into X-WEBAUTH-USER, X-WEBAUTH-EMAIL, X-WEBAUTH-NAME); sub, plan and email_verified unused](assets/03-token-anatomy.png)

The ALB does three things with claims. It **verifies** the signature, `iss`, `aud` and `exp`. It **allows or denies** on exact values such as `sub` or `groups`. It **copies** claims into request headers for the app.

## Deploy from CI with no stored key

![Animated sequence, eight steps, about 30 seconds per loop. Actors: CI job, GitHub, Datum ALB, deploy hook. 1 the job asks GitHub for a token for audience deploy-hook. 2 GitHub returns a signed token valid 5 minutes. 3 the job POSTs to the ALB with Authorization Bearer. 4 the ALB fetches GitHub's public keys. 5 the ALB checks signature, issuer, audience and expiry. 6 a rule requires the main branch. 7 the ALB writes x-repo, x-ref and x-sha from the token. 8 the hook receives the headers and returns 202](assets/10-ci-flow.gif)

*Still version: [10-ci-flow.png](assets/10-ci-flow.png).*

| Step | What happens | On the wire (lab run 48925761479) |
|---|---|---|
| 1 | The job asks GitHub for a token for the deploy hook. The workflow needs `permissions: id-token: write`. | `GET $ACTIONS_ID_TOKEN_REQUEST_URL&audience=deploy-hook` |
| 2 | GitHub signs a token with facts about this run. | `aud: deploy-hook`, `ref: refs/heads/main`, `exp = iat + 300 s` |
| 3 | The job calls the hook's hostname with the token. | `curl -X POST -H "Authorization: Bearer $TOKEN" https://<deploy-host>/` |
| 4 | The ALB fetches GitHub's public keys and caches them. | `https://token.actions.githubusercontent.com/.well-known/jwks` |
| 5 | The ALB checks signature, issuer, audience and expiry. | no token: `401 Jwt is missing`. Default audience: `403 Audiences in Jwt are not allowed` |
| 6 | A rule allows one exact `sub`: the main branch. | other branch, pull request: `403 RBAC: access denied` |
| 7 | The ALB writes `x-repo`, `x-ref`, `x-sha`, `x-actor` from the token and replaces any the caller sent. | caller sent `x-repo: someone/else`, hook got `<owner>/oidc-lab-gha` |
| 8 | The hook starts the deploy. | `202 {"deploying": "<owner>/oidc-lab-gha@aaa6806", "ref": "refs/heads/main"}` |

### Where each step is configured

![Four config files side by side, matching values marked with letters. deploy.yml: permissions id-token write; HOOK set to the deploy hostname (B); the token request with audience=deploy-hook (A); curl with Authorization Bearer. HTTPProxy oidc-lab-deploy: its name and hostname (B), backend networkService oidc-lab-hook (E). SecurityPolicy: targetRefs HTTPRoute oidc-lab-deploy (B), audiences deploy-hook (A), claimToHeaders repository, ref, sha to x-repo, x-ref, x-sha (D), the allowed sub for the main branch (C). hook.py: reads x-repo, x-ref, x-sha (D) and listens on [::]:8080 (E). Legend: A audience must match, steps 1 and 5; B hostname and route name, step 3; C sub, step 6; D header names, steps 7 and 8; E backend, step 8](assets/12-ci-config.png)

The workflow needs three settings: permission to request a token, the audience name, and the ALB hostname to call. GitHub holds no secret for the hook.

This replaces the hook's own API key, not Datum's credentials. A job that runs `datumctl` still signs in with a service account key ([GitHub Actions with datumctl](https://www.datum.net/docs/datumctl/cicd/github-actions)), and a hook that redeploys on Datum needs its own credential.

```yaml
# .github/workflows/deploy.yml (trimmed; the lab file also ran on branches and pull requests to record the 403s)
on:
  push: {branches: [main]}
env:
  HOOK: https://<deploy-host>/       # step 3: the Datum ALB hostname, not the workload's own URL; https only
jobs:
  deploy:
    runs-on: ubuntu-latest
    permissions:
      id-token: write                # step 1: only this job may request a token
      contents: read
    steps:
      - run: |
          # steps 1-2: ask GitHub for a token whose aud is "deploy-hook"
          TOKEN=$(curl -s -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \
            "$ACTIONS_ID_TOKEN_REQUEST_URL&audience=deploy-hook" | jq -r .value)
          # step 3: call the hook through the ALB
          curl -X POST -H "Authorization: Bearer $TOKEN" "$HOOK"
```

```yaml
# Datum: SecurityPolicy on the deploy hook's route (full file: manifests/securitypolicy-deploy.yaml)
# The rule below is the lab's starting point and is not enough on its own: see "Before you copy this" for the hardened rules
targetRefs:
- {group: gateway.networking.k8s.io, kind: HTTPRoute, name: oidc-lab-deploy}  # same name as the HTTPProxy
jwt:
  providers:
  - name: github
    issuer: https://token.actions.githubusercontent.com                         # step 5: who must have signed
    audiences: [deploy-hook]                                                    # step 5: must match the workflow
    remoteJWKS: {uri: https://token.actions.githubusercontent.com/.well-known/jwks}  # step 4
    claimToHeaders:                                                             # step 7
    - {claim: repository, header: x-repo}
    - {claim: ref, header: x-ref}
    - {claim: sha, header: x-sha}
    - {claim: actor, header: x-actor}
authorization:                                                                  # step 6
  defaultAction: Deny
  rules:
  - name: main-branch-only
    action: Allow
    principal:
      jwt:
        provider: github
        claims:
        - {name: sub, values: ["repo:<owner>@<owner-id>/oidc-lab-gha@<repo-id>:ref:refs/heads/main"]}
```

```python
# step 8: the deploy hook's entire identity handling (full file: assets/lab/scripts/deploy-hook/hook.py)
repo = self.headers.get("x-repo")
ref = self.headers.get("x-ref")
sha = self.headers.get("x-sha")
```

| Run | Token `sub` ends with | Hook response |
|---|---|---|
| push to `main` | `ref:refs/heads/main` | 202, deploy started |
| push to `main`, forged `x-repo`, `x-ref`, `x-sha` | `ref:refs/heads/main` | 202, real values used |
| push to a feature branch | `ref:refs/heads/oidc-lab-feature` | 403 `RBAC: access denied` |
| pull request | `pull_request` | 403 `RBAC: access denied` |
| any run, no token | none | 401 `Jwt is missing` |
| any run, default audience | none (wrong `aud`) | 403 `Audiences in Jwt are not allowed` |

*Full output: [10-deploy-hook-github.txt](assets/lab/data/10-deploy-hook-github.txt). Workflow: [deploy.yml](assets/lab/scripts/github/deploy.yml).*

### Before you copy this: pin more than `sub`

The audience is not a secret. Any GitHub repository can request a token with `aud: deploy-hook`, and its signature is valid. The `authorization` rule is what keeps other repositories out. A policy with a `jwt` provider and no rule lets every GitHub Actions job through.

A rule on `sub` alone is weaker than it looks. GitHub leaves the branch out of `sub` in two cases ([GitHub OIDC reference](https://docs.github.com/en/actions/reference/security/oidc)):

- A job that names an `environment` gets `…:environment:<name>`, even when a pull request or a feature branch runs it.
- A `pull_request_target` job runs with the base branch's ref, so its `sub` ends in `ref:refs/heads/main`. A pull request from a fork can trigger it.

The lab sent tokens shaped like these to one ALB hostname, first with a `sub`-only rule, then with extra claims in the rule:

| Job that requested the token | `sub`-only rule | `sub` + `ref`, or `sub` + `job_workflow_ref` + `event_name` |
|---|---|---|
| deploy workflow, push to `main` | 200 | 200 |
| job on `main` with `environment: pro` | 200 | 200 |
| pull request job that adds `environment: pro` | 200 | 403 |
| feature-branch job that adds `environment: pro` | 200 | 403 |
| another workflow on `pull_request_target` | 200 | 403 |
| the deploy workflow on `pull_request_target` | 200 | 403 |

All claims in one rule must match. The lab measured two rules together:

```yaml
# full file: manifests/securitypolicy-deploy-hardened.yaml
- name: deploy-workflow-on-main
  action: Allow
  principal:
    jwt:
      provider: github
      claims:
      - {name: sub, values: ["repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main"]}
      - {name: job_workflow_ref, values: ["<owner>/<repo>/.github/workflows/deploy.yml@refs/heads/main"]}
      - {name: event_name, values: [push, workflow_dispatch]}
# only if the deploy job declares `environment: pro`: that sub has no branch, so pin it in its own rule
- name: env-pro-from-main
  action: Allow
  principal:
    jwt:
      provider: github
      claims:
      - {name: sub, values: ["repo:<owner>@<owner-id>/<repo>@<repo-id>:environment:pro"]}
      - {name: ref, values: [refs/heads/main]}
```

On the GitHub side:

- Protect `main`. Anyone who can push to it can deploy.
- Limit each environment's deployment branches to `main`, and add required reviewers for production.
- Grant `id-token: write` only to the deploy job.
- Call the ALB with `https://` only. It also answers plain HTTP, and a token sent there crosses the network unencrypted. A [redirect to HTTPS](https://www.datum.net/docs/alb/httpproxy/https-redirect) comes too late for a token already sent.

*Full output: [20-claim-and-rules.txt](assets/lab/data/20-claim-and-rules.txt). The lab minted these tokens with its own key; the claim values copy real GitHub tokens from [03-github-run.txt](assets/lab/data/03-github-run.txt).*

## Connecting the ALB to an identity provider

The CI section needs only the issuer's public keys. A browser sign-in needs more: the ALB has to be registered at the IdP as a client, and it has to know the IdP's sign-in, token and key addresses. The policy names only the issuer URL. Datum looks up the rest from the issuer's discovery document.

The lab recorded this first binding from the IdP's side. Keycloak ran behind Caddy, and every request reaching it was logged with its source address and user agent. Timings count from `datumctl apply` of the SecurityPolicy.

![Animated sequence, twelve steps, about 45 seconds per loop. Actors: you, browser, Datum ALB, Keycloak. You, once: 1 create the HTTPProxy and read its hostname. 2 register the ALB as a client in Keycloak with the redirect URI on that hostname. 3 Keycloak returns a client secret. 4 apply the Secret and the SecurityPolicy, which names only the issuer. Datum binds: 5 every edge location fetches the discovery document, t+1 to t+3 s. 6 the document lists the authorization, token and key endpoints. 7 the policy is Accepted at t+7 s and enforced at t+18 s. First sign-in: 8 the browser is redirected and signs in on Keycloak. 9 the location serving the browser posts the code and client secret to the token endpoint. 10 the same location fetches the keys for the first time. 11 the app receives x-webauth-user alice. After: discovery is re-read in bursts, keys are fetched again only after a policy change](assets/14-binding-flow.gif)

*Still version: [14-binding-flow.png](assets/14-binding-flow.png).*

The eleven steps, with what Keycloak logged at each, are in the reference: [5.1 First binding, seen from the IdP](short-oidc-alb-reference.md#51-first-binding-seen-from-the-idp). In short: Datum's edge fetches the issuer's discovery document, the policy is Accepted about 7 s after apply and enforced about 18 s after, and the first sign-in makes the serving location trade the code for tokens and fetch the keys.

Over 16 minutes Keycloak received 296 discovery requests from 9 Datum addresses, in bursts with no fixed interval. Keys were fetched only by the location checking a token, and again after the policy changed.

This sets three requirements for the IdP:

- **Datum must reach it, not only your users.** Discovery, token and key requests come from [Datum edge locations](https://www.datum.net/docs/locations). The lab saw 9 addresses in one test, so an IP allowlist on the IdP is fragile.
- **The discovery URL must answer when you apply the policy.** If it does not, the policy stays Invalid, even after the IdP comes up. Only a spec change makes Datum try again ([15-policy-invalid.txt](assets/lab/data/15-policy-invalid.txt)).
- **The client ID, secret and redirect URI must match exactly.** Each mismatch fails at a different step:

| Mistake at first binding | What the user sees | Where to look |
|---|---|---|
| IdP unreachable when the policy is applied | `401` on every request, no redirect | policy status `Invalid` |
| Redirect URI not registered in the IdP | Keycloak page: `Invalid parameter: redirect_uri` | IdP client settings |
| Wrong client secret in the Datum Secret | `401 OAuth flow failed.` at `/oauth2/callback`, after a successful password entry | IdP log: `POST .../token` `401` |
| IdP keys served from a Datum ALB hostname (seen with Forgejo) | `401 Jwks remote fetch is failed` | `localJWKS` worked (see the Forgejo section) |

A changed Secret took effect at the edge within about 60 s, with no change to the policy.

Datum's [ALB authentication docs](https://www.datum.net/docs/alb/authentication/overview) ask for the label `networking.datumapis.com/gateway-sync: "true"` on the Secret. Add it ([secret-example.yaml](assets/lab/manifests/secret-example.yaml)). The lab's Secrets had no label and sign-in still worked (2026-12-12), so we cannot say where the label matters.

*Full log: [19-first-binding.txt](assets/lab/data/19-first-binding.txt). Manifests: [httpproxy-bind.yaml](assets/lab/manifests/httpproxy-bind.yaml), [securitypolicy-bind.yaml](assets/lab/manifests/securitypolicy-bind.yaml).*

## Sign-in for an internal tool

Grafana ran in auth proxy mode: it has no login form, OAuth settings or client secret, and signs in whichever user the `X-WEBAUTH-USER` header names. The sign-in happens in front of Grafana. When a browser without a session reaches Grafana's ALB hostname, the Datum ALB redirects it to Keycloak (on a Google Cloud VM in this lab). After the user signs in there, the ALB exchanges the returned code with Keycloak for the user's tokens and keeps them in browser cookies. On every request it then checks the ID token and writes the username into `X-WEBAUTH-USER` before forwarding to Grafana.

![Animated sequence, twelve steps, about 40 seconds per loop. Actors: browser, Datum ALB, Keycloak, Grafana. Once per session: 1 GET without a cookie. 2 302 to Keycloak with a PKCE challenge. 3 the user signs in on Keycloak. 4 Keycloak redirects back with a one-time code. 5 the browser delivers the code to the ALB callback. 6 the ALB sends code, client secret and verifier to Keycloak. 7 Keycloak returns ID, access and refresh tokens. 8 the ALB sets encrypted HttpOnly cookies and redirects to /. Every request: 9 GET with cookies. 10 the ALB checks the ID token and the staff group rule. 11 the ALB sends the request to Grafana with X-WEBAUTH-USER alice. 12 Grafana responds, signed in as alice](assets/11-browser-flow.gif)

*Still version: [11-browser-flow.png](assets/11-browser-flow.png).*

The twelve steps, with the wire values from the lab capture, are in the reference: [5. Recipe: Grafana behind the ALB sign-in](short-oidc-alb-reference.md#5-recipe-grafana-behind-the-alb-sign-in). Alice is redirected to Keycloak, signs in there, and the ALB trades the code for tokens, sets cookies, and from then on checks the ID token and the `staff` rule on every request and writes `X-WEBAUTH-USER` for Grafana.

![Left, Grafana's profile page for alice: name Alice Lab, email and username alice, each marked Synced via Auth Proxy. Right, three cards. alice in group staff: 200, Grafana as alice. alice sending a forged X-WEBAUTH-USER admin header: header replaced, /api/user still alice. bob in group dev: 403 RBAC access denied, Grafana never saw the request](assets/05-grafana-results.png)

### Where each step is configured

![Three config sources side by side, matching values marked with letters. Keycloak realm lab, client oidc-lab-alb: accessTokenLifespan 300 and ssoSessionIdleTimeout 1800 (F), clientId oidc-lab-alb (A), secret (C), redirectUris with the ALB callback URL (B), and a group membership mapper with claim name groups and full.path false (D). Datum Secret and SecurityPolicy: client-secret (C), clientID oidc-lab-alb (A), clientSecret reference (C), redirectURL (B), jwt audiences oidc-lab-alb (A), claimToHeaders preferred_username to x-webauth-user (E), and a rule on groups staff (D). Grafana environment: GF_AUTH_PROXY_HEADER_NAME X-WEBAUTH-USER (E). Legend: A client ID, step 2, and the ID token's aud; B redirect URI, step 4; C client secret, step 6; D groups, step 10; E header name, step 11; F lifetimes, cookie Max-Age 300 and 1800 s, step 8](assets/13-browser-config.png)

Three systems hold matching values. The client ID, redirect URI and client secret must agree between Keycloak and Datum, and the header name between Datum and Grafana.

```jsonc
// Keycloak: realm "lab", client "oidc-lab-alb" (full builder: assets/lab/scripts/keycloak/build_realm.py)
{
  "accessTokenLifespan": 300,                 // step 8: token cookies last 300 s; also the revocation window
  "clients": [{
    "clientId": "oidc-lab-alb",               // step 2: sent by the ALB; becomes the ID token's aud
    "publicClient": false,
    "secret": "<client secret>",              // step 6: same value as the Datum Secret
    "standardFlowEnabled": true,              // authorization code flow
    "redirectUris": ["https://<tools-host>/oauth2/callback"],  // step 4: must equal redirectURL below
    "protocolMappers": [{
      "protocolMapper": "oidc-group-membership-mapper",
      "config": {"claim.name": "groups", "full.path": "false", "id.token.claim": "true"}  // step 10: "staff", not "/staff"
    }]
  }]
}
```

```yaml
# Datum: SecurityPolicy on Grafana's route (full file: manifests/securitypolicy-tools.yaml)
oidc:                                             # steps 1-8: redirect to Keycloak, trade the code for tokens, set cookies
  provider: {issuer: https://<idp-host>/realms/lab}
  clientID: oidc-lab-alb                          # step 2
  clientSecret: {name: oidc-lab-tools-secret}     # step 6: Secret key client-secret
  redirectURL: https://<tools-host>/oauth2/callback   # step 4
  cookieNames: {idToken: id-token}                # step 8: name the cookie the jwt provider reads
jwt:                                              # steps 10-11: check the ID token on every request
  providers:
  - name: kc
    issuer: https://<idp-host>/realms/lab
    audiences: [oidc-lab-alb]                     # the ID token's aud is the client ID
    remoteJWKS: {uri: https://<idp-host>/realms/lab/protocol/openid-connect/certs}
    extractFrom: {cookies: [id-token]}
    claimToHeaders:                               # step 11
    - {claim: preferred_username, header: x-webauth-user}
    - {claim: email, header: x-webauth-email}
    - {claim: name, header: x-webauth-name}
authorization:                                    # step 10
  defaultAction: Deny
  rules:
  - name: staff-only
    action: Allow
    principal:
      jwt: {provider: kc, claims: [{name: groups, valueType: StringArray, values: [staff]}]}
```

```bash
# Grafana: auth proxy mode (full manifest: manifests/workload-grafana.yaml)
GF_AUTH_PROXY_ENABLED=true
GF_AUTH_PROXY_HEADER_NAME=X-WEBAUTH-USER     # step 11: the header the ALB writes
GF_AUTH_PROXY_HEADER_PROPERTY=username
GF_AUTH_PROXY_HEADERS="Email:X-WEBAUTH-EMAIL Name:X-WEBAUTH-NAME"   # step 11: the other headers the ALB writes
GF_AUTH_PROXY_AUTO_SIGN_UP=true              # step 12: first visit creates the Grafana user
GF_AUTH_DISABLE_LOGIN_FORM=true
```

Datum's guides set up the same `oidc` block with [Google](https://www.datum.net/docs/alb/authentication/oidc-google) and [Auth0](https://www.datum.net/docs/alb/authentication/oidc-auth0). The Auth0 guide warns about a `jwt` block next to `oidc`. The lab ran the pair without errors (Keycloak, Envoy Gateway), and the `jwt` provider is what makes the group rule and the identity headers possible. We did not test the Auth0 setup.

*Full output: [12-browser-login-chain.json](assets/lab/data/12-browser-login-chain.json), [13-grafana-sso.txt](assets/lab/data/13-grafana-sso.txt).*

## Lock the origin

The ALB protects only requests that pass through it. [`datumctl compute deploy --http-port`](https://www.datum.net/docs/compute/compute-and-alb) also publishes each workload on its own URL, and that URL has no SecurityPolicy.

![Two panels. Left, the workload's own URL: a request with X-WEBAUTH-USER admin and no sign-in opens Grafana's user administration as admin, and /api/user returns login admin with isGrafanaAdmin true; the deploy hook's own URL accepted a forged x-repo with no token and returned 202 deploying someone/else. Right, the ALB hostname: Grafana without a cookie redirects to Keycloak, alice with a forged admin header is still alice, and the deploy hook without a token gets 401. Fix: delete the HTTPProxy that compute deploy created; afterwards the workload URL gives no response and the ALB hostname is unchanged. A later deploy without --http-port did not publish it again](assets/06-origin-lockdown.png)

| Request | Workload's own URL | ALB hostname |
|---|---|---|
| Grafana, `X-WEBAUTH-USER: admin`, no sign-in | 200, `"login": "admin"`, `"isGrafanaAdmin": true` | 302 to Keycloak |
| Grafana, alice signed in, `X-WEBAUTH-USER: admin` | n/a | `"login": "alice"` |
| Deploy hook, forged `x-repo`, no token | 202 `"deploying": "someone/else@0000000"` | 401 `Jwt is missing` |
| After `datumctl delete httpproxy <workload>` | no response | unchanged |

```yaml
# Your route: the ALB hostname with the SecurityPolicy attached (manifests/httpproxy-tools.yaml)
apiVersion: networking.datumapis.com/v1alpha
kind: HTTPProxy
metadata: {name: oidc-lab-tools}     # the SecurityPolicy's targetRefs uses this name
spec:
  rules:
  - matches: [{path: {type: PathPrefix, value: /}}]
    backends:
    - networkService: {name: oidc-lab-grafana, port: http}   # the service compute deploy created
```

```bash
# --http-port creates the workload's service and an HTTPProxy of the same name: its own public URL
datumctl compute deploy oidc-lab-grafana --image=docker.io/grafana/grafana:12.0.2 --http-port=3000 ...
# remove that URL; the service stays, so your route keeps working
datumctl delete httpproxy oidc-lab-grafana
# later updates without --http-port do not publish it again ("Port 3000 has no Datum-managed URL")
datumctl compute deploy oidc-lab-grafana --image=docker.io/grafana/grafana:12.0.2 --location=us-east-1 --env GF_LOG_LEVEL=info
# untested: whether a flag-only redeploy keeps the GF_AUTH_PROXY_* variables. Redeploy from the saved workload.yaml to keep every setting:
datumctl compute deploy -f workload.yaml --yes
```

Datum's docs remove that URL with `datumctl compute deploy --no-http`. The lab deleted the HTTPProxy instead, and did not test `--no-http` with a second route on the same service. The docs also note that `datumctl delete workload` leaves the workload's URL in place ([Compute and ALB](https://www.datum.net/docs/compute/compute-and-alb)).

Grafana in auth proxy mode trusts `X-WEBAUTH-USER` from anything that can reach port 3000, not only the ALB, so another workload on the same Datum network could still sign in as admin after the public URL is deleted. Give Grafana a network that only the ALB shares, or set `GF_AUTH_PROXY_WHITELIST` where that is practical. The lab did not test in-network access.

*Full output: [11-origin-lockdown.txt](assets/lab/data/11-origin-lockdown.txt).*

## People and machines on one hostname

`passThroughAuthHeader: true` means a request that already carries `Authorization: Bearer` is checked as a JWT instead of being redirected to Keycloak. One SecurityPolicy then serves browsers and CI jobs.

![Three callers reach one Datum ALB hostname. A GitHub Actions job and a Forgejo Actions job send bearer tokens. A browser without a cookie is sent to Keycloak to sign in, then returns with a cookie. The ALB has one SecurityPolicy with an OIDC login and JWT providers for Keycloak, GitHub and Forgejo. Requests whose claims say pro or workflow_dispatch go to origin B; other valid tokens go to origin A](assets/02-overview.png)

```yaml
oidc:
  provider: {issuer: https://<idp-host>/realms/lab}
  clientID: oidc-lab-alb
  passThroughAuthHeader: true
jwt:
  providers:
  - {name: kc, extractFrom: {cookies: [id-token]}, ...}   # browser
  - {name: gha, ...}                                      # GitHub Actions
  - {name: fj, ...}                                       # Forgejo Actions
```

| Request to the one hostname | Result |
|---|---|
| no token | 302 to Keycloak |
| `Authorization: Bearer not.a.jwt` | 401 |
| Forgejo token, `workflow_dispatch` | 200, origin B |
| GitHub token, allowed branch | 200, origin A |
| browser, alice (`plan: pro`) | 200, origin B |
| browser, bob with forged `x-plan: pro` | 200, origin A, `x-plan: free` |

*Full output: [08-one-hostname.txt](assets/lab/data/08-one-hostname.txt). Policy: [securitypolicy-one-hostname.yaml](assets/lab/manifests/securitypolicy-one-hostname.yaml).*

## Self-hosted CI: Forgejo on Datum

Forgejo Actions issues job tokens the same way GitHub does, so self-hosted CI also gets deploys without a stored secret. Forgejo 15.0.13 ran as a Datum workload, so the URL where it publishes its signing keys was itself a Datum ALB hostname. The ALB protecting the hook could not fetch keys from that URL, although the same URL worked from a workstation. Pasting the keys into the policy (`localJWKS`) worked.

![Two panels. Left, remoteJWKS pointing at the Forgejo issuer: the Forgejo job gets 401 Jwks remote fetch is failed, while the same JWKS URL returns 200 from a workstation. Right, localJWKS with the keys inline: the job gets 200 from origin B, with x-fj-event workflow_dispatch and x-fj-repo labadmin/oidc-lab-forgejo written from the token](assets/04-remote-vs-local-jwks.png)

|  | GitHub Actions | Forgejo Actions 15 |
|---|---|---|
| Workflow setting | `permissions: id-token: write` | `enable-openid-connect: true` |
| Token lifetime | 300 s | 3600 s |
| Default audience | `https://github.com/<owner>` | `https://<instance>/<owner>` |
| `sub` | owner and repo with numeric IDs | owner and repo names |
| `environment` claim | yes | no |
| Remote JWKS from Datum | works | 401 with Forgejo served through a Datum ALB hostname |
| Runner | hosted | forgejo-runner v13.3.0 (v6.4.0 did not pass the token to the job) |

Forgejo's `sub` uses names, not IDs. A repository deleted and re-created under the same name, by anyone who can take that name, gets the same `sub`. GitHub's IDs prevent this. The lab runner used the `host` label, which runs every job, pull requests included, inside the runner's own container. On a shared instance, run jobs in per-job containers and keep pull request jobs off runners that can reach deploy targets.

*Full output: [05-forgejo-jwks.txt](assets/lab/data/05-forgejo-jwks.txt), [04-forgejo-run.txt](assets/lab/data/04-forgejo-run.txt).*

## Limits

![Three timelines in seconds after the token was issued. GitHub Actions token: 200 until exp at 300 s and still 200 at exp plus 55 s, 401 at exp plus 65 s. Browser login: the user was disabled in Keycloak at 26 s and still reached the origin until the 300 s token expired; the first check after that, at 312 s, was a 302 to sign-in. Forgejo Actions token: valid to 3600 s](assets/07-lifetimes.png)

- **Revocation waits for expiry.** A disabled user kept access until the 300 s token expired. The ALB accepted a GitHub token up to 55 s after `exp`. Keep token lifetimes short.
- **The workload's own URL bypasses the policy.** Delete it (see [Lock the origin](#lock-the-origin)).
- **Tokens can reach the origin.** `forwardAccessToken: true` sends the access token as a bearer token, and the `id-token` and `AccessToken` cookies reach the origin. The Grafana policy left `forwardAccessToken` off.
- **Login does not set headers by itself.** The `oidc` block has no claim-to-header setting. Routing or identity headers need a `jwt` provider that reads the `id-token` cookie.
- **Rules match exact values.** A `StringArray` rule matched one element of `groups`. Wildcards and booleans did not match.
- **Apply the policy after the IdP is reachable.** A policy applied while Keycloak was still starting stayed `Invalid`, and changing an annotation did not fix it. Changing the spec did ([15-policy-invalid.txt](assets/lab/data/15-policy-invalid.txt)).
- **A JWKS URL served through a Datum ALB hostname failed for the ALB** (one issuer: Forgejo). `localJWKS` worked, and rotating the keys then means editing the policy. We did not test a second Datum-hosted JWKS endpoint.
- **One SecurityPolicy per route.**
- **Plain HTTP is served.** A token sent to `http://` reached the policy and got 200 ([20-claim-and-rules.txt](assets/lab/data/20-claim-and-rules.txt)). Clients must use `https://`.

Datum's own list: [ALB limitations](https://www.datum.net/docs/alb/limitations-and-roadmap).

## How the ALB processes a request

Every Datum location runs the same [Envoy fleet](https://www.datum.net/docs/platform/envoy) and applies the policy in this order.

![Request path through the ALB, left to right. 1 a request arrives with a bearer token or a login cookie. 2 signature, issuer and audience are checked; failure returns 401, or 403 for a wrong audience. 3 routing headers sent by the client are dropped and written again from the token's claims. 4 the route is chosen again on the new headers. 5 an authorization rule checks exact claim values; failure returns 403 RBAC: access denied. 6 the request reaches origin A or origin B](assets/09-request-path.png)

| Step | Policy field | Failure |
|---|---|---|
| ② | `jwt.providers[].issuer`, `audiences`, `remoteJWKS` or `localJWKS` | 401, or 403 for a wrong audience |
| ③ | `claimToHeaders` (at most 5 per provider) | — |
| ④ | `recomputeRoute: true` (only when routing on a claim) | — |
| ⑤ | `authorization.rules`, exact values | 403 `RBAC: access denied` |

## Compared with

|  | Hostname-only load balancer | App + oauth2-proxy | Datum ALB |
|---|---|---|---|
| Browser login | in the app | in the proxy | in the ALB |
| Verify a CI token | in the app | in the proxy (`--skip-jwt-bearer-tokens`, `--extra-jwt-issuers`) | in the ALB |
| Allow or deny on a claim | in the app | in the proxy (email, group) | in the ALB |
| Choose the backend from a claim | in the app | in the app | in the ALB |
| Extra processes per app | none | one proxy | none |

Datum's [ALB as your HTTP proxy](https://www.datum.net/docs/guides/alb-as-httpd) guide covers replacing oauth2-proxy. Its example checks that a user signed in. In this lab, a `jwt` provider on the `id-token` cookie plus an `authorization` rule also checked who: bob got `403` above.

## Check an issuer before using it

- Can Datum edge addresses reach its discovery, token and JWKS URLs, not only your users?
- How long do its tokens live?
- Does `sub` survive a rename?
- Which claims does it issue, and can you add one (a group, a plan)?
- Can the caller set the audience?

## Lab architecture

![Lab architecture. Callers: a GitHub hosted runner, and a forgejo-runner and headless Chromium in Podman on a workstation. Datum, us-east-1: ALB hostnames deploy (JWT from GitHub), tools (OIDC and JWT from Keycloak), and ci and combined (JWT from GitHub and Forgejo, OIDC from Keycloak); workloads: a deploy hook in Python, Grafana 12 in auth proxy mode, two echo origins, and Forgejo 15.0.13. The forgejo-runner exchanges jobs and tokens with Forgejo. Keycloak 26.8.2 runs on a Google Cloud VM in us-central1; the browser signs in there and the ALB fetches its keys and exchanges codes there](assets/08-lab-architecture.png)
