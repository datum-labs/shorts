---
title: Cisco NSO on Datum, noticing a change it didn't make
author: Daniel Lotterman
date: Draft, Dec 2026
reference file: https://github.com/datum-labs/shorts/blob/main/shorts/cisco-nso/short-cisco-nso-reference.md
---

![Cisco NSO + Datum](assets/00-cisco-nso-plus-datum.svg)

Cisco NSO (Crosswork Network Services Orchestrator) is the server many network teams use to keep device configuration honest: it holds a model of every device, and tells you when reality drifts from it. It ships as a single container image. Datum Compute runs container images. This short puts the two together: NSO 6.7 on Datum, on its own HTTPS URL, managing a Cisco IOS device that lives on the same Datum network, and catching a change that was made behind its back.

The device here is simulated (Cisco's own `ncs-netsim`, running as a second Datum workload). [What that does and doesn't prove](short-cisco-nso-reference.md#1-what-this-is-and-what-it-is-not)

## What we didn't have to build

![Two rows of boxes. Top, dashed: a typical self-hosted setup of VPN or bastion, reverse proxy and TLS certificate, NSO host, firewall rules and internal DNS, then the device. Bottom, solid: one HTTPS URL, an NSO Workload, a private name in the same network, a device Workload](assets/01-build-vs-get.png)

*Top: the pieces you would usually assemble to put an NSO next to the gear it manages (illustrative, not measured). Bottom: what we used.*

Two Workloads and a URL. The rest of this short walks the bottom row.

## One image, two jobs

NSO and the simulated device come from the same image. The only difference is the command the workload starts.

```yaml
# NSO: the image's own entrypoint
containers:
  - name: nso
    image: ghcr.io/YOUR-USER/datum-cnso@sha256:…
    ports: [{name: http, port: 8080}]

# the device: same image, different command
containers:
  - name: netsim
    image: ghcr.io/YOUR-USER/datum-cnso@sha256:…
    command: ["/netsim/run.sh"]          # <- the only difference
    ports: [{name: cli, port: 10022}, {name: netconf, port: 12022}]
```

The image is Cisco's, so it lives in a private registry, and Datum pulls it with an image pull secret like any other private image. [Build, push and deploy](short-cisco-nso-reference.md#5-build-push-deploy)

## From apply to a synced device

![Timeline in seconds from datumctl apply: apply returned at 7.3, public URL assigned at 10.5, Workload Available at 16.6, NSO answering HTTPS 200 at 71.3, a device synced at 74.3](assets/06-time-to-ready.png)

*One timed run of a fresh copy, under its own name and URL, with `datumctl` run from a container. The container image may have been cached on the node already; we didn't isolate a first-ever pull.*

The Workload is Available at 16.6 s, and NSO, which is a large Java and Erlang server, finishes starting inside the Instance about 55 s later. 74 s after `apply`, a device had synced. [Timing method and caveats](short-cisco-nso-reference.md#5-build-push-deploy)

## The path, step by step

![A browser reaches an HTTPS URL (step 1), which forwards HTTP on 8080 to NSO (step 2). Inside one Datum network, NSO resolves a device's name to a private IPv6 address (step 3) and connects over SSH on 10022 (step 4), 7 ms to a device in the same location and 73 ms to one in us-west-1](assets/02-request-path.png)

1. **HTTPS.** You call NSO on its one public URL.
2. **HTTP :8080.** The proxy, with the WAF in front, hands the request to the NSO Instance.
3. **A name.** Every Instance gets a private DNS name inside its network. From inside the NSO Instance:

   ```text
   $ datumctl compute exec NSO-INSTANCE -- getent ahostsv6 DEVICE.instances.datum.internal
   fd20:0:52:1:0:2:: STREAM cnso-lab-ios-us-east-us-east-1-0.instances.datum.internal
   ```

4. **SSH :10022.** That name goes straight into NSO's device `address` field.

   ```text
   connect:   "info": "(admin) Connected to ios0 - fd20:0:52:1:0:2:::10022"
   sync-from: "result": true
   ```

Adding the device, fetching its SSH host keys, connecting and pulling its configuration took 3.6 s for the whole script in one run, over the public URL. [Register and sync](short-cisco-nso-reference.md#7-register-and-sync-a-device)

## The change it noticed

Now change the device without telling NSO: a new hostname and an SNMP community, typed straight into the device's own CLI. Three views of the same 20 seconds: the device, NSO's API, and NSO's own log, which Datum collects.

![Terminal run in three panels. Left, the device CLI: enable, configure terminal, hostname core-sw-07, an SNMP community, end. Middle, NSO's API: check-sync says in-sync, then out-of-sync after the change, then compare-config shows the diff, then sync-from and check-sync say in-sync. Right, NSO's log lines for each call](assets/10-run-drift.gif)

*Captured run, waits trimmed. Four calls to NSO, nothing installed on the device. The chip at the top is NSO's verdict for the device.*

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

NSO reports what changed and where, then `sync-from` brings it back to `in-sync`. Each call carries a trace ID, so the line you see in the log is the call you just made. [The full run](short-cisco-nso-reference.md#8-drift-nso-as-the-monitor)

The same server has a web UI, reachable at the same public URL. Here are both simulated devices, one per location, with the time each was last in sync:

![NSO's web UI, Device management page, listing two devices: ios0 and ioswest, each on port 10022 with a private Datum DNS name, and a Last in sync timestamp for each](assets/07-nso-ui-devices.png)

*The device table from NSO's web UI, through the public URL, cropped to the table. The page is NSO's own; Datum added nothing to it.*

## Near the device, or far from it

A Datum network spans locations, so the device doesn't have to sit next to NSO. A second simulated device in `us-west-1` (San Jose), reached from NSO in `us-east-1` (Ashburn), over the same private names:

![Dot plot of ten TCP connect times from NSO to the device. Same location: most samples at 7 ms, two outliers at 34 and 56 ms, median 7 ms. us-west-1: all samples at 73 to 74 ms, median 73 ms](assets/05-near-and-far.png)

*10 connects each, from inside the NSO Instance. Registering the device from scratch took 4.1 s in the same location and 3.5 s in `us-west-1`, one run each.*

The distance shows up in the connect time. The end-to-end registration didn't notice it in these single runs. [Cross-location numbers](short-cisco-nso-reference.md#9-near-and-far)

## Your real switches: Connectors, soon

A simulated device lives inside Datum already. Most real gear lives on a LAN. Datum Connect is how that gear is meant to join: per its docs, a Connector on the LAN forwards TCP and UDP to the devices behind it, and each device appears to the project as an IPv6 address on the Datum network.

![A switch at 192.168.1.5 on a lab or site LAN, a Connector beside it, and NSO inside a Datum network that addresses the switch as fd20:db8:4c::a:c0a8:105; the Connector link is marked not yet run](assets/03-connector-soon.png)

![The IPv6 address fd20:db8:4c::a:c0a8:105 split into a prefix Datum assigns and the last 32 bits, c0a8:0105, which are the switch's IPv4 address 192.168.1.5 in hex](assets/04-address-strip.png)

*Planned, not run: we didn't have Connector access when this was written. The addresses are the docs' own example. [What the docs say, and what we couldn't test](short-cisco-nso-reference.md#14-connectors-documented-not-run)*

If the docs hold, NSO's side is the device entry's address and, for a real switch, the SSH port:

```diff
 "name": "core-sw-07",
-"address": "cnso-lab-ios-us-east-us-east-1-0.instances.datum.internal",
-"port": 10022,
+"address": "fd20:db8:4c::a:c0a8:105",
+"port": 22,
 "authgroup": "lab",
 "device-type": { "cli": { "ned-id": "cisco-ios-cli-6.114:cisco-ios-cli-6.114", "protocol": "ssh" } }
```

Same NED, same authgroup, same `check-sync` loop.

## What to know before you try it

Three things, each with the detail in the reference:

- **Size:** the device needs the 2 GiB instance type. On the 512 MiB type its memory limit killed it. [Measured](short-cisco-nso-reference.md#6-the-simulated-device)
- **State:** NSO's database lives on the Instance's ephemeral disk, so a restart starts it empty. Plan to rebuild from git or `sync-from`. [Persistence](short-cisco-nso-reference.md#11-restart-and-persistence)
- **WAF:** keep the WAF in `Observe` for NSO's RESTCONF writes. The default rule set blocks RESTCONF's media types. [Measured](short-cisco-nso-reference.md#10-the-waf-and-restconf)

[Everything else: gotchas, errors and causes, limits](short-cisco-nso-reference.md#15-gotchas-and-errors)

[Rerun it: Containerfile, manifests and scripts](assets/lab/README.md)
