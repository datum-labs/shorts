cd /tmp; until wget -q -O s2.zip "$S2URL"; do echo "download retry"; sleep 3; done; unzip -o -q s2.zip; S2=$(find /tmp -name s2 -type f | head -1); chmod +x $S2; echo "got $S2"
ME=$(hostname).instances.datum.internal; ts(){ date +%T.%N | cut -c1-12; }
peer(){ for h in $PEERS; do [ "$h" = "$ME" ] && continue; wget -q -T 1 -O /dev/null "http://$h/health" 2>/dev/null && return 0; done; return 1; }
while true; do
  while peer; do sleep 1; done
  echo "$(ts) no healthy peer; backoff $((RANK*20))s"; sleep $((RANK*20)); peer && { echo "$(ts) peer recovered, stay standby"; continue; }
  echo "$(ts) PROMOTE"; t0=$(date +%s); $S2 lite --bucket lab --path ha & P=$!; up=0; bad=0
  while kill -0 $P 2>/dev/null; do
    if wget -q -T 2 -O /dev/null http://127.0.0.1/health 2>/dev/null; then [ $up = 0 ] && echo "$(ts) HEALTHY after $(( $(date +%s)-t0 ))s"; up=1; bad=0
    else bad=$((bad+1)); if [ $up = 1 ] && [ $bad -ge 3 ]; then echo "$(ts) FENCED/unhealthy -> step down"; kill $P; wait $P; break; fi
      if [ $up = 0 ] && [ $(( $(date +%s)-t0 )) -gt 60 ]; then echo "$(ts) never healthy -> give up"; kill $P; wait $P; break; fi; fi; sleep 1; done
  echo "$(ts) lite exited"; sleep 2
done
