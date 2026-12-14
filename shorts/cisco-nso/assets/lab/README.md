# Lab: rerun the Cisco NSO short

Everything needed to rebuild the image, deploy it and repeat the measurements in [`short-cisco-nso.md`](../../short-cisco-nso.md). The numbers are in [reference §16](../../short-cisco-nso-reference.md#16-experiments-and-transcripts). The steps, with expected output, are in [reference §3 to §11](../../short-cisco-nso-reference.md#3-build-the-image).

**Not included, on purpose.** Cisco's installer (`nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin`), the image built from it, and the NED are Cisco proprietary software. Get the free-trial bundle from Cisco, under Cisco's terms; this repository hosts and links nothing of Cisco's. Keep every image built from it in a *private* registry. `ncs.conf` is also Cisco's file: `patch_ncs_conf.py` applies our three edits at build time instead of shipping a copy.

| Path | What |
|---|---|
| `prepare.sh` | Copies the image archive and the IOS NED out of Cisco's bundle by exact name (Cisco's installer script is not run), checks both with Cisco's signature verification command, `podman load`s the image, unpacks the NED to `./packages/` |
| `Containerfile` | Thin overlay: patched `ncs.conf`, NED baked in, netsim entrypoint, two ownership fixes for Datum's `no-new-privileges` |
| `patch_ncs_conf.py` | The three `ncs.conf` edits |
| `netsim-run.sh` | Starts `ncs-netsim` IOS devices that listen on IPv6 (image path `/netsim/run.sh`) |
| `manifests/lab.yaml` | Workloads `cnso-lab` (NSO) and `cnso-lab-ios` (device), NetworkService, HTTPProxy, TrafficProtectionPolicy (Observe) |
| `manifests/lab-central.yaml` | A third device in `us-central-1` as `cnso-lab-ios-central` |
| `scripts/capture_devices.py` | Captures inventory and check-sync from one NSO controller for all three devices |
| `manifests/lab-remote.yaml` | The same device in `us-west-1` as `cnso-lab-ios-west` |
| `scripts/pull_secret.py` | Prints the registry pull Secret from a token file, into a pipe only |
| `scripts/datum_secret.py` | Prints the `datum-cnso-env` Secret (NSO admin password) from a `.env` file |
| `scripts/add-device.sh` | Registers a device in NSO over RESTCONF, then fetch-host-keys, connect, sync-from |
| `scripts/drift-demo.sh` | Change on the device, then check-sync, compare-config, and sync-from (accepts the change into NSO), then removes the change on the device |
| `scripts/tcp-rtt.sh` | 10 TCP connects, median in ms. Run inside the NSO Instance |
| `scripts/capture_drift.py` | Runs the drift scenario against a live NSO and records it with timestamps, plus NSO's own log lines (`data/12-drift-capture.json`) |
| `scripts/time_to_ready.py` | Applies a manifest and logs the cold-start milestones (`data/13-apply-to-ready.json`) |
| `build_drift.py` | Builds `10-run-drift.gif` (three panels) from that capture. Needs Pillow, `ffmpeg`, Liberation fonts |
| `scripts/ui_screenshot.js` | Logs into NSO's web UI through the public URL and screenshots Device management (`07-nso-ui-devices.png`). Runs under Node in the mermaid-cli image; needs `HOST`, `NSO_PW` |
| `build_figs.py` | Draws `05-near-and-far.png` and `06-time-to-ready.png` (Pillow) |
| `build_repack.py` | Draws `03-repackage.png` (simple flow, in the Short), `03-repackage-layers.png` (each layer, in the reference) and `04-stock-vs-repack.png` (Cisco's image vs ours under the same limits; text from `data/14-stock-vs-repackaged.txt`) |
| `build_map.py` | Builds `08-map-steps.gif`, the four-step map. Takes the path to a US states GeoJSON (public domain, URL in the script header) |
| `.gitignore` | Keeps `.env`, `packages/`, Cisco archives, `digest.txt` and `*.local.yaml` out of git |
| `data/` | Captured output from the run, one file per experiment |

## Run it, in order

Each step lists what you should see. Details and errors are in the reference sections named at each step. Run from `shorts/cisco-nso/assets/lab`. The lookups, registration and drift steps were rechecked as written against the lab on 2026-12-11 (`data/17-runbook-check.txt`); the build, push and deploy steps are the ones from the lab run in reference §3 and §5.

**1. Prerequisites** ([reference §2](../../short-cisco-nso-reference.md#2-prerequisites-and-licensing)).

- Cisco's NSO free-trial bundle, from Cisco, under Cisco's terms.
- Rootless Podman, `curl`, `python3` (3.6 or later), `openssl`, GNU tar (bsdtar was not tested).
- [`datumctl`](https://www.datum.net/docs/datumctl/install), logged in, with the `compute` plugin, and a Datum project with [Compute enabled](https://www.datum.net/docs/compute/limits-and-quotas). The project must not already have resources named `cnso-lab*`.
- A private registry you can push to, and a separate token that can only read from it (for GHCR: `read:packages` only), saved in a file.
- About 6 GB free on a real disk.

**2. Verify and unpack Cisco's bundle** ([§3](../../short-cisco-nso-reference.md#3-build-the-image)).

```bash
export TMPDIR=$HOME/.cache/nso-tmp && mkdir -p "$TMPDIR"
./prepare.sh ~/nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin
```

Expect `Successfully verified the signature of …` for the image and the NED, then `Loaded image: docker.io/library/cisco-nso-prod:6.7` and `cisco-ios-cli-6.114` (`data/15-prepare-and-build.txt`). If a signature check fails, the script stops before loading anything.

**3. Build** ([§3](../../short-cisco-nso-reference.md#3-build-the-image)).

```bash
podman build --format docker -t nso-local:6.7-lab -f Containerfile .
```

Expect 10 steps and `Successfully tagged localhost/nso-local:6.7-lab`. Optional: the local preflight in [§4](../../short-cisco-nso-reference.md#4-local-preflight).

**4. Push to your private registry, and fill in the manifests** ([§5](../../short-cisco-nso-reference.md#5-build-push-deploy)).

```bash
REPO=ghcr.io/YOUR-USER/datum-cnso
podman login ghcr.io                        # prompts; uses your push credentials
podman tag localhost/nso-local:6.7-lab $REPO:6.7-lab
podman push $REPO:6.7-lab --digestfile digest.txt
IMAGE=$REPO@$(cat digest.txt)
for m in lab lab-remote lab-central; do
  sed "s|ghcr.io/YOUR-USER/datum-cnso@sha256:YOUR-DIGEST|$IMAGE|" manifests/$m.yaml > $m.local.yaml
done
```

Check that the package is private before you go on (GHCR: `gh api /user/packages/container/datum-cnso --jq .visibility` prints `private`).

**5. Create the two Secrets.**

```bash
python3 scripts/pull_secret.py ghcr.io YOUR-USER ~/.config/ghcr-read.token | datumctl apply -f -
echo "NSO_ADMIN_PASSWORD=$(openssl rand -hex 16)" > .env
python3 scripts/datum_secret.py .env | datumctl apply -f -
PW=$(sed -n 's/^NSO_ADMIN_PASSWORD=//p' .env)
```

Expect `secret/registry-credentials created` and `secret/datum-cnso-env created`. `pull_secret.py` reads the token from the file and refuses to print the Secret to a terminal. `.env` is ignored by git. `curl -u` and the scripts below pass `admin:$PW` as an argument, which other users of the same machine can see in the process list; use a machine you control.

**6. Deploy NSO and the first device, and wait for NSO** ([§5](../../short-cisco-nso-reference.md#5-build-push-deploy)).

```bash
datumctl apply -f lab.local.yaml
H=$(datumctl get httpproxy cnso-lab -o jsonpath='{.status.hostnames[0]}')
until [ "$(curl -s -o /dev/null -w '%{http_code}' -u "admin:$PW" https://$H/restconf/data)" = 200 ]; do sleep 5; done
```

`datumctl compute workloads` shows `cnso-lab` and `cnso-lab-ios` Available about 17 s after apply; NSO answered at about 71 s in our run. If `H` is empty, wait a few seconds and run that line again.

**7. Register the device** ([§7](../../short-cisco-nso-reference.md#7-register-and-sync-a-device)).

```bash
DEV=$(datumctl get instances -l compute.datumapis.com/workload-name=cnso-lab-ios -o jsonpath='{.items[0].metadata.name}')
scripts/add-device.sh https://$H "admin:$PW" ios0 $DEV.instances.datum.internal
```

Expect `add: HTTP 204`, `"result": "updated"` (host keys), `Connected to ios0 - fd20:…::10022`, and `"result": true`.

**8. Change the device directly, and watch NSO find it** ([§8](../../short-cisco-nso-reference.md#8-drift-nso-as-the-monitor)).

```bash
scripts/drift-demo.sh https://$H "admin:$PW" ios0 $DEV
```

Expect `in-sync`, then `out-of-sync`, then a diff with `+ hostname core-sw-07;` and `+ community lab-ro`, then `in-sync` after `sync-from`. `sync-from` accepts the device's change into NSO; it does not undo it. Step 6 of the script removes the change on the device. If `datumctl` is not on your `PATH` (for example, it runs in a container), set `DATUMCTL` to the command.

**9. Add the west device** ([§9](../../short-cisco-nso-reference.md#9-near-and-far)).

```bash
datumctl apply -f lab-remote.local.yaml
DEVW=$(datumctl get instances -l compute.datumapis.com/workload-name=cnso-lab-ios-west -o jsonpath='{.items[0].metadata.name}')
scripts/add-device.sh https://$H "admin:$PW" ioswest $DEVW.instances.datum.internal
scripts/drift-demo.sh https://$H "admin:$PW" ioswest $DEVW
```

Wait for the Instance and its SSH listener before registering it; if `DEVW` is empty, run that line again. Inside netsim the device is still named `ios0`; `drift-demo.sh` uses `NETSIM_NAME` (default `ios0`) for that.

**10. Add the central device and capture all three.**

The central device was provisioned and registered on 2026-12-14; the same controller returned `in-sync` for all three devices. Evidence is in `data/18-central-registration.json` and `data/18-three-devices.json`.

```bash
datumctl apply -f lab-central.local.yaml
DEVC=$(datumctl get instances -l compute.datumapis.com/workload-name=cnso-lab-ios-central -o jsonpath='{.items[0].metadata.name}')
# Wait for the Instance and SSH listener before registering it.
scripts/add-device.sh https://$H "admin:$PW" ioscentral $DEVC.instances.datum.internal
python3 scripts/capture_devices.py --project YOUR-PROJECT --output data/18-three-devices.json
```

The capture reads the admin password Secret into memory and records no credentials. It checks `ios0`, `ioscentral`, and `ioswest` through the same NSO controller. It stops if any device is not in sync. If you ran the drift demo, its final cleanup changes the device again; inspect the difference and sync-from to accept that cleanup before capturing.

Render the map with `python3 build_map.py /path/to/us-states.json` (map source is in the script header). It requires the successful capture. `--preview` instead writes separate proposal images with pending status, without changing the published map.

**11. Tear down** ([§19](../../short-cisco-nso-reference.md#19-teardown-and-lab-state)).

```bash
for w in cnso-lab cnso-lab-ios cnso-lab-ios-west cnso-lab-ios-central; do datumctl compute destroy $w --yes; done
datumctl delete trafficprotectionpolicy cnso-lab
datumctl delete secret datum-cnso-env registry-credentials
datumctl compute workloads | grep cnso      # must print nothing
datumctl get httpproxy,networkservice | grep cnso-lab   # must print nothing; delete any that remain
```

For the 2026-12-14 extension, also delete the dedicated `cnso-central-pull` Secret after removing its Workload.

Then delete the image from your registry if you no longer need it, revoke the read-only token, and remove `.env`, `*.local.yaml`, `digest.txt` and `packages/`.
