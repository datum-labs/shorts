---
title: "Technical reference: Repackaging Cisco NSO for Datum Compute"
author: Daniel Lotterman
date: Draft, Dec 2026
short file: https://github.com/datum-labs/shorts/blob/main/shorts/cisco-nso/short-cisco-nso.md
---

# Technical reference: Repackaging Cisco NSO for Datum Compute

Companion to the Short [Repackaging Cisco NSO for Datum Compute](short-cisco-nso.md). This file has the build steps, measurements, errors and limits.

Cisco and Cisco NSO are trademarks of Cisco Systems, Inc. This work is not affiliated with or endorsed by Cisco.

Tags:

| Tag | Meaning |
|---|---|
| **[V]** | Verified in the lab on 2026-12-11 and 2026-12-14 against a live Datum project. Transcripts in §16 |
| **[D]** | Datum docs (datum.net/docs, or the `datum-cloud/docs` repo for pages not yet on the site) |
| **[C]** | `datumctl` / plugin output (`--help`, `explain`, `get`) |
| **[N]** | Field note from earlier work (October 2026), not re-tested |
| **[?]** | Open (§17) |

Compute is in preview and the APIs are `v1alpha`. Re-check before relying on any of this. Versions at the time: `datumctl` v0.25.0, server `v1.37.2-milo.0.42.0`, `compute` plugin v0.12.11 [C]; NSO 6.7 free trial with NED `cisco-ios-cli-6.114.4`.

Contents

1. [What this is, and what it is not](#1-what-this-is-and-what-it-is-not)
2. [Prerequisites and licensing](#2-prerequisites-and-licensing)
3. [Build the image](#3-build-the-image)
4. [Local preflight](#4-local-preflight)
5. [Build, push, deploy](#5-build-push-deploy)
6. [The simulated device](#6-the-simulated-device)
7. [Register and sync a device](#7-register-and-sync-a-device)
8. [Drift: NSO as the monitor](#8-drift-nso-as-the-monitor)
9. [Near and far](#9-near-and-far)
10. [The WAF and RESTCONF](#10-the-waf-and-restconf)
11. [Restart and persistence](#11-restart-and-persistence)
12. [Logs and observability](#12-logs-and-observability)
13. [Reaching devices today](#13-reaching-devices-today)
14. [Datum Connect: in preview, not tested](#14-datum-connect-in-preview-not-tested)
15. [Gotchas and errors](#15-gotchas-and-errors)
16. [Experiments and transcripts](#16-experiments-and-transcripts)
17. [Limits and open questions](#17-limits-and-open-questions)
18. [Sources](#18-sources)
19. [Teardown and lab state](#19-teardown-and-lab-state)

---

## 1. What this is, and what it is not

**The question:** what does it take to repackage Cisco's NSO container image for Datum Compute, and does the result manage network devices on Datum's network?

**What the lab shows [V]:**

- NSO 6.7 runs on a `general-purpose` Instance behind an HTTPProxy, as a stock Cisco container image plus a thin overlay (§3).
- NSO manages a Cisco IOS device (NED `cisco-ios-cli-6.114.4`) that is another Workload on the same Datum network, reached by private DNS name over SSH on IPv6.
- NSO detects an out-of-band configuration change, shows the exact diff and re-syncs (§8).
- The same works to a device in another location (§9).

**What it is not:**

- **The device is simulated.** It is `ncs-netsim`, Cisco's device simulator shipped with NSO, reporting platform model `NETSIM`. It exercises the real NED and the real NSO workflow, not a real platform's quirks, live-status depth, or hardware behavior [V].
- **No physical or LAN-attached device was managed.** Datum Connect (§14) is in preview and was not tested: listing Connectors returned `Forbidden` for the lab account on 2026-12-11 [V].
- **Not a production design.** One NSO Instance, no HA, ephemeral database (§11), NSO's admin password as the only gate on a public URL (§15).
- **Not a performance test.** One NSO Instance managed three simulated devices across three locations. Nothing here says how many real devices fit on 1 vCPU / 2 GiB [?].

## 2. Prerequisites and licensing

- **Cisco software.** The image and NED come from Cisco's free-trial bundle `nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin` (about 864 MB, holds the OCI image, NED and add-on tarballs and signatures). It is Cisco proprietary: obtain it from Cisco under Cisco's terms (this work hosts and links nothing of Cisco's), keep every image built from it in a **private** registry, and never commit it, the NED or the image. [N]
- **Tools.** Rootless Podman, `curl`, `python3`, [`datumctl`](https://www.datum.net/docs/datumctl/install) with the `compute` plugin ([using plugins](https://www.datum.net/docs/datumctl/plugins/using-plugins)), a Datum project with Compute enabled ([enable Compute](https://www.datum.net/docs/compute/limits-and-quotas#enable-compute) [D]).
- **Disk.** About 6 GB free on a real filesystem. `prepare.sh` unpacks roughly 1.5 GB into a temp dir; on our host `/tmp` is a small tmpfs and the unpack failed with `Disk quota exceeded` and a `tar` failure until we set `TMPDIR` to a directory on disk (§15) [V].
- **A private registry** and a way for Datum to pull from it (§5).
- **Names.** Every resource here is prefixed `cnso-lab`. Use your own unique prefix.

## 3. Build the image

Files: [`assets/lab/`](assets/lab/README.md); the ordered run, with expected output at each step, is in [the lab README](assets/lab/README.md#run-it-in-order). `prepare.sh` does not run Cisco's installer script. It lists the bundle's archive, copies out the image archive, the IOS NED archive, their `.signature` files, `tailf.cer` and Cisco's verification program by exact name, and checks both archives with the command from Cisco's `README.signature` (`cisco_x509_verify_release.py3 -e tailf.cer -i FILE -s FILE.signature -v dgst --algo sha512`). Cisco's program verifies `tailf.cer` against Cisco's root and intermediate CA certificates (`crcam2.cer`, `innerspace.cer`, which it downloads from `www.cisco.com/security/pki/` and checks against SHA-256 hashes written in the program, or reads from `CISCO_CA_DIR`), then verifies the file's signature. If either check fails, `prepare.sh` stops before loading anything [V].

Not running the installer does not by itself prove the files are Cisco's; the signature check does. Earlier versions of `prepare.sh` skipped it.

```bash
cd shorts/cisco-nso/assets/lab
export TMPDIR=$HOME/.cache/nso-tmp && mkdir -p "$TMPDIR"       # a directory on real disk, see §2
./prepare.sh ~/nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin
# → "Successfully verified the signature of …" twice, "Loaded image: docker.io/library/cisco-nso-prod:6.7",
#   and ./packages/cisco-ios-cli-6.114/
podman build --format docker -t nso-local:6.7-lab -f Containerfile .
```

`--format docker` keeps the image's `HEALTHCHECK`. Expected: `Successfully tagged localhost/nso-local:6.7-lab`, image about 1.46 GB unpacked [V]. The build has 10 steps; the `prepare.sh` run with both signature checks and a no-cache build log are in `data/15-prepare-and-build.txt` [V].

**tar.** `prepare.sh` finds the members' exact names with `tar -t` and extracts by those names, so it does not depend on wildcard matching. An earlier version passed `nso-*…` patterns to `tar -x`; GNU tar 1.35 matched them only because Cisco's archive stores names without a `./` prefix, and failed with exit code 2 on an archive that has the prefix. Tested with GNU tar 1.35; bsdtar was not tested [V].

![Diagram of the repackaging. Cisco's bundle goes through prepare.sh into Cisco's image and the IOS NED. The Containerfile's layers sit on Cisco's unchanged layers, each tagged with the Datum limit it answers: ENV for plain HTTP and a 1 GiB heap (proxy, 2 GiB), RUN to patch ncs.conf, remove the sudo hook and chown (IPv6, no sudo, proxy), COPY of the NED (no persistent disk), the netsim start script and host key owners (device role). The image goes to a private registry and runs as the NSO Workload and the simulated device Workloads](assets/03-repackage-layers.png)

What the overlay changes, and why:

| Change | Why |
|---|---|
| `patch_ncs_conf.py` on `/defaults/ncs.conf`: local authentication on | Vendor default is PAM-only; `ADMIN_USERNAME`/`ADMIN_PASSWORD` do nothing without it [N][V] |
| Same patch: `0.0.0.0` → `::` | Datum Instances are IPv6-only ([IPv6 readiness](https://www.datum.net/docs/compute/troubleshooting#ipv6-readiness)). Listening on `::` is dual-stack inside the Instance [D][N] |
| Same patch: `webui/match-host-name=false` | The default rejects any `Host` other than `localhost` (HTTP 400), which breaks behind a proxy [N] |
| `NCS_WEBUI_TRANSPORT_TCP=true`, `-Xmx1g` | Plain HTTP on 8080 for the ALB to terminate TLS in front of; heap sized for 2 GiB (upstream default `-Xmx4G`) [N] |
| Remove `10-cron-logrotate.sh` | The post-start hook runs `sudo`, which fails under Datum's default `allowPrivilegeEscalation: false`, and `run-nso.sh` then exits [N][V][D]. Datum's docs describe this case for vendor images and prefer build-time fixes; setting `allowPrivilegeEscalation: true` is the alternative ([images that use sudo or setuid](https://www.datum.net/docs/compute/runtimes/general-compute#images-that-use-sudo-or-setuid)) |
| `chown -R nso:nso /nso/etc` | `run-nso.sh` normally does it via `sudo /take-ownership.sh`. Without a volume (Datum) NSO then cannot write its crypto keys and crashes in `confd_crypto` [N] |
| `COPY packages/` into `/nso/run/packages` | There is no volume on Datum to mount NEDs from. NSO loads packages from here [N] |
| `chown nso …/netsim/confd/etc/confd/ssh/ssh_host_*` | netsim's SSH host keys ship `root:0600`; netsim runs as `nso` (§6) [V] |
| `/netsim/run.sh` | Entrypoint for the device role (§6) |

The patched `ncs.conf` is byte-identical to the one the October overlay shipped (`diff` empty), and the rebuilt image boots to NSO `phase: 2` in 41 s with RESTCONF 200 / wrong password 401 [V].

**Baseline: Cisco's image under the same limits [V].** Cisco's unchanged image and the repackaged image were started side by side with the same flags: an IPv6-only Podman network (`podman network create --subnet fd42:6e73:6f::/64 cnso-v6only`), `--security-opt no-new-privileges`, `--memory 2g`, no volume, and the same `ADMIN_*` and `EXTRA_ARGS`. Cisco's image printed `sudo: The "no new privileges" flag is set`, then `Permission denied` on `/nso/etc/ncs.crypto_keys`, the SSH host key and `/nso/etc/ssl`, then crashed in `confd_crypto` (`function_clause`) and exited with code 19 after 14 s. The repackaged image reached `phase: 2` within 48 s, listened on `[::]:8080`, and from a second container on the IPv6-only network answered RESTCONF 200 (right password) and 401 (wrong password). This confirms the two October field notes on `sudo` and `/nso/etc` [N]. Transcript: `data/14-stock-vs-repackaged.txt`; figure `assets/04-stock-vs-repack.png`.

![Two panels. Left, Cisco's image, unchanged: sudo blocked, Permission denied on /nso/etc, crash in confd_crypto, exit 19 after 14 seconds. Right, the repackaged image: phase 2, listening on [::]:8080, RESTCONF 200 and 401 over IPv6](assets/04-stock-vs-repack.png)

## 4. Local preflight

Two containers on an IPv6-enabled Podman network reproduce Datum closely enough to catch most problems before a deploy [V]:

```bash
podman network create --ipv6 nsolab
podman run -d --name lab-dev --network nsolab --security-opt no-new-privileges --memory 512m \
  --entrypoint /netsim/run.sh nso-local:6.7-lab
podman run -d --name lab-nso --network nsolab --security-opt no-new-privileges --memory 2g \
  -e ADMIN_USERNAME=admin -e 'ADMIN_PASSWORD=$0$labpass' -e EXTRA_ARGS=--with-package-reload nso-local:6.7-lab
until podman exec lab-nso ncs_cmd -c get_phase | grep -q 'phase: 2'; do sleep 5; done   # ~40 s
```

Then run `scripts/add-device.sh` **inside** the NSO container: `podman exec -i lab-nso sh -s -- http://localhost:8080 admin:labpass ios0 "$(podman exec lab-nso getent ahostsv6 lab-dev | awk 'NR==1{print $1}')" < scripts/add-device.sh`. Result: connect, `sync-from` OK in 8 s [V].

Local preflight caveats:

- **Host port-forward fails.** NSO listens on `::` only; Podman's published port connects over IPv4 and the connection resets (`curl: (56) Connection reset by peer`). Test from inside the container, as above. This is a local artifact, not a Datum problem [V].
- **The 512 MiB device limit did not reproduce locally.** `--memory 512m` ran the simulated device fine; the same 512 MiB on Datum killed it (§6). Don't treat a passing local memory limit as proof [V][?].
- Use Podman's default `no-new-privileges` posture and **no volume**: a named volume hides the `/nso/etc` ownership problem through copy-up [N].

## 5. Build, push, deploy

**Push to a private registry** and pin by digest. For GHCR: create the package as private and verify (`gh api /user/packages/container/NAME --jq .visibility` must say `private`) [V].

```bash
podman tag localhost/nso-local:6.7-lab ghcr.io/YOUR-USER/datum-cnso:6.7-lab
podman push ghcr.io/YOUR-USER/datum-cnso:6.7-lab --digestfile digest.txt   # → sha256:…
```

**Pull secret.** A `kubernetes.io/dockerconfigjson` Secret referenced from `imagePullSecrets` works on `general-purpose` ([private registries](https://www.datum.net/docs/compute/configuration#use-images-from-a-private-registry)) [D][V]. Build it from a token **without echoing the token**: `scripts/pull_secret.py` reads the token from a file and prints the Secret only into a pipe.

```bash
python3 scripts/pull_secret.py ghcr.io YOUR-USER ~/.config/ghcr-read.token | datumctl apply -f -   # Secret registry-credentials
```

> **Warning: use a narrow token.** In the lab run the pull secret was created from a broad GitHub CLI token (scopes `repo`, `workflow`, `write:packages`, …). A pull secret only needs `read:packages`. Create a dedicated fine-scoped PAT for the Secret. The lab's pull secret was deleted on 2026-12-11, after the Instances had pulled the image, and the token it held is being revoked. A Datum Secret is readable by anyone with access to the project's Secrets [?].

**NSO admin password Secret:**

```bash
echo "NSO_ADMIN_PASSWORD=$(openssl rand -hex 16)" > .env        # gitignored
python3 scripts/datum_secret.py .env | datumctl apply -f -       # Secret datum-cnso-env, value "$0$<pw>"
PW=$(sed -n 's/^NSO_ADMIN_PASSWORD=//p' .env)                   # used by the commands below
```

`.env`, `packages/`, `digest.txt` and the filled-in manifests (`*.local.yaml`) are listed in `assets/lab/.gitignore`.

NSO reads a `$0$` prefix as "cleartext password" and is only applied on first start of an empty database [N].

**Deploy** (replace the image placeholder in the manifest first):

```bash
datumctl apply -f manifests/lab.yaml
datumctl compute workloads            # cnso-lab, cnso-lab-ios → Available 1/1
datumctl get httpproxy cnso-lab -o jsonpath='{.status.hostnames[0]}'    # the public hostname
```

![Timeline in seconds from datumctl apply: apply returned at 7.3, public URL assigned at 10.5, Workload Available at 16.6, NSO answering HTTPS 200 at 71.3, a device synced at 74.3](assets/06-time-to-ready.png)

Measured [V] (`data/13-apply-to-ready.json`, `scripts/time_to_ready.py`): a fresh copy of the NSO manifest under a new name (own Workload, NetworkService, HTTPProxy and policy), `apply` started at t = 0:

| Milestone | Seconds after `apply` started |
|---|---|
| `datumctl apply` returned | 7.3 |
| Workload listed | 9.1 |
| HTTPProxy hostname assigned | 10.5 |
| Workload Available 1/1 | 16.6 |
| First HTTPS 200 from NSO's RESTCONF | 71.3 |
| Device synced (the 3.0 s registration script, after the first 200) | about 74.3 |

Caveats: **one run**. The URL was polled about every second and the Workload about every three seconds. `datumctl` ran from a container, so each call includes container start-up and part of the 7.3 s may be that [?]. The container image had been pulled by earlier workloads, so this is probably not a first-ever pull and a first pull may add time; we did not isolate it [?]. Before NSO answered, `curl` got no HTTP answer at all; we did not see an intermediate 503 [V]. "Available" means containers are running, not that NSO is listening (§15): NSO needed about 55 s more after Available, in line with the 41 s to `phase: 2` seen locally. An earlier, untimed run showed `cnso-lab` Available by 52 s of age.

Manifest points that matter:

- `runtime.class: general-purpose`: set it explicitly. The default class is now `microvm` (§15) [D][C].
- `resources.instanceType: datumcloud-d1-standard-2` (hyphen, not slash) for both Workloads (§6, §15).
- `minReplicas: 1` for NSO and never scale it out: it keeps its database locally [N].
- The device Workload has **no** NetworkService or HTTPProxy: nothing is published, NSO reaches it inside the network.
- `ADMIN_PASSWORD` comes from `secretKeyRef`. `EXTRA_ARGS=--with-package-reload` loads the baked-in NED.

**Transient CLI error.** Right after creating the Secrets, `datumctl apply` and `get` failed once each with `We couldn't check whether this organization is ready yet.` and worked on retry about a minute later [V].

## 6. The simulated device

`ncs-netsim` ships in the NSO image (`/opt/ncs/current/bin/ncs-netsim`) and the NED carries a `netsim/` directory, so one image serves both roles. `netsim-run.sh` creates `NETSIM_DEVICES` (default 1) IOS devices named `ios0…`, then starts them. Ports: CLI over SSH **10022**, NETCONF over SSH **12022** [V].

Three things had to be fixed before it ran on Datum [V]:

1. **Host keys unreadable.** First start failed with `cp: cannot open '…/ssh_host_rsa_key' for reading: Permission denied` and `Failed to install`. The keys ship `root:0600`; fixed by `chown nso:nso` at build time.
2. **IPv4-only listeners.** netsim's `confd.conf` binds `0.0.0.0` for NETCONF and the CLI listens on any IPv4 address, so an IPv6-only Instance is unreachable. `netsim-run.sh` rewrites the NETCONF `<ip>` to `::` and adds `<ip>::</ip>` to the CLI SSH listener. Check: `/proc/net/tcp6` shows `00000000000000000000000000000000:2EF6` (12022) and `:2726` (10022) listening.
3. **Memory.** See below.

**Memory: the device needs the 2 GiB type [V].** On `datumcloud-d1-micro-1` (250m CPU, 512Mi) the device came up with both ports **closed** from NSO (`Connection refused`). `ncs-netsim start` reported `Daemon died status=137`, and the guest's kernel log showed the memory cgroup killing it:

```text
Memory cgroup out of memory: Killed process 551 (confd.smp) total-vm:2672396kB, anon-rss:514032kB, …
oom-kill:constraint=CONSTRAINT_MEMCG …
Memory cgroup out of memory: Killed process 605 (confd.smp) total-vm:2673124kB, anon-rss:512664kB, …
```

The guest reported `MemTotal` 681,848 kB and `SwapTotal` 0, so plain RAM was not the limit: the container's 512 MiB cgroup was (`CONSTRAINT_MEMCG`). Changing **one variable**, the instance type to `datumcloud-d1-standard-2`, both ports were open from NSO when the replacement Instance was about 70 s old. Transcripts: `data/01-micro-oom.txt`, `data/02-private-ports.txt`.

**Lab-only credentials.** netsim's login is `admin` / `admin` and its SSH host keys are the same well-known keys in every container (the ed25519 fingerprint `5b:d3:cd:77:…` was identical locally and on Datum). That is fine for a throwaway device with no public address, and wrong for anything else [V].

## 7. Register and sync a device

![Request path: a client calls the HTTPS URL (HTTPProxy and WAF), which forwards HTTP on 8080 to NSO. NSO resolves each device's private name to an IPv6 address and connects over SSH on 10022: 7 ms in us-east-1, 73 ms in us-west-1](assets/02-request-path.png)

`scripts/add-device.sh BASE_URL USER:PASS NAME ADDRESS [PORT]` does four RESTCONF calls: a `PATCH` adding an authgroup and the device (`device-type/cli`, NED id `cisco-ios-cli-6.114:cisco-ios-cli-6.114`, protocol `ssh`), then the actions `ssh/fetch-host-keys`, `connect` and `sync-from`.

```bash
H=$(datumctl get httpproxy cnso-lab -o jsonpath='{.status.hostnames[0]}')
DEV=$(datumctl get instances -l compute.datumapis.com/workload-name=cnso-lab-ios -o jsonpath='{.items[0].metadata.name}')
scripts/add-device.sh https://$H "admin:$PW" ios0 $DEV.instances.datum.internal     # $PW from §5
```

Expected [V]: `add: HTTP 204`, `fetch-host-keys` → `"result": "updated"` with fingerprints, `connect` → `"info": "(admin) Connected to ios0 - fd20:0:52:1:0:2:::10022"`, `sync-from` → `"result": true`.

- **Address field.** The device `address` is the private DNS name `<instance>.instances.datum.internal` (30 s TTL, resolves only inside the network [D]). Find the Instance name with `datumctl get instances`; the name has the pattern `<workload>-<placement>-<location>-<n>`. NSO shows the resolved address in `info` (`fd20:0:52:1:0:2::`, the Instance's `/96`).
- **Private path from NSO.** From inside the NSO Instance: `getent ahostsv6 NAME` resolves, and TCP 10022 and 12022 open [V] (`data/02-private-ports.txt`).
- **Timing.** The whole script took 3.6 s (first run), then 4.1 s (re-registration, east) and 3.5 s (west), measured with `time` over the public HTTPS URL; one run each [V]. NSO's own progress log records `sync-from` at 0.350 s and `check-sync` at 0.286 s for that device [V].
- **Through the WAF.** All of this passed through the HTTPProxy with the WAF in `Observe` mode [V]. See §10 for `Enforce`.
- **`datumctl compute exec` does not forward stdin** [V]. `exec … -- bash -s < script` runs with empty input and no error. Pass the script as an argument instead: `exec INSTANCE -- bash -c "$(cat script.sh)" _ ARGS`.
- **NETCONF NED, SNMP, other NEDs:** not tested (§17).

## 8. Drift: NSO as the monitor

`scripts/drift-demo.sh BASE_URL USER:PASS DEVICE DEVICE_INSTANCE` runs the loop in the short. The out-of-band change is made with `datumctl compute exec` on the *device* Instance, into netsim's IOS-style CLI: `enable`, `configure terminal`, `hostname core-sw-07`, `snmp-server community lab-ro RO`, `end` (use `ncs-netsim cli-i`; `cli-c` is the C-style CLI and rejects IOS syntax) [V].

Result [V] (`data/04-drift-demo.txt`; the animation in the short is a second, timestamped run, `data/12-drift-capture.json`, §16):

| Step | RESTCONF call | Result |
|---|---|---|
| baseline | `sync-from`, then `check-sync` | `in-sync` |
| out-of-band change | on the device, NSO not involved | none |
| detect | `check-sync` | `out-of-sync` (`got:`/`expected:` checksums) |
| explain | `compare-config` | diff: `- hostname ios0;` `+ hostname core-sw-07;` `+ community lab-ro { RO; }` |
| accept | `sync-from`, then `check-sync` | `in-sync` |

**`sync-from` accepts the change; it does not undo it.** `sync-from` copies the device's configuration into NSO, so after it the device keeps `hostname core-sw-07` and the SNMP community, and NSO's copy now matches. To undo a change, call `sync-to` instead: NSO pushes its copy to the device. A local run on one NSO and one netsim device shows both (`data/16-sync-from-vs-sync-to.txt`): after `sync-from` the community `lab-ro` stayed on the device; after a second change and `sync-to`, the new community `drift-rw` was gone and `lab-ro`, which NSO's copy now had, stayed [V]. On a real network, which of the two is right depends on whether the change on the device was wanted.

The diff above shows `- hostname ios0;` because an earlier run of the script's cleanup step had set that hostname; netsim starts with none. The cleanup step now runs `no hostname`.

**The baseline must not already contain the change.** The first attempt reported `in-sync` after the change. An earlier manual change had already been absorbed by the baseline `sync-from`, so the scripted change altered nothing. Resetting the device and re-running gave the sequence above. Any drift test needs a baseline that does not already contain the change [V].

**Tracing a call.** Each RESTCONF call has a `trace-id` in NSO's request, progress and response log lines. In the capture, NSO's log time for its first request landed 0.2 s after the client's own timestamp, and `check-sync`, `compare-config` and `sync-from` each logged `progress … ok` at 0.24 to 0.32 s [V].

`check-sync` compares checksums on demand; NSO does not poll devices by itself in this setup. A scheduled `check-sync`, NSO's commit queue and alarms, and the `observability-exporter` package in the bundle are the next step toward continuous monitoring and were not run [?].

## 9. Near and far

The original 2026-12-11 latency measurement used the same device image in two locations. NSO stays in `us-east-1` (Ashburn); one device in `us-east-1`, one in `us-west-1` (San Jose) as Workload `cnso-lab-ios-west` (`manifests/lab-remote.yaml`) [V].

| NSO → device | TCP connect samples (ms), 10 each | Median | Whole registration script |
|---|---|---|---|
| `us-east-1` | 8 7 7 34 7 7 7 7 56 7 | 7 ms | 4.1 s |
| `us-west-1` | 74 74 73 73 73 74 73 74 73 74 | 73 ms | 3.5 s |

![Dot plot of ten TCP connect times from NSO to each device. Same location: most samples at 7 ms, two at 34 and 56 ms, median 7 ms. us-west-1: all samples at 73 to 74 ms, median 73 ms](assets/05-near-and-far.png)

Method: `scripts/tcp-rtt.sh` run inside the NSO Instance with `bash` `/dev/tcp`, timed with `date +%s%N`, so each sample includes a small `bash` process cost. Data: `data/06-tcp-rtt.txt`, `data/07-add-device-east-vs-west.txt`.

- The registration script did not slow down with the extra 66 ms in these single runs, and its two timings differ by less than the noise between runs of the same device (3.6 s and 4.1 s) [V]. It says nothing about large syncs or many devices [?].
- **Placement.** The `Location` API lists 17 locations, but a Workload only accepts `us-central-1`, `us-east-1` and `us-west-1` for Compute: `Unsupported value: "de-1": supported values: "us-central-1", "us-east-1", "us-west-1"` [V][D].
- Instances in one network reach each other across locations on any port, and keep their addresses when Datum replaces them [D]. Cross-region traffic is priced at $0.03/GB and same-region internal traffic is free (see [pricing](https://www.datum.net/pricing)) [D].

### Three-device capture (2026-12-14)

Added `cnso-lab-ios-central` in `us-central-1` (Dallas–Fort Worth) from `manifests/lab-central.yaml`, using the same pinned image and `datumcloud-d1-standard-2` size. The existing NSO controller in `us-east-1` fetched its SSH host keys, connected to it as `ioscentral`, and ran `sync-from`. All three device Workloads had one ready replica, and NSO returned `in-sync` for `ios0`, `ioscentral`, and `ioswest` [V].

Registration output: [`18-central-registration.json`](assets/lab/data/18-central-registration.json). Inventory, image digests, locations, and per-device check-sync responses: [`18-three-devices.json`](assets/lab/data/18-three-devices.json), captured by `scripts/capture_devices.py`. The map uses this capture. No central-region TCP latency measurement was taken; the table above remains the earlier east/west experiment. Checks run on demand; no scheduled monitoring was configured.

## 10. The WAF and RESTCONF

The manifest attaches a `TrafficProtectionPolicy` (OWASP Core Rule Set, paranoia level 1, inbound threshold 5) to the HTTPProxy's Gateway. `Observe` logs and blocks nothing; `Enforce` blocks. All results below are from the same hostname and the same requests [V].

**Observe mode.** Four hostile requests (XSS and SQL injection in the query string, path traversal, a shell metacharacter) all reached NSO and got NSO's own answers: 400, 400, 404, 400 (`data/08-waf-observe.txt`). Nothing flagged them in any log we could reach: the only log stream for the project was `otel_envoy_accesslog` and a text search of two hours of logs for `waf`, `coraza`, `owasp`, `crs`, `rule` and `949110` matched nothing [V]. **We could not find where Observe-mode rule hits are reported**, so "check Observe logs before Enforce" has no place to look in this project today [?].

**Enforce mode** (`data/09-waf-enforce.txt`, `data/10-waf-content-type.txt`):

| Request | Result |
|---|---|
| XSS, SQLi, shell metacharacter in the query; XSS + SQLi in a JSON body | **403** (blocked) |
| `GET …/version`, `GET …/device` with `Accept: application/yang-data+json` | 200 |
| Any request with `Content-Type: application/yang-data+json` or `…+xml`: add device, `check-sync`, `sync-from`, live-status, config push | **403** (blocked) |
| The same `check-sync` POST with **no** `Content-Type` | 200 |
| The same POST with `Content-Type: application/json` or `application/xml` | 415 from NSO (passes the WAF, NSO rejects the type) |
| `POST /jsonrpc` `login` with `Content-Type: application/json` | 200 (`data/11-waf-jsonrpc.txt`) |

**Finding:** under the default rule set, `Enforce` blocks every RESTCONF request that carries a `yang-data` media type, including a `check-sync` with an empty body, so the legitimate NSO write path is blocked with a 403 while hostile payloads in the same position are also blocked. The same request without a `Content-Type` passes, and `application/json` passes the WAF but not NSO. The blocking depends on the media type, not on the payload [V]. That matches the CRS "request content type is not allowed by policy" rule, but no rule ID was visible to us, so that identification is an inference [?].

Options:

1. **Keep `Observe`** and treat NSO's own authentication as the gate (what the lab ran).
2. **Use NSO's JSON-RPC** (`/jsonrpc`, `application/json`) for operations through the proxy. Only `login` was tested; the rest of the API is not verified through the WAF [?].
3. **Run mutating RESTCONF from inside the network**, for example `datumctl compute exec` on an Instance, and expose only reads through the proxy.
4. Tune the rule set (allowing the RESTCONF media types) if Datum exposes that for `TrafficProtectionPolicy` [?].

**Enforce takes time to take effect.** `datumctl get tpp` reported `Policy generation 2 programmed on edges` immediately after the change, and the first round of tests still returned 400 for the hostile requests (NSO's answer, not the WAF's). A second round a few minutes later returned 403. We did not measure the delay and did not keep a transcript of the first round [V][?]. After the tests the policy was set back to `Observe` and re-checked (`spec.mode`).

**One unexplained 400.** In `Enforce`, `GET …/device?fields=name` with no `Accept` header returned 400 and with `Accept: application/yang-data+json` returned 200. It is not a 403, so it is probably NSO, not the WAF; we did not isolate it [?].

## 11. Restart and persistence

`datumctl compute restart cnso-lab` is a rolling restart. Before: `GET …/devices/device?fields=name` returned `ios0`. After: **HTTP 204, an empty list**. The registered device was gone [V] (`data/05-restart-cdb-lost.txt`).

- NSO's database (`/nso`, the CDB) is on the Instance's ephemeral disk. Persistent disks do not exist: the `disk` volume type is rejected, and files written at runtime are lost when Datum replaces an Instance [D].
- Rollouts replace Instances one at a time per location, with no surge, so there is a gap and no second NSO to take over [D].
- **How long NSO took to answer again was not measured.** The wait loop in the lab matched on a non-empty body and never matched the empty 204 [V].
- Ways to cope, none run here [?]: rebuild config at start from git/CI through the same RESTCONF calls; `sync-from` to re-learn device config (restores device state, not NSO-only service data); `ncs-backup` to an object store (Datum has no object storage yet, enhancement [#837](https://github.com/datum-cloud/enhancements/issues/837)).
- `ADMIN_PASSWORD` is applied only to an empty database; after a replacement the database is empty again, so it is applied again [N].

## 12. Logs and observability

- **NSO's own logs flow to Datum.** `datumctl plugin install telemetry`, then `datumctl telemetry logs '{datum_workload_name="cnso-lab"}' --since 30m --limit 15`. The lines are NSO's audit and progress logs with trace IDs, for example `audit user: admin/135 RESTCONF: response with http: … sync-from 200 duration 365663 us trace-id=…` and `ncs progress … check-sync: ok (0.286 s)`, so a RESTCONF call can be followed from request to device action [V].
- **Gateway access logs** carry method, path, response code, `upstream_host` (the NSO Instance's private address) and `x_forwarded_for`: `{authority="<proxy host>"}`, label `log_name="otel_envoy_accesslog"` [V]. Labels for filtering include `datum_workload_name`, `response_code`, `path`, `method` (`datumctl telemetry labels`) [V].
- **No WAF event stream** was visible (§10) [V][?].
- A container that exits too fast to `exec` into can still be debugged from these logs [N].

## 13. Reaching devices today

Facts that decide which devices NSO can reach today [D] unless tagged:

| Path | Works for | Limits |
|---|---|---|
| Private network (this lab) | Other Datum Workloads in the same network | One network interface per Instance. Datum assigns all addresses (`/48` per network, `/64` per location, `/96` per Instance). MTU 1440 |
| Internet egress | Public devices with an IPv6 address or a DNS name | Source address is shared NAT66 and **unpublished**: devices **cannot allowlist NSO's source IP** |
| Internet egress to IPv4-only devices | Only **by hostname** (DNS64 + NAT64). An IPv4 literal fails with "network is unreachable". Publish an `A` record for an IPv4-only device and use the name as NSO's `address` | Private RFC1918 addresses are not reachable |
| NLB (new, early access) | Inbound TCP/UDP to a Workload: device-initiated NETCONF call-home, SNMP traps, syslog | `us-central-1`, `us-east-1`, `us-west-1`; one port per listener; no firewall or ACLs; UDP payload over 1392 bytes is dropped; an Instance cannot reach an NLB address in its own location [D] |

- **Do not publish NETCONF (2022) or SSH CLI (2024) on an [NLB](https://www.datum.net/docs/nlb/overview).** It has no firewall, so NSO's own authentication would be the only protection on the open internet [D]. We did not deploy an NLB [?].
- **ALB response cap.** The ALB's default response limit is about 15 s (raisable to 1 h with a `BackendTrafficPolicy`). The lab's actions all finished in under a second, so this was **not exercised**; a long `sync-from` on a big device might hit it [D][?].
- **Outbound ICMP** works on the internet path [D].
- **Instance types:** `datumcloud-d1-standard-2` (1 vCPU / 2 GiB) and `datumcloud-d1-micro-1` (250m CPU / 512 MiB). NSO and the simulated device need `standard-2` (§6) [C][D].

## 14. Datum Connect: in preview, not tested

> **Not tested, and not a released feature for this use.** `datumctl get connectors` and `get connectgateways` returned `Forbidden` for the lab account on 2026-12-11 [V]. Nothing in this section was run.

- Datum Connect is in preview. Reaching devices on a LAN through a Connector is a direction for Connect, not a feature in a published release: the Connect repo's README says the latest published preview (v1.0.0-preview.34, 2026-11-21) ships the earlier daemon, and the customer roadmap lists Connector attachment as planned ([roadmap](https://www.datum.net/docs/platform)) [D].
- The `Connector`, `ConnectorClass`, `ConnectGateway` and `ConnectorAdvertisement` kinds exist in the project's API (`datumctl api-resources`) [C][V]. Their presence does not mean the LAN path is available.
- This Short does not describe how NSO would address a LAN device through Connect, because that behavior is not released. Re-test against a published release before writing about it.

## 15. Gotchas and errors

**What changed since our October deployment [V][D]:**

| Then (Oct 2026) | Now (Dec 2026) |
|---|---|
| `instanceType: datumcloud/d1-standard-2` | The API now lists `datumcloud-d1-micro-1` and `datumcloud-d1-standard-2` (hyphen). The docs still show only `datumcloud/d1-standard-2` (read 2026-12-11). The slash form was **accepted on create for `standard-2`** (and stayed stored that way) and **rejected for `micro-1`** with `Unsupported value … supported values: "datumcloud-d1-micro-1", "datumcloud-d1-standard-2"`. Use the hyphen everywhere |
| `unikernel` was the fast class | Renamed `microvm` and now the **default** runtime class. Always set `class: general-purpose` for NSO. `unikernel` still exists, not default |
| HTTP(S) only ingress | Network Load Balancer (TCP/UDP) in early access (§13) |
| No Datum Connect | Datum Connect is in preview; API kinds exist (§14), access was `Forbidden` for the lab account |
| `datumctl` v0.2x | v0.25.0; `datumctl telemetry` plugin for logs |

**Errors and causes:**

| Symptom | Cause | Fix |
|---|---|---|
| `prepare.sh`: `tar: Exiting with failure status`, `Disk quota exceeded` | `mktemp -d` landed on a small tmpfs `/tmp` | `export TMPDIR` to a directory on disk |
| NSO crashes at start, `confd_crypto` function_clause [N][V] | `/nso/etc` root-owned and `sudo` blocked | `chown -R nso:nso /nso/etc` at build |
| `run-nso.sh` exits after start [N] | `10-cron-logrotate.sh` calls `sudo` | remove the hook |
| `curl: (56) Connection reset by peer` to a published local port | NSO listens on `::` only, Podman forwards over IPv4 | run curl inside the container, or use `[::1]` |
| netsim: `cp … ssh_host_rsa_key: Permission denied`, `Failed to install`, `./start.sh: No such file` | host keys `root:0600` | chown at build |
| Device ports closed, `Daemon died status=137` | cgroup OOM on 512 Mi | `standard-2` for the device |
| `datumctl compute exec … -- bash -s < file` does nothing | `exec` does not forward stdin | pass the script as an argument |
| `datumctl … We couldn't check whether this organization is ready yet` | transient | retry after about a minute |
| `Unsupported value: "de-1"` | placement location names are only `us-central-1`, `us-east-1`, `us-west-1` | use those |
| RESTCONF write returns 403 only through the proxy | WAF `Enforce` vs `yang-data` media types (§10) | §10 options |
| Empty device list after restart | ephemeral CDB (§11) | re-register |

**Other warnings:**

- **Public NSO, one gate.** The HTTPProxy publishes NSO's web UI and RESTCONF on the internet. The only authentication is NSO's admin password. Use a long random password, keep the WAF on, and consider whether the UI needs to be public at all. The lab ran with the WAF in `Observe`, which blocks nothing (§10) [V].
- **No health probes.** "Available" means the container is running ([Compute operations](https://www.datum.net/docs/compute/operations)). There is no readiness check for NSO; poll `get_phase` or RESTCONF [D].
- **One container per Instance, one network interface** [D]. NSO plus a database sidecar is not possible.
- **Single, 1 vCPU / 2 GiB instance for NSO** with `-Xmx1g`. NSO used about 1.3 GB RSS in the October test [N]. Sizing for many devices is untested [?].
- **netsim is not a real device** (§1). Behaviors that depend on real platforms (live-status depth, auth quirks, OS-specific CLI output) are unverified.
- **Cisco licensing.** The free trial has its own terms. Do not push the image to a public registry or publish it [N].
- **Secrets in the pull secret** (§5).
- **Compute billing starts 2027-02-01**; during the public beta it is free, and an Instance at 1 vCPU / 2 GiB is about $0.083/h (about $60/month, our arithmetic from the [pricing page](https://www.datum.net/pricing)) [D].

## 16. Experiments and transcripts

Original experiments on 2026-12-11; the three-device extension on 2026-12-14, in the same lab project, Workloads in `us-east-1` unless stated. Files are in [`assets/lab/data/`](assets/lab/data/).

| # | Question | Result | Data |
|---|---|---|---|
| 1 | Does the rebuilt image boot NSO? | `phase: 2` in 41 s, RESTCONF 200, wrong password 401 | terminal only |
| 2 | Local two-container run | `connect`, `sync-from` OK, 8 s | terminal only |
| 3 | Device on `d1-micro-1` | cgroup OOM kill of `confd.smp`, ports closed | `01-micro-oom.txt` |
| 4 | Same device on `d1-standard-2` | ports 10022, 12022 open via private DNS | `02-private-ports.txt` |
| 5 | Register on Datum via public HTTPS | all four calls OK, 3.6 s | `03-add-device-on-datum.txt` |
| 6 | Out-of-band change | `out-of-sync`, exact diff, back to `in-sync` | `04-drift-demo.txt` |
| 7 | NSO restart | device list empty (HTTP 204) | `05-restart-cdb-lost.txt` |
| 8 | Same-location vs `us-west-1` | median 7 ms vs 73 ms (n=10 each) | `06-tcp-rtt.txt`, `07-add-device-east-vs-west.txt` |
| 9 | WAF `Observe`, hostile requests | all reach NSO (400, 400, 404, 400) | `08-waf-observe.txt` |
| 10 | WAF `Enforce`, hostile vs legitimate | hostile 403; `yang-data` writes 403 | `09-waf-enforce.txt` |
| 11 | Content-type isolation | blocked by media type, not payload | `10-waf-content-type.txt` |
| 12 | JSON-RPC under `Enforce` | `login` 200 | `11-waf-jsonrpc.txt` |
| 13 | Timestamped drift run for the animation | 8 steps, about 10 s of API calls, 85 NSO log lines in the window; the device step took 7.5 s because of `datumctl compute exec` | `12-drift-capture.json` |
| 14 | Cold start: apply to first 200 to device synced | 71.3 s to NSO answering, about 74 s to a synced device (one run) | `13-apply-to-ready.json` |
| 15 | Cisco's image vs the repackaged image, local, same limits | Cisco's: `sudo` blocked, `Permission denied`, exit 19 after 14 s. Ours: `phase: 2`, RESTCONF 200 / 401 over IPv6 | `14-stock-vs-repackaged.txt` |
| 16 | `prepare.sh` with Cisco's signature checks, and a no-cache build | both signatures verified, image loaded, NED unpacked, 10 build steps | `15-prepare-and-build.txt` |
| 17 | `sync-from` vs `sync-to`, local | `sync-from` keeps the device's change; `sync-to` removes it | `16-sync-from-vs-sync-to.txt` |
| 18 | The lab README's lookups, registration and drift steps, as written, on the live lab (including the first drift run on the `us-west-1` device) | all as expected | `17-runbook-check.txt` |

| 19 | One NSO controller, three regional devices (2026-12-14) | central registered; all three check-sync responses in-sync | `18-central-registration.json`, `18-three-devices.json` |

Figures: `assets/03-repackage.png` (the simple flow in the Short), `assets/03-repackage-layers.png` (§3) and `assets/04-stock-vs-repack.png` (§3) are drawn by `assets/lab/build_repack.py`; the text in 04 is copied from `data/14-stock-vs-repackaged.txt`. `assets/10-run-drift.gif` is built from `data/12-drift-capture.json` by `assets/lab/build_drift.py`, with waits trimmed. `assets/08-map-steps.gif` is drawn by `assets/lab/build_map.py` from a public-domain US states outline; its three in-sync states come from `data/18-three-devices.json` (§9). `assets/lab/build_figs.py` draws the dot plot (`data/06-tcp-rtt.txt`) and the timeline (`data/13-apply-to-ready.json`). `assets/02-request-path.png` is rendered from the Mermaid source in `assets/02-request-path.md`.

`assets/07-nso-ui-devices.png` is a real screenshot of NSO's web UI (Device management) taken through the public URL by `assets/lab/scripts/ui_screenshot.js` (Puppeteer in the mermaid-cli image; `HOST` and `NSO_PW` come from the environment). Notes: the login form is a custom-element page, so the script types into the auto-focused Username field and Tabs twice (the first Tab lands on the clear button) before the password; login occasionally needs a second attempt, which the script retries. The UI opens with a banner saying the NSO license has expired or is not sufficient for the setup; the script dismisses it before the screenshot, so the image doesn't show it. The image is cropped to the table (no header, hostname or login); the full page carries Cisco branding because it is Cisco's product.

Sample sizes: one run unless a table says n=10. Timings are wall-clock from the operator's machine to the public URL unless stated.

## 17. Limits and open questions

1. **Datum Connect.** Re-test against a published release that supports reaching LAN devices; nothing was run here.
2. **A real device.** Everything here is netsim. A real Cisco device, or a virtual one (CML, XRd, CSR), would test NED behavior, auth, and live-status.
3. **WAF.** Which CRS rule blocks the `yang-data` media types, where do Observe-mode hits go, and can the rule set be tuned? Does the rest of NSO's JSON-RPC pass `Enforce`?
4. **How long does `Enforce` take to apply** after `Programmed`?
5. **NSO restart time** on Datum after a rolling restart (the cold start is measured in §5, a restart is not), whether a first-ever image pull adds time, and how best to rebuild the database.
6. **Scale.** How many real devices fit in 1 vCPU / 2 GiB? Does a large `sync-from` hit the ALB's 15 s response cap? NSO's data model (`tailf-ncs-devices.yang` in the image) has `check-sync` on `/devices` (every device) and on each device group, with `suppress-positive-result` to return only out-of-sync devices; the lab ran only the per-device action, on three devices.
7. **Continuous monitoring.** Scheduled `check-sync`, alarms, commit queue, and the bundle's `observability-exporter` were not run.
8. **NLB.** Device-initiated NETCONF call-home, SNMP traps or syslog into NSO were not tried.
9. **Why the 512 MiB device limit passed locally** but not on Datum (swap and page-cache accounting are our guess).
10. **NSO source address.** Devices cannot allowlist NSO on the internet path (shared, unpublished NAT66 source).
11. **The unexplained 400** on a RESTCONF list GET without `Accept` in `Enforce`.
12. **MicroVM.** We did not try to run NSO as a `microvm`: the docs say the image must be packaged with `datumctl compute build`, everything it loads must be in the image, the root filesystem is held in memory against the 2 GiB, and a shell entrypoint needs a shell. An unpacked NSO image of 1.46 GB plus about 1.3 GB RSS would not fit [D][?].

## 18. Sources

Datum docs: [Compute overview](https://www.datum.net/docs/compute/overview) · [runtime classes](https://www.datum.net/docs/compute/runtimes/overview) · [general-purpose runtime](https://www.datum.net/docs/compute/runtimes/general-compute) · [MicroVM](https://github.com/datum-cloud/docs/blob/main/compute/runtimes/microvm.mdx) · [configuration, secrets and private registries](https://www.datum.net/docs/compute/configuration) · [limits and quotas](https://www.datum.net/docs/compute/limits-and-quotas) · [limitations and roadmap](https://www.datum.net/docs/compute/limitations-and-roadmap) · [private DNS](https://www.datum.net/docs/compute/private-dns) · [instance shell](https://www.datum.net/docs/compute/instance-shell) · [network traffic and egress](https://www.datum.net/docs/galactic-vpc/networks/traffic) · [addressing](https://www.datum.net/docs/galactic-vpc/networks/addressing) · [NLB overview](https://www.datum.net/docs/nlb/overview) · [NLB limits](https://www.datum.net/docs/nlb/limits-and-quotas) · [ALB request handling](https://www.datum.net/docs/alb/request-handling) · [DNS](https://www.datum.net/docs/domain-dns/dns) · [secrets](https://www.datum.net/docs/operations/secrets) · [changelog](https://www.datum.net/changelog).

More Datum docs: [IPv6 readiness](https://www.datum.net/docs/compute/troubleshooting#ipv6-readiness) · [images that use sudo or setuid](https://www.datum.net/docs/compute/runtimes/general-compute#images-that-use-sudo-or-setuid) · [Isolation](https://www.datum.net/docs/platform/isolation) · [Monitor Compute workloads](https://www.datum.net/docs/compute/observability) · [Compute and ALB](https://www.datum.net/docs/compute/compute-and-alb) · [Roll out traffic protection safely](https://www.datum.net/docs/alb/operations/traffic-protection) · [gVPC overview](https://www.datum.net/docs/galactic-vpc/overview) · [Install datumctl](https://www.datum.net/docs/datumctl/install).

Datum blog: [How debugging a 503 turned into an IPv6 crash course](https://www.datum.net/blog/ipv6-crash-course/) · [It's not magic, it's just IPv6](https://www.datum.net/blog/ipv6-datum-compute/) · [What came first, the computer or the network?](https://www.datum.net/blog/network-vs-compute/) · [Meet me in the Galactic VPC](https://www.datum.net/blog/galactic-vpc-backbone/).

Datum source: [datumctl](https://github.com/datum-cloud/datumctl) · [compute](https://github.com/datum-cloud/compute) · [galactic](https://github.com/datum-cloud/galactic) · [docs](https://github.com/datum-cloud/docs) · [kata-provider](https://github.com/datum-labs/kata-provider) (the `general-purpose` runtime class, built on Kata Containers).

Datum Connect: [README](https://github.com/datum-cloud/connect/blob/main/README.md) · [v1.0.0-preview.34](https://github.com/datum-cloud/connect/releases/tag/v1.0.0-preview.34).

Other Shorts: [Same docker run, three regions](https://github.com/datum-labs/shorts/blob/main/shorts/datumctl-podman-docker/short-datumctl-podman-docker.md) (build, push and deploy an image with `datumctl compute`) · [Four ways to join Datum Compute to Istio Service Meshes](https://github.com/datum-labs/shorts/blob/main/shorts/istio/short-istio.md).

Cisco: NSO 6.7 free-trial bundle and install guide (Cisco-supplied, not linked or redistributed here).

## 19. Teardown and lab state

Teardown (also in [`assets/lab/README.md`](assets/lab/README.md)):

```bash
for w in cnso-lab cnso-lab-ios cnso-lab-ios-west cnso-lab-ios-central; do datumctl compute destroy $w --yes; done
datumctl delete trafficprotectionpolicy cnso-lab    # compute destroy also removed the HTTPProxy and NetworkService in our run; check and delete them if not
datumctl delete secret datum-cnso-env registry-credentials   # registry-credentials may already be gone
datumctl compute workloads | grep cnso     # must print nothing
datumctl get httpproxy,networkservice | grep cnso-lab   # must print nothing; delete any that remain
```

A temporary copy used for the cold-start timing (`cnso-t`) was destroyed and the inventory verified empty of `cnso-t` (the Workload, HTTPProxy and NetworkService went with `compute destroy`; the TrafficProtectionPolicy needed `datumctl delete`) [V].

**State at the end of the lab run (2026-12-11):** Workloads `cnso-lab`, `cnso-lab-ios` and `cnso-lab-ios-west`, NetworkService, HTTPProxy and TrafficProtectionPolicy `cnso-lab` (mode `Observe`), and Secret `datum-cnso-env` were **still running** (the pull secret `registry-credentials` was deleted early, see §5) in the lab project, owner the lab operator, kept for review. This section is updated when they are removed. The private image `datum-cnso` remains in the registry.

**Extension state (2026-12-14):** `cnso-lab-ios-central` and its dedicated pull Secret `cnso-central-pull` remain in the same lab project for review, owned by the lab operator. The existing controller and east/west devices were not replaced. Delete the central Workload with the others and delete `cnso-central-pull` during teardown. No new public endpoint was created.
