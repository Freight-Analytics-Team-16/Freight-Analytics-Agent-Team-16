#!/bin/sh
# Task L5 section 4.5 (Supplement L5, deviations L5-1..3): smoke runs on the 3.8 schema path (no tools sent).
# Per model, in screening rank order: parallel slots p (largest of 4, 2, 1 with size_vram == size at num_ctx 32768),
# settings A (S1, think false), B (S1 + think true, only if the model lists thinking), C (S1 + temperature 0),
# seeds 7 and 11; then the chosen setting (l5_choose.py) with seed 13. 5-hour limit for all smoke runs: a model that
# would start after the limit is skipped and named.
# Between runs the chain waits while data/interim/eval/l5/PAUSE exists (GPU gaps for the gpt-oss harmony checks);
# after a pause the model's server settings are applied again.
# l5_smoke_one.sh: one run of l5_smoke.sh inside a pause, on the server settings already in place.
# Usage: sh scratch/eval/l5_smoke_one.sh <ollama tag> <short> <p> <A|B|C> <seed>
set -u
L5=data/interim/eval/l5
LOG=$L5/logs
mkdir -p $LOG
T0=$(date +%s)
LIMIT=$((5 * 3600))
setp() { ssh gpu-host "Copy-Item C:\\ProgramData\\Remote-Admin\\ollama-server.log (\"C:\\ProgramData\\Remote-Admin\\ollama-server.\" + (Get-Date -Format yyyyMMdd-HHmmss) + \".log\"); Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL=$1'; powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1" | tr -d '\r'; }
gate() {  # wait for PAUSE to clear; return 0 if a pause happened
  [ "${NOGATE:-0}" = 1 ] && return 1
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
NOGATE=1
run1 "$@"
