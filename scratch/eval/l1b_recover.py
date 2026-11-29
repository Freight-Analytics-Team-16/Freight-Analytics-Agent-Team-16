"""Task L1b: rebuild the outputs of a local run whose last step (db.write_run) failed after every explanation was read
(fixed in db.py: raw submissions read with .get). Uses records_before_duplicates.jsonl as written by l1_run; no model
call. l1_timing.jsonl was lost with the crash: scoring then falls back to the stored per-call seconds (reading only).
Usage: uv run python scratch/eval/l1b_recover.py <run> <set name> <workers> <server settings> <FL_LOCAL_* env as k=v>..."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scratch" / "eval"))
import l1_run  # noqa: E402

from freight_lineitems import llm_client  # noqa: E402
from freight_lineitems.config import RUNS_DIR  # noqa: E402
from freight_lineitems.pipeline import finish_batch, run_record, write_outputs  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402

run, set_name, workers, server = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
for kv in sys.argv[5:]:
    k, v = kv.split("=", 1)
    os.environ[k] = v
d = RUNS_DIR / run
sel = json.loads(l1_run.SEL.read_text())
recs = l1_run.load(set_name, sel[set_name])
results = [json.loads(x) for x in (d / "records_before_duplicates.jsonl").open()]
done = {r["record_id"] for r in results}
from freight_lineitems.records import group_explanations  # noqa: E402
ships = {g[0].shipment_key for g in group_explanations(recs) if g[0].record_id in done}
rows = [r for r in recs if r.shipment_key in ships]
kw = llm_client.request_kwargs()
results, shipments = finish_batch(rows, results, prior_history=NO_HISTORY)
write_outputs(d, run, run, rows, results, shipments, kw, prior_history=NO_HISTORY, relation_suggestions=None)
from freight_lineitems.local_backend import LocalClient  # noqa: E402
cl = LocalClient.from_env()
cl.raw_log = str(d / "raw_answers.jsonl")
info = {"run_id": run, "n_records": len(rows), "n_explanations": len(results), "n_shipments": len(shipments),
        "n_explanations_planned": len(group_explanations(recs)), "n_explanations_not_started": 0, "hours_limit": None,
        "wall_seconds": None, "workers": workers, "run_record": run_record(kw), "model_settings": kw,
        "local_settings": cl.settings(), "server": {"settings": server}, "raw_log": cl.raw_log,
        "recovered": "outputs rebuilt by l1b_recover.py after db.write_run failed; l1_timing.jsonl lost"}
(d / "run_info.json").write_text(json.dumps(info, default=str, indent=1))
print(run, {k: info[k] for k in ("n_explanations", "n_explanations_planned")})
