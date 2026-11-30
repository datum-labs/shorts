#!/bin/bash
# writer.sh <seconds> <outfile>: append one record every ~250ms through the ALB, log ms status owner router seq
U=https://$(cat .url)/v1; T=$(cat ../geo/.token); end=$(( $(date +%s)+$1 )); i=0
while [ $(date +%s) -lt $end ]; do i=$((i+1)); t=$(date +%s%3N)
 r=$(curl -sS -m 5 -D /tmp/claude-1000/hdr -H "x-lab-token: $T" -H 's2-basin: ha-basin' -H 'content-type: application/json' -d "{\"records\":[{\"body\":\"w$i\"}]}" $U/streams/fo/records 2>&1)
 code=$(grep -E '^HTTP/' /tmp/claude-1000/hdr | tail -1 | awk '{print $2}'); own=$(grep -i x-s2-owner /tmp/claude-1000/hdr | awk '{print $2}' | tr -d '\r'); rt=$(grep -i x-router /tmp/claude-1000/hdr | awk '{print $2}' | tr -d '\r')
 seq=$(echo "$r" | jq -r '.start.seq_num // empty' 2>/dev/null); echo "$t w$i ${code:-ERR} ${own:--} ${rt:--} ${seq:--} $(( $(date +%s%3N)-t ))ms" >> $2; sleep 0.25; done
