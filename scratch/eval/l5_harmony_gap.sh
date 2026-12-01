#!/bin/sh
# Task L5 deviation L5-3: GPU validation of the gpt-oss harmony path in a gap between smoke runs.
# Sets data/interim/eval/l5/PAUSE, waits until the smoke chain reports "paused" (it stops only between runs), runs
#   probe: preflight + one reading turn on the harmony path (l5_harmony_probe.py), then, unless "probe" only,
#   the 3.8 validation: the 20 smoke explanations, seeds 7 and 11, setting A (= smoke runs A s7 / A s11 of gpt-oss),
# restores nothing itself (the chain re-applies its model's settings after a pause) and removes PAUSE.
# Usage: sh scratch/eval/l5_harmony_gap.sh <smoke chain log> [probe]
set -u
L5=data/interim/eval/l5
LOG=$L5/logs
CHAIN=$1; MODE=${2:-full}
setp() { ssh gpu-host "Copy-Item C:\\ProgramData\\Remote-Admin\\ollama-server.log (\"C:\\ProgramData\\Remote-Admin\\ollama-server.\" + (Get-Date -Format yyyyMMdd-HHmmss) + \".log\"); Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL=$1'; powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1" | tr -d '\r'; }
touch $L5/PAUSE
echo "$(date +%H:%M) PAUSE set; waiting for the chain"
if [ -n "$CHAIN" ] && [ "$CHAIN" != "-" ]; then
  until tail -1 "$CHAIN" | grep -q "paused\|smoke chain done"; do sleep 15; done
fi
echo "$(date +%H:%M) chain paused; gpt-oss harmony checks start"
[ "${NOSETP:-0}" = 1 ] || setp 2   # NOSETP=1: settings already p=2 (no restart, e.g. during a pull)
uv run python scratch/eval/l5_harmony_probe.py > $LOG/harmony_probe.json 2>$LOG/harmony_probe.err
python3 -c "import json; d=json.load(open('$LOG/harmony_probe.json')); print('$(date +%H:%M) probe', {k: d[k] for k in ('preflight','stop_reason','tool','reasoning_chars','phase_http','error')})" || tail -5 $LOG/harmony_probe.err
if [ "$MODE" = full ]; then
  SRV="FLASH_ATTENTION=1 KV_CACHE_TYPE=f16 MAX_LOADED_MODELS=1 NUM_PARALLEL=2 num_ctx=32768 KEEP_ALIVE=30m Ollama $(curl -s http://192.0.2.2:11434/api/version | python3 -c "import json,sys; print(json.load(sys.stdin)['version'])") RTX4080"
  for seed in 7 11; do
    echo "$(date +%H:%M) gptoss harmony A seed $seed start"
    FL_LLM_BACKEND=ollama FL_LOCAL_MODEL=gpt-oss:20b FL_LOCAL_URL=http://192.0.2.2:11434 FL_LOCAL_SEED=$seed FL_LOCAL_NUM_CTX=32768 \
      FL_LOCAL_OUTPUT=harmony FL_LOCAL_THINK=0 FL_LOCAL_TEMPERATURE=default \
      uv run python scratch/eval/l1_run.py --tag L5gptossAs$seed --sets smoke_dev --workers 2 --server-settings "$SRV" \
      > $LOG/smoke_gptossAs$seed.log 2>&1
    run=$(ls -d data/interim/runs/*-L1SmokeL5gptossAs$seed-* 2>/dev/null | tail -1 | xargs basename)
    [ -n "$run" ] || { echo "no run directory"; tail -5 $LOG/smoke_gptossAs$seed.log; continue; }
    uv run python scratch/eval/l1b_eval.py smoke --run $run --raw data/interim/runs/$run/raw_answers.jsonl > $LOG/eval_$run.json 2>$LOG/eval_$run.err
    python3 -c "import json; d=json.load(open('$LOG/eval_$run.json')); print('$(date +%H:%M)', 'gptoss harmony A seed $seed', 'ff', d['format_failure'], 'server_err', d['server_errors'], 'timeouts', d['timeouts'], 'screen', d['screening'], 'repair', d['repair_rounds'], 'agree', d['sum_agrees']['local'], '/', d['sum_agrees']['comparable'], 'passed', d['passed_checks'], 'sec', d['seconds']['screen_plus_reading_seconds_median'], 'wall', d['wall_minutes'])" || tail -3 $LOG/eval_$run.err
    python3 -c "
import json; rows=[json.loads(x) for x in open('data/interim/runs/$run/raw_answers.jsonl')]
rc=[r['answer'].get('reasoning_chars') or len((r['answer'].get('message') or {}).get('thinking') or '') for r in rows]
print('reasoning chars per call: mean', round(sum(rc)/max(len(rc),1)), 'calls', len(rc))"
  done
fi
rm -f $L5/PAUSE
echo "$(date +%H:%M) PAUSE removed"
