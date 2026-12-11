---
title: Cisco NSO on Datum Compute
author: Daniel Lotterman
date: Draft, Dec 2026
reference file: https://github.com/datum-labs/shorts/blob/main/shorts/cisco-nso/short-cisco-nso-reference.md
---

![Cisco NSO + Datum](assets/00-cisco-nso-plus-datum.svg)

*Datum Compute · Cisco NSO 6.7 · lab capture 11 Dec 2026. Cisco and Cisco NSO are trademarks of Cisco Systems, Inc. This Short is not affiliated with or endorsed by Cisco.*

Cisco NSO runs on Datum Compute and manages devices on the same Datum network. In our lab, NSO found a configuration change made directly on a device and showed the exact lines that changed. Each NSO call took less than 0.4 seconds.

The devices in the lab are simulated. Physical devices on a LAN are out of scope.

## Terms used here

- **NSO:** Cisco Network Services Orchestrator. NSO keeps a copy of each device's configuration and compares the copy with the device.
- **netsim:** the device simulator that ships with NSO. netsim uses the same device driver (NED) as a real Cisco IOS device.
- **Workload:** a container image deployed on Datum Compute. Each running copy of a Workload is an **Instance**.

## NSO and two devices run as Workloads in two locations

![Animated map in four steps. 1: NSO runs as a Workload in us-east-1 (Ashburn) with a public HTTPS URL. 2: a device starts in the same location; NSO connects over SSH, 7 ms. 3: a second device starts in us-west-1 (San Jose); NSO connects over SSH, 73 ms. 4: NSO runs check-sync on both devices, and both are in sync](assets/08-map-steps.gif)

*Times are median TCP connect times from NSO, 10 samples each.*

NSO and the devices run from one container image. The device Workloads start a different command:

```yaml
# NSO
containers:
  - name: nso
    image: ghcr.io/YOUR-USER/datum-cnso@sha256:…
    ports: [{name: http, port: 8080}]

# device
containers:
  - name: netsim
    image: ghcr.io/YOUR-USER/datum-cnso@sha256:…
    command: ["/netsim/run.sh"]
    ports: [{name: cli, port: 10022}, {name: netconf, port: 12022}]
```

Only NSO has a public URL. The devices have no public address.

## NSO reaches each device by its private DNS name

Every Instance has a private DNS name, `<instance>.instances.datum.internal`, that resolves inside the Datum network. NSO uses the name as the device address.

`add-device.sh` makes four calls to NSO's REST API (RESTCONF): add the device, fetch its SSH host keys, connect, and copy the device's configuration into NSO (`sync-from`).

```text
$ scripts/add-device.sh https://$NSO_URL admin:$PW ios0 \
    cnso-lab-ios-us-east-us-east-1-0.instances.datum.internal
add: HTTP 204
ssh/fetch-host-keys: "result": "updated"
connect: "info": "(admin) Connected to ios0 - fd20:0:52:1:0:2:::10022"
sync-from: "result": true
```

The script took 3.6 seconds over the public URL.

## check-sync finds a change made on the device

The change is a new hostname and an SNMP community, typed into the device's command line. NSO is not involved in the change. NSO then makes four calls: `check-sync`, `compare-config`, `sync-from` and `check-sync`.

![Three panels on one timeline. Left, the device command line: enable, configure terminal, hostname core-sw-07, an SNMP community, end. Middle, NSO's REST API: check-sync returns in-sync, then out-of-sync after the change; compare-config shows the diff; sync-from and check-sync return in-sync. Right, NSO's log lines for each call](assets/10-run-drift.gif)

*Left: the device command line. Middle: NSO's REST API. Right: NSO's log, read with `datumctl telemetry logs`.*

```text
== check-sync
  "result": "out-of-sync"

== compare-config
   device ios0 {
     config {
-      hostname ios0;
+      hostname core-sw-07;
       snmp-server {
+        community lab-ro { RO; }
```

- `check-sync` reports `out-of-sync`.
- `compare-config` shows the changed lines.
- `sync-from` copies the device's configuration into NSO.
- The second `check-sync` reports `in-sync`.

NSO's web UI is at the same public URL:

![NSO's Device management table: devices ios0 and ioswest, each on port 10022 with a private Datum DNS name, and the time each was last in sync](assets/07-nso-ui-devices.png)

## Physical devices on a LAN were not tested

Datum Connect is in preview, and one direction for Connect is reaching devices on a LAN. This Short did not test Connect. The lab devices run as Workloads on the Datum network.

## Limits we found in the lab

- **Instance type:** the device Workload needs `datumcloud-d1-standard-2` (2 GiB). On the 512 MiB type, the memory limit stopped the simulator.
- **State:** NSO stores its database on the Instance's local disk. When the Instance restarts, the database is empty. Re-add the devices, or rebuild the configuration from version control.
- **Web application firewall:** in `Enforce` mode, Datum's web application firewall blocks RESTCONF requests that use the `yang-data` media types. The lab used `Observe` mode, which blocks nothing.
- **Startup:** after `datumctl apply`, the Workload was available at 17 seconds and NSO answered at 71 seconds (one run).

The [reference](short-cisco-nso-reference.md) has the build steps, measurements, errors and limits. The [lab files](assets/lab/README.md) have the Containerfile, manifests and scripts.
