"""Task 49 (audits F01 / E-01; method section 12): the annotation pack (the parser's own number table) against a run
whose spaced-number step rebuilt a claim's table. A difference is allowed only where that claim's own decisions
joined or split a place, with the same digits and nothing else changed (scratch/final/spaced_tables.py), and
manifests.pack_numbers_match then lists the claim for claim-level scoring; any other difference is refused.

Synthetic claims through the real pipeline (prepare, the spaced-number step with a fake answer, a reading through
Session.submit, assemble); no model call, no data file."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import spaced_tables as ST  # noqa: E402

from helpers import L, N, S  # noqa: E402
from test_t43_spaced import P as parts, R, applied, read  # noqa: E402

LUMPER, LIFT = "ACCESSORIAL.LUMPER", "ACCESSORIAL.LIFTGATE"


def _result(text, answer, reading):
    prep, out, _ = applied(text, answer)
    return prep, read(out, reading)


def _pack(prep):
    """The pack's pairs, as final_check.numbers_of writes them (the parser's table of the prepared record)."""
    import final_check as F
    return [(n["number_id"], n["as_written"]) for n in F.numbers_of(prep)]


CASES = {
    "one": ("LUMPER FEE UNPAID $ 8 400.00", R(ev="UNPAID $ 8 400.00"),
            S([N("#1", codes=[LUMPER], ev="LUMPER FEE")], [L("#1")]), False),
    "decimal": ("LUMPER FEE 250 00", R(cat="DECIMAL_POINT_AS_SPACE", ev="LUMPER FEE 250 00"),
                S([N("#1", codes=[LUMPER], ev="LUMPER FEE")], [L("#1")]), True),
    "split": ("LIFTGATE 2 150.00 THEN $5.00", R(cat="QUANTITY_AND_AMOUNT", ev="LIFTGATE 2 150.00",
                                                 parts=parts(("2", "QUANTITY"), ("150.00", "AMOUNT"))),
              S([N("#1", kind="QUANTITY", status="NONE", ev="LIFTGATE 2"), N("#2", codes=[LIFT], ev="LIFTGATE"),
                 N("#3", codes=[LIFT], ev="LIFTGATE")], [L("#2"), L("#3")]), True),
}


@pytest.mark.parametrize("name", list(CASES))
def test_t49_a_difference_the_spaced_step_explains_is_allowed(name):
    text, answer, reading, changes = CASES[name]
    prep, res = _result(text, answer, reading)
    want = _pack(prep)
    assert ST.table_changed(res) is changes
    assert ST.pairs(ST.parser_table(res)) == want                       # the parser's table is the pack's
    assert ST.difference_explained(want, res) is None
    if name == "decimal":
        assert ST.pairs(res["facts"]["number_table"]) == [("#1", "250 00")] and want == [("#1", "250"), ("#2", "00")]
    if name == "split":                                                 # the later amount moves from #2 to #3
        assert want == [("#1", "2 150.00"), ("#2", "$5.00")]
        assert ST.pairs(res["facts"]["number_table"]) == [("#1", "2"), ("#2", "150.00"), ("#3", "$5.00")]


def test_t49_a_difference_outside_the_joined_or_split_place_is_refused():
    """The pack's later number is not the run's (a parser drift or a wrong pack): refused, the place does not explain it."""
    text, answer, reading, _ = CASES["split"]
    prep, res = _result(text, answer, reading)
    want = _pack(prep)
    assert "outside the places" in ST.difference_explained([want[0], ("#2", "$6.00")], res)


def test_t49_a_place_whose_digits_differ_is_refused():
    text, answer, reading, _ = CASES["decimal"]
    prep, res = _result(text, answer, reading)
    assert "digits" in ST.difference_explained([("#1", "251"), ("#2", "00")], res)


def test_t49_a_difference_without_a_joined_or_split_place_is_refused():
    text, answer, reading, _ = CASES["decimal"]
    prep, res = _result(text, answer, reading)
    for d in res["facts"]["spaced_numbers"]:
        d["category"] = "UNDECIDED"
    assert "no place of the spaced-number step" in ST.difference_explained(_pack(prep), res)


def test_t49_pack_numbers_match_lists_the_rebuilt_claims_and_refuses_the_rest(tmp_path, monkeypatch):
    """manifests.pack_numbers_match: run -> the claims compared at claim level; an unexplained difference stops it,
    and so does a pack that is not the parser's own table of a rebuilt claim."""
    import manifests as MF
    import freight_lineitems.config as cfg
    monkeypatch.setattr(cfg, "RUNS_DIR", tmp_path)
    run = tmp_path / "run-1"
    run.mkdir()
    recs, items, key = [], [], {}
    for k, name in enumerate(CASES):
        text, answer, reading, _ = CASES[name]
        prep, res = _result(text, answer, reading)
        res["record_id"] = f"syn#{name}"
        recs.append(res)
        items.append({"item_id": f"I{k}", "numbers": [{"number_id": i, "as_written": w} for i, w in _pack(prep)]})
        key[f"I{k}"] = {"explanation": f"syn#{name}", "rows": []}
    (run / "records.jsonl").write_text("".join(json.dumps(r, default=str) + "\n" for r in recs))
    assert MF.pack_numbers_match(items, key, ["run-1"]) == {"run-1": ["syn#decimal", "syn#split"]}
    bad = json.loads(json.dumps(items))
    bad[2]["numbers"][1]["as_written"] = "$6.00"                       # split claim: outside the place
    with pytest.raises(MF.ManifestError, match="item I2 in run run-1: number ids differ .*outside the places"):
        MF.pack_numbers_match(bad, key, ["run-1"])
    bad = json.loads(json.dumps(items))
    bad[0]["numbers"][0]["number_id"] = "#9"                           # unchanged claim: refused as before
    with pytest.raises(MF.ManifestError, match="item I0 in run run-1: number ids differ"):
        MF.pack_numbers_match(bad, key, ["run-1"])
    # Task 50 (audit R-08, Fable's mutant T10): a pack the decisions explain but that is not the parser's own table
    # (decimal claim: "25" and "000" in the pack, the parser wrote "250" and "00"; same digits, so the spaced-number
    # check alone lets it through) is refused by the second condition.
    bad = json.loads(json.dumps(items))
    bad[1]["numbers"] = [{"number_id": "#1", "as_written": "25"}, {"number_id": "#2", "as_written": "000"}]
    assert ST.difference_explained([("#1", "25"), ("#2", "000")], recs[1]) is None
    with pytest.raises(MF.ManifestError, match="item I1 in run run-1: .*the pack is not the parser's own table"):
        MF.pack_numbers_match(bad, key, ["run-1"])


def test_t49_a_rebuilt_claim_is_compared_at_claim_level_on_the_parser_table():
    """final_check: differences() of a rebuilt claim is the counted sum only, against the reference's on the parser's
    table; the shipment reference reading is built on the parser's table too."""
    import final_check as F
    from mock_eval import signed_sum
    text, answer, reading, _ = CASES["split"]
    prep, res = _result(text, answer, reading)
    import metrics as M
    ptable = ST.parser_table(res)
    e = {"table_changed": True, "parser_table": ptable, "ref_rows": M.table_rows({"facts": {"number_table": ptable}}),
         "rows": M.table_rows(res), "sum": signed_sum(res["facts"]["reading"], res["facts"]["number_table"]),
         "view": {}, "result": res}
    counted = {"is_money": True, "claim": "COUNTED", "category": "ACCESSORIAL"}
    assert e["sum"] == 155                                              # 150.00 + 5.00 (2 is a quantity)
    assert F.differences(e, {"#1": counted, "#2": counted}) == ["sum"]          # 2150.00 + 5.00 by the reference
    not_money = {"is_money": False, "claim": "NOT_COUNTED", "category": ""}
    assert F.differences(e, {"#1": not_money, "#2": counted}) == ["sum"]        # 5.00 by the reference
    assert F.reading_from_reference(F._result_for_reference(e), {"#1": counted, "#2": counted})["facts"]["number_table"] \
        == ptable
