#!/bin/sh
# NSO as monitor: detect an out-of-band change on a device, show the diff, re-sync.
# Usage: drift-demo.sh BASE_URL USER:PASS DEVICE DEVICE_INSTANCE
# Needs `datumctl` (as $DATUMCTL, default `datumctl`) for the out-of-band step on the device instance.
set -eu
B=$1; A=$2; N=$3; INST=$4; DC=${DATUMCTL:-datumctl}
c() { curl -sS -u "$A" -H 'Content-Type: application/yang-data+json' -H 'Accept: application/yang-data+json' "$@"; }
D="$B/restconf/data/tailf-ncs:devices/device=$N"
oob() { $DC compute exec "$INST" -- sh -c "cd /tmp/netsim-run && printf '$1' | ncs-netsim cli-i $N >/dev/null"; }
echo "== 1. baseline (after sync-from)"; c -X POST "$D/sync-from" >/dev/null; c -X POST "$D/check-sync"
echo "== 2. out-of-band change on the device, NSO not involved"
oob 'enable\nconfigure terminal\nhostname core-sw-07\nsnmp-server community lab-ro RO\nend\nexit\n'
echo "== 3. NSO check-sync"; c -X POST "$D/check-sync"
echo "== 4. NSO compare-config (what changed)"; c -X POST "$D/compare-config"
echo "== 5. sync-from, then check-sync"; c -X POST "$D/sync-from" >/dev/null; c -X POST "$D/check-sync"
echo "== 6. cleanup on device"
oob 'enable\nconfigure terminal\nhostname ios0\nno snmp-server community lab-ro\nend\nexit\n'
