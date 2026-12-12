---
title: Repackaging Cisco NSO for Datum Compute
author: Daniel Lotterman
date: Draft, Dec 2026
reference file: https://github.com/datum-labs/shorts/blob/main/shorts/cisco-nso/short-cisco-nso-reference.md
---

![Cisco NSO + Datum](assets/00-cisco-nso-plus-datum.svg)

*Datum Compute · Cisco NSO 6.7 · lab capture 11 Dec 2026. Cisco and Cisco NSO are trademarks of Cisco Systems, Inc. This Short is not affiliated with or endorsed by Cisco.*

Cisco ships NSO as a container image. We took Cisco's image, added a short Containerfile, and ran the result on Datum Compute. The same image also runs simulated devices, and NSO managed them across locations over Datum's private network.

This Short shows the repackaging: what is in Cisco's bundle, what had to change for Datum Compute, and why each change was needed. The same checks apply to other network software that a vendor ships as a container image.

## Terms used here

- **NSO:** Cisco Network Services Orchestrator. NSO keeps a copy of each device's configuration and compares the copy with the device.
- **NED:** the NSO device driver for one device type. This lab uses the Cisco IOS NED.
- **netsim:** the device simulator that ships with NSO. netsim uses the same NED as a real Cisco IOS device.
- **Workload:** a container image deployed on [Datum Compute](https://www.datum.net/docs/compute/overview). Each running copy of a Workload is an **Instance**.

## Datum Compute runs an image you build, on the network

Network providers that host virtual devices usually run them from a catalog of vendor images. The catalog decides what you can run. Some application platforms run any container image, but start and control it from their own request handlers.

Datum Compute [runs a container image that you build](https://www.datum.net/docs/compute/runtimes/general-compute). Each Instance gets an IPv6 address on a [gVPC network](https://www.datum.net/docs/galactic-vpc/overview) and a [private DNS name](https://www.datum.net/docs/compute/private-dns), in every location. You can repackage vendor software yourself, and the result runs on the same private network as your other Workloads. [What came first, the computer or the network?](https://www.datum.net/blog/network-vs-compute/) explains why Datum launched Compute and the private network together.

## What is in Cisco's bundle

Get NSO from Cisco, under Cisco's terms. This Short does not host or link any Cisco software. We used the NSO 6.7 free trial.

![Diagram. Cisco's NSO free-trial bundle, one signed self-extracting file of about 864 MB, goes through prepare.sh into Cisco's image, cisco-nso-prod:6.7, and the IOS NED; the installer script is not run. A Containerfile adds layers on top of Cisco's unchanged layers: environment for plain HTTP and a 1 GiB Java heap, a RUN step that patches ncs.conf, removes the sudo hook and changes owners, a copy of the NED, the netsim start script and SSH host key owners. The image is pushed to a private registry and runs as two Workloads: NSO with a public HTTPS URL in us-east-1, and a simulated IOS device with no public URL in us-east-1 and us-west-1](assets/03-repackage.png)

The trial is one signed, self-extracting file of about 864 MB. The file holds an OCI image archive, NED archives and signatures. `prepare.sh` copies the image archive and the IOS NED out of the file. The script does not run Cisco's installer.

```text
$ ./prepare.sh ~/nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin
Getting image source signatures
Copying blob sha256:9e9764e4b7ad…
Copying blob sha256:8ccf53d2705a…
Copying blob sha256:0444bb5deeba…
Copying config sha256:ee26886db589…
Writing manifest to image destination
Loaded image: docker.io/library/cisco-nso-prod:6.7
$ ls packages/
cisco-ios-cli-6.114
```

Keep any image you build from Cisco's software in a private registry. Datum Compute [pulls from a private registry](https://www.datum.net/docs/compute/configuration#use-images-from-a-private-registry) with a pull secret. [Same docker run, three regions](https://github.com/datum-labs/shorts/blob/main/shorts/datumctl-podman-docker/short-datumctl-podman-docker.md) shows the build, push and deploy steps for any image.

## What we changed for Datum Compute, and why

Cisco's image expects IPv4, `sudo`, a mounted volume, and web requests addressed to `localhost`. A Datum Compute Instance is IPv6-only, blocks `sudo` by default, has no persistent disk, and sits behind an HTTPS proxy. Each row is one change in the Containerfile:

| Datum Compute | Cisco's default | Change |
|---|---|---|
| [Instances are IPv6-only](https://www.datum.net/docs/compute/overview#ipv6-readiness) | NSO listens on `0.0.0.0` | Listen on `::` |
| [No privilege escalation by default](https://www.datum.net/docs/compute/runtimes/general-compute#images-that-use-sudo-or-setuid) | A start-up hook runs `sudo`, fails, and stops the container | Remove the hook |
| No privilege escalation by default | `sudo` changes the owner of `/nso/etc` at start | Change the owner at build time |
| [No persistent disk](https://www.datum.net/docs/compute/configuration#disk-volumes) | NEDs are mounted from a volume | Copy the NED into the image |
| [HTTPS proxy in front](https://www.datum.net/docs/compute/compute-and-alb) | The web UI rejects any `Host` other than `localhost` | Turn off the host-name match |
| HTTPS proxy in front | The plain-HTTP listener is off | Turn on plain HTTP on 8080; the proxy terminates TLS |
| [2 GiB Instance](https://www.datum.net/docs/compute/limits-and-quotas) | Java heap of 4 GiB | Java heap of 1 GiB |
| [Password from a Secret](https://www.datum.net/docs/compute/configuration) | PAM login only | Turn on NSO local login |

Datum's docs recommend the same fix for `sudo`: do the privileged work at build time. A workload can also set `allowPrivilegeEscalation: true`; we kept the default. [How debugging a 503 turned into an IPv6 crash course](https://www.datum.net/blog/ipv6-crash-course/) shows the IPv4 listener problem with nginx.

Three of the changes are edits to Cisco's `ncs.conf`, made by `patch_ncs_conf.py` during the build. The rest of the Containerfile:

```dockerfile
FROM docker.io/library/cisco-nso-prod:6.7
COPY patch_ncs_conf.py /tmp/patch_ncs_conf.py
ENV NCS_WEBUI_TRANSPORT_TCP=true \
    NCS_JAVA_VM_OPTIONS="-Xmx1g -XX:+UseG1GC -XX:+UseStringDeduplication"
EXPOSE 8080
USER root
RUN python3 /tmp/patch_ncs_conf.py /defaults/ncs.conf && rm /tmp/patch_ncs_conf.py \
 && rm -f /etc/ncs/post-ncs-start.d/10-cron-logrotate.sh && chown -R nso:nso /nso/etc
COPY --chown=998:997 packages/ /nso/run/packages/
COPY --chmod=0755 netsim-run.sh /netsim/run.sh
RUN chown nso:nso /opt/ncs/current/netsim/confd/etc/confd/ssh/ssh_host_*
USER nso
```

The last three instructions let the same image run netsim as a device. netsim needed two more fixes. Its SSH host keys belong to `root`, so the build changes their owner. netsim listens on IPv4 only, so `netsim-run.sh` changes its listeners to `::`.

We ran Cisco's image and the repackaged image side by side, under the same limits as a Datum Compute Instance:

![Two panels. Left, Cisco's image, unchanged: sudo is blocked by the no-new-privileges flag, writes to /nso/etc fail with Permission denied, NSO's crypto component crashes, and the container exits with code 19 after 14 seconds. Right, the repackaged image: NSO reaches phase 2, listens on [::]:8080, and answers RESTCONF over IPv6 with HTTP 200 for the right password and 401 for a wrong one](assets/04-stock-vs-repack.png)

*Local Podman run: IPv6-only network, no privilege escalation, no volume, 2 GiB. Datum's docs suggest [the same local test](https://www.datum.net/docs/compute/runtimes/general-compute#images-that-use-sudo-or-setuid) before a deploy.*

## Check these in any vendor image

The table above is a checklist for other vendor software, such as container network functions (CNFs), virtual network functions (VNFs), and monitoring or operations tools:

1. **Listen address.** An IPv4 address such as `0.0.0.0` cannot be reached on an IPv6-only Instance. See [IPv6 readiness](https://www.datum.net/docs/compute/troubleshooting#ipv6-readiness).
2. **Root at start.** Find `sudo` and other privileged steps in the start-up scripts. Move them into the build.
3. **File owners.** Directories the process writes to must belong to the user the process runs as.
4. **Volumes.** Copy packages, licenses and configuration into the image.
5. **State.** Data on the Instance's disk is lost when the Instance restarts.
6. **Proxy.** Check for host-name checks and for TLS that the proxy already provides.
7. **Memory.** Compare the default heap or cache sizes with the Instance type.

CNFs and most monitoring and operations tools ship as container images, so the checks apply directly. VNFs that ship only as virtual-machine images need a container build first. We tested only NSO.

## A single image lets us run the NSO controller and multiple devices

![Animated map in four steps. 1: NSO runs as a Workload in us-east-1 (Ashburn) with a public HTTPS URL. 2: a device starts in the same location; NSO connects over SSH, 7 ms. 3: a second device starts in us-west-1 (San Jose); NSO connects over SSH, 73 ms. 4: NSO runs check-sync on both devices, and both are in sync](assets/08-map-steps.gif)

*Times are median TCP connect times from NSO, 10 samples each.*

NSO and the devices run from the same image. The device Workloads start a different command:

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

Only NSO has a public URL, through Datum's [Application Load Balancer](https://www.datum.net/docs/alb/overview). NSO uses each device's [private DNS name](https://www.datum.net/docs/compute/private-dns), `<instance>.instances.datum.internal`, as the device address:

```text
$ scripts/add-device.sh https://$NSO_URL admin:$PW ios0 \
    cnso-lab-ios-us-east-us-east-1-0.instances.datum.internal
add: HTTP 204
ssh/fetch-host-keys: "result": "updated"
connect: "info": "(admin) Connected to ios0 - fd20:0:52:1:0:2:::10022"
sync-from: "result": true
```

## NSO finds changes made directly on a device

On a network that has run for years, changes made directly on devices pile up: a hostname fixed by hand, an SNMP community added during an outage. Finding them by logging in to each of thousands of devices, over slow or unreliable links, is not practical. NSO keeps a copy of every device's configuration and compares each device with its copy.

In the lab we changed the device's hostname and added an SNMP community from the device's command line. NSO's `check-sync` reported `out-of-sync`, and `compare-config` showed the changed lines:

![Three panels on one timeline. Left, the device command line: enable, configure terminal, hostname core-sw-07, an SNMP community, end. Middle, NSO's REST API: check-sync returns in-sync, then out-of-sync after the change; compare-config shows the diff; sync-from and check-sync return in-sync. Right, NSO's log lines for each call](assets/10-run-drift.gif)

*Left: the device command line. Middle: NSO's REST API. Right: NSO's log, read with `datumctl telemetry logs`. See [Monitor Compute workloads](https://www.datum.net/docs/compute/observability).*

```text
== compare-config
   device ios0 {
     config {
-      hostname ios0;
+      hostname core-sw-07;
       snmp-server {
+        community lab-ro { RO; }
```

The same `check-sync` action runs on one device, on a device group, or on every device NSO manages. With `suppress-positive-result`, it returns only the devices that are out of sync. When the device driver supports it, `check-sync` compares a signature of the configuration, such as a transaction ID or hash, instead of the whole configuration. Otherwise `compare-config` does the full comparison. The lab ran it on two simulated devices; we did not test it at scale.

## Devices outside Datum were not tested

The lab devices run as Workloads on the Datum network. Reaching physical devices, or devices in another network, needs Datum features that are not released, such as Datum Connect, which is in preview. This Short did not test them.

## Limits we found in the lab

- **Instance type:** the device Workload needs `datumcloud-d1-standard-2` (2 GiB). On the 512 MiB type, the memory limit stopped the simulator.
- **State:** NSO stores its database on the Instance's local disk. When the Instance restarts, the database is empty ([persistent disks are not available yet](https://www.datum.net/docs/compute/limitations-and-roadmap)). Re-add the devices, or rebuild the configuration from version control.
- **Web application firewall:** in `Enforce` mode, Datum's web application firewall blocks RESTCONF requests that use the `yang-data` media types. The lab used `Observe` mode, which blocks nothing. See [Roll out traffic protection safely](https://www.datum.net/docs/alb/operations/traffic-protection).
- **Startup:** after `datumctl apply`, the Workload was available at 17 seconds and NSO answered at 71 seconds (one run).

The [reference](short-cisco-nso-reference.md) has the build steps, measurements, errors and limits. The [lab files](assets/lab/README.md) have the Containerfile, manifests and scripts.
