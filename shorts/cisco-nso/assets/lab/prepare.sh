#!/bin/bash
# Load Cisco's NSO production image from the signed free-trial bundle into local Podman storage,
# and unpack the Cisco IOS NED into ./packages/ (the Containerfile copies it into the image).
#
# Get the bundle from Cisco, under Cisco's terms. This script does not run Cisco's installer script.
# It copies files out of the bundle's archive by exact name, then checks the image archive and the
# NED archive with Cisco's own verification program and command (see README.signature in the bundle).
# If a signature check fails, the script stops before loading anything.
#
# Usage: ./prepare.sh [path/to/nso-*.container-image-prod.linux.x86_64.signed.bin]
#
# Needs: bash, GNU tar or bsdtar, gzip, python3 (3.6 or later), openssl, podman.
# Cisco's verification program downloads two Cisco CA certificates from www.cisco.com and checks
# them against SHA-256 hashes written in the program. To use copies you already have, set
# CISCO_CA_DIR to a directory that holds crcam2.cer and innerspace.cer.
# Unpacking needs about 1.5 GB in TMPDIR; set TMPDIR to a directory on disk if /tmp is small.
set -euo pipefail
BIN=${1:-$HOME/nso-6.7-freetrial.container-image-prod.linux.x86_64.signed.bin}
[ -f "$BIN" ] || { echo "bundle not found: $BIN" >&2; exit 1; }
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

SKIP=$(awk '/^#__BEGIN_SELF_EXTRACT_ARCHIVE__#/ {print NR+1; exit 0}' "$BIN")
[ -n "$SKIP" ] || { echo "not a self-extracting NSO bundle: $BIN" >&2; exit 1; }
payload() { tail -n +"$SKIP" "$BIN"; }

# Find exact member names. No wildcard matching in tar, so GNU tar and bsdtar behave the same.
payload | tar -tzf - > "$WORK/members.txt"
pick() { # pick <regex>: the one member whose name, without a leading ./, matches
  local m; m=$(sed 's|^\./||' "$WORK/members.txt" | grep -E "$1" || true)
  [ "$(printf '%s\n' "$m" | grep -c .)" = 1 ] || { echo "expected one member matching $1, found: ${m:-none}" >&2; exit 1; }
  grep -xE "(\./)?$m" "$WORK/members.txt"
}
IMG=$(pick '^nso-[0-9.]+\.container-image-prod\.linux\.x86_64\.tar\.gz$')
NED=$(pick '^ncs-[0-9.]+-cisco-ios-[0-9.]+\.tar\.gz$')
VFY=$(pick '^cisco_x509_verify_release\.py3$')
CER=$(pick '^tailf\.cer$')

echo "tar: $(tar --version | head -1)"
payload | tar -zxf - -C "$WORK" "$IMG" "$IMG.signature" "$NED" "$NED.signature" "$VFY" "$CER"

# Signature checks, with the command from Cisco's README.signature.
CA_ARGS=()
[ -n "${CISCO_CA_DIR:-}" ] && CA_ARGS=(-c "$(cd "$CISCO_CA_DIR" && pwd)")
for f in "$IMG" "$NED"; do
  echo "== verifying $(basename "$f")"
  (cd "$WORK" && python3 "$VFY" -e "$CER" -i "$f" -s "$f.signature" -v dgst --algo sha512 "${CA_ARGS[@]}")
done

podman load -i "$WORK/$IMG"
mkdir -p packages && tar -xzf "$WORK/$NED" -C packages
ls packages/
