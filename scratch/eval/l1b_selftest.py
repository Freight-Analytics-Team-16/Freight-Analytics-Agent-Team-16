"""Task L1b step 2: harness self-test of the local backend on Sonnet's stored, schema-valid tool calls (no model).
Pre-registration addendum L1b, step 2, checks 1-3 (check 4, the server-rendered prompt, is l1b_render.py).
Usage: uv run python scratch/eval/l1b_selftest.py   Prints counts; failures (if any) to data/interim/eval/l1b/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import compare_variants as cv  # noqa: E402
import l1_run  # noqa: E402

from freight_lineitems import screen  # noqa: E402
from freight_lineitems.agent import Session  # noqa: E402
from freight_lineitems.config import RUNS_DIR  # noqa: E402
from freight_lineitems.local_backend import to_message, to_ollama_messages, to_ollama_tools  # noqa: E402
from freight_lineitems.pipeline import prepare, system_prompt  # noqa: E402
from freight_lineitems.schemas import Submission  # noqa: E402
from freight_lineitems import tools as T  # noqa: E402

OUT = ROOT / "data" / "interim" / "eval" / "l1b"
RUN = "devFullT19routed-055d"


def schema_valid(att: dict) -> bool:
    return not any(e["code"] == "RUN.SUBMIT.SCHEMA_INVALID" for e in att["repair_errors"])


def main() -> None:
    d = RUNS_DIR / cv.replay.find_run(RUN)
    recs = [json.loads(x) for x in (d / "records_before_duplicates.jsonl").open()]
    fails: dict[str, list] = {"c1": [], "c2a": [], "c2b": [], "c3": [], "c3_tools": []}
    n = {"c1_blocks": 0, "c1_variants": 0, "c2a_accepted": 0, "c2b_explanations": 0, "c2b_submissions": 0,
         "c3_conversations": 0, "c3_tool_calls": 0, "c3_tool_results": 0}
    # check 1: every tool_use block (and every screening answer) through to_message, args as object and as string
    for r in recs:
        p = r["process"]
        blocks = [(b, "".join(x.get("text", "") for x in c["content"] if x["type"] == "text"))
                  for c in (p.get("transcript") or {}).get("calls", []) for b in c["content"] if b["type"] == "tool_use"]
        scr = (p.get("screening") or {}).get("result")
        if scr is not None:
            blocks.append(({"type": "tool_use", "name": "submit_screen_result", "input": scr}, ""))
        for b, text in blocks:
            n["c1_blocks"] += 1
            for args in (b["input"], json.dumps(b["input"])):
                n["c1_variants"] += 1
                m = to_message({"message": {"content": text, "tool_calls": [{"function": {"name": b["name"], "arguments": args}}]},
                                "done_reason": "stop"}, "selftest")
                uses = [x for x in m.content if x.type == "tool_use"]
                texts = [x.text for x in m.content if x.type == "text"]
                ok = (len(uses) == 1 and uses[0].name == b["name"] and uses[0].input == b["input"]
                      and m.stop_reason == "tool_use" and (texts == ([text] if text.strip() else [])))
                if not ok:
                    fails["c1"].append({"record_id": r["record_id"], "name": b["name"], "args_as": type(args).__name__})
        if scr is not None and screen.validate(scr, "") not in (None,) and not scr.get("addressed_to_system"):
            fails["c1"].append({"record_id": r["record_id"], "screen_invalid": screen.validate(scr, "")})
        # check 2a: every accepted (schema-valid) submission validates
        for a in p.get("attempts") or []:
            if schema_valid(a):
                n["c2a_accepted"] += 1
                try:
                    Submission.model_validate(a["raw_submission"])
                except Exception as e:  # noqa: BLE001
                    fails["c2a"].append({"record_id": r["record_id"], "attempt": a["attempt_no"], "error": str(e)[:200]})
    # check 2b: the 20 smoke explanations, every stored submission replayed through a fresh Session, in order
    sel = json.loads(l1_run.SEL.read_text())
    smoke = l1_run.load("smoke_dev", sel["smoke_dev"])
    rows_all = [json.loads(x) for x in (d / "records.jsonl").open()]
    by_row = {s["record_id"]: r for r in rows_all for s in r["facts"]["source_rows"]}
    for rec in smoke:
        r = by_row[rec.record_id]
        prep = prepare(rec)
        sess = Session(ctx=prep["ctx"], llm_input=prep["llm_input"])
        n["c2b_explanations"] += 1
        for a in r["process"].get("attempts") or []:
            n["c2b_submissions"] += 1
            res = sess.submit(a["raw_submission"])
            got = sess.attempts[-1]
            same = (schema_valid(got) == schema_valid(a) and got["checks_passed"] == a["checks_passed"]
                    and sorted(e["code"] for e in got["repair_errors"]) == sorted(e["code"] for e in a["repair_errors"]))
            if not same:
                fails["c2b"].append({"record_id": rec.record_id, "attempt": a["attempt_no"],
                                     "stored": [schema_valid(a), a["checks_passed"], sorted(e["code"] for e in a["repair_errors"])],
                                     "now": [schema_valid(got), got["checks_passed"], sorted(e["code"] for e in got["repair_errors"])],
                                     "result": res.get("result")})
    # check 3: every stored conversation through to_ollama_messages; tools through to_ollama_tools
    sp = system_prompt(None, "routed")
    for r in recs:
        tr = (r["process"].get("transcript") or {})
        calls = tr.get("calls") or []
        if not calls:
            continue
        n["c3_conversations"] += 1
        msgs = [{"role": "user", "content": [{"type": "text", "text": tr["first_user_message"]}]}]
        want_calls, want_results = [], []
        for c in calls:
            msgs.append({"role": "assistant", "content": c["content"]})
            uses = [b for b in c["content"] if b["type"] == "tool_use"]
            want_calls += [(b["name"], b["input"]) for b in uses]
            if c.get("tool_results"):
                res = [{"type": "tool_result", "tool_use_id": t["tool_use_id"], "content": t["content"]} for t in c["tool_results"]]
                names = {b["id"]: b["name"] for b in uses}
                want_results += [(names[t["tool_use_id"]], t["content"]) for t in c["tool_results"]]
                msgs.append({"role": "user", "content": res})
            elif c.get("nudge_after"):
                msgs.append({"role": "user", "content": [{"type": "text", "text": c["nudge_after"]}]})
        out = to_ollama_messages([{"type": "text", "text": sp}], msgs)
        got_calls = [(tc["function"]["name"], tc["function"]["arguments"]) for m in out if m["role"] == "assistant"
                     for tc in m.get("tool_calls", [])]
        got_results = [(m["tool_name"], m["content"]) for m in out if m["role"] == "tool"]
        n["c3_tool_calls"] += len(want_calls)
        n["c3_tool_results"] += len(want_results)
        ok = (out[0] == {"role": "system", "content": sp} and out[1]["content"] == tr["first_user_message"]
              and got_calls == want_calls and got_results == want_results)
        if not ok:
            fails["c3"].append({"record_id": r["record_id"], "calls_equal": got_calls == want_calls,
                                "results_equal": got_results == want_results})
    for t, o in zip(T.TOOLS + screen.SCREEN_TOOLS, to_ollama_tools(T.TOOLS + screen.SCREEN_TOOLS)):
        if o["function"]["parameters"] != t["input_schema"] or o["function"]["name"] != t["name"] \
                or o["function"]["description"] != t["description"]:
            fails["c3_tools"].append(t["name"])
    res = {"run": RUN, "counts": n, "failures": {k: len(v) for k, v in fails.items()},
           "pass": all(not v for v in fails.values())}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "selftest.json").write_text(json.dumps(res | {"failure_rows": fails}, indent=1, default=str))
    print(json.dumps(res, indent=1))
    for k, v in fails.items():
        for x in v[:5]:
            print(k, json.dumps(x, default=str)[:400])


if __name__ == "__main__":
    main()
