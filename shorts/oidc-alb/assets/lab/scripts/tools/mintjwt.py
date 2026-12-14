#!/usr/bin/env python3
"""Mint, decode and verify test JWTs (RS256 or alg=none).

Standard library + the `openssl` CLI only. Nothing is verified against
iss/aud/sub; verify checks the signature (RS256) and the exp claim only.

Subcommands:
  genkey --kid KID --out DIR [--add]
  mint   --key K.pem --kid KID --iss ISS --aud AUD [--sub S] [--exp-offset N]
         [--claim n=v ...] [--claim-json n=JSON ...] [--alg RS256|none]
         [--typ JWT] [--bad-sig]
  decode TOKEN
  verify --jwks jwks.json TOKEN
"""
import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def die(msg: str):
    sys.exit(f"error: {msg}")


def run(args, input_bytes=None):
    p = subprocess.run(args, input=input_bytes, capture_output=True)
    if p.returncode != 0:
        die(f"{args[0]} {args[1]} failed: {p.stderr.decode(errors='replace').strip()}")
    return p


def int_to_b64u(n: int) -> str:
    return b64u(n.to_bytes((n.bit_length() + 7) // 8, "big"))


def split_kv(item: str):
    if "=" not in item:
        die(f"claim must be name=value, got: {item}")
    name, value = item.split("=", 1)
    if not name:
        die(f"empty claim name in: {item}")
    return name, value


# ---------------------------------------------------------------- genkey
def cmd_genkey(a):
    os.makedirs(a.out, exist_ok=True)
    key_path = os.path.join(a.out, f"{a.kid}.key.pem")
    pub_path = os.path.join(a.out, f"{a.kid}.pub.pem")
    jwks_path = os.path.join(a.out, "jwks.json")

    keys = []
    if a.add and os.path.exists(jwks_path):
        with open(jwks_path) as f:
            keys = json.load(f)["keys"]
        if any(k.get("kid") == a.kid for k in keys):
            die(f"kid {a.kid} already present in {jwks_path}")
    elif not a.add and os.path.exists(jwks_path):
        print(f"note: overwriting {jwks_path} (use --add to append)", file=sys.stderr)

    run(["openssl", "genrsa", "-out", key_path, "2048"])
    run(["openssl", "rsa", "-in", key_path, "-pubout", "-out", pub_path])

    mod = run(["openssl", "rsa", "-pubin", "-in", pub_path, "-noout", "-modulus"]).stdout.decode()
    m = re.search(r"Modulus=([0-9A-Fa-f]+)", mod)
    if not m:
        die("could not parse modulus from openssl output")
    n = int(m.group(1), 16)
    text = run(["openssl", "rsa", "-pubin", "-in", pub_path, "-noout", "-text"]).stdout.decode()
    e_m = re.search(r"Exponent:\s*(\d+)", text)
    if not e_m:
        die("could not parse exponent from openssl output")
    e = int(e_m.group(1))

    keys.append({"kty": "RSA", "use": "sig", "alg": "RS256", "kid": a.kid,
                 "n": int_to_b64u(n), "e": int_to_b64u(e)})
    with open(jwks_path, "w") as f:
        json.dump({"keys": keys}, f, indent=2)
        f.write("\n")
    print(f"wrote {key_path}, {pub_path}, {jwks_path} ({len(keys)} key(s) in JWKS)")


# ---------------------------------------------------------------- mint
def cmd_mint(a):
    now = int(time.time())
    header = {"alg": a.alg, "typ": a.typ, "kid": a.kid}
    payload = {}
    if a.iss is not None:
        payload["iss"] = a.iss
    if a.aud is not None:
        payload["aud"] = a.aud
    if a.sub is not None:
        payload["sub"] = a.sub
    payload["iat"] = now
    payload["nbf"] = now
    payload["exp"] = now + a.exp_offset
    payload["jti"] = secrets.token_urlsafe(16)
    for item in a.claim or []:
        name, value = split_kv(item)
        payload[name] = value
    for item in a.claim_json or []:
        name, value = split_kv(item)
        try:
            payload[name] = json.loads(value)
        except json.JSONDecodeError as ex:
            die(f"--claim-json {name}: invalid JSON ({ex})")

    signing_input = (b64u(json.dumps(header, separators=(",", ":")).encode()) + "." +
                     b64u(json.dumps(payload, separators=(",", ":")).encode()))

    if a.alg == "none":
        if a.bad_sig:
            die("--bad-sig needs a signed token (not alg none)")
        token = signing_input + "."
    else:
        if not a.key:
            die("--key is required for RS256")
        # Signing input goes on stdin; no secret or payload on the command line.
        sig = run(["openssl", "dgst", "-sha256", "-sign", a.key],
                  input_bytes=signing_input.encode()).stdout
        if a.bad_sig:
            # Flip the lowest bit of the last signature byte. That changes the
            # final base64url character (it always holds the last data bit).
            sig = sig[:-1] + bytes([sig[-1] ^ 0x01])
        token = signing_input + "." + b64u(sig)
    sys.stdout.write(token + "\n")


# ---------------------------------------------------------------- decode
def split_token(token: str):
    parts = token.strip().split(".")
    if len(parts) != 3:
        die("token must have 3 dot-separated parts")
    return parts


def cmd_decode(a):
    h, p, s = split_token(a.token)
    print("header:")
    print(json.dumps(json.loads(b64u_dec(h)), indent=2))
    print("payload:")
    print(json.dumps(json.loads(b64u_dec(p)), indent=2))
    if s:
        print(f"signature: present ({len(s)} base64url chars) - NOT verified")
    else:
        print("signature: empty (unsigned) - NOT verified")


# ---------------------------------------------------------------- verify
def der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def der(tag: int, content: bytes) -> bytes:
    return bytes([tag]) + der_len(len(content)) + content


def der_uint(raw: bytes) -> bytes:
    if raw[0] & 0x80:
        raw = b"\x00" + raw
    return der(0x02, raw)


def spki_pem(n: int, e: int) -> str:
    """Build a PEM SubjectPublicKeyInfo for an RSA key from n and e."""
    n_raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    e_raw = e.to_bytes((e.bit_length() + 7) // 8, "big")
    rsa_pub = der(0x30, der_uint(n_raw) + der_uint(e_raw))
    # AlgorithmIdentifier: rsaEncryption (1.2.840.113549.1.1.1) + NULL
    alg_id = der(0x30, bytes.fromhex("06092a864886f70d010101" "0500"))
    spki = der(0x30, alg_id + der(0x03, b"\x00" + rsa_pub))
    body = base64.b64encode(spki).decode()
    lines = [body[i:i + 64] for i in range(0, len(body), 64)]
    return "-----BEGIN PUBLIC KEY-----\n" + "\n".join(lines) + "\n-----END PUBLIC KEY-----\n"


def cmd_verify(a):
    with open(a.jwks) as f:
        jwks = json.load(f)
    h, p, s = split_token(a.token)
    header = json.loads(b64u_dec(h))
    payload = json.loads(b64u_dec(p))
    alg = header.get("alg")
    kid = header.get("kid")

    sig_ok, sig_reason = False, ""
    if alg == "none":
        sig_reason = "alg=none, token is unsigned"
    elif alg != "RS256":
        sig_reason = f"unsupported alg {alg!r}"
    elif not s:
        sig_reason = "empty signature"
    else:
        keys = [k for k in jwks.get("keys", []) if k.get("kid") == kid]
        if not keys:
            sig_reason = f"no key with kid {kid!r} in JWKS"
        else:
            jwk = keys[0]
            n = int.from_bytes(b64u_dec(jwk["n"]), "big")
            e = int.from_bytes(b64u_dec(jwk["e"]), "big")
            with tempfile.TemporaryDirectory() as td:
                pub = os.path.join(td, "pub.pem")
                data = os.path.join(td, "data")
                sigf = os.path.join(td, "sig")
                with open(pub, "w") as f:
                    f.write(spki_pem(n, e))
                with open(data, "wb") as f:
                    f.write(f"{h}.{p}".encode())
                with open(sigf, "wb") as f:
                    f.write(b64u_dec(s))
                p_ver = subprocess.run(["openssl", "dgst", "-sha256", "-verify", pub,
                                        "-signature", sigf, data], capture_output=True)
            if p_ver.returncode == 0 and b"Verified OK" in p_ver.stdout:
                sig_ok = True
            else:
                sig_reason = "signature does not match key"

    now = time.time()
    exp = payload.get("exp")
    if exp is None:
        exp_status, exp_ok = "no exp claim", True
    elif now >= exp:
        exp_status, exp_ok = f"EXPIRED ({int(now - exp)}s ago)", False
    else:
        exp_status, exp_ok = f"valid for {int(exp - now)}s more", True

    print(f"signature: {'OK' if sig_ok else 'FAIL (' + sig_reason + ')'}")
    print(f"exp: {exp_status}")
    print(f"iss: {payload.get('iss')}  (printed only; not checked by verify)")
    print(f"aud: {payload.get('aud')}  (printed only; not checked by verify)")
    if sig_ok and exp_ok:
        print("RESULT: OK")
        return 0
    reasons = []
    if not sig_ok:
        reasons.append(sig_reason)
    if not exp_ok:
        reasons.append("token expired")
    print("RESULT: FAIL - " + "; ".join(reasons))
    return 1


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("genkey", help="generate RSA-2048 key + JWKS")
    g.add_argument("--kid", required=True)
    g.add_argument("--out", required=True, help="output directory")
    g.add_argument("--add", action="store_true", help="append key to existing jwks.json")
    g.set_defaults(func=cmd_genkey)

    m = sub.add_parser("mint", help="print a compact JWT to stdout")
    m.add_argument("--key", help="private key PEM (RS256)")
    m.add_argument("--kid", required=True)
    m.add_argument("--iss", required=True)
    m.add_argument("--aud", required=True)
    m.add_argument("--sub")
    m.add_argument("--exp-offset", type=int, default=600, help="seconds from now (negative = past)")
    m.add_argument("--claim", action="append", metavar="NAME=VALUE", help="string claim")
    m.add_argument("--claim-json", action="append", metavar="NAME=JSON", help="JSON-typed claim")
    m.add_argument("--alg", default="RS256", choices=["RS256", "none"])
    m.add_argument("--typ", default="JWT")
    m.add_argument("--bad-sig", action="store_true", help="corrupt the signature after signing")
    m.set_defaults(func=cmd_mint)

    d = sub.add_parser("decode", help="print header and payload (no verification)")
    d.add_argument("token")
    d.set_defaults(func=cmd_decode)

    v = sub.add_parser("verify", help="verify RS256 signature against JWKS and report exp")
    v.add_argument("--jwks", required=True)
    v.add_argument("token")
    v.set_defaults(func=cmd_verify)

    a = ap.parse_args()
    rc = a.func(a)
    sys.exit(rc or 0)


if __name__ == "__main__":
    main()
