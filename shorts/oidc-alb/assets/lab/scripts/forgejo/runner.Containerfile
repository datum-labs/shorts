FROM code.forgejo.org/forgejo/runner:13
USER root
RUN (apk add --no-cache curl jq nodejs git || (apt-get update && apt-get install -y curl jq git)) 2>&1 | tail -2
USER 1000
