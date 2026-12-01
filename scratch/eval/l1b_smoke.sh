#!/bin/sh
# Task L1b section 2 step 4: the 20 smoke explanations for one model under S0-S3, seeds 7 and 11, then scoring.
# Usage: sh scratch/eval/l1b_smoke.sh <ollama tag> <short> <p> <num_ctx> <think capable 0|1> [settings ...]
# Server settings are set beforehand (ollama-settings.txt + restart) and passed through for the record.
set -u
M=$1; S=$2; P=$3; CTX=$4; THINK=$5; shift 5
SETTINGS=${*:-S0 S1 S2 S3}
LOG=data/interim/eval/l1b/logs
mkdir -p $LOG
SRV="FLASH_ATTENTION=1 KV_CACHE_TYPE=f16 MAX_LOADED_MODELS=1 NUM_PARALLEL=$P num_ctx=$CTX KEEP_ALIVE=30m Ollama $(curl -s http://192.0.2.2:11434/api/version | python3 -c "import json,sys; print(json.load(sys.stdin)['version'])") RTX4080"
for st in $SETTINGS; do
  for seed in ${SEEDS:-7 11}; do
    out=tools; think=0; temp=default
    case $st in
      S1) out=schema;;
      S2) [ "$THINK" = 1 ] || { echo "$(date +%H:%M) $S $st: model has no thinking capability, skipped"; continue; }; think=1;;
      S3) temp=0;;
    esac
    echo "$(date +%H:%M) $S $st seed $seed start"
    FL_LLM_BACKEND=ollama FL_LOCAL_MODEL=$M FL_LOCAL_URL=http://192.0.2.2:11434 FL_LOCAL_SEED=$seed FL_LOCAL_NUM_CTX=$CTX \
      FL_LOCAL_OUTPUT=$out FL_LOCAL_THINK=$think FL_LOCAL_TEMPERATURE=$temp \
      uv run python scratch/eval/l1_run.py --tag "$S$st"s$seed --sets smoke_dev --workers $P --server-settings "$SRV" \
      > $LOG/smoke_$S${st}s$seed.log 2>&1
    run=$(ls -d data/interim/runs/*-L1Smoke$S${st}s$seed-* | tail -1 | xargs basename)
    uv run python scratch/eval/l1b_eval.py smoke --run $run --raw data/interim/runs/$run/raw_answers.jsonl > $LOG/eval_$run.json 2>$LOG/eval_$run.err
    python3 -c "import json; d=json.load(open('$LOG/eval_$run.json')); print('$(date +%H:%M)', '$S $st seed $seed', 'ff', d['format_failure'], 'classes', d['classes_last_turn'], 'agree', d['sum_agrees'], 'sec', d['seconds']['screen_plus_reading_seconds_median'], 'wall', d['wall_minutes'])"
  done
done
