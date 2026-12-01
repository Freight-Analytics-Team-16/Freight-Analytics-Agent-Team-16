#!/bin/sh
# Task L5 section 2.5: after the Ollama update, re-run gemma4:12b and gpt-oss:20b on the 20 smoke explanations:
# S1 with seeds 7 and 11 (compare with L1b), S0 with seed 7 (only to record whether the upstream parsing is fixed).
set -u
LOG=data/interim/eval/l1b/logs
setp() { ssh gpu-host "Copy-Item C:\\ProgramData\\Remote-Admin\\ollama-server.log (\"C:\\ProgramData\\Remote-Admin\\ollama-server.\" + (Get-Date -Format yyyyMMdd-HHmmss) + \".log\"); Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL=$1'; powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1" | tr -d '\r'; }
for spec in "gemma4:12b-it-qat 12bv19 4" "gpt-oss:20b gptossv19 2"; do
  set -- $spec; M=$1; S=$2; P=$3
  setp $P
  uv run python scratch/eval/l1b_vram.py $M 32768 2>/dev/null > $LOG/vram_${S}_p${P}_32768.json
  python3 -c "import json; d=json.load(open('$LOG/vram_${S}_p${P}_32768.json')); print('$S', 'size', d['size'], 'vram', d['size_vram'], 'all_in_vram', d['all_in_vram'])"
  SEEDS="7 11" sh scratch/eval/l1b_smoke.sh $M $S $P 32768 1 S1
  SEEDS="7" sh scratch/eval/l1b_smoke.sh $M $S $P 32768 1 S0
done
echo "$(date +%H:%M) baseline done"
