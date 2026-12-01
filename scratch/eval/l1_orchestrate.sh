#!/bin/sh
# Task L1: after the smoke runs, apply the smoke gate and run the formal comparison for each model that passes,
# at most 4 hours each, then score it. Local runs only (FL_LLM_BACKEND=ollama); aggregates go to the log.
# Usage: sh scratch/eval/l1_orchestrate.sh   (from the worktree root)
set -u
OLLAMA=/opt/homebrew/opt/ollama/bin/ollama
RUNS=data/interim/runs
EVAL=data/interim/eval/l1
restart_ollama() {
  pkill -f "ollama serve"; sleep 3
  (cd "$HOME/.cache/l1" && OLLAMA_HOST=127.0.0.1:11434 OLLAMA_FLASH_ATTENTION=1 OLLAMA_NUM_PARALLEL=$1 \
    OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_CONTEXT_LENGTH=32768 OLLAMA_KEEP_ALIVE=30m \
    nohup $OLLAMA serve >> "$HOME/.cache/l1/ollama.log" 2>&1 &)
  sleep 5
}
latest() { ls -d $RUNS/*-L1$1$2-* 2>/dev/null | tail -1 | xargs basename; }

# wait for the last smoke run (qwen9b) to finish writing its run_info.json
until ls $RUNS/*-L1Smokeqwen9b-*/run_info.json >/dev/null 2>&1; do sleep 30; done
while pgrep -f "l1_run.py" >/dev/null; do sleep 30; done
restart_ollama 4
for p in "e4b gemma4:e4b-it-qat" "12b gemma4:12b-it-qat" "qwen9b qwen3.5:9b-q4_K_M"; do
  set -- $p
  smoke=$(latest Smoke $1)
  uv run python scratch/eval/l1_eval.py smoke --run "$smoke" > "$EVAL/smoke_$1.log" 2>&1
  if grep -q '"gate_format_failure_over_20pct": true' "$EVAL/smoke_$1.log"; then
    echo "$(date +%H:%M) $1: smoke format failure above 20%, not in the formal comparison"
    continue
  fi
  echo "$(date +%H:%M) $1: formal start"
  FL_LLM_BACKEND=ollama FL_LOCAL_MODEL=$2 uv run python scratch/eval/l1_run.py --tag $1 \
    --sets formal_dev_rows formal_mock3_rows formal_mock4new_rows --hours 4 --workers 4 2>&1 | grep -v Warning | tail -5
  uv run python scratch/eval/l1_eval.py formal --tag $1 --dev "$(latest Dev $1)" --mock3 "$(latest Mock3 $1)" \
    --mock4new "$(latest Mock4new $1)" > "$EVAL/formal_$1.log" 2>&1
  echo "$(date +%H:%M) $1: formal scored"
done
echo "$(date +%H:%M) all done"
