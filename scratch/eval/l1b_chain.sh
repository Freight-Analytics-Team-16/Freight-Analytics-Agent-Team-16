#!/bin/sh
# Task L1b: per model, pick the server settings by the pre-registered rule (largest p of 4, 2, 1 with the model
# entirely in GPU memory at num_ctx 32768; then num_ctx 24576, 16384 at p = 1; "partial" models: p = 1, 32768),
# run the render check (step 2 check 4) and the step-4 smoke matrix.
# Usage: sh scratch/eval/l1b_chain.sh "<tag> <short> <full|partial>" ...
set -u
LOG=data/interim/eval/l1b/logs
mkdir -p $LOG
setp() {
  ssh gpu-host "Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL=$1'; powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1" | tr -d '\r'
}
for spec in "$@"; do
  set -- $spec
  M=$1; S=$2; MODE=$3
  chosen=""
  if [ "$MODE" = partial ]; then
    setp 1
    uv run python scratch/eval/l1b_vram.py $M 32768 2>/dev/null > $LOG/vram_${S}_p1_32768.json
    chosen="1 32768"
  else
    for pc in "4 32768" "2 32768" "1 32768" "1 24576" "1 16384"; do
      set -- $pc
      setp $1
      uv run python scratch/eval/l1b_vram.py $M $2 2>/dev/null > $LOG/vram_${S}_p$1_$2.json
      if grep -q '"all_in_vram": true' $LOG/vram_${S}_p$1_$2.json; then chosen="$1 $2"; break; fi
    done
  fi
  if [ -z "$chosen" ]; then echo "$(date +%H:%M) $S: does not fit in GPU memory with p=1 and num_ctx 16384; not run"; continue; fi
  set -- $chosen
  P=$1; CTX=$2
  echo "$(date +%H:%M) $S: p=$P num_ctx=$CTX $(python3 -c "import json; d=json.load(open('$LOG/vram_${S}_p${P}_${CTX}.json')); print('size', d['size'], 'vram', d['size_vram'], 'share', d['vram_share'], 'caps', d['capabilities'])")"
  ssh gpu-host 'nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader' | tr -d '\r' | sed "s/^/$S nvidia-smi: /"
  THINK=$(grep -q '"thinking"' $LOG/vram_${S}_p${P}_${CTX}.json && echo 1 || echo 0)
  uv run python scratch/eval/l1b_render.py $M > $LOG/render_$S.json 2>/dev/null
  python3 -c "import json; d=json.load(open('$LOG/render_$S.json')); d.pop('nullable_fields_rendering', None); print('$S render', d)"
  sh scratch/eval/l1b_smoke.sh $M $S $P $CTX $THINK
done
echo "$(date +%H:%M) chain done"
