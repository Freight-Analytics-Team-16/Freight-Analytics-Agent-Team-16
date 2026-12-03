"""The key-concept demo (demo/key_concept_demo.py) keeps showing what it says: an amount not in the text and an
unsupported credit are refused by the real submit tool, and a correct reading is accepted with code's total."""

import importlib.util
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1] / "demo" / "key_concept_demo.py"


def _load():
    spec = importlib.util.spec_from_file_location("key_concept_demo", DEMO)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_runs_and_shows_the_three_parts(capsys):
    out = _load().main()
    printed = capsys.readouterr().out
    assert out["table"] == {"#1": "150.00", "#2": "50.00"}
    assert out["invented"]["accepted"] is False
    assert "NUM.REF.UNKNOWN_ID" in {e["code"] for e in out["invented"]["errors"]}
    assert out["credit"]["accepted"] is False
    assert [e["code"] for e in out["credit"]["errors"]] == ["NUM.JUDGMENT.CREDIT_UNSUPPORTED"]
    assert out["good"] == {"accepted": True}
    assert out["parse_status"] == "PASSED_CHECKS" and out["recommendation"] == "PASSED_CHECKS"
    assert str(out["signed_sum"]) == "200.00"
    for part in ("Part 1.", "Part 2.", "Part 3."):
        assert part in printed


def test_demo_uses_the_product_functions_not_a_copy():
    src = DEMO.read_text()
    assert "from freight_lineitems.agent import Session" in src
    assert "from freight_lineitems.pipeline import assemble, prepare" in src
    assert "Original code of this project" in src
