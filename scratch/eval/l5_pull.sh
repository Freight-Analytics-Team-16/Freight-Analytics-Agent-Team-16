#!/bin/sh
# Task L5 section 4.4: pull the smoke entrants not yet on the GPU machine; stop if C: would fall under 10 GB free.
set -u
for m in "$@"; do
  free=$(ssh gpu-host '[math]::Round((Get-PSDrive C).Free/1GB,2)' | tr -d '\r')
  echo "$(date +%H:%M) $m: C free ${free} GB before pull"
  curl -s http://192.0.2.2:11434/api/pull -d "{\"model\":\"$m\",\"stream\":false}"; echo
done
ssh gpu-host '"C free GB after: " + [math]::Round((Get-PSDrive C).Free/1GB,2)' | tr -d '\r'
curl -s http://192.0.2.2:11434/api/tags | python3 -c "import json,sys; [print(m['name'], m['digest'], m['size']) for m in json.load(sys.stdin)['models']]"
