#!/bin/bash
# reader.sh <seconds> <outfile>: SSE tail through ALB; reconnect with Last-Event-ID; log arrival ms + seq + body
U=https://$(cat .url)/v1; T=$(cat ../geo/.token); end=$(( $(date +%s)+$1 )); last=""
while [ $(date +%s) -lt $end ]; do echo "$(date +%s%3N) CONNECT last=$last" >> $2
 while IFS= read -r line; do case "$line" in id:*) last=${line#id: };; data:*\"records\"*) echo "$line" | sed 's/^data: //' | jq -r --arg t "$(date +%s%3N)" '.records[]|"\($t) \(.seq_num) \(.body)"' >> $2;; event:\ error*) echo "$(date +%s%3N) SSE-ERROR" >> $2;; esac
 done < <(curl -sSN --speed-limit 1 --speed-time 8 -m $(( end-$(date +%s) )) -H "x-lab-token: $T" -H 's2-basin: ha-basin' -H 'accept: text/event-stream' ${last:+-H "last-event-id: $last"} "$U/streams/fo/records?seq_num=$( [ -z "$last" ] && echo 0 || echo 0)" 2>>$2.err)
 echo "$(date +%s%3N) DISCONNECT" >> $2; sleep 0.5; done
