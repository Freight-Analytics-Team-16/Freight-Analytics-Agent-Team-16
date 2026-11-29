"""Task L1b: failure classes and smoke scoring for local runs (pre-registration addendum L1b, steps 1, 4, 5).
No model call. Per-record rows go to data/interim/eval/l1b/ (git-ignored); prints aggregates only.

  classify: uv run python scratch/eval/l1b_eval.py classify --run <run>
  smoke:    uv run python scratch/eval/l1b_eval.py smoke --run <run> [--raw <raw log>]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval")]
import l1_eval as L1  # noqa: E402
from l1_eval import RUNS_DIR, T19, cv  # noqa: E402

OUT = ROOT / "data" / "interim" / "eval" / "l1b"
SONNET_DEV = L1.SONNET["dev"]
CLASSES = {"A1": "no tool call: empty answer although output tokens > 0", "A2": "no tool call: text only",
           "B": "arguments not valid JSON", "C": "required field missing", "D": "wrong type or value not allowed",
           "E": "wrong nesting", "F": "extra content", "G": "broken by our translation", "H": "other"}


def records(run: str) -> list[dict]:
    d = RUNS_DIR / cv.replay.find_run(run)
    f = d / "records_before_duplicates.jsonl"
    if not f.exists():
        f = d / "checkpoint.jsonl"
    return [json.loads(x) for x in f.open()]


def error_class(msg: str) -> str:
    if msg.startswith("Field required"):
        return "C"
    if msg.startswith("Extra inputs"):
        return "F"
    if "dictionary" in msg or "model" in msg.lower() and "instance" in msg or "valid list" in msg or "valid array" in msg:
        return "E"
    if msg.startswith("Input should be"):
        return "D"
    return "H"


def turn_classes(call: dict, attempt: dict | None, raw: dict | None) -> set[str]:
    """Classes of one model turn. `attempt` is the submit attempt this turn made (if any)."""
    uses = [b for b in call["content"] if b["type"] == "tool_use"]
    if not uses:
        texts = "".join(b.get("text", "") for b in call["content"] if b["type"] == "text").strip()
        if call["stop_reason"] in ("max_tokens",):
            return {"H"}
        return {"A2"} if texts else ({"A1"} if (call["usage"].get("output_tokens") or 0) > 0 else {"H"})
    out = set()
    for b in uses:
        if "_unparsed_arguments" in (b.get("input") or {}) or "_value" in (b.get("input") or {}):
            out.add("B")
    if raw is not None:
        rcalls = (raw["answer"].get("message") or {}).get("tool_calls") or []
        for rb, b in zip(rcalls, uses):
            a = (rb.get("function") or {}).get("arguments")
            if isinstance(a, str):
                try:
                    a = json.loads(a)
                except json.JSONDecodeError:
                    continue
            if isinstance(a, dict) and a != b.get("input"):
                out.add("G")
    if attempt is not None:
        for e in attempt["repair_errors"]:
            if e["code"] == "RUN.SUBMIT.SCHEMA_INVALID":
                out.add(error_class(e["evidence"].get("msg", "")))
    return out


def classify_one(e: dict, raw_by_id: dict) -> dict:
    """Pre-registered: classes of the last model turn. Supplementary: classes of every turn."""
    p = e["process"]
    calls = (p.get("transcript") or {}).get("calls") or []
    atts = list(p.get("attempts") or [])
    codes = {d["code"] for d in e["judgment"]["diagnostics"]}
    per_turn, ai = [], 0
    for c in calls:
        submits = [b for b in c["content"] if b["type"] == "tool_use" and b.get("name") == "submit_line_items"]
        att = None
        if submits and ai < len(atts):
            att = atts[ai]
            ai += len(submits)
        per_turn.append(turn_classes(c, att, raw_by_id.get(c.get("request_id"))))
    last = set(per_turn[-1]) if per_turn else {"H"}
    if codes & {"RUN.MODEL.ERROR", "RUN.MODEL.TRUNCATED"}:
        last.add("H")
    if not last:          # last turn was a valid non-submit tool call (e.g. lookup) and the run ended
        last = {"H"}
    return {"record_id": e["record_id"], "last_turn": sorted(last),
            "any_turn": sorted(set().union(*per_turn)) if per_turn else ["H"],
            "status": e["facts"]["parse_status"], "n_calls": len(calls), "n_attempts": len(atts),
            "server_parse_error": any("error parsing tool call" in str(d["evidence"]) for d in e["judgment"]["diagnostics"]
                                      if d["code"] == "RUN.MODEL.ERROR"),
            "empty_turns_with_tokens": sum(not c["content"] and (c["usage"].get("output_tokens") or 0) > 0 for c in calls),
            "last_errors": [(x["path"], x["evidence"].get("msg", "")[:60]) for x in (atts[-1]["repair_errors"] if atts else [])
                            if x["code"] == "RUN.SUBMIT.SCHEMA_INVALID"]}


def load_raw(path: str | None) -> dict:
    if not path or not Path(path).exists():
        return {}
    return {json.loads(x)["message_id"]: json.loads(x) for x in open(path)}


def classify(recs: list[dict], raw: dict) -> dict:
    ff = [r for r in recs if L1.format_failure(r)]
    rows = [classify_one(r, raw) for r in ff]
    return {"format_failures": len(ff), "of": len(recs),
            "last_turn_classes": dict(sorted(Counter(c for r in rows for c in r["last_turn"]).items())),
            "any_turn_classes": dict(sorted(Counter(c for r in rows for c in r["any_turn"]).items())),
            "empty_turns_with_tokens": sum(r["empty_turns_with_tokens"] for r in classify_one_all(recs, raw)),
            "rows": rows}


def classify_one_all(recs, raw):
    return [classify_one(r, raw) for r in recs]


def sum_agreement(run: str, keep: set[str]) -> dict:
    rows = L1.annotation_side(run, keep)
    comp = [r for r in rows if r["sum_agrees"] is not None]
    return {"comparable": len(comp), "agrees": sum(r["sum_agrees"] for r in comp),
            "by_record": {r["record_id"]: r["sum_agrees"] for r in comp}}


def smoke(a) -> dict:
    recs = records(a.run)
    raw = load_raw(a.raw)
    keep = set(L1.SEL["smoke_dev"])
    ex, _s, _sent = T19.views(a.run)
    st = L1.explanation_stats(list(ex.values()), L1.timing_of(a.run))
    cl = classify(recs, raw)
    loc = sum_agreement(a.run, keep)
    son = sum_agreement(SONNET_DEV, keep)
    both = set(loc["by_record"]) & set(son["by_record"])
    info = json.loads((RUNS_DIR / cv.replay.find_run(a.run) / "run_info.json").read_text())
    ok_rows = {s["record_id"] for e in ex.values() if not L1.format_failure(e) for s in e["facts"]["source_rows"]}
    res = {"run": a.run, "settings": info.get("local_settings"), "server": info.get("server"),
           "explanations": st["explanations"], "format_failure": st["format_failure"],
           "format_failure_pct": st["format_failure_pct"], "first_attempt_schema_valid": st["first_attempt_schema_valid"],
           "status": st["status"], "classes_last_turn": cl["last_turn_classes"], "classes_any_turn": cl["any_turn_classes"],
           "empty_turns_with_tokens": cl["empty_turns_with_tokens"], "model_calls_mean": st["model_calls_mean"],
           "truncated": st["truncated"], "model_errors": st["model_errors"],
           "server_errors": sum(any(d["code"] == "RUN.MODEL.ERROR" and "HTTP 5" in str(d["evidence"]) for d in e["judgment"]["diagnostics"])
                                for e in ex.values()),
           "timeouts": sum(any(d["code"] == "RUN.MODEL.ERROR" and "Timeout" in str(d["evidence"]) for d in e["judgment"]["diagnostics"])
                           for e in ex.values()),
           "screening": {"ran": st["screening_ran"], "failed": st["screening_failed"],
                         "server_errors": sum("HTTP 5" in str((e["process"].get("screening") or {}).get("error") or "") for e in ex.values()),
                         "format_failures": sum((e["process"].get("screening") or {}).get("result") is None for e in ex.values())},
           "repair_rounds": {"explanations_with_resubmission": sum(len(e["process"].get("attempts") or []) > 1 for e in ex.values()),
                             "passed_after_resubmission": sum(len(e["process"].get("attempts") or []) > 1 and e["facts"]["parse_status"] == "PASSED_CHECKS"
                                                              for e in ex.values())},
           "passed_checks": sum(e["facts"]["parse_status"] == "PASSED_CHECKS" for e in ex.values()), "self_reported_doubt": st["self_reported_doubt"],
           "sum_agrees": {"local": sum(loc["by_record"][k] for k in both), "sonnet": sum(son["by_record"][k] for k in both),
                          "comparable": len(both),
                          "local_on_format_valid": sum(loc["by_record"][k] for k in both if k in ok_rows),
                          "sonnet_on_same": sum(son["by_record"][k] for k in both if k in ok_rows),
                          "format_valid_comparable": len([k for k in both if k in ok_rows])},
           "seconds": {k: st.get(k) for k in ("screen_plus_reading_seconds_median", "screen_plus_reading_seconds_mean",
                                              "reading_seconds_median", "reading_seconds_p90")},
           "wall_minutes": round(info["wall_seconds"] / 60, 1) if info.get("wall_seconds") else None, "workers": info["workers"]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"smoke_{a.run}.json").write_text(json.dumps(res | {"class_rows": cl["rows"]}, indent=1, default=str))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("classify")
    c.add_argument("--run", required=True)
    c.add_argument("--raw")
    s = sub.add_parser("smoke")
    s.add_argument("--run", required=True)
    s.add_argument("--raw")
    a = ap.parse_args()
    if a.cmd == "classify":
        res = classify(records(a.run), load_raw(a.raw))
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"classes_{a.run}.json").write_text(json.dumps(res, indent=1, default=str))
        print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))
        for r in res["rows"]:
            print(r["record_id"][-5:], r["status"], "last", r["last_turn"], "any", r["any_turn"], r["last_errors"][:3])
    else:
        print(json.dumps(smoke(a), indent=1, default=str))


if __name__ == "__main__":
    main()
