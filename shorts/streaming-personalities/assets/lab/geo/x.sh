#!/bin/bash
# x.sh <metro> <script.js> [js-args-object] : submit script to metro's agent via ALB, poll for result
U=$(cat "$(dirname $0)/.url"); T=$(cat "$(dirname $0)/.token"); m=$1; f=$(mktemp)
printf 'const A=%s;\n' "${3:-{\}}" | cat - "$2" > $f
id=$(curl -sS --fail-with-body -H "x-lab-token: $T" -H "x-tmo: ${TMO:-600000}" --data-binary @$f "$U/$m/run") || { echo "submit failed: $id"; exit 1; }; rm -f $f
for i in $(seq 1 600); do j=$(curl -sS -H "x-lab-token: $T" "$U/$m/job/$id"); [ "$(echo "$j" | jq -r .done 2>/dev/null)" = true ] && { echo "$j" | jq -r .out; exit 0; }; sleep 2; done; echo "poll timeout: $j"
