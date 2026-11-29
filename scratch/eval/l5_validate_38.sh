#!/bin/sh
# Task L5 section 3.8 validation: the schema path without `tools`, gemma4:12b and gpt-oss:20b, seeds 7 and 11,
# the 20 smoke explanations (those that hit HTTP 500 under S1-tools included); render check first.
set -u
LOG=data/interim/eval/l1b/logs
setp() { ssh gpu-host "Copy-Item C:\\ProgramData\\Remote-Admin\\ollama-server.log (\"C:\\ProgramData\\Remote-Admin\\ollama-server.\" + (Get-Date -Format yyyyMMdd-HHmmss) + \".log\"); Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL=$1'; powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1" | tr -d '\r'; }
for spec in "gemma4:12b-it-qat 12bnt 4" "gpt-oss:20b gptossnt 2"; do
  set -- $spec; M=$1; S=$2; P=$3
  setp $P
  uv run python scratch/eval/l1b_render.py $M schema > $LOG/render_${S}_schema.json 2>/dev/null
  python3 -c "import json; d=json.load(open('$LOG/render_${S}_schema.json')); d.pop('nullable_fields_rendering', None); print('$S render', {k: d.get(k) for k in ('system_prompt_whole_but_trailing_whitespace','tool_description_whole','missing_properties','missing_enums','prompt_tokens','fits')})"
  SEEDS="7 11" sh scratch/eval/l1b_smoke.sh $M $S $P 32768 1 S1
done
echo "$(date +%H:%M) validation done"
