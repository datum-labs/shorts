#!/bin/sh
# NSO as monitor: detect a change made directly on a device, show the diff, then accept it into NSO.
# Usage: drift-demo.sh BASE_URL USER:PASS DEVICE DEVICE_INSTANCE
#   DEVICE           the device's name in NSO (ios0, ioswest, ...)
#   DEVICE_INSTANCE  the Datum Instance that runs the simulated device
# Env: DATUMCTL (default `datumctl`) runs the change on the device Instance with `compute exec`.
#      NETSIM_NAME (default ios0) is the device's name inside netsim; netsim-run.sh names the first one ios0.
#
# Step 5 uses sync-from: NSO copies the device's configuration, so the change stays on the device and
# NSO's copy now includes it. To undo the change instead, call sync-to: NSO pushes its copy back to the
# device. Step 6 removes the change on the device by hand, so the script can run again.
set -eu
B=$1; A=$2; N=$3; INST=$4; DC=${DATUMCTL:-datumctl}; NS=${NETSIM_NAME:-ios0}
c() { curl -sS -u "$A" -H 'Content-Type: application/yang-data+json' -H 'Accept: application/yang-data+json' "$@"; }
D="$B/restconf/data/tailf-ncs:devices/device=$N"
oob() { $DC compute exec "$INST" -- sh -c "cd /tmp/netsim-run && printf '$1' | ncs-netsim cli-i $NS >/dev/null"; }
echo "== 1. baseline (after sync-from)"; c -X POST "$D/sync-from" >/dev/null; c -X POST "$D/check-sync"
echo "== 2. change made directly on the device, NSO not involved"
oob 'enable\nconfigure terminal\nhostname core-sw-07\nsnmp-server community lab-ro RO\nend\nexit\n'
echo "== 3. NSO check-sync"; c -X POST "$D/check-sync"
echo "== 4. NSO compare-config (what changed)"; c -X POST "$D/compare-config"
echo "== 5. accept the device's change into NSO (sync-from), then check-sync"; c -X POST "$D/sync-from" >/dev/null; c -X POST "$D/check-sync"
echo "== 6. cleanup on the device (netsim starts with no hostname and no community)"
oob 'enable\nconfigure terminal\nno hostname\nno snmp-server community lab-ro\nend\nexit\n'
