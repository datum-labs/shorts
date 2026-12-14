#!/usr/bin/env bash
# usage: call.sh LABEL AUDIENCE|- "SLEEP1 SLEEP2 ..." [extra curl args...]
# Mints a GitHub Actions OIDC token, calls the Datum ALB with it, prints ONE summary line per call. Never prints the token.
set -uo pipefail
LABEL=$1; AUD=$2; SLEEPS=$3; shift 3
URL="$ACTIONS_ID_TOKEN_REQUEST_URL"; [ "$AUD" != "-" ] && URL="$URL&audience=$AUD"
RESP=$(curl -sS -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" "$URL")
TOKEN=$(echo "$RESP" | jq -r .value); echo "::add-mask::$TOKEN"
claims=$(python3 - "$TOKEN" <<'P'
import sys,json,base64
p=sys.argv[1].split('.')[1]; p+='='*(-len(p)%4); c=json.loads(base64.urlsafe_b64decode(p))
print(json.dumps({k:c.get(k) for k in ('aud','sub','environment','ref','event_name')}|{'lifetime_s':c['exp']-c['iat']}))
P
)
echo "[$LABEL] token claims: $claims"
n=0
for s in 0 $SLEEPS; do
  n=$((n+1)); [ "$s" != 0 ] && sleep "$s"
  out=$(curl -s --max-time 30 -D /tmp/hdr.$$ -o /tmp/body.$$ -w '%{http_code} %{time_total}' -H "Authorization: Bearer $TOKEN" "$@" "https://$GW_HOST/")
  code=${out% *}; tt=${out#* }
  if [ "$code" = 200 ]; then
    info=$(jq -c '{origin:(.os.hostname|sub("oidc-lab-";"")|.[0:6]), x_plan:.headers["x-plan"], x_repo:.headers["x-repo"], x_ref:.headers["x-ref"], x_event:.headers["x-event"], x_wf:.headers["x-wf"], authz_at_origin:(.headers.authorization!=null)}' /tmp/body.$$ 2>/dev/null)
  else info="\"body\":\"$(head -c 300 /tmp/body.$$ | tr -d '\n"' | tr -s ' ')\" hdr:$(grep -a -i -E '^(server|via|x-request-id|x-envoy-[a-z-]+|content-type|www-authenticate):' /tmp/hdr.$$ | tr -d '\r' | tr '\n' '|')"; fi
  echo "[$LABEL] call#$n after_sleep=${s}s status=$code time_total=${tt}s $info"
done
if [ -n "${CTRL_HOST:-}" ]; then
  for i in 1 2 3; do cs=$(curl -s --max-time 30 -o /dev/null -w '%{http_code} %{time_total}' "https://$CTRL_HOST/"); echo "[$LABEL] control(no-policy ALB, no token) #$i status=$cs"; done
fi
