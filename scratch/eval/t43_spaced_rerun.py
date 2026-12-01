"""Task 43: digits separated by spaces, on the dev split (the test split is never opened) and the public mock.

  uv run python scratch/eval/t43_spaced_rerun.py survey                         # counts, no model call
  uv run python scratch/eval/t43_spaced_rerun.py run --group sonnet --set dev   # the step + the reading, per claim
  uv run python scratch/eval/t43_spaced_rerun.py run --group local --set dev    # same through the GPU machine
  uv run python scratch/eval/t43_spaced_rerun.py replay --rerun <tag>           # dev replay with the reruns in place
  uv run python scratch/eval/t43_spaced_rerun.py compare <base> <new>           # counts only

`run` calls the model only for claims whose text has digits separated by spaces: the spaced-number step and the
reading, with the production code (pipeline.run_spaced, pipeline.run_model, pipeline.assemble). Screening is not
called again: on dev the stored screening answer of the claim is reused (screening never sees the number table);
on the mock it is left out. Every call is booked in the tracked ledger (budget.reserve / append_entry), local calls at
$0. Output under data/interim/eval/t43/ (git-ignored): one JSON line per claim, and the examples for the report.
Printed and tracked outputs hold counts only; any text stays under data/.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]

from pydantic import BaseModel, ConfigDict, ValidationError  # noqa: E402
from typing import Literal  # noqa: E402

from freight_lineitems import budget, features, pipeline, run_groups, skilltext, spaced  # noqa: E402
from freight_lineitems.records import group_explanations, load_dev, load_mock_r3, load_mock_r4  # noqa: E402
from freight_lineitems.tools import load_examples  # noqa: E402

OUT = ROOT / "data" / "interim" / "eval" / "t43"
DEV_RUN = ROOT / "data" / "interim" / "runs" / "20261115-170854-devFullT19routed-055d"
SONNET = "claude-sonnet-5-5"


def claims(set_name: str):
    recs = load_dev() if set_name == "dev" else load_mock_r3() if set_name == "mock3" else \
        load_mock_r4(rounds=("round_04_new",))
    return [g[0] for g in group_explanations(recs)]


def with_places(set_name: str):
    out = []
    for r in claims(set_name):
        prep = pipeline.prepare(r)
        if prep["spaced"]["candidates"]:
            out.append(prep)
    return out


def stored_dev() -> dict:
    return {json.loads(x)["record_id"]: json.loads(x) for x in (DEV_RUN / "records.jsonl").read_text().splitlines() if x.strip()}


def shape(raw: str) -> str:
    import re
    return re.sub(r"\d", "9", raw)


# --------------------------------------------------------------------------------------------- survey

def survey() -> dict:
    from freight_lineitems.disposition import flags_from
    from freight_lineitems.schemas import Diagnostic
    res: dict = {}
    ex: dict = {}
    for s in ("dev", "mock3", "mock4new"):
        n_claims, places, kinds, shapes = 0, 0, Counter(), Counter()
        for prep in with_places(s):
            n_claims += 1
            for c in prep["spaced"]["candidates"]:
                places += 1
                k = "one token joined across spaces" if len(c["number_ids"]) == 1 else "neighbouring tokens"
                kinds[k] += 1
                shapes[shape(c["raw"])] += 1
                t, (a, b) = prep["redacted"], c["span"]
                ex.setdefault(s, {}).setdefault(shape(c["raw"]), []).append(
                    {"record_id": prep["rec"].record_id, "context": t[max(0, a - 40):b + 30]})
        res[s] = {"claims": len(claims(s)), "claims_with_places": n_claims, "places": places, "by_kind": dict(kinds),
                  "by_shape": dict(shapes.most_common())}
    # dev, today's flags on the stored readings: claims with Two possible readings, and how many because of spaces
    two, space, only = 0, 0, 0
    for e in stored_dev().values():
        fl = flags_from([Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"])
        t = {f["code"] for f in fl if f.get("review_type") == "TWO_READINGS"}
        two += bool(t)
        space += "NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM" in t
        only += t == {"NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM"}
    res["dev_two_readings"] = {"claims_with_two_readings": two, "of_which_spaced": space, "spaced_is_the_only_two_readings": only}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "survey.json").write_text(json.dumps(res, indent=1))
    (OUT / "survey_examples.json").write_text(json.dumps(ex, indent=1, ensure_ascii=False))     # git-ignored
    return res


# --------------------------------------------------------------------------------------------- run

class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    role: Literal["AMOUNT", "QUANTITY", "REFERENCE", "DATE_OR_TIME", "MEASURE"]


class _Reading(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    category: Literal[tuple(spaced.CATEGORIES)]  # type: ignore[valid-type]   # the tool's own enum
    not_money_kind: Literal["REFERENCE", "DATE_OR_TIME", "MEASURE"] | None
    parts: list[_Part] | None
    evidence_phrase: str
    reason: str


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    readings: list[_Reading]


def format_failures(step: dict | None) -> int:
    """Replies of the spaced-number step that are not one submit_spaced_numbers call valid against its schema
    (from the call list of a step result, or from `answers_per_call` of a stored summary)."""
    if step and "answers_per_call" in step:
        answers = [a[0] if a else None for a in step["answers_per_call"]]
    else:
        answers = []
        for c in (step or {}).get("calls", []):
            uses = [b for b in c.get("content", []) if b.get("type") == "tool_use" and b.get("name") == "submit_spaced_numbers"]
            answers.append(uses[0].get("input") if uses else None)
    n = 0
    for a in answers:
        try:
            _Answer.model_validate(a)
        except ValidationError:
            n += 1
    return n


def run(group: str, set_name: str, workers: int, limit: int | None, tag: str, est: float, reading: str,
        ids: list[str] | None = None, stop_at: float | None = None) -> dict:
    """`reading`: `all` = the reading is called again for every claim; `money` (dev only) = it is called again only
    for claims with a place the step did not call NOT_MONEY (the number table or what can be money changes); for the
    others the stored dev reading is submitted again through the real checks against the new prepared record (as the
    offline run does), so their flags are today's. Results are written claim by claim and the usage is booked even
    when the run stops."""
    from freight_lineitems.agent import Session
    import threading
    preps = with_places(set_name)
    if ids:
        preps = [p for p in preps if p["rec"].record_id in set(ids)]
    preps = preps[:limit]
    stored = stored_dev() if set_name == "dev" else {}
    if reading == "money" and set_name != "dev":
        raise SystemExit("--reading money needs the stored dev readings")
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-t43-{group}-{set_name}"
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ok, msg = budget.reserve(run_id, round(est * len(preps), 4))
    if not ok:
        raise SystemExit("budget: " + msg)
    book = budget.UsageBook()
    d = OUT / tag
    d.mkdir(parents=True, exist_ok=True)
    res_file = d / "results.jsonl"
    res_file.write_text("")
    lock = threading.Lock()
    steps: dict = {}
    results: list = []
    try:
        first, _ = run_groups.readers(group, workers)
        cl, kw = first.client, first.kw
        workers = first.workers
        if stop_at is not None:              # no new model call once the measured cost of this run passes stop_at
            cl = pipeline._ReservationGuard(book, stop_at).wrap(cl)
        lay = skilltext.layout()
        ex = load_examples()
        library = features.example_library() if lay == "routed" else None
        sp = pipeline.system_prompt(None, lay)

        def one(prep):
            t0 = time.time()
            rid = prep["rec"].record_id
            try:
                res = spaced.classify(prep["redacted"], prep["spaced"]["candidates"], cl, kw, book)
            except Exception as e:  # noqa: BLE001 - as pipeline.run_spaced
                res = {"readings": {}, "errors": {}, "calls": [], "error": f"{type(e).__name__}: {str(e)[:200]}"}
            steps[rid] = res
            p2 = pipeline.apply_spaced(prep, res)
            cats = {x["category"] for x in p2["spaced"]["decisions"]}
            call = reading == "all" or (reading == "money" and cats != {"NOT_MONEY"})
            try:
                if reading == "none":            # the step only: no reading (classification evidence)
                    out = pipeline.assemble(p2, None)
                    out["process"]["t43_reading"] = "none"
                    run_groups.mark(out, group, kw["model"])
                    out["process"] |= {"t43_seconds": round(time.time() - t0, 2), "t43_format_failures": format_failures(res)}
                    with lock:
                        results.append(out)
                        with res_file.open("a") as f:
                            f.write(json.dumps(out, default=str, ensure_ascii=False) + "\n")
                    return out
                if call:
                    mo = pipeline.run_model(p2, cl, kw, book, sp, ex, set(), lay, library)
                else:
                    sess = Session(ctx=p2["ctx"], llm_input=p2["llm_input"])
                    sess.submit(json.loads(json.dumps(stored[rid]["facts"]["reading"])))
                    mo = {"session": sess, "transcript": {"calls": [], "events": [], "first_user_message": None},
                          "routing": {"layout": "stored reading (task 43)"}}
                if rid in stored and (stored[rid].get("process") or {}).get("screening") is not None:
                    mo["screening"] = stored[rid]["process"]["screening"]
                out = pipeline.assemble(p2, mo)
            except Exception as e:  # noqa: BLE001
                out = pipeline.assemble(p2, None, [pipeline.diag("RUN.MODEL.ERROR", "run", {"error": type(e).__name__,
                                                                                             "message": str(e)[:300]}, "3")])
            run_groups.mark(out, group, kw["model"])
            out["process"] |= {"t43_seconds": round(time.time() - t0, 2), "t43_format_failures": format_failures(res),
                               "t43_reading": "called" if call else "stored, checked again"}
            with lock:
                results.append(out)
                with res_file.open("a") as f:
                    f.write(json.dumps(out, default=str, ensure_ascii=False) + "\n")
            return out

        if preps:
            one(preps[0])
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(one, preps[1:]))
    finally:
        entry = budget.append_entry(run_id, book.usages(), note=f"task 43: spaced-number step on every claim, reading "
                                    f"{ {'all': 'on every claim', 'money': 'only where a place is not NOT_MONEY', 'none': 'not called'}[reading]}; "
                                    f"{group}, {set_name} claims with digits separated by spaces ({len(preps)}; "
                                    f"{len(results)} finished)",
                                    started_at=started, n_records=len(preps), estimate_usd=round(est * len(preps), 4))
        budget.release(run_id)
    info = {"run_id": run_id, "group": group, "set": set_name, "n_claims": len(preps), "n_finished": len(results),
            "model": kw["model"], "reader_facts": first.facts, "cost_usd": entry["cost_usd"], "usage": entry["usage"],
            "readings_called": sum(r["process"].get("t43_reading") == "called" for r in results),
            "format_failures": sum(r["process"]["t43_format_failures"] for r in results),
            "step_errors": sum(1 for s in steps.values() if s.get("error")),
            "categories": dict(Counter(str(x["category"]) for r in results for x in r["facts"]["spaced_numbers"])),
            "seconds_median": sorted(r["process"]["t43_seconds"] for r in results)[len(results) // 2] if results else None}
    (d / "run_info.json").write_text(json.dumps(info, indent=1, default=str))
    return info


# --------------------------------------------------------------------------------------------- replay and compare

def replay(rerun_tag: str, out_name: str) -> dict:
    """The dev replay of task 38 (stored readings, sonnet group marks, finish_batch, write_outputs) with the
    claims of the rerun replaced by their rerun results."""
    import t38_replay_compare as R
    from freight_lineitems.disposition import flags_from, recommend
    from freight_lineitems.history_sources import NO_HISTORY
    from freight_lineitems.schemas import Diagnostic
    new = {json.loads(x)["record_id"]: json.loads(x) for x in (OUT / rerun_tag / "results.jsonl").read_text().splitlines()}
    ex = R.T.C.cv.explanations(R.T.RUN)
    recs = R.T.C.cv.records_for(ex[0]["facts"]["source"]["source"])
    rows, out = [], []
    for e in ex:
        rows += [recs[s["record_id"]] for s in e["facts"]["source_rows"]]
        if e["record_id"] in new:
            out.append(new[e["record_id"]])
            continue
        diags = [Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"]
        fl = flags_from(diags)
        e["judgment"] = {"flags": fl, **recommend(fl), "diagnostics": [d.model_dump() for d in diags]}
        run_groups.mark(e, "sonnet", SONNET)
        out.append(e)
    results, ships = pipeline.finish_batch(rows, out, prior_history=NO_HISTORY)
    d = OUT / out_name
    import shutil
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    counts = pipeline.write_outputs(d, "t43-replay", "t43-replay", rows, results, ships, {"model": SONNET},
                                    prior_history=NO_HISTORY, relation_suggestions=None)
    pipeline.assert_counts(counts, "t43-replay")
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("survey")
    r = sub.add_parser("run")
    r.add_argument("--group", choices=("sonnet", "local"), required=True)
    r.add_argument("--set", choices=("dev", "mock3", "mock4new"), required=True)
    r.add_argument("--workers", type=int, default=6)
    r.add_argument("--limit", type=int)
    r.add_argument("--tag")
    r.add_argument("--est", type=float, default=0.03)
    r.add_argument("--reading", choices=("all", "money", "none"), default="all")
    r.add_argument("--ids", nargs="*")
    r.add_argument("--stop-at", type=float, help="USD: no new model call once this run's measured cost passes it")
    p = sub.add_parser("replay")
    p.add_argument("--rerun", required=True)
    p.add_argument("--out", default="replay_new")
    a = ap.parse_args()
    if a.cmd == "survey":
        print(json.dumps(survey(), indent=1))
    elif a.cmd == "run":
        print(json.dumps(run(a.group, a.set, a.workers, a.limit, a.tag or f"{a.group}_{a.set}", a.est, a.reading, a.ids, a.stop_at), indent=1, default=str))
    elif a.cmd == "replay":
        print(json.dumps(replay(a.rerun, a.out)))


if __name__ == "__main__":
    main()
