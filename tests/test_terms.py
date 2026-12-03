"""Task 30 section 1: the words people see come from one file (config/review_terms.yaml) plus taxonomy.yaml and
charge_map.yaml. Configuration checks only; no data."""

from pathlib import Path

from freight_lineitems import terms as T
from freight_lineitems.charge_map import charge_map
from freight_lineitems.config import TAXONOMY

ROOT = Path(__file__).resolve().parents[1]


def test_handling_has_two_values_and_every_reason_sits_under_one():
    assert list(T.HANDLING) == ["PROCESSED", "CONTEXT"]
    assert {k: v["handling"] for k, v in T.REASONS.items()} == {
        "added": "PROCESSED", "credit": "PROCESSED", "history": "CONTEXT", "covered": "CONTEXT",
        "restated": "CONTEXT", "removed": "CONTEXT", "not_asked": "CONTEXT"}
    assert set(T.PARSER_REASONS) == set(T.REASONS) - {"restated", "removed"}   # task 40: `removed` is a reviewer's too


def test_two_actions_and_four_void_triggers():
    assert list(T.ACTIONS) == ["PROCESS", "VOID"]
    assert list(T.TRIGGERS) == ["same_charge", "ratio", "tax_follows", "reviewer"]


def test_labels_of_the_task_table():
    assert T.HANDLING["CONTEXT"]["definition"] == ("This number is in the text and is not proposed for posting. It "
                                                   "explains or supports the claim.")
    assert T.REASONS["covered"]["label"] == "Covered by another amount in this claim"
    assert T.REASONS["restated"]["label"] == "Same charge already processed"
    assert T.KINDS["STATED_AMOUNT_DUE"]["label"] == "Stated amount due" and T.KINDS["STATED_AMOUNT_DUE"]["display_only"]
    assert "STATED_AMOUNT_DUE" not in T.READING_KINDS


def test_every_charge_code_has_a_name_a_definition_and_a_relation_sentence():
    assert set(charge_map()["codes"]) == set(TAXONOMY["codes"])
    rels = {e["relation"] for e in charge_map()["codes"].values()}
    assert rels <= set(T.RELATIONS) and set(T.RELATIONS) == {"EXACT", "APPROX", "ONE_TO_MANY", "CHILD", "EXTENSION",
                                                             "TOP_LEVEL"}
    for c in T.all_charges():
        assert c["name"] and c["definition"] and c["relation_text"]
        assert c["name"] == charge_map()["codes"][c["code"]]["client_name"]
    assert T.charge_name(["LINEHAUL.BASE"]) == "Freight" and T.charge_name([]) == ""
    hover = T.charge_hover("LINEHAUL.BASE")
    assert "Base freight or line-haul charge" in hover and "Internal code: LINEHAUL.BASE" in hover


def test_no_second_copy_of_the_words_in_code():
    """Labels with a definition live in review_terms.yaml only: no source file under src/ or scratch/ spells them."""
    labels = [v["label"] for grp in ("reasons", "void_triggers", "relations") for v in T.TERMS[grp].values()]
    labels += [v["definition"] for grp in ("handling", "reasons", "kinds") for v in T.TERMS[grp].values()]
    files = [p for d in ("src", "scratch") for p in (ROOT / d).rglob("*") if p.suffix in (".py", ".html", ".js")]
    hits = [(p.name, w) for p in files for w in labels if w in p.read_text(errors="ignore")]
    assert hits == []


def test_charge_definition_for_people_overrides_taxonomy_code_by_code():
    """Task 31 section 1: review_terms.yaml charge_definitions replace the taxonomy text people read; codes it does
    not list keep the taxonomy definition; taxonomy.yaml (what the model reads) is unchanged."""
    code = "PENDING.PURCHASED_TRANSPORTATION"
    want = ('A charge carriers write as "purchased transportation" (surcharge or fee). We have not confirmed with the client '
            'what it covers. We keep it as its own category under Freight.')
    assert T.charge_definition(code) == want == T.charge_info(code)["definition"]
    assert want in T.charge_hover(code) and "Do not explain" not in T.charge_hover(code)
    assert "Do not explain" in TAXONOMY["codes"][code]["definition"]
    assert set(T.CHARGE_DEFINITIONS) <= set(TAXONOMY["codes"])
    for c in TAXONOMY["codes"]:
        if c not in T.CHARGE_DEFINITIONS:
            assert T.charge_definition(c) == TAXONOMY["codes"][c].get("definition", "")
    from freight_lineitems.review_views import options
    assert {o["key"]: o["definition"] for o in options()["charges"]}[code] == want
