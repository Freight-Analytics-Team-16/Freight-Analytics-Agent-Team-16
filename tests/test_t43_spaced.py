"""Task 43: digits separated by spaces. Code finds the places, a model call gives each a category, code applies it.
Scripted fake client, no API call; synthetic texts only."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from freight_lineitems import budget, pipeline, spaced
from freight_lineitems.agent import Session, run_agent
from freight_lineitems.disposition import flags_from, recommend
from freight_lineitems.numbers import parse
from helpers import L, N, S, record
from test_agent import FakeClient

KW = {"model": "claude-sonnet-5-5", "max_tokens": 100}


def R(i="S1", cat="ONE_NUMBER", ev="", parts=None, kind=None, reason="because the words say so"):
    return {"id": i, "category": cat, "not_money_kind": kind, "parts": parts, "evidence_phrase": ev, "reason": reason}


def P(*xs):
    return [{"text": t, "role": r} for t, r in xs]


def cands(text):
    return spaced.candidates(parse(text), text)


def applied(text, *readings):
    """The prepared record after the step answered `readings` (one call, no errors)."""
    prep = pipeline.prepare(record(text, "0"))
    fc = FakeClient([("submit_spaced_numbers", {"readings": list(readings)})])
    out = pipeline.run_spaced(prep, fc, KW, budget.UsageBook())
    return prep, out, fc


def table(prep):
    return [(n.raw, n.value) for n in prep["parse"].numbers]


# --------------------------------------------------------------------------------------------- candidates (code)

@pytest.mark.parametrize("text,raws,ids", [
    ("SYNTHETIC LUMPER CHARGE - UNPAID $ 8 400.00", ["$ 8 400.00"], [["#1"]]),           # one token joined across spaces
    ("RATED AS 20 000 LBS", ["20 000"], [["#1"]]),
    ("LUMPER FEE 400 00 DUE", ["400 00"], [["#1", "#2"]]),               # neighbouring tokens, only a space between
    ("DETENTION $8 $400.00", ["$8 $400.00"], [["#1", "#2"]]),
    ("LUMPER 69.00 $ 69.00 AND STOP $25 OFF 12 345 678", ["69.00 $ 69.00", "12 345 678"], [["#1", "#2"], ["#4"]]),
])
def test_candidates_are_every_run_of_digit_groups_separated_only_by_spaces(text, raws, ids):
    c = cands(text)
    assert [x["raw"] for x in c] == raws and [x["number_ids"] for x in c] == ids
    assert [x["id"] for x in c] == [f"S{i}" for i in range(1, len(raws) + 1)]


@pytest.mark.parametrize("text", [
    "LIFTGATE $75.00",                         # no space between digits
    "DELIVERED 1/28/2022 1/30 LATE",           # dates are claimed by their own pattern
    "DETENTION $15.00 CV19 WAS APPLIED",       # a code mixing letters and digits
    "8 PALLETS AT $40.00",                     # a word between the numbers
    "DETENTION 2 HRS, 150.00",                 # punctuation between the numbers
])
def test_no_candidate_without_digit_groups_separated_only_by_spaces(text):
    assert cands(text) == []


def test_marked_text_wraps_each_place():
    t = "PALLETS 8 400.00 AND LUMPER 400 00"
    assert spaced.marked_text(t, cands(t)) == "PALLETS [S1 8 400.00] AND LUMPER [S2 400 00]"


# --------------------------------------------------------------------------------------------- each category

def test_one_number_joins_the_digits():
    _, out, _ = applied("SYNTHETIC LUMPER CHARGE - UNPAID $ 8 400.00", R(ev="UNPAID $ 8 400.00"))
    assert table(out) == [("$ 8 400.00", Decimal("8400.00"))]
    d = out["spaced"]["decisions"][0]
    assert d["category"] == "ONE_NUMBER" and d["number_ids"] == ["#1"] and d["decided_by"] == "model"
    assert spaced.diagnostics(out["spaced"]["decisions"]) == []


def test_one_number_also_joins_neighbouring_tokens_and_a_stray_space():
    prep, out, _ = applied("BALANCE DUE 84 00.00", R(ev="BALANCE DUE 84 00.00"))
    assert table(prep) == [("84", Decimal("84")), ("00.00", Decimal("0.00"))]
    assert table(out) == [("84 00.00", Decimal("8400.00"))]


def test_decimal_point_as_space_gives_two_decimals():
    prep, out, _ = applied("LUMPER FEE 400 00 DUE", R(cat="DECIMAL_POINT_AS_SPACE", ev="LUMPER FEE 400 00"))
    assert table(prep) == [("400", Decimal("400")), ("00", Decimal("0"))]
    assert table(out) == [("400 00", Decimal("400.00"))]
    assert out["llm_input"].numbers[0].value == "400.00"


def test_two_amounts_split_and_each_is_read():
    prep, out, _ = applied("DETENTION $ 8 400.00", R(cat="TWO_AMOUNTS", ev="DETENTION $ 8 400.00",
                                                    parts=P(("$ 8", "AMOUNT"), ("400.00", "AMOUNT"))))
    assert table(prep) == [("$ 8 400.00", Decimal("8400.00"))]
    assert table(out) == [("$ 8", Decimal("8")), ("400.00", Decimal("400.00"))]
    assert out["spaced"]["decisions"][0]["number_ids"] == ["#1", "#2"]


def test_quantity_and_amount_split_and_the_quantity_is_context():
    _, out, _ = applied("PALLETS 8 400.00", R(cat="QUANTITY_AND_AMOUNT", ev="PALLETS 8 400.00",
                                              parts=P(("8", "QUANTITY"), ("400.00", "AMOUNT"))))
    assert table(out) == [("8", Decimal("8")), ("400.00", Decimal("400.00"))]
    view = out["llm_input"].spaced_numbers[0]
    assert view["category"] == "QUANTITY_AND_AMOUNT"
    assert view["number_roles"] == [{"number_id": "#1", "role": "QUANTITY"}, {"number_id": "#2", "role": "AMOUNT"}]


def test_number_and_amount_split():
    _, out, _ = applied("INVOICE 55120 150.00", R(cat="NUMBER_AND_AMOUNT", ev="INVOICE 55120 150.00",
                                                  parts=P(("55120", "REFERENCE"), ("150.00", "AMOUNT"))))
    assert table(out) == [("55120", Decimal("55120")), ("150.00", Decimal("150.00"))]


def test_not_money_keeps_the_parser_table_and_names_the_kind():
    prep, out, _ = applied("RATED AS 20 000 LBS", R(cat="NOT_MONEY", kind="MEASURE", ev="20 000 LBS"))
    assert table(out) == table(prep) == [("20 000", Decimal("20000"))]
    assert out["llm_input"].spaced_numbers[0]["number_roles"] == [{"number_id": "#1", "role": "MEASURE"}]
    assert spaced.diagnostics(out["spaced"]["decisions"]) == []


def test_undecided_keeps_the_parser_table_and_goes_to_a_person_with_the_reason():
    why = "It may be 8,400.00, or 8 items at 400.00; nothing in the text says which."
    prep, out, _ = applied("CHARGE 8 400.00", R(cat="UNDECIDED", ev="CHARGE 8 400.00", reason=why))
    assert table(out) == table(prep)
    d = spaced.diagnostics(out["spaced"]["decisions"])
    assert [x.code for x in d] == ["NUM.SPACE.UNDECIDED"]
    f = flags_from(d)[0]
    assert f["review_type"] == "TWO_READINGS" and why in f["reason"] and "'8 400.00'" in f["reason"]
    assert f["targets"][0]["number_id"] == "#1" and f["targets"][0]["point"] == "value"
    assert recommend(flags_from(d))["recommendation"] == "HUMAN_REVIEW"


# --------------------------------------------------------------------------------------------- answers that do not fit

T8 = "DETENTION $ 8 400.00"


@pytest.mark.parametrize("reading,msg", [
    (R(cat="ONE_NUMBER", ev="NOT IN TEXT"), "evidence_phrase is not found"),
    (R(cat="ONE_NUMBER", ev=T8, reason=" "), "reason is empty"),
    (R(cat="DECIMAL_POINT_AS_SPACE", ev=T8), "cannot have a decimal point written as a space"),
    (R(cat="TWO_AMOUNTS", ev=T8), "needs parts"),
    (R(cat="TWO_AMOUNTS", ev=T8, parts=P(("$ 8", "AMOUNT"), ("400.0", "AMOUNT"))), "cut at its spaces"),
    (R(cat="TWO_AMOUNTS", ev=T8, parts=P(("$ 8", "AMOUNT"), ("400.00", "QUANTITY"))), "every part has role AMOUNT"),
    (R(cat="QUANTITY_AND_AMOUNT", ev=T8, parts=P(("$ 8", "AMOUNT"), ("400.00", "AMOUNT"))), "at least one QUANTITY"),
    (R(cat="NUMBER_AND_AMOUNT", ev=T8, parts=P(("$ 8", "QUANTITY"), ("400.00", "AMOUNT"))), "REFERENCE, DATE_OR_TIME"),
    (R(cat="NOT_MONEY", ev=T8), "not_money_kind is required"),
])
def test_an_entry_that_does_not_fit_the_text_is_named(reading, msg):
    errs = spaced.validate({"readings": [reading]}, cands(T8), T8)
    assert any(msg in e for e in errs.get("S1", [])), errs


def test_one_number_is_refused_for_two_dollar_signs():
    t = "DETENTION $8 $400.00"
    errs = spaced.validate({"readings": [R(ev=t)]}, cands(t), t)
    assert any("cannot be one number" in e for e in errs["S1"])


def test_missing_extra_and_repeated_places():
    t = "PALLETS 8 400.00 AND 20 000 LBS"
    errs = spaced.validate({"readings": [R("S1", ev=t), R("S1", ev=t), R("S9", ev=t)]}, cands(t), t)
    assert "S2" in errs and any("more than one" in e for e in errs["S1"]) and any("S9" in e for e in errs["_"])


def test_errors_go_back_once_then_a_place_still_wrong_is_not_classified():
    bad = {"readings": [R(cat="TWO_AMOUNTS", ev=T8)]}
    prep = pipeline.prepare(record(T8, "0"))
    fc = FakeClient([("submit_spaced_numbers", bad), ("submit_spaced_numbers", bad)])
    out = pipeline.run_spaced(prep, fc, KW, budget.UsageBook())
    assert len(fc.requests) == 2
    assert json.loads(fc.requests[1]["messages"][-1]["content"][0]["content"])["recorded"] is False
    assert table(out) == table(prep)
    d = spaced.diagnostics(out["spaced"]["decisions"])
    assert [x.code for x in d] == ["NUM.SPACE.NOT_CLASSIFIED"]
    assert "needs parts" in " ".join(d[0].evidence["because"])


def test_a_fixed_resubmission_is_used():
    prep = pipeline.prepare(record(T8, "0"))
    fc = FakeClient([("submit_spaced_numbers", {"readings": [R(cat="TWO_AMOUNTS", ev=T8)]}),
                     ("submit_spaced_numbers", {"readings": [R(ev=T8)]})])
    out = pipeline.run_spaced(prep, fc, KW, budget.UsageBook())
    assert out["spaced"]["decisions"][0]["category"] == "ONE_NUMBER" and spaced.diagnostics(out["spaced"]["decisions"]) == []


def test_no_answer_or_a_crash_means_not_classified():
    prep = pipeline.prepare(record(T8, "0"))
    out = pipeline.run_spaced(prep, FakeClient([]), KW, budget.UsageBook())      # plain text twice, no tool call
    assert [x.code for x in spaced.diagnostics(out["spaced"]["decisions"])] == ["NUM.SPACE.NOT_CLASSIFIED"]

    class Boom:
        class messages:
            @staticmethod
            def create(**kw):
                raise RuntimeError("server down")
    out = pipeline.run_spaced(prep, Boom(), KW, budget.UsageBook())
    d = spaced.diagnostics(out["spaced"]["decisions"])
    assert [x.code for x in d] == ["NUM.SPACE.NOT_CLASSIFIED"] and "server down" in d[0].evidence["because"][0]


def test_a_claim_assembled_without_the_step_flags_its_places():
    """Offline replays and a model error: no call was made, so the places are not classified (never a silent join)."""
    res = pipeline.assemble(pipeline.prepare(record(T8, "0")), None)
    assert "NUM.SPACE.NOT_CLASSIFIED" in {f["code"] for f in res["judgment"]["flags"]}
    assert res["facts"]["spaced_numbers"][0]["decided_by"] is None


def test_budget_stop_is_not_turned_into_a_flag():
    prep = pipeline.prepare(record(T8, "0"))

    class Stop:
        class messages:
            @staticmethod
            def create(**kw):
                raise pipeline.BudgetCapReached("spent")
    with pytest.raises(pipeline.BudgetCapReached):
        pipeline.run_spaced(prep, Stop(), KW, budget.UsageBook())


# --------------------------------------------------------------------------------------------- the reading after it

def read(prep, reading):
    sess = Session(ctx=prep["ctx"], llm_input=prep["llm_input"])
    sess.submit(reading)
    return pipeline.assemble(prep, {"session": sess, "transcript": {"calls": [], "events": [], "first_user_message": None},
                                    "routing": {"layout": "offline"}})


def test_a_clear_spaced_amount_no_longer_gets_two_readings():
    _, out, _ = applied("SYNTHETIC LUMPER CHARGE - UNPAID $ 8 400.00", R(ev="UNPAID $ 8 400.00"))
    res = read(out, S([N("#1", kind="UNSPECIFIED_AMOUNT", status="UNPAID", ev="UNPAID")], [L("#1")]))
    codes = {f["code"] for f in res["judgment"]["flags"]}
    assert not codes & {"NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM", "NUM.SPACE.UNDECIDED", "NUM.SPACE.READING_DISAGREES"}
    assert res["facts"]["claim"]["signed_sum"] == "8400.00"
    assert res["facts"]["spaced_numbers"][0]["category"] == "ONE_NUMBER"


def test_counting_a_context_part_is_a_disagreement():
    _, out, _ = applied("PALLETS 8 400.00", R(cat="QUANTITY_AND_AMOUNT", ev="PALLETS 8 400.00",
                                              parts=P(("8", "QUANTITY"), ("400.00", "AMOUNT"))))
    res = read(out, S([N("#1", ev="PALLETS"), N("#2", ev="PALLETS")], [L("#1"), L("#2")]))
    f = [x for x in res["judgment"]["flags"] if x["code"] == "NUM.SPACE.READING_DISAGREES"]
    assert len(f) == 1 and f[0]["targets"][0]["number_id"] == "#1" and f[0]["review_type"] == "TWO_READINGS"
    assert "a quantity here" in f[0]["reason"]
    ok = read(out, S([N("#1", kind="QUANTITY", status="NONE", ev="PALLETS"), N("#2", ev="PALLETS")], [L("#2")]))
    assert "NUM.SPACE.READING_DISAGREES" not in {x["code"] for x in ok["judgment"]["flags"]}


def test_counting_a_not_money_place_or_reading_an_amount_as_a_reference_is_a_disagreement():
    _, out, _ = applied("SEE BOL 123 456", R(cat="NOT_MONEY", kind="REFERENCE", ev="BOL 123 456"))
    res = read(out, S([N("#1", kind="UNSPECIFIED_AMOUNT", ev="SEE BOL")], [L("#1")]))
    assert "NUM.SPACE.READING_DISAGREES" in {x["code"] for x in res["judgment"]["flags"]}
    _, out, _ = applied("PALLETS 8 400.00", R(cat="QUANTITY_AND_AMOUNT", ev="PALLETS 8 400.00",
                                              parts=P(("8", "QUANTITY"), ("400.00", "AMOUNT"))))
    res = read(out, S([N("#1", kind="QUANTITY", status="NONE", ev="PALLETS"),
                       N("#2", kind="QUANTITY", status="NONE", ev="PALLETS")], []))
    f = [x for x in res["judgment"]["flags"] if x["code"] == "NUM.SPACE.READING_DISAGREES"]
    assert len(f) == 1 and f[0]["targets"][0]["number_id"] == "#2" and "an amount here" in f[0]["reason"]


def test_the_reading_model_is_told_the_decision_and_other_claims_see_no_change():
    _, out, _ = applied("PALLETS 8 400.00", R(cat="QUANTITY_AND_AMOUNT", ev="PALLETS 8 400.00",
                                              parts=P(("8", "QUANTITY"), ("400.00", "AMOUNT"))))
    fc = FakeClient([])
    tr = run_agent(Session(ctx=out["ctx"], llm_input=out["llm_input"]), "SYSTEM", fc, KW, budget.UsageBook(), [], set(), None)
    assert '"spaced_numbers"' in tr["first_user_message"] and "QUANTITY_AND_AMOUNT" in tr["first_user_message"]
    plain = pipeline.prepare(record("LIFTGATE $75.00", "0"))
    assert pipeline.run_spaced(plain, None, KW, budget.UsageBook()) is plain          # no call at all
    tr = run_agent(Session(ctx=plain["ctx"], llm_input=plain["llm_input"]), "SYSTEM", FakeClient([]), KW,
                   budget.UsageBook(), [], set(), None)
    assert "spaced_numbers" not in tr["first_user_message"]
    want = plain["llm_input"].model_dump_json(indent=1, exclude={"spaced_numbers"})
    assert want in tr["first_user_message"]


def test_the_step_sends_only_the_marked_text_and_its_own_tool():
    _, _, fc = applied("SYNTHETIC LUMPER CHARGE - UNPAID $ 8 400.00", R(ev="UNPAID $ 8 400.00"))
    req = fc.requests[0]
    assert [t["name"] for t in req["tools"]] == ["submit_spaced_numbers"]
    assert "[S1 $ 8 400.00]" in req["messages"][0]["content"][0]["text"]
    assert req["system"][0]["text"] == spaced.system_prompt()


def test_tool_is_strict_and_fully_described():
    t = spaced.SUBMIT_SPACED
    assert t["strict"] is True
    for part in ("What it does", "When to use", "Arguments", "Returns", "Failure modes"):
        assert part in t["description"]
    item = t["input_schema"]["properties"]["readings"]["items"]
    assert set(item["required"]) == set(item["properties"]) and item["properties"]["category"]["enum"] == spaced.CATEGORIES


def test_hybrid_keeps_the_original_prepared_record():
    prep = pipeline.prepare(record(T8, "0"))
    before = table(prep)
    pipeline.run_spaced(prep, FakeClient([("submit_spaced_numbers", {"readings": [
        R(cat="TWO_AMOUNTS", ev=T8, parts=P(("$ 8", "AMOUNT"), ("400.00", "AMOUNT"))) ]})]), KW, budget.UsageBook())
    assert table(prep) == before and prep["spaced"]["decisions"] is None


def test_a_space_before_the_decimal_point_is_a_stray_space():
    t = "LUMPER FEE 400 .00 DUE"
    assert [c["raw"] for c in cands(t)] == ["400 .00"]
    _, out, _ = applied(t, R(ev="LUMPER FEE 400 .00"))
    assert table(out) == [("400 .00", Decimal("400.00"))]


def test_evidence_copied_with_the_marks_is_checked_without_them():
    t = "HAZMAT $150 BOL 9 642 LBS"
    assert spaced.validate({"readings": [R(cat="NOT_MONEY", kind="MEASURE", ev="[S1 9 642] LBS")]}, cands(t), t) == {}
    assert "S1" in spaced.validate({"readings": [R(cat="NOT_MONEY", kind="MEASURE", ev="[S1 9 643] LBS")]}, cands(t), t)


@pytest.mark.parametrize("args", [{"readings": ["S1 ONE_NUMBER"]}, {"readings": "S1"}, {}, {"readings": [None, 3]}])
def test_a_malformed_answer_is_an_error_not_a_crash(args):
    errs = spaced.validate(args, cands(T8), T8)
    assert "S1" in errs or "_" in errs
    prep = pipeline.prepare(record(T8, "0"))
    out = pipeline.run_spaced(prep, FakeClient([("submit_spaced_numbers", args), ("submit_spaced_numbers", args)]),
                              KW, budget.UsageBook())
    assert [x.code for x in spaced.diagnostics(out["spaced"]["decisions"])] == ["NUM.SPACE.NOT_CLASSIFIED"]


@pytest.mark.parametrize("reading", [
    R(cat="ONE_NUMBER", ev="9 642 LBS"),
    R(cat="QUANTITY_AND_AMOUNT", ev="9 642 LBS", parts=P(("9", "QUANTITY"), ("642", "AMOUNT"))),
    R(cat="TWO_AMOUNTS", ev="9 642 LBS", parts=P(("9", "AMOUNT"), ("642", "AMOUNT"))),
])
def test_an_amount_followed_by_a_unit_word_is_refused(reading):
    t = "HAZMAT $150 BOL 9 642 LBS"
    assert any("is followed by LBS" in e for e in spaced.validate({"readings": [reading]}, cands(t), t)["S1"])
    ok = R(cat="NOT_MONEY", kind="MEASURE", ev="9 642 LBS")
    assert spaced.validate({"readings": [ok]}, cands(t), t) == {}
    ok = R(cat="NUMBER_AND_AMOUNT", ev="9 642 LBS", parts=P(("9", "AMOUNT"), ("642", "MEASURE")))
    assert spaced.validate({"readings": [ok]}, cands(t), t) == {}


def test_fields_that_do_not_apply_are_ignored_not_refused():
    """A kind on a money category, or parts on a join, NOT_MONEY or UNDECIDED, change nothing code does."""
    t = "RATED AS 20 000 LBS"
    r = R(cat="NOT_MONEY", kind="MEASURE", ev="20 000 LBS", parts=P(("20", "QUANTITY"), ("000", "AMOUNT")))
    assert spaced.validate({"readings": [r]}, cands(t), t) == {}
    _, out, _ = applied(t, r)
    assert table(out) == [("20 000", Decimal("20000"))] and out["spaced"]["decisions"][0]["parts"] is None
    _, out, _ = applied(T8, R(ev=T8, kind="MEASURE"))
    assert out["spaced"]["decisions"][0]["not_money_kind"] is None and table(out) == [("$ 8 400.00", Decimal("8400.00"))]
    assert spaced.validate({"readings": [R(cat="UNDECIDED", ev=T8, parts=P(("$ 8", "AMOUNT"), ("400.00", "AMOUNT")))]},
                           cands(T8), T8) == {}


def test_same_amount_twice_is_one_number_with_that_value():
    t = "INSIDE PLACEMENT 69.00 $ 69.00"
    r = R(cat="SAME_AMOUNT_TWICE", ev=t, parts=P(("69.00", "AMOUNT"), ("$ 69.00", "AMOUNT")))
    prep, out, _ = applied(t, r)
    assert table(prep) == [("69.00", Decimal("69.00")), ("$ 69.00", Decimal("69.00"))]
    assert table(out) == [("69.00 $ 69.00", Decimal("69.00"))] and out["parse"].numbers[0].decimals == 2
    res = read(out, S([N("#1", ev="INSIDE PLACEMENT")], [L("#1")]))
    assert res["facts"]["claim"]["signed_sum"] == "69.00"
    assert not {f["code"] for f in res["judgment"]["flags"]} & {"NUM.SPACE.READING_DISAGREES", "NUM.SPACE.UNDECIDED"}


def test_same_amount_twice_needs_the_same_figure():
    t = "INSIDE PLACEMENT 69.00 $ 96.00"
    r = R(cat="SAME_AMOUNT_TWICE", ev=t, parts=P(("69.00", "AMOUNT"), ("$ 96.00", "AMOUNT")))
    assert any("not the same amount" in e for e in spaced.validate({"readings": [r]}, cands(t), t)["S1"])
    r = R(cat="SAME_AMOUNT_TWICE", ev=t)
    assert any("needs parts" in e for e in spaced.validate({"readings": [r]}, cands(t), t)["S1"])


def test_decimal_point_as_space_has_two_decimals():
    _, out, _ = applied("LUMPER FEE 400 00 DUE", R(cat="DECIMAL_POINT_AS_SPACE", ev="LUMPER FEE 400 00"))
    assert out["parse"].numbers[0].decimals == 2
