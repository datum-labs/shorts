---
title: Repackaging Cisco NSO for Datum Compute
author: Daniel Lotterman
date: Draft, Dec 2026
reference file: https://github.com/datum-labs/shorts/blob/main/shorts/cisco-nso/short-cisco-nso-reference.md
---

![Cisco NSO + Datum](assets/00-cisco-nso-plus-datum.svg)

*Datum Compute · Cisco NSO 6.7 · lab captures 11 and 14 Dec 2026. Cisco and Cisco NSO are trademarks of Cisco Systems, Inc. This Short is not affiliated with or endorsed by Cisco.*

NSO is Cisco's network automation controller, which Cisco ships as a container. Because it's a container, all it takes is a little elbow grease to get it working on [Datum Compute](https://www.datum.net/docs/compute/overview), where NSO can then access any devices attached to Datum's [Galactic network](https://www.datum.net/blog/galactic-vpc-backbone).

This is a disposable lab for repackaging vendor software. The devices are simulated, NSO's database is lost when its Instance restarts, and nothing here is a production design. The same steps apply to other vendor software that ships as a container image. To rerun the lab, follow the [lab README](assets/lab/README.md#run-it-in-order).

## Repackaging NSO's image for Datum Compute

Get NSO from Cisco, under Cisco's terms. This Short does not host or link any Cisco software. We used the NSO 6.7 free trial.

We ran Cisco's image unchanged with the same limits as an Instance: an IPv6-only network, no privilege escalation, no volume, and 2 GiB of memory. Datum's docs suggest [this local test](https://www.datum.net/docs/compute/runtimes/general-compute#images-that-use-sudo-or-setuid) before a deploy. The container exited:

```text
sudo: The "no new privileges" flag is set, which prevents sudo from running as root.
/run-nso.sh: line 134: /nso/etc/ncs.crypto_keys: Permission denied
mkdir: cannot create directory '/nso/etc/ssl': Permission denied
<CRIT> … ncs[19]: - Internal error: Supervision terminated
run-nso.sh: NSO exited during startup (exit code 19) - exiting container
```

Cisco's start-up script uses `sudo` to take ownership of NSO's directories. Without `sudo`, NSO cannot write its keys, and it stops.

## What we changed, and why

![Diagram. Cisco's NSO bundle, from Cisco, goes through prepare.sh, which checks Cisco's signatures and unpacks it into Cisco's image and the IOS NED, a device driver. A Containerfile turns them into the repackaged image, kept in a private registry. datumctl apply runs it as the NSO controller, with a public HTTPS URL in us-east-1, and as simulated devices on the private network only, in us-east-1, us-central-1 and us-west-1](assets/03-repackage.png)

Cisco's free trial is one signed, self-extracting file. It holds the image, NSO's device drivers (NEDs), and a signature for each. `prepare.sh` copies out the image and the Cisco IOS NED, checks both with Cisco's own signature verification command, and loads the image. The script does not run Cisco's installer.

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

Under the same limits, the repackaged image started. NSO was ready within 48 seconds, listened on IPv6, and answered a second container on the IPv6-only network:

```text
$ ncs_cmd -c get_phase                       # inside the NSO container
phase: 2 flags: 0x0
$ grep ' 0A ' /proc/net/tcp6                 # listening sockets
00000000000000000000000000000000:1F90        # [::]:8080
# from a second container:
RESTCONF, right password: HTTP 200
RESTCONF, wrong password: HTTP 401
```

## A single image lets us run the NSO controller and multiple devices

NSO ships with netsim, a device simulator that uses the same NED as a real Cisco IOS device. The last three build steps let the image run netsim instead of NSO. netsim needed two more fixes: its SSH host keys belong to `root`, so the build changes their owner, and it listens on IPv4 only, so `netsim-run.sh` changes its listeners to `::`.

On Datum Compute, a Workload runs a container image, and each running copy of a Workload is an Instance. NSO is one Workload. Each device is another Workload from the same image, with a different command:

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

![Animated map. One NSO controller in us-east-1 manages three simulated Cisco IOS devices: ios0 in us-east-1 (Ashburn), ioscentral in us-central-1 (Dallas–Fort Worth), and ioswest in us-west-1 (San Jose). All three use private IPv6 and SSH. NSO check-sync returns in-sync for each device](assets/08-map-steps.gif)

*One controller, three devices in three locations. On 14 Dec 2026, NSO returned `in-sync` for all three. These are on-demand checks, not a continuous polling setup. [Captured inventory and results](assets/lab/data/18-three-devices.json).*

Only NSO has a public URL, through Datum's [Application Load Balancer](https://www.datum.net/docs/alb/overview). NSO uses each device's [private DNS name](https://www.datum.net/docs/compute/private-dns), `<instance>.instances.datum.internal`, as the device address:

```text
$ scripts/add-device.sh https://$H "admin:$PW" ios0 \
    cnso-lab-ios-us-east-us-east-1-0.instances.datum.internal
add: HTTP 204
ssh/fetch-host-keys: "result": "updated"
connect: "info": "(admin) Connected to ios0 - fd20:0:52:1:0:2:::10022"
sync-from: "result": true
```

## NSO finds changes made directly on a device

On a network that has run for years, changes made directly on devices pile up: a hostname fixed by hand, an SNMP community added during an outage. Finding them by logging in to each of thousands of devices, over slow or unreliable links, is not practical. NSO keeps a copy of every device's configuration and compares each device with its copy.

In the lab we changed the device's hostname and added an SNMP community from the device's command line. NSO's `check-sync` reported `out-of-sync`, and `compare-config` showed the changed lines:

```text
== compare-config
   device ios0 {
     config {
-      hostname ios0;
+      hostname core-sw-07;
       snmp-server {
+        community lab-ro { RO; }
```

![Three panels on one timeline. Left, the device command line: enable, configure terminal, hostname core-sw-07, an SNMP community, end. Middle, NSO's REST API: check-sync returns in-sync, then out-of-sync after the change; compare-config shows the diff; sync-from and check-sync return in-sync. Right, NSO's log lines for each call](assets/10-run-drift.gif)

*Left: the device command line. Middle: NSO's REST API. Right: NSO's log, read with `datumctl telemetry logs`. See [Monitor Compute workloads](https://www.datum.net/docs/compute/observability).*

Then `sync-from` copied the device's configuration into NSO, and `check-sync` reported `in-sync`. `sync-from` accepts the change: the device keeps its new hostname and community, and NSO's copy now matches. To undo a change instead, `sync-to` pushes NSO's copy back to the device. In a local run, `sync-to` removed a community that was added on the device.

The same `check-sync` action runs on one device, on a device group, or on every device NSO manages. With `suppress-positive-result`, it returns only the devices that are out of sync. When the device driver supports it, `check-sync` compares a signature of the configuration, such as a transaction ID or hash, instead of the whole configuration. Otherwise `compare-config` does the full comparison. The lab ran it on three simulated devices; we did not test it at scale.

## Check these in any vendor image

The table above is a checklist for other vendor software, such as container network functions (CNFs), virtual network functions (VNFs), and monitoring or operations tools:

1. **Listen address.** An IPv4 address such as `0.0.0.0` cannot be reached on an IPv6-only Instance. See [IPv6 readiness](https://www.datum.net/docs/compute/troubleshooting#ipv6-readiness).
2. **Root at start.** Find `sudo` and other privileged steps in the start-up scripts. Move them into the build.
3. **File owners.** Directories the process writes to must belong to the user the process runs as.
4. **Volumes.** Copy packages, licenses and configuration into the image.
5. **State.** Data on the Instance's disk is lost when the Instance restarts.
6. **Proxy.** Check for host-name checks and for TLS that the proxy already provides.
7. **Memory.** Compare the default heap or cache sizes with the Instance type.
8. **Signatures.** Check the vendor's signatures with the vendor's own tools before you build.

CNFs and most monitoring and operations tools ship as container images, so the checks apply directly. VNFs that ship only as virtual-machine images need a container build first. We tested only NSO.

## Datum Compute runs an image you build, on the network

Network providers that host virtual devices usually run them from a catalog of vendor images. The catalog decides what you can run. Some application platforms run any container image, but start and control it from their own request handlers.

Datum Compute [runs a container image that you build](https://www.datum.net/docs/compute/runtimes/general-compute). Each Instance gets an IPv6 address on a [gVPC network](https://www.datum.net/docs/galactic-vpc/overview) and a [private DNS name](https://www.datum.net/docs/compute/private-dns), in every location. You can repackage vendor software yourself, and the result runs on the same private network as your other Workloads. [What came first, the computer or the network?](https://www.datum.net/blog/network-vs-compute/) explains why Datum launched Compute and the private network together. [Same docker run, three regions](https://github.com/datum-labs/shorts/blob/main/shorts/datumctl-podman-docker/short-datumctl-podman-docker.md) shows the build, push and deploy steps for any image, including [pulls from a private registry](https://www.datum.net/docs/compute/configuration#use-images-from-a-private-registry).

## Devices outside Datum were not tested

The lab devices run as Workloads on the Datum network. Reaching physical devices, or devices in another network, needs Datum features that are not released, such as Datum Connect, which is in preview. This Short did not test them.

## Limits we found in the lab

- **Instance type:** the device Workload needs `datumcloud-d1-standard-2` (2 GiB). On the 512 MiB type, the memory limit stopped the simulator.
- **State:** NSO stores its database on the Instance's local disk. When the Instance restarts, the database is empty ([persistent disks are not available yet](https://www.datum.net/docs/compute/limitations-and-roadmap)). Re-add the devices, or rebuild the configuration from version control.
- **Web application firewall:** in `Enforce` mode, Datum's web application firewall blocks RESTCONF requests that use the `yang-data` media types. The lab used `Observe` mode, which blocks nothing. See [Roll out traffic protection safely](https://www.datum.net/docs/alb/operations/traffic-protection).
- **Startup:** after `datumctl apply`, the Workload was available at 17 seconds and NSO answered at 71 seconds (one run).

The [reference](short-cisco-nso-reference.md) has the measurements, errors and limits. The [lab README](assets/lab/README.md#run-it-in-order) has the steps to rerun the lab, in order, from Cisco's bundle to teardown.
