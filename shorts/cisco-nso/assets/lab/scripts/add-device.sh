#!/bin/sh
# Register a netsim device in NSO over RESTCONF, then fetch host keys, connect, sync-from.
# Usage: add-device.sh BASE_URL USER:PASS NAME ADDRESS [PORT]
set -eu
B=$1; A=$2; N=$3; H=$4; PORT=${5:-10022}
c() { curl -sS -u "$A" -H 'Content-Type: application/yang-data+json' -H 'Accept: application/yang-data+json' "$@"; }
c -X PATCH "$B/restconf/data/tailf-ncs:devices" -d '{"tailf-ncs:devices":{
  "authgroups":{"group":[{"name":"netsim","default-map":{"remote-name":"admin","remote-password":"admin"}}]},
  "device":[{"name":"'"$N"'","address":"'"$H"'","port":'"$PORT"',"authgroup":"netsim",
   "device-type":{"cli":{"ned-id":"cisco-ios-cli-6.114:cisco-ios-cli-6.114","protocol":"ssh"}},
   "state":{"admin-state":"unlocked"}}]}}' -w 'add: HTTP %{http_code}\n'
for act in ssh/fetch-host-keys connect sync-from; do
  printf '%s: ' "$act"; c -X POST "$B/restconf/data/tailf-ncs:devices/device=$N/$act" -w '\n'
done
