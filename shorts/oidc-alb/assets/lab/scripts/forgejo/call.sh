#!/usr/bin/env bash
# usage: call.sh LABEL AUDIENCE|- [extra curl args...]   (Forgejo Actions; never prints the token)
set -uo pipefail
LABEL=$1; AUD=$2; shift 2
URL="$ACTIONS_ID_TOKEN_REQUEST_URL"; [ "$AUD" != "-" ] && URL="$URL&audience=$AUD"
TOKEN=$(curl -sS -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" "$URL" | jq -r .value)
echo "::add-mask::$TOKEN"
claims=$(echo "$TOKEN" | cut -d. -f2 | tr '_-' '/+' | jq -R '. as $s | ($s + ("="*((4-($s|length)%4)%4))) | @base64d | fromjson | {aud,sub,ref,event_name,lifetime_s:(.exp-.iat)}' -c)
echo "[$LABEL] token claims: $claims"
for n in 1 2; do
  out=$(curl -s --max-time 30 -D /tmp/hdr.$$ -o /tmp/body.$$ -w '%{http_code} %{time_total}' -H "Authorization: Bearer $TOKEN" "$@" "https://$GW_HOST/")
  code=${out% *}; tt=${out#* }
  if [ "$code" = 200 ]; then
    info=$(jq -c '{origin:(.os.hostname|sub("oidc-lab-";"")|.[0:6]), fj_event:.headers["x-fj-event"], fj_repo:.headers["x-fj-repo"], fj_ref:.headers["x-fj-ref"], fj_wf:.headers["x-fj-wf"], x_plan:.headers["x-plan"], authz_at_origin:(.headers.authorization!=null)}' /tmp/body.$$ 2>/dev/null)
  else info="\"body\":\"$(head -c 200 /tmp/body.$$ | tr -d '\n"' | tr -s ' ')\""; fi
  echo "[$LABEL] call#$n status=$code time_total=${tt}s $info"
done
cs=$(curl -s --max-time 30 -o /dev/null -w '%{http_code}' "https://$CTRL_HOST/"); echo "[$LABEL] control(no-policy ALB, no token) status=$cs"
