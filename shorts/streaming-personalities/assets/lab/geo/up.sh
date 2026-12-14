#!/bin/bash
U=$(cat "$(dirname $0)/.url"); T=$(cat "$(dirname $0)/.token")
for m in ${@:-dfw iad sjc}; do gzip -9c runner.cjs | curl -sS -H "x-lab-token: $T" --data-binary @- "$U/$m/up"; echo " $m"; done
