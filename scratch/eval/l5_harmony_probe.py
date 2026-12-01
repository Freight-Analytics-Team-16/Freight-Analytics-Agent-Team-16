"""Task L5 deviation L5-3: first GPU check of the gpt-oss harmony path (synthetic text only, no record).
Preflight (version + probe) on the harmony path, then one screening call on a synthetic line. Prints JSON."""
import json
import tempfile
import traceback

from freight_lineitems import screen
from freight_lineitems.budget import UsageBook
from freight_lineitems.local_backend import LocalClient

out = {"preflight": None, "stop_reason": None, "tool": None, "reasoning_chars": None, "phase_http": None, "error": None}
log = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False).name
try:
    c = LocalClient("gpt-oss:20b", output="harmony", seed=7, raw_log=log)
    out["preflight"] = c.preflight("0.40.19")
    res = screen.screen("FUEL SURCHARGE $10.00 PER CARRIER TARIFF", c, {"model": "local:gpt-oss:20b", "max_tokens": 2000},
                        UsageBook())
    out["tool"] = {"result": res.get("result"), "error": res.get("error")}
    rows = [json.loads(x) for x in open(log)]
    a = rows[-1]["answer"]
    out["stop_reason"] = a.get("done_reason")
    out["reasoning_chars"] = a.get("reasoning_chars")
    out["phase_http"] = [{k: p.get(k) for k in ("done_reason", "prompt_eval_count", "eval_count")} |
                         {"response_head": (p.get("response") or "")[:200], "keys": sorted(p)} for p in a["phases"]]
except Exception as e:  # noqa: BLE001
    out["error"] = f"{type(e).__name__}: {e}"
    out["trace"] = traceback.format_exc()[-1500:]
print(json.dumps(out, indent=1, default=str))
