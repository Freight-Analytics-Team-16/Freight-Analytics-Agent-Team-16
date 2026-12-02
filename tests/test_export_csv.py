"""CSV exports: same content as the JSON exports, credits signed, formulas neutralised, readable by csv and Excel.

Synthetic structures only; no model call and no data files."""

import csv
from decimal import Decimal

from freight_lineitems import export_csv

FACTS = [
    {"dispute_id": "x#1", "shipment_gid": "S1", "carrier_invoice_id": "C|I1", "currency": "CAD",
     "currency_basis": "DERIVED_FROM_COUNTRY",
     "line_items": [
         {"line_item_id": "r:x#1:1:0", "amount": "85.00", "is_credit": 0, "charge_code": "ACCESSORIAL.INSIDE_DELIVERY",
          "combined_group": None, "raw_charge_label": "INSIDE DELIVERY", "carrier_stated_basis_type": "NONE"},
         {"line_item_id": "r:x#1:1:1", "amount": "20.00", "is_credit": 1, "charge_code": "FUEL.SURCHARGE",
          "combined_group": None, "raw_charge_label": "=HYPERLINK(\"http://x\")", "carrier_stated_basis_type": "NONE"},
         {"line_item_id": "r:x#1:1:2", "amount": None, "is_credit": 0, "charge_code": "TAX.HST",
          "combined_group": None, "raw_charge_label": "HST", "carrier_stated_basis_type": "NONE"}]},
    {"dispute_id": "x#2", "shipment_gid": "S2", "carrier_invoice_id": "C|I2", "currency": "USD",
     "currency_basis": "DERIVED_FROM_COUNTRY", "line_items": []},
]
REVIEW = [
    {"dispute_id": "x#1", "carrier_invoice_id": "C|I1", "text_redacted": "-$20.00 CREDIT, ÄÖ", "parse_status": "PASSED_CHECKS",
     "recommendation": "HUMAN_REVIEW",
     "flags": [{"code": "ITEM.TAX.PRESENT", "severity": "attention", "points_to": None},
               {"code": "ITEM.CODE.PENDING_MEANING", "severity": "info", "points_to": None},
               {"code": "DUP.ROW.COPY", "severity": "ATTENTION", "points_to": "x#0"}]},
    {"dispute_id": "x#2", "carrier_invoice_id": "C|I2", "text_redacted": "", "parse_status": "PASSED_CHECKS",
     "recommendation": "PASSED_CHECKS", "flags": []},
]


def _read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def test_facts_csv_has_one_row_per_line_item_with_signed_amounts(tmp_path):
    export_csv.write_run_csvs(tmp_path, FACTS, REVIEW)
    rows = _read(tmp_path / "export_facts.csv")
    assert [r["line_item_id"] for r in rows] == ["r:x#1:1:0", "r:x#1:1:1", "r:x#1:1:2"]      # a dispute with no items adds no row
    assert [r["signed_amount"] for r in rows] == ["85.00", "-20.00", ""]
    assert sum(Decimal(r["signed_amount"]) for r in rows if r["signed_amount"]) == Decimal("65.00")
    assert rows[2]["amount"] == "" and rows[2]["charge_category"] == "TAX"                  # tax named without an amount
    assert rows[0]["charge_category"] == "ACCESSORIAL" and rows[1]["is_credit"] == "1"


def test_csv_does_not_let_carrier_text_run_as_a_formula(tmp_path):
    export_csv.write_run_csvs(tmp_path, FACTS, REVIEW)
    assert _read(tmp_path / "export_facts.csv")[1]["raw_charge_label"] == "'=HYPERLINK(\"http://x\")"
    assert _read(tmp_path / "export_review.csv")[0]["text_redacted"].startswith("'-$20.00")
    assert _read(tmp_path / "export_facts.csv")[1]["signed_amount"] == "-20.00"            # numeric column is not prefixed


def test_review_csv_counts_flags_by_severity_and_keeps_every_dispute(tmp_path):
    export_csv.write_run_csvs(tmp_path, FACTS, REVIEW)
    rows = _read(tmp_path / "export_review.csv")
    assert len(rows) == 2
    assert (rows[0]["n_attention"], rows[0]["n_return"], rows[0]["n_info"]) == ("2", "0", "1")
    assert rows[0]["flag_codes"] == "ITEM.TAX.PRESENT;ITEM.CODE.PENDING_MEANING;DUP.ROW.COPY"
    assert rows[1]["flag_codes"] == "" and rows[1]["recommendation"] == "PASSED_CHECKS"


def test_files_open_in_excel_with_a_byte_order_mark_and_non_ascii_text_survives(tmp_path):
    export_csv.write_run_csvs(tmp_path, FACTS, REVIEW)
    assert (tmp_path / "export_review.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert "ÄÖ" in _read(tmp_path / "export_review.csv")[0]["text_redacted"]


def test_csv_matches_the_json_exports_of_a_real_run(tmp_path):
    """The offline demo goes through the real pipeline, which writes the JSON and the CSV exports; the two must agree."""
    import importlib.util
    import json
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("demo", Path(__file__).parents[1] / "scratch" / "demo" / "build_offline_demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    demo.main(["--runs-dir", str(tmp_path)])
    run = tmp_path / demo.RUN_ID
    facts = json.loads((run / "export_facts.json").read_text())
    review = json.loads((run / "export_review.json").read_text())
    assert len(_read(run / "export_facts.csv")) == sum(len(d["line_items"]) for d in facts) > 0
    assert len(_read(run / "export_review.csv")) == len(review) > 0
    assert {r["dispute_id"] for r in _read(run / "export_facts.csv")} == {d["dispute_id"] for d in facts}
    assert (run / "export_review.csv").read_bytes().startswith(b"\xef\xbb\xbf")


# ---------------------------------------------------------------------------------------------- task 49
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
LIFT, INSIDE, FUEL, HST = "ACCESSORIAL.LIFTGATE", "ACCESSORIAL.INSIDE_DELIVERY", "FUEL.SURCHARGE", "TAX.HST"


def _combined_cases():
    from helpers import L, N, S
    return {
        # one amount for two codes
        "two codes": ("LIFTGATE AND INSIDE DELIVERY $100.00",
                      S([N("#1", codes=[LIFT, INSIDE], ev="LIFTGATE AND INSIDE DELIVERY")],
                        [L("#1", label="LIFTGATE AND INSIDE DELIVERY")]), "100.00"),
        # a credit for two codes and a charge
        "credit": ("LIFTGATE AND INSIDE DELIVERY CREDIT $40.00 FUEL $10.00",
                   S([N("#1", codes=[LIFT, INSIDE], ev="LIFTGATE AND INSIDE DELIVERY CREDIT", credit=True),
                      N("#2", codes=[FUEL], ev="FUEL")],
                     [L("#1", label="LIFTGATE AND INSIDE DELIVERY"), L("#2", label="FUEL")]), "-30.00"),
        # two codes and a tax named without an amount
        "tax without amount": ("LIFTGATE AND INSIDE DELIVERY $100.00 PLUS HST",
                               S([N("#1", codes=[LIFT, INSIDE], ev="LIFTGATE AND INSIDE DELIVERY")],
                                 [L("#1", label="LIFTGATE AND INSIDE DELIVERY"), L(None, codes=[HST], label="HST")]),
                               "100.00"),
    }


def _run_one(tmp_path, name, text, reading):
    from helpers import record
    from test_t43_spaced import read
    from freight_lineitems import pipeline as P
    from freight_lineitems.history_sources import NO_HISTORY
    r = record(text, "0", rid=f"syn#{name.replace(' ', '-')}", shipment="S-" + name.replace(" ", "-"))
    res = read(P.prepare(r), reading)
    rs, ships = P.finish_batch([r], [res], prior_history=NO_HISTORY)
    counts = P.write_outputs(tmp_path, "run-t49", "t49", [r], rs, ships, {"model": None}, prior_history=NO_HISTORY,
                             relation_suggestions=None)
    return res, counts


@pytest.mark.parametrize("name", ["two codes", "credit", "tax without amount"])
def test_t49_one_amount_for_several_codes_is_summed_once(tmp_path, name):
    """F03: the summable column of the facts CSV adds up to the claim's signed_sum (worked out from the text, not taken
    from the code: 100.00; -40.00 + 10.00 = -30.00; 100.00 and a tax with no amount) when one amount is given for
    two charge codes. The tax case is sent to a person (ITEM.TAX.PRESENT), so the export filter leaves it out of
    export_facts; its rows are built here from the stored line items with the same function."""
    from freight_lineitems import db
    text, reading, want = _combined_cases()[name]
    res, counts = _run_one(tmp_path, name, text, reading)
    assert res["facts"]["claim"]["signed_sum"] == want and counts["csv_export"]["ok"]
    if res["judgment"]["recommendation"] == "PASSED_CHECKS":
        rows = _read(tmp_path / "export_facts.csv")
    else:
        con = db.connect(tmp_path / "run.sqlite")
        con.execute("UPDATE dispute_assessment SET recommendation = 'PASSED_CHECKS'")   # only to export its items
        rows = [{k: str(v) for k, v in r.items()} for r in export_csv.facts_rows(db.export_facts(con, "run-t49"))]
        con.close()
    group = [r for r in rows if r["combined_group"] not in ("", "None")]
    assert len(group) == 2 and {r["charge_code"] for r in group} == {LIFT, INSIDE}
    assert [r["signed_amount"] != "" for r in group] == [True, False]          # summable once
    assert all(r["amount"] == group[0]["amount"] for r in group)                # the amount stays on each row
    assert sum(Decimal(r["signed_amount"]) for r in rows if r["signed_amount"]) == Decimal(want)


def test_t49_a_failed_csv_export_does_not_fail_write_outputs_and_the_csv_can_be_rebuilt(tmp_path, monkeypatch):
    """F02 / E-04: the CSV writer raises after the JSON exports are written; the JSON files, the database and the
    count check are complete, the failure is returned (run_batch records it in run_info.json), and the CSV files are
    rebuilt from the JSON exports without a model call (python -m freight_lineitems.export_csv)."""
    import subprocess
    text, reading, _ = _combined_cases()["two codes"]

    def fail(*_a, **_kw):
        raise OSError("synthetic CSV writer failure")
    monkeypatch.setattr(export_csv, "write_run_csvs", fail)
    _, counts = _run_one(tmp_path, "two codes", text, reading)
    assert counts["ok"] and counts["claims_stored"] == 1
    assert counts["csv_export"]["ok"] is False and "synthetic CSV writer failure" in counts["csv_export"]["error"]
    assert "python -m freight_lineitems.export_csv" in counts["csv_export"]["rebuild"]
    for f in ("records.jsonl", "shipments.jsonl", "run.sqlite", "export_facts.json", "export_review.json"):
        assert (tmp_path / f).exists(), f
    assert not (tmp_path / "export_facts.csv").exists() and not list(tmp_path.glob("*.tmp"))
    r = subprocess.run([sys.executable, "-m", "freight_lineitems.export_csv", str(tmp_path)], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stderr
    rows = _read(tmp_path / "export_facts.csv")
    assert [x["signed_amount"] for x in rows] == ["100.00", ""] and (tmp_path / "export_review.csv").exists()


def test_t49_a_write_that_fails_half_way_leaves_no_partial_file(tmp_path, monkeypatch):
    """The CSV is written to a temporary file and moved into place: a failure keeps the earlier file whole."""
    export_csv.write_run_csvs(tmp_path, FACTS, REVIEW)
    before = (tmp_path / "export_facts.csv").read_bytes()

    def bad_rows(_facts):
        return [{"dispute_id": "x"}]                  # a row without the other columns: KeyError while writing
    monkeypatch.setattr(export_csv, "facts_rows", bad_rows)
    with pytest.raises(KeyError):
        export_csv.write_run_csvs(tmp_path, FACTS, REVIEW)
    assert (tmp_path / "export_facts.csv").read_bytes() == before and not list(tmp_path.glob("*.tmp"))
