"""Print the datum-cnso-env Secret manifest built from .env, for `datumctl apply -f -`."""

import json
import sys

data = {}
for line in open(sys.argv[1] if len(sys.argv) > 1 else ".env"):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    data[key.strip()] = value.strip()

# NSO reads a `$0$` prefix as "cleartext password".
data["ADMIN_PASSWORD"] = "$0$" + data.pop("NSO_ADMIN_PASSWORD")

print(json.dumps({
    "apiVersion": "v1",
    "kind": "Secret",
    "metadata": {"name": "datum-cnso-env"},
    "type": "Opaque",
    "stringData": {"ADMIN_PASSWORD": data["ADMIN_PASSWORD"]},
}))
