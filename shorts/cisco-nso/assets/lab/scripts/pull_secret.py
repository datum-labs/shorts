"""Print a registry pull Secret (kubernetes.io/dockerconfigjson) for `datumctl apply -f -`.

The token is read from a file and written only to standard output, so it never appears in a
command line, shell history or terminal. Pipe the output straight into datumctl.

Use a token that can only read packages (for GHCR: a fine-grained or classic token with
read:packages and nothing else). A Datum Secret is readable by anyone who can read the project's
Secrets.

Usage:
  python3 scripts/pull_secret.py REGISTRY USERNAME TOKEN_FILE [SECRET_NAME] | datumctl apply -f -
  e.g. python3 scripts/pull_secret.py ghcr.io YOUR-USER ~/.config/ghcr-read.token | datumctl apply -f -
SECRET_NAME defaults to registry-credentials, the name the manifests use.
"""

import base64
import json
import sys

if len(sys.argv) not in (4, 5):
    sys.exit(__doc__)
registry, user, token_file = sys.argv[1:4]
name = sys.argv[4] if len(sys.argv) == 5 else "registry-credentials"
token = open(token_file).read().strip()
if not token:
    sys.exit(f"{token_file} is empty")
if sys.stdout.isatty():
    sys.exit("refusing to print a Secret to a terminal; pipe it into `datumctl apply -f -`")

auth = base64.b64encode(f"{user}:{token}".encode()).decode()
config = {"auths": {registry: {"auth": auth}}}
print(json.dumps({
    "apiVersion": "v1",
    "kind": "Secret",
    "metadata": {"name": name},
    "type": "kubernetes.io/dockerconfigjson",
    "data": {".dockerconfigjson": base64.b64encode(json.dumps(config).encode()).decode()},
}))
