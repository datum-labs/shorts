#!/bin/sh
# Simulated Cisco IOS devices (ncs-netsim) listening on IPv6 for an NSO on the same gVPC.
# Env: NETSIM_DEVICES (default 1), NETSIM_PREFIX (default "ios" -> ios0, ios1...).
# CLI over SSH :10022, NETCONF over SSH :12022. Default netsim login admin/admin: LAB ONLY.
set -eu
N=${NETSIM_DEVICES:-1}
P=${NETSIM_PREFIX:-ios}
mkdir -p /tmp/netsim-run && cd /tmp/netsim-run
ncs-netsim create-network /nso/run/packages/cisco-ios-cli-6.114 "$N" "$P" >/dev/null
for f in netsim/"$P"/*/confd.conf; do
  # bind IPv6 (dual-stack) instead of IPv4 0.0.0.0: Datum instances are IPv6-only
  sed -i 's#<ip>0.0.0.0</ip>#<ip>::</ip>#; /<port>10022<\/port>/i\      <ip>::</ip>' "$f"
done
ncs-netsim start
ncs-netsim list
exec tail -F netsim/"$P"/*/logs/devel.log 2>/dev/null || exec sleep infinity
