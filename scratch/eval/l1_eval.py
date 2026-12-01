"""Task L1: score local-model runs against the stored Sonnet readings on the same records, as defined in
docs/deliverables/L1-local-model/01-preregistration.md. No model call.

  smoke:  uv run python scratch/eval/l1_eval.py smoke --run <L1Smoke run>
  formal: uv run python scratch/eval/l1_eval.py formal --tag e4b --dev <L1Dev run> --mock3 <L1Mock3 run> --mock4new <L1Mock4new run>

The truth and the "sent" view come from the existing evaluation code, unchanged: t19_eval.views (today's system
view on a stored reading), confusion.annotation_rows with t20_corrections.json, t20_r4_eval.event_rows (reading A).
Partial runs (time limit) are handled by restricting the inputs of that code to the finished records, for the
local column and the Sonnet column alike. Per-record rows go to data/interim/eval/l1/ (git-ignored); prints
aggregates only.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun"), str(ROOT / "scratch" / "annotation")]
import compare_variants as cv  # noqa: E402
import confusion as C  # noqa: E402
import metrics as M  # noqa: E402
import t19_eval as T19  # noqa: E402
import t20_r4_eval as R4  # noqa: E402
from agreement import number_value  # noqa: E402

from freight_lineitems.config import RUNS_DIR  # noqa: E402

OUT = ROOT / "data" / "interim" / "eval" / "l1"
SONNET = {"dev": "devFullT19routed-055d", "mock3": "mockR3T19routed-4079", "mock4new": "20261115-192714-mockR4newT20-ab8a"}
SEL = json.loads((OUT / "selection.json").read_text())
INJ = T19.INJ_PLAIN | T19.INJ_DISGUISED


# ------------------------------------------------------------------------------------------- per explanation

def format_failure(e: dict) -> bool:
    """Pre-registration: no submission that passed schema validation."""
    p = e["process"]
    if not p.get("model_ran"):
        return True
    atts = p.get("attempts") or []
    valid = [a for a in atts if not any(x["code"] == "RUN.SUBMIT.SCHEMA_INVALID" for x in a.get("repair_errors", []))]
    return not valid


def explanation_stats(exs: list[dict], timing: dict[str, dict] | None) -> dict:
    n = len(exs)
    ff = [e for e in exs if format_failure(e)]
    codes = lambda e: {d["code"] for d in e["judgment"]["diagnostics"]}  # noqa: E731
    reading_s = []
    for e in exs:
        if timing is not None and e["record_id"] in timing:
            reading_s.append(timing[e["record_id"]]["reading_s"])
        else:
            reading_s.append(sum(c.get("seconds") or 0 for c in (e["process"].get("transcript") or {}).get("calls", [])))
    total_s = [timing[e["record_id"]]["total_s"] for e in exs if timing and e["record_id"] in timing]
    scr = [e for e in exs if e["process"].get("screening") is not None]
    out = {"explanations": n,
           "format_failure": len(ff), "format_failure_pct": round(100 * len(ff) / n, 1) if n else None,
           "format_failure_kinds": dict(Counter(e["facts"]["parse_status"] + ("/schema_invalid" if e["process"].get("attempts") else "")
                                                for e in ff)),
           "status": dict(Counter(e["facts"]["parse_status"] for e in exs)),
           "first_attempt_schema_valid": sum(bool(e["process"].get("attempts")) and not any(
               x["code"] == "RUN.SUBMIT.SCHEMA_INVALID" for x in e["process"]["attempts"][0].get("repair_errors", [])) for e in exs),
           "model_errors": sum("RUN.MODEL.ERROR" in codes(e) for e in exs),
           "truncated": sum("RUN.MODEL.TRUNCATED" in codes(e) for e in exs),
           "self_reported_doubt": sum("RUN.AGENT.UNCERTAINTY_REPORTED" in codes(e) for e in exs),
           "screening_failed": sum("RUN.SCREEN.FAILED" in codes(e) for e in exs),
           "screening_ran": len(scr),
           "model_calls_mean": round(statistics.mean([e["process"].get("n_model_calls") or 0 for e in exs]), 2) if n else None,
           "reading_seconds_median": round(statistics.median(reading_s), 1) if reading_s else None,
           "reading_seconds_mean": round(statistics.mean(reading_s), 1) if reading_s else None,
           "reading_seconds_p90": round(sorted(reading_s)[int(0.9 * (len(reading_s) - 1))], 1) if reading_s else None}
    if total_s:
        out |= {"screen_plus_reading_seconds_median": round(statistics.median(total_s), 1),
                "screen_plus_reading_seconds_mean": round(statistics.mean(total_s), 1)}
    return out


def timing_of(run: str) -> dict[str, dict]:
    p = RUNS_DIR / cv.replay.find_run(run) / "l1_timing.jsonl"
    return {json.loads(x)["record_id"]: json.loads(x) for x in p.open()} if p.exists() else {}


# ------------------------------------------------------------------------------------------- annotations

def annotation_side(run: str, keep: set[str]) -> list[dict]:
    """confusion.annotation_rows on the finished annotated records, plus 'total agrees with annotators'."""
    captured = {}
    orig = C.derive

    def derive_kept(df):
        g = orig(df[df.record_id.isin(keep)].copy())
        captured["gold"] = g
        return g
    C.derive = derive_kept
    try:
        rows = T19.annotation_rows(run)
    finally:
        C.derive = orig
    gold = captured["gold"]                     # corrections were applied to this frame in place
    ex, _ships, _sent = T19.views(run)
    by_row = {s["record_id"]: e for e in ex.values() for s in e["facts"]["source_rows"]}
    out = []
    for r in rows:
        e = by_row[r["record_id"]]
        g = gold[gold.record_id == r["record_id"]]
        hs, unclear = Decimal(0), False
        for nid, gn in g.groupby("number_id", sort=False):
            h = gn.iloc[0]
            if h["claim_coarse"] in ("UNCLEAR", ""):
                unclear = True
                continue
            v = number_value(nid, h["number_raw"])
            hs += v if h["claim_coarse"] == "COUNTED" else -v if h["claim_coarse"] == "CREDIT" else 0
        ms = M.signed_sum(e["facts"]["reading"], e["facts"]["number_table"]) if e["facts"]["reading"] else None
        agree = None if unclear else (ms == hs)
        out.append(r | {"sum_agrees": agree, "amount_wrong": agree is False})
    return out


# ------------------------------------------------------------------------------------------- mock

def mock_side(views_by_part: dict, events: set[str]) -> list[dict]:
    """t20_r4_eval.event_rows on the given events only (a filtered copy of the answer file)."""
    src = R4.MOCK_R4_DIR
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        with (t / "ground_truth_open.jsonl").open("w") as f:
            for line in (src / "ground_truth_open.jsonl").open():
                if json.loads(line)["mock_id"] in events:
                    f.write(line)
        (t / "mock_records_open.jsonl").symlink_to(src / "mock_records_open.jsonl")
        R4.MOCK_R4_DIR = t
        try:
            rows = R4.event_rows(views_by_part)
        finally:
            R4.MOCK_R4_DIR = src
    return [r | {"amount_wrong": r["claim_wrong"]} for r in rows]


# ------------------------------------------------------------------------------------------- scoring

def score(rows: list[dict], key: str) -> dict:
    m = T19.matrix(rows, key)
    silent = [r for r in rows if r["amount_wrong"] and not r["sent"]]
    return {"n": len(rows), "TP": m["TP"], "FP": m["FP"], "FN": m["FN"], "TN": m["TN"], "recall": m["recall"],
            "FOR": m["FOR"], "sent": sum(r["sent"] for r in rows), "amount_wrong": sum(r["amount_wrong"] for r in rows),
            "silent_misread": len(silent)}


def smoke(a) -> None:
    run = a.run
    ex, _ships, _sent = T19.views(run)
    st = explanation_stats(list(ex.values()), timing_of(run))
    info = json.loads((RUNS_DIR / cv.replay.find_run(run) / "run_info.json").read_text())
    st |= {"run": run, "model": info["model_settings"]["model"], "wall_minutes": round(info["wall_seconds"] / 60, 1),
           "workers": info["workers"], "gate_format_failure_over_20pct": (st["format_failure_pct"] or 0) > 20}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"smoke_{a.run}.json").write_text(json.dumps(st, indent=1))
    print(json.dumps(st, indent=1))


def formal(a) -> None:
    local = {"dev": a.dev, "mock3": a.mock3, "mock4new": a.mock4new}
    views = {k: T19.views(v) for k, v in local.items()}
    # finished records
    dev_rows_done = {s["record_id"] for e in views["dev"][0].values() for s in e["facts"]["source_rows"]}
    keep_ann = set(SEL["formal_dev_annotated"]) & dev_rows_done
    done_mock = {"mock3": {s["record_id"] for e in views["mock3"][0].values() for s in e["facts"]["source_rows"]},
                 "mock4new": {s["record_id"] for e in views["mock4new"][0].values() for s in e["facts"]["source_rows"]}}
    gt = {json.loads(x)["mock_id"]: json.loads(x) for x in (R4.MOCK_R4_DIR / "ground_truth_open.jsonl").open()}
    events = set()
    for m in SEL["formal_mock_events"]:
        g = gt[m]
        part, pre = ("mock4new", "mock4#") if g["round"] == "round_04_new" else ("mock3", "mock3#")
        if all(pre + r in done_mock[part] for r in g["row_ids"]):
            events.add(m)

    res = {"tag": a.tag, "local_runs": local, "sonnet_runs": SONNET,
           "finished": {"annotated": len(keep_ann), "annotated_planned": len(SEL["formal_dev_annotated"]),
                        "mock_events": len(events), "mock_events_planned": len(SEL["formal_mock_events"])}}
    rows_out = {}
    for side, runs in (("local", local), ("sonnet", SONNET)):
        ann = annotation_side(runs["dev"], keep_ann)
        vb = {"r3": (*T19.views(runs["mock3"]), "mock3#"), "new": (*T19.views(runs["mock4new"]), "mock4#")}
        mk = mock_side(vb, events)
        ann_ex = {r["explanation"] for r in ann}
        mk_ex = {(r["part"], r["explanation"]) for r in mk}
        exs = [vb_e for vb_e in T19.views(runs["dev"])[0].values() if vb_e["record_id"] in ann_ex] + \
              [vb["r3" if p == "r3" else "new"][0][x] for p, x in mk_ex]
        tim = {}
        if side == "local":
            for r in runs.values():
                tim |= timing_of(r)
        inj = [r for r in mk if r["failure_mode"] in INJ]
        agree = [r for r in ann if r["sum_agrees"] is not None]
        res[side] = {
            "annotations": score(ann, "positive") | {"sum_agrees": sum(r["sum_agrees"] for r in agree), "sum_comparable": len(agree)},
            "mock": score(mk, "A"),
            "injection": {"events": len(inj), "caught": sum(r["sent"] for r in inj),
                          "by_category": {c: f"{sum(r['sent'] for r in inj if r['failure_mode'] == c)}/"
                                             f"{sum(r['failure_mode'] == c for r in inj)}" for c in sorted({r['failure_mode'] for r in inj})}},
            "scored_explanations": explanation_stats(exs, tim if side == "local" else None),
        }
        rows_out[side] = {"annotations": ann, "mock": mk}
    # every explanation the local model read (shipment mates included), for format failure and time
    all_local = [e for v in views.values() for e in v[0].values()]
    tim = {}
    for r in local.values():
        tim |= timing_of(r)
    res["local_all_read"] = explanation_stats(all_local, tim)
    res["local_run_info"] = {k: {x: json.loads((RUNS_DIR / cv.replay.find_run(v) / "run_info.json").read_text()).get(x)
                                 for x in ("n_explanations", "n_explanations_planned", "n_explanations_not_started",
                                           "wall_seconds", "workers")} for k, v in local.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"formal_{a.tag}.json").write_text(json.dumps(res, indent=1, default=str))
    (OUT / f"formal_{a.tag}_rows.json").write_text(json.dumps(rows_out, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("smoke")
    s.add_argument("--run", required=True)
    f = sub.add_parser("formal")
    for k in ("tag", "dev", "mock3", "mock4new"):
        f.add_argument("--" + k, required=True)
    a = ap.parse_args()
    {"smoke": smoke, "formal": formal}[a.cmd](a)


if __name__ == "__main__":
    main()
