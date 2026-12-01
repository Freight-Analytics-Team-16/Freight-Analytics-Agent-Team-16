"""Task L1: which schema fields a run's submissions got wrong (counts of RUN.SUBMIT.SCHEMA_INVALID paths, with list
indices collapsed). Usage: uv run python scratch/eval/l1_schema_errors.py <run>. Prints counts only."""
import json, re, sys
from collections import Counter
from freight_lineitems.config import RUNS_DIR
sys.path.insert(0, str(RUNS_DIR.parents[2] / "scratch" / "autorun"))
import compare_variants as cv  # noqa: E402
run = cv.replay.find_run(sys.argv[1])
paths, msgs, per_attempt = Counter(), Counter(), Counter()
for line in (RUNS_DIR / run / "records_before_duplicates.jsonl").open():
    r = json.loads(line)
    for a in r["process"].get("attempts", []):
        errs = [e for e in a["repair_errors"] if e["code"] == "RUN.SUBMIT.SCHEMA_INVALID"]
        per_attempt[a["attempt_no"], bool(errs)] += 1
        for e in errs:
            paths[re.sub(r"\.\d+", "[]", e["path"])] += 1
            msgs[e["evidence"].get("msg", "")[:60]] += 1
print({"attempt_schema_invalid": {f"attempt{k[0]}_{'invalid' if k[1] else 'valid'}": v for k, v in sorted(per_attempt.items())},
       "paths": dict(paths.most_common(12)), "messages": dict(msgs.most_common(8))})
