"""Task 41: unit tests for the fixes of the two re-check reports that do not need the rehearsal clone. Synthetic data
only; no model call; nothing of the test split is read.

Guards (audit ids):
- R02: the shipment New total starts from every shipment of the run; a shipment none of whose claims has a reference
  is left out and counted in the same table as a shipment only part of whose claims have one.
- N-03: the frozen-asset check without a stub (no frozen_assets.json, the skill folder and the system prompt
  fingerprints); a balance is never one of its own addable amounts; the manifest's screening and budget counts when
  they are not 0; the four proxy variables (and SSL_CERT_DIR) are refused.
- N-04: the met / not met line on both sides of recall 95% and FOR 2% (and precision 60%), with 20 or more positives.
- N-07: `export NAME=value` in .env names NAME.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import final_check as F  # noqa: E402
import freeze_assets as FA  # noqa: E402
import outcomes as O  # noqa: E402
import report_final as RF  # noqa: E402
import run_test_once as R  # noqa: E402

from freight_lineitems import llm_client  # noqa: E402
from freight_lineitems.pipeline import BEHAVIOUR_ENV  # noqa: E402

from test_t38_scoring import MONEY, offline  # noqa: E402


# ---------------------------------------------------------------------------------------------- R02
def test_r02_a_shipment_with_no_reference_at_all_is_left_out_and_counted(tmp_path):
    """Two shipments; S2 has no reference for any claim. Before task 41 the loop started from the references, so S2
    never entered it: n 1, left out none. Now: n 1, left out 1 (not every claim has a reference: whole shipment)."""
    side, key, iid = offline(tmp_path, [("S1", "P1", "LIFTGATE $45.00", "100.00", 1),
                                        ("S2", "P2", "LIFTGATE $30.00", "100.00", 2)], {})
    by_ship = {v["shipment_key"]: k for k, v in side.items()}
    refs = {iid[by_ship["S1"]]: {"#1": MONEY("COUNTED", "ACCESSORIAL")}}
    t = F.shipment_totals(refs, side, key)
    assert (t["n"], t["skipped_shipments"]) == (1, 1)
    assert t["excluded"] == {"not_every_claim_has_a_reference": 1}
    assert t["missing_reference"] == {"whole_shipment": 1}


def test_r02_whole_and_part_missing_go_to_the_same_reason(tmp_path):
    side, key, iid = offline(tmp_path, [("S1", "P1", "LIFTGATE $45.00", "100.00", 1),
                                        ("S1", "P2", "LIFTGATE $15.00 FEE", "100.00", 3),
                                        ("S2", "P3", "LIFTGATE $30.00", "100.00", 2),
                                        ("S3", "P4", "LIFTGATE $20.00", "100.00", 4)], {})
    ships = {}
    for k, v in side.items():
        ships.setdefault(v["shipment_key"], []).append(k)
    refs = {iid[ships["S1"][0]]: {"#1": MONEY("COUNTED", "ACCESSORIAL")},      # the other S1 claim has none
            iid[ships["S3"][0]]: {"#1": MONEY("COUNTED", "ACCESSORIAL")}}      # S2 has none at all
    t = F.shipment_totals(refs, side, key)
    assert t["n"] == 1 and t["excluded"] == {"not_every_claim_has_a_reference": 2}
    assert t["missing_reference"] == {"whole_shipment": 1, "part_of_shipment": 1}
    md = "\n".join(RF.metrics_md({"claims": 4, "routing": _routing(0, 0, 0, 4), "shipment_new_total_equal": t,
                                  "numbers": {k: {"percent": None} for k in ("money", "claim_where_reference_is_money",
                                                                              "category_where_both_count")},
                                  "reading_sum_equal": {"k": 0, "n": 0, "ci95": None}, "claims_differing": 0}))
    assert "left out: not every claim has a reference 2 |" in md


# ---------------------------------------------------------------------------------------------- N-03
def test_n03_without_frozen_assets_json_the_run_is_refused(tmp_path, monkeypatch):
    """No stub: the real problems() and the real refusals()."""
    missing = tmp_path / "frozen_assets.json"
    p = FA.problems(missing)
    assert any("frozen_assets.json is missing" in x for x in p)
    monkeypatch.setattr(FA, "FROZEN", missing)
    assert any(x.startswith("frozen assets: ") and "is missing" in x for x in R.refusals(1, "sonnet"))


@pytest.fixture
def frozen_now(tmp_path, monkeypatch):
    """A frozen file equal to the fingerprints now, the examples counted as the dev file (a clean checkout has only
    the synthetic ones), and a copy of the skill folder to change."""
    skill = tmp_path / "skill"
    shutil.copytree(FA.SKILL_DIR, skill)
    monkeypatch.setattr(FA, "SKILL_DIR", skill)
    import freight_lineitems.config as cfg
    real = cfg.examples_file
    monkeypatch.setattr(cfg, "examples_file", lambda: (real()[0], "dev_redacted"))
    f = tmp_path / "frozen_assets.json"
    f.write_text(json.dumps(FA.fingerprints()))
    assert FA.problems(f) == []
    return f, skill


def test_n03_a_changed_skill_folder_is_refused(frozen_now):
    f, skill = frozen_now
    target = next(p for p in sorted(skill.rglob("*.md")))
    target.write_text(target.read_text() + "\n")
    (p,) = FA.problems(f)
    assert p.startswith("frozen assets: skill_folder_sha256 is ")


def test_n03_a_changed_system_prompt_is_refused(frozen_now, monkeypatch):
    f, _ = frozen_now
    import freight_lineitems.pipeline as P
    real = P.system_prompt
    monkeypatch.setattr(P, "system_prompt", lambda *a, **k: real(*a, **k) + " ")
    (p,) = FA.problems(f)
    assert p.startswith("frozen assets: system_prompt_sha256 is ")


def test_n03_an_empty_frozen_value_is_refused(frozen_now):
    f, _ = frozen_now
    d = json.loads(f.read_text())
    d["examples_sha256"] = ""
    f.write_text(json.dumps(d))
    (p,) = FA.problems(f)
    assert p.startswith("frozen assets: examples_sha256 is ")


def test_n03_a_balance_is_not_one_of_its_own_addable_amounts():
    """#2 is the balance (marked COUNTED itself): the addable sum is #1 alone, 10.00, not 20.00; a credit subtracts."""
    rows = [("x", "#1", "$10.00"), ("x", "#2", "$10.00"), ("x", "#3", "$4.00")]
    ref = {"#1": MONEY("COUNTED"), "#2": MONEY("COUNTED"), "#3": MONEY("NOT_TOTAL")}
    assert O.addable_sum(ref, rows, "#2") == Decimal("10.00")
    ref["#3"] = MONEY("CREDIT")
    assert O.addable_sum(ref, rows, "#2") == Decimal("6.00")
    assert O.addable_sum({"#2": MONEY("COUNTED")}, rows, "#2") is None


def _result(flags=(), diags=()):
    return {"judgment": {"flags": [{"code": c, "review_type": t} for c, t in flags],
                         "diagnostics": [{"code": c, "evidence": e} for c, e in diags]}}


def test_n03_the_manifest_counts_when_they_are_not_zero():
    res = [_result([("RUN.SCREEN.FAILED", "ATTENTION"), ("RUN.MODEL.ERROR", "NO_READING")],
                   [("RUN.MODEL.ERROR", {"error": "APIConnectionError"})]),
           _result([("RUN.MODEL.ERROR", "NO_READING")], [("RUN.MODEL.ERROR", {"stage": "budget", "model_calls": 0})]),
           _result([("RUN.MODEL.ERROR", "NO_READING")], [("RUN.MODEL.ERROR", {"stage": "budget", "calls_before_error": 1})]),
           _result([("RUN.SUBMIT.NONE", "NO_READING")]), _result()]
    c = R.claim_counts(res)
    assert c["claims_with_no_reading"] == 4 and c["no_reading_by_code"] == {"RUN.MODEL.ERROR": 3, "RUN.SUBMIT.NONE": 1}
    assert c["claims_with_screening_failed"] == 1
    assert (c["claims_stopped_by_budget"], c["claims_stopped_by_budget_before_any_call"],
            c["claims_stopped_by_budget_part_way"]) == (2, 1, 1)
    assert c["claims_by_review_type"] == {"ATTENTION": 1, "NO_READING": 4}


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in list(os.environ):
        if k in BEHAVIOUR_ENV or R.route_variable(k) or k in llm_client.DOTENV_FORBIDDEN:
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(llm_client, "DOTENV", tmp_path / "no.env")
    return monkeypatch, tmp_path


def _route_hits():
    return [p for p in R.refusals() if "sends requests" in p or "read gates" in p]


@pytest.mark.parametrize("var", ["HTTP_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "SSL_CERT_DIR"])
def test_n03_every_proxy_variable_is_refused(env, var):
    mp, _ = env
    assert _route_hits() == []
    mp.setenv(var, "http://proxy.invalid:3128")
    (hit,) = _route_hits()
    assert hit.startswith(f"{var} is in the environment")


# ---------------------------------------------------------------------------------------------- N-07
@pytest.mark.parametrize("line", ["export ANTHROPIC_BASE_URL=https://other.invalid",
                                  "  export\tANTHROPIC_BASE_URL = https://other.invalid"])
def test_n07_an_export_line_in_dotenv_is_refused_by_name(env, line):
    mp, tmp = env
    (tmp / ".env").write_text(f"ANTHROPIC_API_KEY=sk-syn\n{line}\nexport FL_ALLOW_RAW=1\nEXPORTED_NAME=1\n")
    mp.setattr(llm_client, "DOTENV", tmp / ".env")
    assert llm_client.dotenv_names() == ["ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "FL_ALLOW_RAW", "EXPORTED_NAME"]
    hits = _route_hits()
    assert any(h.startswith("ANTHROPIC_BASE_URL is named in .env") for h in hits)
    assert any(h.startswith("FL_ALLOW_RAW is named in .env") for h in hits)


# ---------------------------------------------------------------------------------------------- N-04
def _routing(tp, fp, fn, tn):
    """The routing matrix of final_check.final_tables for these counts (the real code, rows built to match)."""
    rows = ([(True, True)] * tp + [(False, True)] * fp + [(True, False)] * fn + [(False, False)] * tn)
    side = {f"c{k}": {"sent": sent, "pos": pos, "sum": Decimal(0), "rows": []} for k, (pos, sent) in enumerate(rows)}
    key = {f"I{k}": {"explanation": f"c{k}"} for k in range(len(rows))}
    refs = {f"I{k}": {} for k in range(len(rows))}
    mp = pytest.MonkeyPatch()
    mp.setattr(F, "gates", lambda e, ref: ["G3"] if e["pos"] else [])
    mp.setattr(F, "ref_sum", lambda ref, rows: Decimal(0))
    try:
        return F.final_tables(refs, side, key, {i: "agreed_sampled" for i in key})["routing"]
    finally:
        mp.undo()


@pytest.mark.parametrize("tp,fp,fn,tn,want", [
    (38, 0, 2, 98, "recall >= 95% (hard): met; FOR <= 2% (hard): met; precision >= 60% (soft): met"),       # 95.0, 2.0
    (37, 0, 3, 97, "recall >= 95% (hard): not met; FOR <= 2% (hard): not met"),                             # 92.5, 3.0
    (39, 0, 1, 49, "recall >= 95% (hard): met; FOR <= 2% (hard): met"),                                     # 97.5, 2.0
    (39, 0, 1, 48, "recall >= 95% (hard): met; FOR <= 2% (hard): not met"),                                 # 97.5, 2.04
    (19, 0, 1, 99, "recall >= 95% (hard): met; FOR <= 2% (hard): met"),                                     # 95.0 at 20
    (18, 0, 2, 98, "recall >= 95% (hard): not met"),                                                        # 90.0 at 20
    (30, 20, 0, 50, "precision >= 60% (soft): met"),                                                        # 60.0
    (30, 21, 0, 50, "precision >= 60% (soft): not met"),                                                    # 58.8
])
def test_n04_met_and_not_met_on_both_sides_of_the_lines(tp, fp, fn, tn, want):
    r = _routing(tp, fp, fn, tn)
    assert (r["TP"], r["FP"], r["FN"], r["TN"]) == (tp, fp, fn, tn) and r["recall"]["positives"] == tp + fn >= 20
    (line,) = RF.targets(r)
    assert line.startswith("Targets (card V7): ") and want in line


def test_n04_below_twenty_positives_no_conclusion_and_a_zero_denominator_is_na():
    (line,) = RF.targets(_routing(19, 0, 0, 10))
    assert line == "Targets: **no conclusion** (19 positives, fewer than 20; method 4)."
    (line,) = RF.targets(_routing(20, 0, 0, 0))
    assert line == ("Targets (card V7): recall >= 95% (hard): met; FOR <= 2% (hard): N/A; precision >= 60% (soft): "
                    "met.")


# ---------------------------------------------------------------------------------------------- N-08
def test_n08_the_formal_ledger_is_merged_once_and_then_moved_aside(tmp_path, monkeypatch):
    import merge_final_ledger as M
    from freight_lineitems import budget
    tracked, final = tmp_path / "budget_ledger.jsonl", tmp_path / "budget_ledger_final.jsonl"
    tracked.write_text(json.dumps({"run": "dev-1", "cost_usd": 117.0}) + "\n")
    final.write_text("".join(json.dumps({"run": r, "cost_usd": c}) + "\n" for r, c in (("t1", 2.5), ("t2", 0.0),
                                                                                         ("t3", 0.4))))
    monkeypatch.setattr(budget, "LEDGER", tracked)
    monkeypatch.setattr(budget, "FINAL_LEDGER", final)
    monkeypatch.setattr(M, "ROOT", tmp_path)
    with budget.side_ledger(final):
        before = budget.spent_usd()
    assert M.merge(dry_run=True) == {"formal_entries": 3, "already_in_tracked": 0, "appended": 3,
                                     "cost_usd_appended": 2.9, "dry_run": True}
    assert final.exists() and len(tracked.read_text().splitlines()) == 1
    out = M.merge()
    assert out["appended"] == 3 and not final.exists() and out["formal_ledger_renamed_to"].startswith(
        "budget_ledger_final.merged-")
    assert [json.loads(x)["run"] for x in tracked.read_text().splitlines()] == ["dev-1", "t1", "t2", "t3"]
    with budget.side_ledger(final):                   # counted once: the same total as before the merge
        assert budget.spent_usd() == pytest.approx(before) == pytest.approx(119.9)
    final.write_text(json.dumps({"run": "t1", "cost_usd": 2.5}) + "\n")      # merged again: nothing appended twice
    assert M.merge()["appended"] == 0 and len(tracked.read_text().splitlines()) == 4
    with pytest.raises(SystemExit, match="nothing to merge"):
        M.merge()
