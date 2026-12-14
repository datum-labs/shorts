#!/bin/bash
# Apply Secret then SecurityPolicy, log status and an unauthenticated probe every 5 s.
cd "${WORK:?set WORK to the folder with hosts.txt, secret.yaml, sp-bind.yaml}"; D="datumctl --project ${PROJECT:?set PROJECT}"
T=$(cut -d= -f2 hosts.txt); LOG=../evidence/bind-timeline.txt
ts(){ date -u +%H:%M:%S; }
echo "$(ts) probe before policy: $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 https://$T/)" >> $LOG
$D apply -f secret.yaml >/dev/null && echo "$(ts) Secret oidc-lab-bind-secret applied" >> $LOG
$D apply -f sp-bind.yaml >/dev/null && echo "$(ts) SecurityPolicy oidc-lab-bind applied" >> $LOG
last=""
for i in $(seq 1 36); do
  st=$($D get securitypolicy oidc-lab-bind -o jsonpath='{.status.ancestors[0].conditions[*].reason}' 2>/dev/null)
  pr=$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 10 https://$T/ | sed -E 's/\?.*/?.../')
  cur="status=[$st] probe=$pr"; [ "$cur" != "$last" ] && echo "$(ts) $cur" >> $LOG; last=$cur
  sleep 5
done
echo "$(ts) end" >> $LOG
