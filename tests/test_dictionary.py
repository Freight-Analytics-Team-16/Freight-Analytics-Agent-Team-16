"""Task 30 section 7: the read-only dictionary page. Configuration and synthetic client answers only."""

import json

from freight_lineitems import review_views as V
from freight_lineitems import terms as T


def _items(d, key):
    return next(s for s in d["sections"] if s["key"] == key)["items"]


def test_dictionary_lists_every_word_from_the_configuration():
    d = V.dictionary({})
    assert d["locked"] == "Locked" and not d["feedback_loaded"]
    assert [s["key"] for s in d["sections"]] == ["charge", "kind", "handling", "reason", "action", "entry_state",
                                                 "reading_state", "proposed_totals", "trigger", "flag_type",
                                                 "review_status"]
    ch = _items(d, "charge")
    assert len(ch) == 37 and all(c["label"] and c["definition"] and c["relation"] and c["code"] for c in ch)
    assert {i["label"] for i in _items(d, "handling")} == {"Processed", "Context"}
    assert len(_items(d, "reason")) == 7 and len(_items(d, "flag_type")) == 6 and len(_items(d, "review_status")) == 5
    assert all(i["client"]["label"] == "Not confirmed yet" for s in d["sections"] for i in s["items"])


def test_client_states_are_shown_apart_from_the_definition(tmp_path):
    fb = {"charge:LINEHAUL.BASE": {"status": "CORRECT", "comment": "", "date": "2026-11-29", "source": "a.json"},
          "reason:covered": {"status": "NEEDS_CHANGE", "comment": "Synthetic: say 'included in'", "date": "2026-11-29",
                             "source": "a.json"},
          "kind:TOTAL": {"status": "NOT_SURE", "comment": "", "date": "2026-11-30", "source": "b.xlsx"},
          "kind:RATE": {"status": None, "comment": "Synthetic comment only", "date": "2026-11-30", "source": "b.xlsx"}}
    d = V.dictionary(fb)
    base = next(c for c in _items(d, "charge") if c["code"] == "LINEHAUL.BASE")
    assert base["client"] == {"key": "CORRECT", "label": "Confirmed by client", "comment": "", "date": "2026-11-29"}
    cov = next(i for i in _items(d, "reason") if i["id"] == "reason:covered")
    assert cov["client"]["label"] == "Change requested" and cov["client"]["comment"].startswith("Synthetic")
    assert cov["definition"].endswith(T.REASONS["covered"]["definition"])          # the definition is unchanged
    kinds = {i["id"]: i["client"] for i in _items(d, "kind")}
    assert kinds["kind:TOTAL"]["label"] == "Not sure" and kinds["kind:RATE"]["label"] == "Not confirmed yet"
    p = tmp_path / "feedback.json"
    p.write_text(json.dumps({"items": fb}))
    assert T.client_feedback(p) == fb and T.client_feedback(tmp_path / "missing.json") == {}
    (tmp_path / "bad.json").write_text("not json")
    assert T.client_feedback(tmp_path / "bad.json") == {}
