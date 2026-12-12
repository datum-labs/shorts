# Lab: rerun the Cisco NSO short

Everything needed to rebuild the image, deploy it and repeat the measurements in [`short-cisco-nso.md`](../../short-cisco-nso.md). The numbers are in [reference §16](../../short-cisco-nso-reference.md#16-experiments-and-transcripts). The steps, with expected output, are in [reference §3 to §11](../../short-cisco-nso-reference.md#3-build-the-image).

**Not included, on purpose.** Cisco's installer (`nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin`), the image built from it, and the NED are Cisco proprietary software. Get the free-trial bundle from Cisco, under Cisco's terms; this repository hosts and links nothing of Cisco's. Keep every image built from it in a *private* registry. `ncs.conf` is also Cisco's file: `patch_ncs_conf.py` applies our three edits at build time instead of shipping a copy.

| Path | What |
|---|---|
| `prepare.sh` | Slices the OCI image and the cisco-ios NED out of the signed bundle (the vendor script is not run), `podman load`s the image, unpacks the NED to `./packages/` |
| `Containerfile` | Thin overlay: patched `ncs.conf`, NED baked in, netsim entrypoint, two ownership fixes for Datum's `no-new-privileges` |
| `patch_ncs_conf.py` | The three `ncs.conf` edits |
| `netsim-run.sh` | Starts `ncs-netsim` IOS devices that listen on IPv6 (image path `/netsim/run.sh`) |
| `manifests/lab.yaml` | Workloads `cnso-lab` (NSO) and `cnso-lab-ios` (device), NetworkService, HTTPProxy, TrafficProtectionPolicy (Observe) |
| `manifests/lab-remote.yaml` | The same device in `us-west-1` as `cnso-lab-ios-west` |
| `scripts/datum_secret.py` | Prints the `datum-cnso-env` Secret (NSO admin password) from a `.env` file |
| `scripts/add-device.sh` | Registers a device in NSO over RESTCONF, then fetch-host-keys, connect, sync-from |
| `scripts/drift-demo.sh` | Out-of-band change on the device, then check-sync, compare-config, sync-from |
| `scripts/tcp-rtt.sh` | 10 TCP connects, median in ms. Run inside the NSO Instance |
| `scripts/capture_drift.py` | Runs the drift scenario against a live NSO and records it with timestamps, plus NSO's own log lines (`data/12-drift-capture.json`) |
| `scripts/time_to_ready.py` | Applies a manifest and logs the cold-start milestones (`data/13-apply-to-ready.json`) |
| `build_drift.py` | Builds `10-run-drift.gif` (three panels) from that capture. Needs Pillow, `ffmpeg`, Liberation fonts |
| `scripts/ui_screenshot.js` | Logs into NSO's web UI through the public URL and screenshots Device management (`07-nso-ui-devices.png`). Runs under Node in the mermaid-cli image; needs `HOST`, `NSO_PW` |
| `build_figs.py` | Draws `05-near-and-far.png` and `06-time-to-ready.png` (Pillow) |
| `build_repack.py` | Draws `03-repackage.png` (the repackaging) and `04-stock-vs-repack.png` (Cisco's image vs ours under the same limits; text from `data/14-stock-vs-repackaged.txt`) |
| `build_map.py` | Builds `08-map-steps.gif`, the four-step map. Takes the path to a US states GeoJSON (public domain, URL in the script header) |
| `data/` | Captured output from the run, one file per experiment |

Replace `ghcr.io/YOUR-USER/datum-cnso@sha256:YOUR-DIGEST` in both manifests with your own image digest.

Prerequisites: Podman (rootless), `curl`, `python3`, a logged-in [`datumctl`](https://www.datum.net/docs/datumctl/install) with the `compute` plugin and a Datum project with [Compute enabled](https://www.datum.net/docs/compute/limits-and-quotas), a private registry you can push to, and about 6 GB free on a real disk (not a small tmpfs: see [reference §15](../../short-cisco-nso-reference.md#15-gotchas-and-errors)). Name every resource with a unique prefix and tear it down afterwards.

Teardown: `datumctl compute destroy NAME --yes` for each workload, delete the TrafficProtectionPolicy named `cnso-lab` (in our run `compute destroy` also removed the HTTPProxy and NetworkService; check, and delete them if not), delete Secrets `datum-cnso-env` and `registry-credentials` if you created them for this run, then `datumctl compute workloads | grep cnso` must print nothing.
