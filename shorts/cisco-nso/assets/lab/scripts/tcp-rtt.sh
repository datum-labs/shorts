#!/bin/bash
# 10 TCP connects to host:port, print ms for each and the median. Run inside the NSO instance.
H=$1; P=$2; v=()
for i in $(seq 1 10); do s=$(date +%s%N); timeout 5 bash -c "</dev/tcp/$H/$P" 2>/dev/null || { echo fail; continue; }; e=$(date +%s%N); v+=($(( (e-s)/1000000 ))); done
echo "$H:$P samples(ms)=${v[*]} median=$(printf '%s\n' "${v[@]}" | sort -n | sed -n "$(( (${#v[@]}+1)/2 ))p")"
