#!/bin/bash
# roll kafka brokers one at a time, waiting for full ISR on topic geo
for m in ${@:-sjc iad dfw}; do node lab.cjs deploy g-kafka-$m >/dev/null; sleep 20
  for i in $(seq 1 40); do r=$(./x.sh $( [ $m = dfw ] && echo iad || echo dfw ) t/kafka.js "{op:'meta',topic:'geo'}" 2>/dev/null); n=$(echo "$r" | jq '[.result.parts[]?|select((.isr|length)==3)]|length' 2>/dev/null); echo "$(date +%T) $m fullISR=$n"; [ "$n" = 6 ] && break; sleep 10; done; done
