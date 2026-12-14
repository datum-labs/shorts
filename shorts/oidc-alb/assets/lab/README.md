# Lab: rerun the OIDC short

Sources for [`short-oidc-alb.md`](../../short-oidc-alb.md): manifests, the CI and browser scripts, raw captures, and the scripts that draw the figures. Hostnames, account names and IDs are replaced with `<placeholders>`.

Prerequisites: a logged-in `datumctl`, a Datum project, Podman, a GitHub repository you can run Actions in, and for the browser test a Keycloak you can reach over HTTPS. Name every resource with a unique prefix and delete it afterwards.

| Step | Files |
|---|---|
| Two echo origins | `datumctl compute deploy <prefix>-echo-a --image=docker.io/mendhak/http-https-echo:latest --http-port=8080 ...` (same for `-echo-b`) |
| CI hostname | `manifests/httpproxy.yaml`, `manifests/securitypolicy-ci.yaml` |
| GitHub Actions caller | `scripts/github/call.yml` goes to `.github/workflows/call.yml` and `scripts/github/call.sh` to `.github/scripts/call.sh` on `main` of your repository (the workflow downloads the script from there at run time, so a missing file is a 404). Edit `GW_HOST` (the ALB hostname) and `CTRL_HOST` (origin A's own hostname, called directly as a control), and the `sub` values in the policy |
| Forgejo on Datum | `datumctl compute deploy <prefix>-forgejo --image=code.forgejo.org/forgejo/forgejo:15-rootless --http-port=3000` with `FORGEJO__server__ROOT_URL` set to its URL |
| Forgejo runner | `scripts/forgejo/runner.Containerfile` (forgejo-runner v13; v6.4.0 does not pass the token), label `host` (jobs run inside the runner container; lab only, see the note in `call.yml`) |
| Forgejo caller | `scripts/forgejo/call.yml` goes to `.forgejo/workflows/call.yml` and `call.sh` to `.forgejo/scripts/call.sh` on `main` of your Forgejo repository; edit `GW_HOST`, `CTRL_HOST` and the `<forgejo-host>` in the workflow. Paste the output of `https://<forgejo-host>/api/actions/.well-known/keys` into `localJWKS` |
| Keycloak realm | `scripts/keycloak/build_realm.py` (realm `lab`, client `oidc-lab-alb`, users alice `plan=pro`, bob `plan=free`) |
| One hostname | `manifests/httpproxy-one-hostname.yaml`, `manifests/securitypolicy-one-hostname.yaml`. Create the client-secret Secret (`manifests/secret-example.yaml`) before the SecurityPolicy |
| Browser | `scripts/browser/browser_run.py` in `mcr.microsoft.com/playwright/python:v1.49.0-jammy` |
| Deploy hook | ConfigMap from `scripts/deploy-hook/hook.py`, workload `python:3.13-alpine` with `command: [python3, -u, /app/hook.py]` and `--http-port=8080`. Binds to `::` because Datum networks are IPv6 |
| Deploy hook route | `manifests/httpproxy-deploy.yaml`, then `manifests/securitypolicy-deploy-hardened.yaml` (edit the `sub`, `job_workflow_ref` and, if you use environments, the environment rule). `securitypolicy-deploy.yaml` is the `sub`-only rule the lab started from; it lets pull_request_target and environment jobs through |
| Deploy hook caller | `scripts/github/deploy.yml`: push to `main`, push to a branch, and open a pull request |
| Grafana | `manifests/workload-grafana.yaml` (auth proxy mode; set your own admin password). Auth proxy mode trusts `X-WEBAUTH-USER` from anything that can reach port 3000: share its network only with the ALB, or set `GF_AUTH_PROXY_WHITELIST` where you can |
| Grafana route | Keycloak first, then `manifests/secret-example.yaml` (the client secret), `manifests/httpproxy-tools.yaml` and `manifests/securitypolicy-tools.yaml`. A policy applied before the IdP answers stays `Invalid` until its spec changes |
| Grafana browser run | `scripts/browser/grafana_run.py`. Set `locale='en-US'` on the browser context, or Grafana's frontend fails with `Incorrect locale information provided` |
| First binding (§5.1) | `manifests/httpproxy-bind.yaml` first, then a Keycloak client with its redirect URI, then `scripts/binding/bind.sh` (Secret + `manifests/securitypolicy-bind.yaml`, status and probe every 5 s). Put Caddy in front of Keycloak with `log { output stdout; format json }`; `scripts/binding/serial.py` reads it from the VM serial port and `scripts/binding/mk19.py` writes `data/19`. `scripts/binding/login.py` signs in once |
| Multi-claim rules (data/20) | `scripts/tools/mintjwt.py` to mint RS256 tokens with GitHub-shaped claims; an HTTPProxy to any test origin; `manifests/securitypolicy-deploy-hardened.yaml` with the issuer changed and `localJWKS` holding the minting key; curl each token until results settle. Then a `sub`-only rule for comparison |
| Origin lockdown | `datumctl delete httpproxy <workload>` for each workload that `compute deploy --http-port` published |

Figures (render containers: `docker.io/minlag/mermaid-cli:11.4.2`, and Debian with `python3-pil`, `ffmpeg`, `fonts-liberation`, `fonts-jetbrains-mono`):

| Figure | Source |
|---|---|
| 02, 08, 09 | `figures/*.mmd`: `mmdc -i X.mmd -o X.png -w 1000 -s 2 -b '#F6F5F1'` |
| 01, 03, 05, 06 | `python3 figures/build_identity.py ..` (from this folder) |
| 12, 13 | `python3 figures/build_config.py ..`. Lines copied from the manifests and scripts named on each figure |
| 04, 07 | `python3 figures/build_figs.py ..` |
| 14 (GIF and still) | `python3 figures/build_binding.py ..`. Step text from `data/19` |
| 10, 11 (GIF and still) | `python3 figures/build_flows.py ..`. Each step's text and wire values are in the script, copied from `data/10`, `12`, `13` and `14` |

`data/90-known-issue-503-uf.txt`: during the GitHub runs some requests to origin A failed with 503 and Envoy flag `UF` (upstream connection failure). They came from GitHub-hosted runners only; origin A answered from a workstation at the same time. Those calls are left out of `03-github-run.txt`.
