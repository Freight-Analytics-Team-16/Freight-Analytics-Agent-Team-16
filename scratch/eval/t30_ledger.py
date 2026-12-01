"""Task 30 sections 4 and 11.2-11.4: the processing ledger on the stored dev run (replay; no model call; the test
split is never opened). Aggregates only on stdout (counts and claim ids, no text, no single amounts).

  uv run python scratch/eval/t30_ledger.py check      the four properties on every shipment; PROCESS / VOID counts,
                                                      triggers, ledger_complete false; same input twice, same bytes
  uv run python scratch/eval/t30_ledger.py table      dev count per roll-up rule, per SHIP.ROLLUP.* / SHIP.HISTORY.*
                                                      code and per non-default switch value (each switch value
                                                      replayed on the same stored results)
  uv run python scratch/eval/t30_ledger.py flags      the six review types (flags and total) and which claims carry a
                                                      flag before (task 29: by targets) and after (task 30: a flag
                                                      about two claims on the later claim)
"""

from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import confusion as C  # noqa: E402

from freight_lineitems import ledger as LG, pipeline  # noqa: E402
from freight_lineitems.config import RULES  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402

RUN = "20261115-170854-devFullT19routed-055d"
SEND = ("attention", "return")
TYPES = ("NO_READING", "SUSPECTED_MALICIOUS", "MODEL_UNSURE", "TWO_READINGS", "MISSING", "INCONSISTENT")


def _view():
    ex, ships = C.system_view(RUN)
    return ex, ships


def check() -> None:
    ex, ships = _view()
    act, trig, bad, problems = Counter(), Counter(), {}, Counter()
    det_diff = 0
    n_incomplete_reading = 0
    for k, s in ships.items():
        a, b = copy.deepcopy(s), copy.deepcopy(s)
        LG.annotate_shipment(a, ex)
        LG.annotate_shipment(b, ex)
        det_diff += json.dumps(a, sort_keys=True, default=str) != json.dumps(b, sort_keys=True, default=str)
        v = LG.check(s)
        if v:
            bad[k] = v
        for e in a["ledger"][1:]:
            act[e["action"]] += 1
            if e["trigger"]:
                trig[e["trigger"]] += 1
        if not a["ledger_complete"]:
            problems.update(p.split(":")[0] for p in a["ledger_problems"])
        n_incomplete_reading += not a["ledger"][0]["complete"]
    print(json.dumps({"shipments": len(ships), "claims": len(ex), "property_1_to_3_violations": len(bad),
                      "violating_shipments": sorted(bad)[:20], "property_4_byte_differences": det_diff,
                      "entries": dict(act), "void_triggers": dict(trig),
                      "ledger_complete_false": sum(problems.values()), "ledger_problems_by_rule": dict(problems),
                      "shipments_marked_incomplete_no_reading": n_incomplete_reading}, indent=1))


def _ship_codes(ships) -> Counter:
    return Counter(f["code"] for s in ships for f in s["flags"])


def _rule_counts(ships) -> dict:
    lines = [ln for s in ships for ln in s["lines"]]
    flags = _ship_codes(ships)
    multi = [s for s in ships if len(s["explanations"]) > 1]
    led = [LG.annotate_shipment(copy.deepcopy(s)) for s in ships]
    void = [e for s in led for e in s["ledger"] if e["action"] == "VOID"]
    return {
        "rule 1 order (shipments with more than one claim / ORDER_TIED)": f"{len(multi)} / {flags['SHIP.ROLLUP.ORDER_TIED']}",
        "rule 2 same charge (VOID same_charge)": sum(1 for e in void if e["trigger"] == "same_charge"),
        "rule 3 tax follows (VOID tax_follows) / TAX_PARTLY_ORPHANED": f"{sum(1 for e in void if e['trigger'] == 'tax_follows')} / {flags['SHIP.ROLLUP.TAX_PARTLY_ORPHANED']}",
        "rule 4 different charges add (multi-claim shipments without a VOID)": sum(
            1 for s in led if len(s["explanations"]) > 1 and not any(e["action"] == "VOID" for e in s["ledger"])),
        "rule 5 same amount earlier (flags)": flags["SHIP.ROLLUP.SAME_AMOUNT_EARLIER"],
        "rule 6a covered (context lines)": sum(1 for ln in lines if ln["status"] == "NOT_COUNTED"),
        "rule 6a counted by code (PROCESS by_code)": sum(1 for s in led for e in s["ledger"] if e.get("by_code")),
        "rule 6b adjacent ratio (VOID ratio)": sum(1 for e in void if e["trigger"] == "ratio"),
        "rule 6c BALANCE_DUE_UNRESOLVED / READING_DIFFERS": f"{flags['SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED']} / {flags['SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS']}",
        "rule 7 relation undecided (flags)": flags["SHIP.ROLLUP.RELATION_UNDECIDED"],
        "rule 8 claims without reading (shipments incomplete)": sum(1 for s in ships if not s["complete"]),
        "rule 9 echo of history (flags)": flags["SHIP.ROLLUP.ECHO_OF_HISTORY_AMOUNT"],
    }


def table() -> None:
    ex, ships = _view()
    out = {"rules (default switches)": _rule_counts(list(ships.values())),
           "shipment flag codes (default switches)": dict(sorted((k, v) for k, v in _ship_codes(ships.values()).items()
                                                                 if k.startswith(("SHIP.ROLLUP.", "SHIP.HISTORY.")))),
           "switches (replayed)": {}}
    results = list(ex.values())
    for k, v in (("same_charge_later", "add"), ("notify_on_supersede", False), ("balance_due_ratio", "review"),
                 ("balance_due_ratio", "add")):
        keep = RULES["rollup"].get(k)
        RULES["rollup"][k] = v
        try:
            sh = pipeline.shipments_of(copy.deepcopy(results), prior_history=NO_HISTORY)
        finally:
            RULES["rollup"][k] = keep
        bad = sum(1 for s in sh if LG.check(s))
        led = [LG.annotate_shipment(copy.deepcopy(s)) for s in sh]
        acts = Counter(e["action"] for s in led for e in s["ledger"][1:])
        trig = Counter(e["trigger"] for s in led for e in s["ledger"][1:] if e["trigger"])
        codes = _ship_codes(sh)
        out["switches (replayed)"][f"{k} = {v}"] = {
            "property_violations": bad, "ledger_complete_false": sum(1 for s in led if not s["ledger_complete"]),
            "entries": dict(acts), "void_triggers": dict(trig),
            "SAME_CHARGE_ADDED": codes["SHIP.ROLLUP.SAME_CHARGE_ADDED"],
            "RATIO_FOR_REVIEW": codes["SHIP.ROLLUP.RATIO_FOR_REVIEW"], "RATIO_ADDED": codes["SHIP.ROLLUP.RATIO_ADDED"],
            "supersede flags lowered to info": sum(1 for s in sh for f in s["flags"] if f.get("switch") == "rollup.notify_on_supersede = false")}
    print(json.dumps(out, indent=1))


def _claims_with_flags(ex, ships, after: bool) -> tuple[dict, set]:
    """Per review type the number of flags (claim flags + shipment flags, each once), and the set of claims that
    carry at least one typed flag: task 29 by targets, task 30 by review_claim for flags about two claims."""
    by_type, flagged = Counter(), set()
    for did, e in ex.items():
        for f in e["judgment"]["flags"]:
            if f["severity"] in SEND and f.get("review_type"):
                by_type[f["review_type"]] += 1
                flagged.add(did)
    for s in ships.values():
        s = LG.annotate_shipment(copy.deepcopy(s), ex) if after else s
        for f in s["flags"]:
            if f["severity"] not in SEND or not f.get("review_type"):
                continue
            by_type[f["review_type"]] += 1
            if after:
                flagged |= set(LG.flag_claims(s, f))
            else:
                for t in f.get("targets") or []:
                    d = t.get("explanation") or LG.claim_of(t.get("line_id"))
                    if d:
                        flagged.add(d)
    return {t: by_type[t] for t in TYPES} | {"total": sum(by_type.values())}, flagged


def flags() -> None:
    ex, ships = _view()
    before, fb = _claims_with_flags(ex, ships, False)
    after, fa = _claims_with_flags(ex, ships, True)
    print(json.dumps({"flags_before": before, "flags_after": after, "claims_with_a_flag_before": len(fb),
                      "claims_with_a_flag_after": len(fa), "claims_in": sorted(fa - fb), "claims_out": sorted(fb - fa)},
                     indent=1))


if __name__ == "__main__":
    {"check": check, "table": table, "flags": flags}[sys.argv[1]]()
