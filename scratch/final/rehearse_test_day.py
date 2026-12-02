"""Task 38 section 9: the whole test day, rehearsed in a temporary clone with a fake model.

In a temporary copy of this working tree (tests/t38_chain.py: the tracked files only, task 41; its own git
repository, a SYNTHETIC test split and the synthetic worked examples at the dev-examples path) every step of
docs/eval/test_day_runbook.md runs for real: the annotation pack, a synthetic reference recorded before the freeze,
the frozen-asset fingerprints, the tag `final-frozen`, the six runs (three groups, two halves) with run_test_once.main
and the manifest committed after each, the import of the reference, the disagreement groups, their classing, and
the final table. Nothing of the real test split, the annotation folder or the real budget ledger is read or written;
no model is called. The clone is deleted at the end unless --keep is given, and always when a step fails (task 41).

The synthetic claims hold at least: a claim without a reading that has a balance amount; a claim the page shows as
Parsed in a shipment that carries a flag; a hybrid claim sent on to Sonnet; an amount the reference counts and the
system did not. Task 49 (audits F01 / E-01, S-01): BALANCE DUE written out (the switch balance_due_ratio is reached);
five claims with digits separated by spaces, answered by the fake model's spaced-number step: one number read as one
(the table does not change), two numbers read as one (a decimal point typed as a space; the same amount written
twice), one number read as two (a quantity and an amount), and one claim the two models read differently (Sonnet: a
decimal point; the local model: undecided, so hybrid sends it on to Sonnet). Those whose table changes are compared at
claim level (method section 12).

  uv run python scratch/final/rehearse_test_day.py --log <folder for the step outputs> [--keep]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import t38_chain as C  # noqa: E402

LIFT, FUEL, INSIDE, LUMPER = "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE", "ACCESSORIAL.INSIDE_DELIVERY", "ACCESSORIAL.LUMPER"
DET, REDEL, APPT, GST, STOR = ("DETENTION_STORAGE.DRIVER_DETENTION", "ACCESSORIAL.REDELIVERY", "ACCESSORIAL.APPOINTMENT",
                               "TAX.GST", "DETENTION_STORAGE.TERMINAL_STORAGE")
HEAD = ["SHIPMENT_GID", "SAP BOL", "PK", "Carrier Invoice", "Descritipion", "Shipment Amount", "Carrier", "Source State",
        "Destination State", "Event Date", "Reason Code"]


def N(i, kind="CHARGE_AMOUNT", status="CLAIMED", codes=(), ev="", excl=None, credit=False):
    return {"id": i, "kind": kind, "status": status, "is_credit": credit, "charge_codes": list(codes),
            "other_phrase": None, "evidence_phrase": ev, "exclusion_phrase": excl}


def L(ref, label):
    return {"amount_ref": ref, "charge_codes": [], "raw_charge_label": label, "carrier_stated_reason": None,
            "carrier_stated_basis_type": "NONE", "carrier_stated_basis": None}


def S(numbers, items, due=None, due_ev=None):
    return {"response_type": "FIRST", "reason": None, "numbers": numbers, "line_items": items, "relations": [],
            "unrecognized_reads": [], "earlier_claim_quote": None, "stated_amount_due_id": due,
            "stated_amount_due_evidence": due_ev}


M = lambda claim, cat="": ("MONEY", claim, cat)    # noqa: E731
NM = lambda what: (what, "", "")                    # noqa: E731

# (shipment, text, original amount, day, reading, sonnet mode, local mode, reference by number id, confident)
CLAIMS = [
    ("SYN-A", "LIFTGATE CHARGE $45.00", "100.00", 1,
     S([N("#1", codes=[LIFT], ev="LIFTGATE CHARGE")], [L("#1", "LIFTGATE CHARGE")]), None, None,
     {"#1": M("NOT_HISTORY")}, True),                                     # Parsed on the page, shipment flagged
    ("SYN-A", "LIFTGATE FEE $45.00 STILL DUE", "100.00", 5,
     S([N("#1", codes=[LIFT], ev="LIFTGATE FEE")], [L("#1", "LIFTGATE FEE")]), None, None,
     {"#1": M("COUNTED", "ACCESSORIAL")}, True),
    ("SYN-B", "DRIVER DETENTION $30.00 BALANCE DUE $30.00", "200.00", 2,
     S([N("#1", codes=[DET], ev="DRIVER DETENTION"), N("#2", kind="TOTAL", status="NONE", ev="BALANCE DUE")],
       [L("#1", "DRIVER DETENTION")], due="#2", due_ev="BALANCE DUE"), "error", None,
     {"#1": M("COUNTED", "DETENTION_STORAGE"), "#2": M("NOT_TOTAL")}, True),   # no reading (sonnet) and a balance
    ("SYN-C", "INSIDE DELIVERY $85.00 NOT ON THE INVOICE", "300.00", 3,
     S([N("#1", codes=[INSIDE], ev="INSIDE DELIVERY")], [L("#1", "INSIDE DELIVERY")]), None, "unsure",
     {"#1": M("COUNTED", "ACCESSORIAL")}, True),                          # hybrid: Model unsure -> Sonnet
    ("SYN-D", "LUMPER $60.00 HANDLING $15.00", "150.00", 4,
     S([N("#1", codes=[LUMPER], ev="LUMPER"), N("#2", status="BILLED", codes=[LUMPER], ev="HANDLING", excl="HANDLING")],
       [L("#1", "LUMPER")]), None, None,
     {"#1": M("COUNTED", "ACCESSORIAL"), "#2": M("COUNTED", "ACCESSORIAL")}, True),   # the reference counts #2
    ("SYN-E", "FUEL SURCHARGE $12.00", "400.00", 6,
     S([N("#1", codes=[FUEL], ev="FUEL SURCHARGE")], [L("#1", "FUEL SURCHARGE")]), None, None,
     {"#1": M("COUNTED", "FUEL")}, True),
    ("SYN-F", "REDELIVERY $95.00 PLUS GST $4.75", "250.00", 7,
     S([N("#1", codes=[REDEL], ev="REDELIVERY"), N("#2", kind="TAX_AMOUNT", codes=[GST], ev="GST")],
       [L("#1", "REDELIVERY"), L("#2", "GST")]), None, None,
     {"#1": M("COUNTED", "ACCESSORIAL"), "#2": M("COUNTED", "TAX")}, True),
    ("SYN-G", "STORAGE 3 DAYS AT $40.00 PER DAY = $120.00", "500.00", 8,
     S([N("#1", kind="QUANTITY", status="NONE", ev="3 DAYS"), N("#2", kind="RATE", status="NONE", ev="PER DAY",
                                                                 excl="PER DAY"),
        N("#3", codes=[STOR], ev="STORAGE")], [L("#3", "STORAGE")]), None, "error",
     {"#1": NM("QUANTITY"), "#2": NM("RATE"), "#3": M("COUNTED", "DETENTION_STORAGE")}, False),   # not sure; hybrid: No reading -> Sonnet
    ("SYN-H", "APPOINTMENT $35.00 BALANCE DUE $36.75", "120.00", 9,       # task 49 (S-01): BALANCE DUE, so the
     S([N("#1", codes=[APPT], ev="APPOINTMENT"), N("#2", kind="TOTAL", status="NONE", ev="BALANCE DUE")],   # switch
       [L("#1", "APPOINTMENT")], due="#2", due_ev="BALANCE DUE"), None, None,           # balance_due_ratio is reached
     {"#1": M("COUNTED", "ACCESSORIAL"), "#2": M("NOT_TOTAL")}, True),     # 1.05 times: does not add up
    # task 49 (audits F01 / E-01, method section 12): digits separated by spaces, answered by the spaced-number step
    # (SPACED below). The pack is the parser's table; the runs' tables after the step:
    ("SYN-J", "INSIDE DELIVERY UNPAID $ 2 600.00", "1000.00", 10,          # one number, read as one: table unchanged
     S([N("#1", codes=[INSIDE], ev="INSIDE DELIVERY")], [L("#1", "INSIDE DELIVERY")]), None, None,
     {"#1": M("COUNTED", "ACCESSORIAL")}, True),
    ("SYN-K", "LUMPER FEE 250 00", "600.00", 11,                           # two numbers into one: decimal point
     S([N("#1", codes=[LUMPER], ev="LUMPER FEE")], [L("#1", "LUMPER FEE")]), None, None,   # typed as a space
     {"#1": M("COUNTED", "ACCESSORIAL"), "#2": NM("ID")}, True),
    ("SYN-L", "REDELIVERY 69.00 69.00", "700.00", 12,                      # two numbers into one: the same amount
     S([N("#1", codes=[REDEL], ev="REDELIVERY")], [L("#1", "REDELIVERY")]), None, None,     # written twice
     {"#1": M("COUNTED", "ACCESSORIAL"), "#2": M("NOT_REFERENCE")}, True),
    ("SYN-M", "LIFTGATE 2 150.00", "800.00", 13,                            # one number into two: quantity and amount;
     S([N("#1", kind="QUANTITY", status="NONE", ev="LIFTGATE 2"), N("#2", codes=[LIFT], ev="LIFTGATE")],
       [L("#2", "LIFTGATE")]), None, None,                                 # the reference counts the whole: 2150.00
     {"#1": M("COUNTED", "ACCESSORIAL")}, True),
    ("SYN-N", "STORAGE FEE 300 00", "900.00", 14,                          # the two groups differ: Sonnet decimal,
     S([N("#1", codes=[STOR], ev="STORAGE FEE")], [L("#1", "STORAGE FEE")]), None, None,   # the local model undecided
     {"#1": M("COUNTED", "DETENTION_STORAGE"), "#2": NM("ID")}, True),     # (hybrid: sent on to Sonnet)
]


def _sp(cat, ev, parts=None):
    return [{"id": "S1", "category": cat, "not_money_kind": None, "parts": parts, "evidence_phrase": ev,
             "reason": "synthetic"}]


# task 49: the spaced-number step's answer per claim text and model; the local model's own reading where it differs
SPACED = {
    "INSIDE DELIVERY UNPAID $ 2 600.00": {g: _sp("ONE_NUMBER", "UNPAID $ 2 600.00") for g in ("sonnet", "local")},
    "LUMPER FEE 250 00": {g: _sp("DECIMAL_POINT_AS_SPACE", "LUMPER FEE 250 00") for g in ("sonnet", "local")},
    "REDELIVERY 69.00 69.00": {g: _sp("SAME_AMOUNT_TWICE", "REDELIVERY 69.00 69.00",
                                      [{"text": "69.00", "role": "AMOUNT"}, {"text": "69.00", "role": "AMOUNT"}])
                               for g in ("sonnet", "local")},
    "LIFTGATE 2 150.00": {g: _sp("QUANTITY_AND_AMOUNT", "LIFTGATE 2 150.00",
                                [{"text": "2", "role": "QUANTITY"}, {"text": "150.00", "role": "AMOUNT"}])
                         for g in ("sonnet", "local")},
    "STORAGE FEE 300 00": {"sonnet": _sp("DECIMAL_POINT_AS_SPACE", "STORAGE FEE 300 00"),
                           "local": _sp("UNDECIDED", "300 00")},
}
LOCAL_READING = {   # undecided: the local model reads the parser's two numbers
    "STORAGE FEE 300 00": S([N("#1", codes=[STOR], ev="STORAGE FEE"), N("#2", kind="REFERENCE", status="NONE", ev="00")],
                            [L("#1", "STORAGE FEE")]),
}


def write_inputs(base: Path) -> tuple[Path, Path, dict]:
    """The synthetic test CSV, the fake model's script (marker = the claim's text) and the reference by text."""
    csv_path = base / "test_split_synthetic.csv"
    with csv_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        for k, (ship, text, amt, day, *_rest) in enumerate(CLAIMS):
            w.writerow([ship, f"9{k:017d}", f"PK-{k}", f"INV-{ship}", text, amt, "SYNTHETIC CARRIER", "ON", "ON",
                        f"2022-03-{day:02d} 10:00:00", "SYN"])
    spec = {"sonnet": {}, "local": {}}
    for _s, text, _a, _d, reading, smode, lmode, *_ in CLAIMS:
        sp = SPACED.get(text) or {}
        spec["sonnet"][text] = {"reading": reading} | ({"mode": smode} if smode else {}) | \
            ({"spaced": sp["sonnet"]} if "sonnet" in sp else {})
        spec["local"][text] = {"reading": LOCAL_READING.get(text, reading)} | ({"mode": lmode} if lmode else {}) | \
            ({"spaced": sp["local"]} if "local" in sp else {})
    sp = base / "spec.json"
    sp.write_text(json.dumps(spec))
    ref = {text: (refs, conf) for _s, text, _a, _d, _r, _sm, _lm, refs, conf in CLAIMS}
    return csv_path, sp, ref


def answers_from_pack(work: Path, ref: dict, out: Path) -> tuple[Path, list[str], list[str]]:
    """answers.csv for the pack (one row per number), from the synthetic reference; the not-sure and confident items."""
    items = [json.loads(x) for x in (work / "pack" / "items.jsonl").read_text().splitlines()]
    rows, not_sure, confident = [], [], []
    for it in items:
        refs, conf = ref[it["text"]]
        (confident if conf else not_sure).append(it["item_id"])
        for j, n in enumerate(it["numbers"]):
            what, claim, cat = refs[n["number_id"]]
            rows.append([it["item_id"], n["number_id"], n["as_written"], what, claim, cat if claim == "COUNTED" else "",
                         ("YES" if conf else "NO") if j == 0 else "", ""])
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "number_id", "as_written", "what", "claim", "category", "confident", "note"])
        w.writerows(rows)
    return out, not_sure, confident


def rehearse(log: Path, keep: bool = False) -> dict:
    log.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="t38-rehearsal-"))
    steps = []

    def step(name, r):
        steps.append({"step": name, "returncode": r.returncode, "stdout": r.stdout[-6000:], "stderr": r.stderr[-3000:]})
        (log / f"{len(steps):02d}-{name}.txt").write_text(f"$ {name}\nreturn code {r.returncode}\n\n{r.stdout}\n{r.stderr}")
        if r.returncode:
            raise RuntimeError(f"step {name} failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
        return r

    done = False
    try:
        csv_path, sp, ref = write_inputs(base)
        c = C.make_clone(base / "repo", csv_path)
        work = "data/interim/rehearsal/work"
        # the pack (method 2), before the freeze, as on 2026-11-27
        step("pack", C.py(c, "scratch/final/final_check.py", "pack", "--split", "test", "--work", work,
                          "--owner-allows-held-out-split", allow_test=True))
        ans, not_sure, confident = answers_from_pack(c / work, ref, base / "answers.csv")
        sha = hashlib.sha256(ans.read_bytes()).hexdigest()
        rec = c / "docs" / "eval" / "external_annotation_record.md"
        import re
        rec.write_text(re.sub(r"SHA-256 of `answers\.csv`: `[0-9a-f]{64}`", f"SHA-256 of `answers.csv`: `{sha}`",
                              rec.read_text()))
        C.git(c, "commit", "-q", "-am", "rehearsal: the synthetic annotation recorded before the freeze")
        frozen = C.freeze(c)
        steps.append({"step": "freeze", "frozen_commit": frozen})
        (log / f"{len(steps):02d}-freeze.txt").write_text(f"freeze_assets.py --write, commit, git tag final-frozen\n"
                                                         f"frozen commit {frozen}\n"
                                                         + (c / "docs" / "eval" / "frozen_assets.json").read_text())
        # step 4: six checks, then the six runs in the runbook's order, each manifest committed before the next run
        checks = []
        for g in ("sonnet", "local", "hybrid"):
            for h in (1, 2):
                checks.append((g, h, C.py(c, "scratch/final/run_test_once.py", "--check", "--group", g, "--half", str(h),
                                          check=False).stdout.strip()))
        steps.append({"step": "check x6", "results": checks})
        (log / f"{len(steps):02d}-check-x6.txt").write_text("\n".join(f"{g} half {h}: {o}" for g, h, o in checks) + "\n")
        manifests = {}
        for g in ("sonnet", "local", "hybrid"):
            for h in (1, 2):
                step(f"run-{g}-h{h}", C.run_half(c, sp, g, h))
                manifests[(g, h)] = json.loads((c / "docs" / "eval" / f"final_run_manifest_h{h}_{g}.json").read_text())
        run = {g: ",".join(manifests[(g, h)]["run_id"] for h in (1, 2)) for g in ("sonnet", "local", "hybrid")}
        # step 6: import (review: every not-sure item, and two random confident items)
        review = base / "review.csv"
        review.write_text("item_id,selected_because,verdict\n" + "".join(f"{i},NOT_SURE,CORRECT\n" for i in not_sure)
                          + "".join(f"{i},RANDOM_CONFIDENT,CORRECT\n" for i in confident[:2]))
        imp = "data/interim/rehearsal/import"
        step("import", C.py(c, "scratch/final/import_reference.py", "--work", work, "--answers", str(ans), "--review",
                            str(review), "--random-n", "2", "--out", imp))
        out = "data/interim/rehearsal/groups"
        reference = f"{imp}/reference_answers.csv"
        step("group", C.py(c, "scratch/final/disagreements.py", "group", "--work", work, "--run", run["sonnet"],
                           "--reference", reference, "--out", out))
        # step 8: classing (rehearsal: the first group is an open definition, reported both ways; the others isolated)
        tmpl = list(csv.DictReader((c / out / "classification_template.csv").open()))
        for k, r in enumerate(tmpl):
            if k == 0 and r["condition"] != "sum":
                r.update({"class": "INTERPRETATION", "guideline_settles": "NO", "resolution": "REPORT_BOTH"})
            else:
                r.update({"class": "ISOLATED", "resolution": "KEEP_REFERENCE"})
        filled = c / out / "classification_filled.csv"
        with filled.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(tmpl[0]) if tmpl else ["group_id"])
            w.writeheader()
            w.writerows(tmpl)
        step("final", C.py(c, "scratch/final/disagreements.py", "final", "--work", work, "--run", run["sonnet"],
                           "--reference", reference, "--out", out, "--classification", str(filled), "--import-report",
                           f"{imp}/import_report.json", *[x for g in ("sonnet", "local", "hybrid")
                                                          for x in ("--group-run", f"{g}={run[g]}")]))
        summary = (c / out / "final_summary.md").read_text()
        tables = json.loads((c / out / "final_tables.json").read_text())
        (log / "final_summary.md").write_text(summary)
        (log / "manifests.json").write_text(json.dumps({f"h{h}_{g}": m for (g, h), m in manifests.items()}, indent=1))
        (log / "git_log.txt").write_text(C.git(c, "log", "--oneline", "--decorate"))
        tracked_ledger_unchanged = C.git(c, "diff", "--name-only", "final-frozen", "HEAD")
        done = True
        return {"steps": steps, "summary": summary, "tables": tables, "manifests": manifests, "checks": checks,
                "diff_since_freeze": tracked_ledger_unchanged.splitlines(), "clone": str(c) if keep else None}
    finally:
        if not keep or not done:                  # task 41 (N-09): a failed rehearsal removes its clone too
            shutil.rmtree(base, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    r = rehearse(a.log, a.keep)
    print(r["summary"])
    print("\nchanged since the freeze:", r["diff_since_freeze"])


if __name__ == "__main__":
    main()
