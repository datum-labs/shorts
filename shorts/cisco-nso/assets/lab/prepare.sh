#!/bin/bash
# Load Cisco's NSO production image from the signed installer into local podman storage.
# Does NOT execute the vendor script; it only slices the embedded OCI archive out of it.
# Usage: ./prepare.sh [path/to/nso-*.container-image-prod.linux.x86_64.signed.bin]
# Also unpacks the cisco-ios NED into ./packages/ (the Containerfile bakes it in).
# Signature verification (cisco_x509_verify_release.py3 + tailf.cer) is not done here.
set -euo pipefail
BIN=${1:-$HOME/nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

SKIP=$(awk '/^#__BEGIN_SELF_EXTRACT_ARCHIVE__#/ {print NR+1;exit 0;}' "$BIN")
[ -n "$SKIP" ] || { echo "not a self-extracting NSO bin" >&2; exit 1; }
tail -n +"$SKIP" "$BIN" | tar -zxf - -C "$WORK" 'nso-*.container-image-prod.linux.x86_64.tar.gz'
podman load -i "$WORK"/nso-*.container-image-prod.linux.x86_64.tar.gz

tail -n +"$SKIP" "$BIN" | tar -zxf - -C "$WORK" 'ncs-*-cisco-ios-*.tar.gz'
mkdir -p packages && tar -xzf "$WORK"/ncs-*-cisco-ios-*.tar.gz -C packages
