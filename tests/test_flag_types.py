"""Task 28 section 1.4: config/flag_types.yaml against rules.yaml. Synthetic, no model call."""

from __future__ import annotations

import re

import yaml

from freight_lineitems.config import CONFIG_DIR, RULES
from freight_lineitems.tools import UNCERTAINTY_TYPES

CFG = yaml.safe_load((CONFIG_DIR / "flag_types.yaml").read_text())
SIX = {"NO_READING", "SUSPECTED_MALICIOUS", "MODEL_UNSURE", "TWO_READINGS", "MISSING", "INCONSISTENT"}
POINTS = {"value", "what", "charge", "counted", "claim", "order"}
SENT = {c for c, v in RULES["flags"].items() if v["severity"] in ("attention", "return")}


def test_every_attention_or_return_code_has_an_entry():
    assert SENT - set(CFG["codes"]) == set()


def test_no_entry_for_a_code_rules_yaml_does_not_have_or_rates_info():
    assert set(CFG["codes"]) - set(RULES["flags"]) == set()
    assert {c for c in CFG["codes"] if RULES["flags"][c]["severity"] == "info"} == set()


def test_the_six_types_and_the_six_points():
    assert set(CFG["types"]) == SIX
    assert set(CFG["points"]) == POINTS
    for t in CFG["types"].values():
        assert t["label"] and t["definition"]


def test_each_entry_uses_a_known_type_point_and_placeholder():
    for code, e in CFG["codes"].items():
        assert e["type"] in SIX, code
        assert e["point"] in POINTS, code
        assert e["reason"].strip(), code
        assert set(re.findall(r"\{(\w+)\}", e["reason"])) <= {"note", "minutes_apart"}, code   # task 40: SUSPECTED_DUPLICATE
        for k, p in (e.get("point_by_reason_type") or {}).items():
            assert k in UNCERTAINTY_TYPES and p in POINTS, (code, k)
        for k, p in (e.get("point_by_field") or {}).items():
            assert k in ("kind", "status", "is_credit", "charge_codes") and p in POINTS, (code, k)


def test_point_by_reason_type_covers_every_reason_type_the_model_may_give():
    assert set(CFG["codes"]["RUN.AGENT.UNCERTAINTY_REPORTED"]["point_by_reason_type"]) == set(UNCERTAINTY_TYPES)


def test_counts_of_the_task_table():
    by_type = {}
    for e in CFG["codes"].values():
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    assert len(CFG["codes"]) == 52       # task 40: SAME_CHARGE_ADDED, SUSPECTED_DUPLICATE; task 43: + NUM.SPACE.UNDECIDED, NOT_CLASSIFIED, READING_DISAGREES; task 53: + ITEM.CODE.MAPPING_UNCONFIRMED, OUTSIDE_EXAMPLES
    assert by_type == {"NO_READING": 7, "SUSPECTED_MALICIOUS": 3, "MODEL_UNSURE": 3, "TWO_READINGS": 23,
                       "MISSING": 11, "INCONSISTENT": 5}


# ------------------------------------------------------------------------------- section 2: the three output fields
import pytest  # noqa: E402

from freight_lineitems import db, duplicates, flag_types  # noqa: E402
from freight_lineitems.checks import diag  # noqa: E402
from freight_lineitems.disposition import flags_from  # noqa: E402
from freight_lineitems.offline import read_one  # noqa: E402
from freight_lineitems.pipeline import prepare  # noqa: E402

from helpers import L, N, S, record  # noqa: E402
from rollup_helpers import C, DAY1, DAY2, T, expl, roll  # noqa: E402

LIFT, FUEL, PT = "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE", "PENDING.PURCHASED_TRANSPORTATION"
KEYS = {"scope", "explanation", "number_id", "line_item", "line_id", "record_id", "point", "reason"}


def one(flags, code):
    return next(f for f in flags if f["code"] == code)


def where(f):
    """(scope, explanation, number_id, line_item, line_id, record_id, point) of each target."""
    return [(t["scope"], t["explanation"], t["number_id"], t["line_item"], t["line_id"], t["record_id"], t["point"])
            for t in f["targets"]]


def flag_of(code, path, evidence):
    return one(flags_from([diag(code, path, evidence, "4")]), code)


# --- claim level, built with the same path and evidence shape as the code that raises each flag

def test_record_text_flags_point_at_the_whole_claim():
    empty = prepare(record("", "0"))
    f = one(flags_from(empty["pre_diags"]), "REC.TEXT.EMPTY")
    assert (f["review_type"], f["reason"]) == ("NO_READING", "The carrier text is empty.")
    assert where(f) == [("claim", None, None, None, None, None, "claim")]
    nums = read_one(prepare(record("120.00 45.00", "0")), None)
    f = one(nums["judgment"]["flags"], "REC.TEXT.NUMBERS_ONLY")
    assert f["review_type"] == "MISSING" and where(f)[0][0] == "claim"
    assert one(flags_from([diag("REC.TEXT.NO_NUMBER", "text", {}, "2")]), "REC.TEXT.NO_NUMBER")["targets"][0]["scope"] == "claim"


def test_unnamed_amount_points_at_its_line_item_and_number():
    """The synthetic example of docs/reading_output_contract.md section 7."""
    text = "LIFTGATE 75.00 FUEL $12.00"
    reading = S([N("#1", ev="75.00"), N("#2", codes=[FUEL], ev="FUEL $12.00")], [L("#1"), L("#2", label="FUEL")])
    res = read_one(prepare(record(text, "0")), reading)
    f = one(res["judgment"]["flags"], "ITEM.AMOUNT.UNNAMED")
    assert f["review_type"] == "MISSING" and f["reason"] == "This amount has no charge name."
    assert f["targets"] == [{"scope": "line_item", "explanation": None, "number_id": "#1", "line_item": 0,
                             "line_id": None, "record_id": None, "point": "charge",
                             "reason": "This amount has no charge name."}]


@pytest.mark.parametrize("code,path,evidence,expected", [
    ("CLAIM.RECON.TOTAL_MISMATCH", "numbers/#3", {"total_id": "#3", "total": "60.00", "counted_sum": "50.00"},
     [("number", "#3", None, "value")]),
    ("NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM", "numbers/#2", {"id": "#2", "raw": "1 250.00"}, [("number", "#2", None, "value")]),
    ("ITEM.ARITH.QTY_RATE_NO_RESULT", "numbers/#2", {"quantity_id": "#1", "rate_id": "#2", "quantity": "3", "rate": "75",
                                                     "product": "225", "stated_result_ids": []}, [("number", "#2", None, "what")]),
    ("ITEM.AMOUNT.LEADING_DOT_COUNTED", "claim", {"ids": ["#1", "#4"]}, [("number", "#1", None, "what"), ("number", "#4", None, "what")]),
    ("ITEM.AMOUNT.MISSING", "line_items/1", {"codes": [LIFT]}, [("line_item", None, 1, "value")]),
    ("ITEM.TAX.NO_AMOUNT", "line_items/2", {"expected_tax_from_table": "2.50", "province": "AB"}, [("line_item", None, 2, "value")]),
    ("ITEM.CODE.OTHER", "line_items/0", {"other_phrase": "CV FEE"}, [("line_item", None, 0, "charge")]),
    ("ITEM.ARITH.RELATION_FAILS", "relations/0", {"relation_type": "PRODUCT", "operand_ids": ["#1", "#2"], "result_id": "#3",
                                                  "computed": "150", "stated": "160"},
     [("number", "#3", None, "value"), ("number", "#1", None, "value"), ("number", "#2", None, "value")]),
    ("NUM.JUDGMENT.EXCLUSION_BASIS_UNLISTED", "numbers/#1", {"id": "#1", "exclusion_phrase": "SEE ABOVE"}, [("number", "#1", None, "counted")]),
    ("NUM.JUDGMENT.CREDIT_MINUS_UNCLEAR", "numbers/#2", {"id": "#2", "raw": "-$20", "is_credit": False, "local_scope": [0, 9]},
     [("number", "#2", None, "counted")]),
    ("CLAIM.NOTHING_COUNTED", "claim", {"money_ids": ["#1"], "statuses": {"#1": "BILLED"}}, [("claim", None, None, "claim")]),
    ("RUN.SUBMIT.FAILED_CHECKS", "run", {"attempts": 3, "last_errors": []}, [("claim", None, None, "claim")]),
])
def test_claim_level_targets(code, path, evidence, expected):
    f = flag_of(code, path, evidence)
    assert f["review_type"] == CFG["codes"][code]["type"] and f["reason"] == CFG["codes"][code]["reason"]
    assert [(t["scope"], t["number_id"], t["line_item"], t["point"]) for t in f["targets"]] == expected
    assert all(set(t) == KEYS and t["explanation"] is None for t in f["targets"])


def test_model_doubt_takes_its_place_from_the_model_and_its_point_from_the_reason_type():
    d1 = diag("RUN.AGENT.UNCERTAINTY_REPORTED", "numbers/#2", {"reason_type": "kind_or_status_ambiguous",
                                                               "note": "balance may replace the fee"}, "3", origin="MODEL_REPORTED")
    d2 = diag("RUN.AGENT.UNCERTAINTY_REPORTED", "text", {"reason_type": "number_parse_suspect", "note": "odd digits"}, "3",
              origin="MODEL_REPORTED")
    f = one(flags_from([d1, d2]), "RUN.AGENT.UNCERTAINTY_REPORTED")
    assert f["review_type"] == "MODEL_UNSURE"
    assert f["reason"] == "The model was unsure here: balance may replace the fee / odd digits"
    assert [(t["scope"], t["number_id"], t["point"]) for t in f["targets"]] == [("number", "#2", "counted"), ("claim", None, "value")]
    assert f["targets"][0]["reason"] == "The model was unsure here: balance may replace the fee"


def test_attempt_change_points_at_each_changed_number_by_field():
    f = flag_of("CLAIM.ATTEMPT.STATUS_CHANGED", "attempts", {"changes": [
        {"id": "#1", "field": "status", "from": "CLAIMED", "to": "BILLED"},
        {"id": "#2", "field": "kind", "from": "TOTAL", "to": "CHARGE_AMOUNT"}], "from_attempt": 1, "to_attempt": 2})
    assert [(t["number_id"], t["point"]) for t in f["targets"]] == [("#1", "counted"), ("#2", "what")]


def test_order_copy_flag_points_at_the_order_rows():
    recs = [record("LIFTGATE $50.00", "0", rid=f"syn#r{k}", pk=pk) for k, pk in enumerate(("P1", None, "P1"))]
    f = one(flags_from(duplicates.copy_diagnostics(recs)), "SHIP.COPY.SAME_OR_NO_PK")
    assert f["review_type"] == "MISSING"
    assert [(t["scope"], t["record_id"], t["point"]) for t in f["targets"]] == [("order", "syn#r1", "order"), ("order", "syn#r2", "order")]


# --- shipment level, through the real roll-up

def test_superseded_same_charge_points_at_the_replaced_line():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    f = one(sh["flags"], "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE")
    assert f["review_type"] == "TWO_READINGS" and f["reason"].startswith("This claim names a charge that an earlier claim")
    assert where(f) == [("line_item", "a", "#1", None, "a:#1", None, "counted")]


def test_order_tied_points_at_both_claims():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 5, DAY1, rid="a"),
              expl("LIFTGATE $60.00", [C("#1", [LIFT], "LIFTGATE")], 3, DAY1, rid="b"))
    f = one(sh["flags"], "SHIP.ROLLUP.ORDER_TIED")
    assert [(t["scope"], t["explanation"]) for t in f["targets"]] == [("claim", "a"), ("claim", "b")]


def test_ratio_superseded_points_at_the_replaced_amount_in_both_cases():
    within = roll(expl("SURCHARGE $20.00 BALANCE DUE $20.95", [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1))
    f = one(within["flags"], "SHIP.ROLLUP.RATIO_SUPERSEDED")
    assert where(f) == [("number", "syn#r1", "#1", None, "syn#r1:#1", None, "counted")]
    g = one(within["flags"], "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS")
    assert g["review_type"] == "INCONSISTENT" and [t["number_id"] for t in g["targets"]] == ["#1"]
    adjacent = roll(expl("TRANSPORTATION FEE - $44.00", [C("#1", [PT], "TRANSPORTATION FEE")], 1, DAY1, rid="a"),
                    expl("BALANCE DUE $46.20", [C("#1", [], "")], 2, DAY2, rid="b"))
    f = one(adjacent["flags"], "SHIP.ROLLUP.RATIO_SUPERSEDED")
    assert where(f) == [("line_item", "a", "#1", None, "a:#1", None, "counted")]


def test_balance_due_unresolved_points_at_the_balance_due_amount():
    sh = roll(expl("SURCHARGE $20.00 BALANCE DUE $40.00", [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1))
    f = one(sh["flags"], "SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED")
    assert where(f) == [("number", "syn#r1", "#2", None, "syn#r1:#2", None, "counted")]


def test_relation_undecided_and_same_amount_point_at_the_later_line():
    und = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
               expl("PLEASE PAY $80.00", [C("#1", [], "")], 2, DAY2, rid="b"))
    assert where(one(und["flags"], "SHIP.ROLLUP.RELATION_UNDECIDED")) == [("line_item", "b", "#1", None, "b:#1", None, "counted")]
    same = roll(expl("LIFTGATE $45.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
                expl("INSIDE DELIVERY $45.00", [C("#1", ["ACCESSORIAL.INSIDE_DELIVERY"], "INSIDE DELIVERY")], 2, DAY2, rid="b"))
    assert where(one(same["flags"], "SHIP.ROLLUP.SAME_AMOUNT_EARLIER")) == [("line_item", "b", "#1", None, "b:#1", None, "counted")]


def test_tax_partly_orphaned_points_at_the_tax_line():
    sh = roll(expl("LIFTGATE $50.00 FSC $10.00 GST $3.00", [C("#1", [LIFT], "LIFTGATE"), C("#2", [FUEL], "FSC"), T("#3")], 1, DAY1, rid="a"),
              expl("LIFTGATE $55.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    assert where(one(sh["flags"], "SHIP.ROLLUP.TAX_PARTLY_ORPHANED")) == [("line_item", "a", "#3", None, "a:#3", None, "counted")]


def test_incomplete_points_at_the_claim_without_a_reading():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("GARBLED", [], 2, DAY2, rid="b", usable=False))
    f = one(sh["flags"], "SHIP.ROLLUP.INCOMPLETE")
    assert f["review_type"] == "NO_READING" and [(t["scope"], t["explanation"]) for t in f["targets"]] == [("claim", "b")]


# --- no type for info, visible when unconfigured, unchanged severities

def test_info_flags_carry_targets_but_no_type_or_reason():
    f = flag_of("NUM.PARSE.LEADING_DOT", "numbers/#1", {"id": "#1", "raw": ".74"})
    assert f["severity"] == "info" and f["review_type"] is None and f["reason"] is None
    assert where(f) == [("number", None, "#1", None, None, None, None)]


def test_a_flag_lowered_by_subsumption_has_no_type():
    sub = RULES.get("subsumption", {})
    code, by = next((c, bs[0]) for c, bs in sub.items() if bs)
    fl = flags_from([diag(code, "claim", {}, "4"), diag(by, "text", {}, "2")])
    f = one(fl, code)
    assert f["severity"] == "info" and f["review_type"] is None and f["reason"] is None


def test_a_flag_lowered_by_the_notify_switch_has_no_type(monkeypatch):
    monkeypatch.setitem(RULES["rollup"], "notify_on_supersede", False)
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    f = one(sh["flags"], "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE")
    assert f["severity"] == "info" and f["review_type"] is None and f["reason"] is None and f["targets"]


def test_a_code_without_an_entry_is_shown_as_unconfigured(monkeypatch):
    monkeypatch.delitem(flag_types.CODES, "ITEM.CODE.OTHER")
    f = flag_of("ITEM.CODE.OTHER", "line_items/0", {"other_phrase": "CV FEE"})
    assert f["severity"] == "attention" and f["review_type"] == "UNCONFIGURED"
    assert "ITEM.CODE.OTHER" in f["reason"] and f["targets"][0]["line_item"] == 0
    unknown = flag_of("NEW.CODE.NOT_IN_RULES", "numbers/#1", {})
    assert unknown["unconfigured"] and unknown["severity"] == "attention" and unknown["review_type"] == "UNCONFIGURED"


def test_review_fields_change_no_severity_and_no_recommendation():
    from freight_lineitems.disposition import recommend
    ds = [diag("ITEM.AMOUNT.UNNAMED", "line_items/0", {"amount_ref": "#1"}, "4"),
          diag("NUM.PARSE.LEADING_DOT", "numbers/#1", {"id": "#1", "raw": ".74"}, "2")]
    fl = flags_from(ds)
    assert [(f["code"], f["severity"]) for f in fl] == [("ITEM.AMOUNT.UNNAMED", "attention"), ("NUM.PARSE.LEADING_DOT", "info")]
    assert recommend(fl)["recommendation"] == "HUMAN_REVIEW"


# --- database: new columns, and databases written before task 28

def _old_db(path):
    """A database with the flag table as it was before task 28 (no review_type, reason, targets) and one row."""
    import sqlite3
    con = sqlite3.connect(path)
    for name, t in db.schema()["tables"].items():
        cols = [c for c in t["columns"] if not (name == "flag" and c in ("review_type", "reason", "targets"))]
        pk = ", ".join(f'"{c}"' for c in t["primary_key"])
        con.execute(f'CREATE TABLE "{name}" ({", ".join(chr(34) + c + chr(34) for c in cols)}, PRIMARY KEY ({pk}))')
    old_cols = [c for c in db.schema()["tables"]["flag"]["columns"] if c not in ("review_type", "reason", "targets")]
    con.execute(f'INSERT INTO flag ({", ".join(old_cols)}) VALUES ({", ".join("?" * len(old_cols))})',
                ["old:f0", "old", "ITEM.CODE.OTHER", "PARSE", "DISPUTE", "d1", "d1", "ATTENTION", "CODE_RULE", None, None,
                 None, "[]", None, "rules-old"])
    con.commit()
    con.close()


def test_flag_rows_carry_the_review_fields(tmp_path):
    res = read_one(prepare(record("LIFTGATE 75.00 FUEL $12.00", "0")),
                   S([N("#1", ev="75.00"), N("#2", codes=[FUEL], ev="FUEL $12.00")], [L("#1"), L("#2", label="FUEL")]))
    rows = db.flag_rows("run", "run:d", "d", res["judgment"]["flags"], "v")
    r = next(x for x in rows if x["code"] == "ITEM.AMOUNT.UNNAMED")
    assert r["review_type"] == "MISSING" and r["targets"][0]["number_id"] == "#1"
    assert r["target_type"] == "DISPUTE" and r["level"] == "PARSE"           # existing columns unchanged
    old = {k: v for k, v in res["judgment"]["flags"][0].items() if k not in ("review_type", "reason", "targets")}
    assert db.flag_rows("run", "run:d", "d", [old], "v")[0]["review_type"] is None   # a stored pre-task-28 flag


def test_an_old_database_is_upgraded_by_adding_columns_only(tmp_path):
    import sqlite3
    path = tmp_path / "old.sqlite"
    _old_db(path)
    con = db.connect(path)
    cols = [r[1] for r in con.execute('PRAGMA table_info("flag")')]
    assert cols[-3:] == ["review_type", "reason", "targets"]
    assert con.execute("SELECT code, severity, rules_version, review_type, targets FROM flag").fetchall() == [
        ("ITEM.CODE.OTHER", "ATTENTION", "rules-old", None, None)]
    assert db.add_missing_columns(con) == []                                 # idempotent
    db._ins(con, "flag", db.flag_rows("new", "new:d2", "d2", flags_from([diag("ITEM.CODE.OTHER", "line_items/0", {"other_phrase": "X"}, "4")]), "v")[0])
    assert con.execute("SELECT review_type FROM flag WHERE run_id = 'new'").fetchone() == ("MISSING",)
    con.commit()
    con.close()
    ro = sqlite3.connect(f"file:{path}?mode=ro", uri=True)                    # still readable by a plain reader
    assert ro.execute("SELECT count(*) FROM flag").fetchone() == (2,)


def test_an_old_database_without_the_columns_is_still_read_by_the_review_page(tmp_path):
    """Task 30 section 8: the review page is review_app (the first page, review_ui, is archived). It opens the
    database read-only, so a run written before task 28 cannot be upgraded; it loads with no typed flag."""
    import sqlite3
    from freight_lineitems.review_data import RunData, open_run_db
    path = tmp_path / "old.sqlite"
    _old_db(path)
    con = sqlite3.connect(path)
    con.execute("INSERT INTO pipeline_run (run_id, started_at) VALUES ('old', '2026-11-01T00:00:00')")
    con.commit()
    con.close()
    ro = open_run_db(path)
    data = RunData(ro, "old")
    assert data.run_id == "old" and data.claims == {}


def test_old_flag_objects_without_review_fields_still_go_through_the_shipment_table():
    from freight_lineitems import shipment_table
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    new_rows, new_csv = shipment_table.table_rows(sh), shipment_table.to_csv([sh])
    for f in sh["flags"]:
        for k in ("review_type", "reason", "targets"):
            f.pop(k)
    assert shipment_table.table_rows(sh) == new_rows and shipment_table.to_csv([sh]) == new_csv   # no new CSV column


def test_ratio_reason_follows_the_case_of_the_finding():
    """Task 31 section 4: RATIO_SUPERSEDED / RATIO_FOR_REVIEW between two claims and inside one claim (rule 6) say
    different sentences, both from the claim the flag is shown on."""
    from freight_lineitems.flag_types import review_fields
    for code in ("SHIP.ROLLUP.RATIO_SUPERSEDED", "SHIP.ROLLUP.RATIO_FOR_REVIEW"):
        cfg = CFG["codes"][code]
        one_claim = diag(code, "explanations/a", {"case": "balance_due_in_one_explanation", "explanation": "a"}, "6")
        two = diag(code, "shipment", {"case": "adjacent_explanations"}, "6")
        inside = cfg["reason_by_case"]["balance_due_in_one_explanation"]
        assert review_fields(code, "attention", [one_claim])["reason"] == inside and "in this claim" in inside
        assert review_fields(code, "attention", [two])["reason"] == cfg["reason"] and "earlier amount" in cfg["reason"]
        assert review_fields(code, "attention", [one_claim, two])["reason"] == f"{inside} {cfg['reason']}"
