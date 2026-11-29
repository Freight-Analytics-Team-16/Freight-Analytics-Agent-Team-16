#!/bin/sh
# Task L5 section 4.5 (Supplement L5, deviations L5-1..3): smoke runs on the 3.8 schema path (no tools sent).
# Per model, in screening rank order: parallel slots p (largest of 4, 2, 1 with size_vram == size at num_ctx 32768),
# settings A (S1, think false), B (S1 + think true, only if the model lists thinking), C (S1 + temperature 0),
# seeds 7 and 11; then the chosen setting (l5_choose.py) with seed 13. 5-hour limit for all smoke runs: a model that
# would start after the limit is skipped and named.
# Between runs the chain waits while data/interim/eval/l5/PAUSE exists (GPU gaps for the gpt-oss harmony checks);
# after a pause the model's server settings are applied again.
# Usage: sh scratch/eval/l5_smoke.sh "<ollama tag> <short>" ...
set -u
L5=data/interim/eval/l5
LOG=$L5/logs
mkdir -p $LOG
T0=$(date +%s)
LIMIT=$((5 * 3600))
setp() { ssh gpu-host "Copy-Item C:\\ProgramData\\Remote-Admin\\ollama-server.log (\"C:\\ProgramData\\Remote-Admin\\ollama-server.\" + (Get-Date -Format yyyyMMdd-HHmmss) + \".log\"); Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL=$1'; powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1" | tr -d '\r'; }
gate() {  # wait for PAUSE to clear; return 0 if a pause happened
  [ -e $L5/PAUSE ] || return 1
  echo "$(date +%H:%M) paused (PAUSE present)"
  while [ -e $L5/PAUSE ]; do sleep 20; done
  echo "$(date +%H:%M) resumed"
  return 0
}
run1() {  # model short p setting seed
  M=$1; S=$2; P=$3; st=$4; seed=$5
  if gate; then setp $P; fi
  think=0; temp=default
  case $st in B) think=1;; C) temp=0;; esac
  SRV="FLASH_ATTENTION=1 KV_CACHE_TYPE=f16 MAX_LOADED_MODELS=1 NUM_PARALLEL=$P num_ctx=32768 KEEP_ALIVE=30m Ollama $(curl -s http://192.0.2.2:11434/api/version | python3 -c "import json,sys; print(json.load(sys.stdin)['version'])") RTX4080"
  echo "$(date +%H:%M) $S $st seed $seed start"
  FL_LLM_BACKEND=ollama FL_LOCAL_MODEL=$M FL_LOCAL_URL=http://192.0.2.2:11434 FL_LOCAL_SEED=$seed FL_LOCAL_NUM_CTX=32768 \
    FL_LOCAL_OUTPUT=schema FL_LOCAL_THINK=$think FL_LOCAL_TEMPERATURE=$temp \
    uv run python scratch/eval/l1_run.py --tag "L5$S$st"s$seed --sets smoke_dev --workers $P --server-settings "$SRV" \
    > $LOG/smoke_$S${st}s$seed.log 2>&1
  run=$(ls -d data/interim/runs/*-L1SmokeL5$S${st}s$seed-* 2>/dev/null | tail -1 | xargs basename)
  [ -n "$run" ] || { echo "$(date +%H:%M) $S $st seed $seed: no run directory (see $LOG/smoke_$S${st}s$seed.log)"; tail -3 $LOG/smoke_$S${st}s$seed.log; return; }
  uv run python scratch/eval/l1b_eval.py smoke --run $run --raw data/interim/runs/$run/raw_answers.jsonl > $LOG/eval_$run.json 2>$LOG/eval_$run.err
  python3 -c "import json; d=json.load(open('$LOG/eval_$run.json')); print('$(date +%H:%M)', '$S $st seed $seed', 'ff', d['format_failure'], 'server_err', d['server_errors'], 'timeouts', d['timeouts'], 'screen', d['screening'], 'repair', d['repair_rounds'], 'agree', d['sum_agrees']['local'], '/', d['sum_agrees']['comparable'], 'sec', d['seconds']['screen_plus_reading_seconds_median'], 'wall', d['wall_minutes'])" || tail -3 $LOG/eval_$run.err
}
for spec in "$@"; do
  set -- $spec; M=$1; S=$2
  el=$(( $(date +%s) - T0 ))
  if [ $el -ge $LIMIT ]; then echo "$(date +%H:%M) $S ($M): skipped, 5-hour smoke limit reached after $((el / 60)) min"; continue; fi
  gate || true
  P=0
  for p in 4 2 1; do
    setp $p
    uv run python scratch/eval/l1b_vram.py $M 32768 > $LOG/vram_${S}_p${p}.json 2>$LOG/vram_${S}_p${p}.err
    if python3 -c "import json,sys; sys.exit(0 if json.load(open('$LOG/vram_${S}_p${p}.json'))['all_in_vram'] else 1)" 2>/dev/null; then P=$p; break; fi
  done
  python3 -c "import json; d=json.load(open('$LOG/vram_${S}_p${P:-1}.json')); print('$(date +%H:%M) $S p=$P', {k: d[k] for k in ('size','size_vram','all_in_vram','quantization','capabilities')})" 2>/dev/null
  [ $P -gt 0 ] || { echo "$(date +%H:%M) $S: not entirely in GPU memory even at p=1; skipped"; continue; }
  THINK=$(python3 -c "import json; print(1 if 'thinking' in (json.load(open('$LOG/vram_${S}_p${P}.json')).get('capabilities') or []) else 0)")
  uv run python scratch/eval/l1b_render.py $M schema > $LOG/render_${S}_schema.json 2>/dev/null
  python3 -c "import json; d=json.load(open('$LOG/render_${S}_schema.json')); print('$S render', {k: d.get(k) for k in ('supported','system_prompt_whole_but_trailing_whitespace','missing_properties','missing_enums','prompt_tokens','fits')})" 2>/dev/null
  for st in A B C; do
    [ $st = B ] && [ "$THINK" = 0 ] && { echo "$(date +%H:%M) $S B: capabilities do not list thinking; skipped"; continue; }
    for seed in 7 11; do run1 $M $S $P $st $seed; done
  done
  CH=$(uv run python scratch/eval/l5_choose.py $S)
  echo "$(date +%H:%M) $S chosen setting: $CH"
  run1 $M $S $P $CH 13
done
echo "$(date +%H:%M) smoke chain done, $(( ($(date +%s) - T0) / 60 )) min"
