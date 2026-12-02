"""Synthetic tax display and saved shipment workbook checks; no client data or model calls."""

import io

import pytest
from openpyxl import load_workbook

from freight_lineitems import db, review_views as V
from freight_lineitems.config import RULES
from freight_lineitems.history_sources import NO_HISTORY
from freight_lineitems.pipeline import finish_batch
from freight_lineitems.review_app import App
from helpers import record
from test_review_app import _result


def _rows(ws):
    values = list(ws.values)
    return [dict(zip(values[0], row)) for row in values[1:]]


@pytest.fixture
def tax_app(tmp_path):
    # Distinct values make each number's role unambiguous. Tax has no inferred subtype.
    rec = record("FREIGHT $40.00 TAX $6.00 FOR 2 DAYS", "0", rid="synthetic#tax", shipment="SYN-TAX")
    out = _result(rec, [("40", "CHARGE_AMOUNT", "CLAIMED", ["FUEL.SURCHARGE"], "FREIGHT", False),
                        ("6", "TAX_AMOUNT", "CLAIMED", [], "TAX", False),
                        ("2", "QUANTITY", "NONE", [], "DAYS", False)])
    results, shipments = finish_batch([rec], [out], prior_history=NO_HISTORY)
    path = tmp_path / "run.sqlite"
    con = db.connect(path)
    db.write_run(con, "synthetic-tax-export", "synthetic", [rec], results, {"model": "none"}, RULES)
    db.write_shipments(con, "synthetic-tax-export", shipments)
    con.close()
    app = App(path, tmp_path / "review.sqlite", "Synthetic reviewer")
    yield app
    app.store.close()


def _tax(app):
    return next(r for r in app.claim("synthetic#tax", False)["rows"] if r["kind"] == "TAX_AMOUNT")


def _book(app):
    return load_workbook(io.BytesIO(V.export_ledger_xlsx(app.ctx(), "SYN-TAX", run_id=app.data.run_id)))


def test_tax_without_subtype_is_visible_and_does_not_change_arithmetic(tax_app):
    assert _tax(tax_app)["charge_name"] == "Tax (type not specified)"
    assert _tax(tax_app)["charge"] == ""
    ledger = tax_app.claim("synthetic#tax", False)["shipment_ledger"]["rows"]
    tax = next(r for r in ledger if r.get("kind_label") == "Tax")
    assert tax["charge"] == "Tax (type not specified)" and tax["amount"] == "6.00"
    assert ledger[-1]["balance"] == "146.00"
    wb = _book(tax_app)
    assert wb.sheetnames == ["ledger", "Notes", "Parse details", "Audit trail"]
    exported = next(r for r in _rows(wb["ledger"]) if r["Amount type"] == "Tax")
    assert exported["Amount"] == 6 and exported["Charge code"] is None
    details = _rows(wb["Parse details"])
    assert len(details) == 3  # quantity kept as context; not lost just because it is absent from the ledger
    quantity = next(r for r in details if r["Current value"] == 2)
    assert quantity["Added to total"] == 0
    assert wb["Audit trail"].max_row == 1
    notes = dict(wb["Notes"].values)
    assert notes["Shipment"] == "SYN-TAX" and "unsaved" in notes["Saved snapshot"]


def test_tax_credit_correction_saved_and_preview_excluded(tax_app):
    nid = _tax(tax_app)["id"]
    tax_app.preview("synthetic#tax", {"rows": {nid: {"value": "9"}}})
    assert next(r for r in _rows(_book(tax_app)["Parse details"]) if r["Amount type"] == "Tax")["Current value"] == 6
    tax_app.decide("synthetic#tax", {"action": "correct", "mode": "single", "stay": True,
                   "correction": {"rows": {nid: {"value": "5", "charge": "TAX.GST", "reason": "credit"}}}})
    wb = _book(tax_app)
    tax = next(r for r in _rows(wb["ledger"]) if r["Amount type"] == "Tax")
    assert tax["Amount"] == -5 and tax["Parser amount"] == -6 and tax["Charge code"] == "TAX.GST"
    assert tax["Line"].startswith("Tax · ")
    assert _rows(wb["ledger"])[-1]["Balance"] == 135
    details = next(r for r in _rows(wb["Parse details"]) if r["Amount type"] == "Tax")
    assert (details["Parser amount"], details["Current value"], details["Added to total"]) == (6, 5, -5)
    assert len(_rows(wb["Audit trail"])) == 1


def test_context_tax_remains_in_parse_details_without_entering_total(tax_app):
    nid = _tax(tax_app)["id"]
    tax_app.decide("synthetic#tax", {"action": "correct", "mode": "single", "stay": True,
                   "correction": {"rows": {nid: {"reason": "not_asked"}}}})
    wb = _book(tax_app)
    assert not any(r["Amount type"] == "Tax" for r in _rows(wb["ledger"]))
    tax = next(r for r in _rows(wb["Parse details"]) if r["Amount type"] == "Tax")
    assert tax["Current value"] == 6 and tax["Added to total"] == 0
    assert _rows(wb["ledger"])[-1]["Balance"] == 140


def test_workbook_neutralizes_untrusted_text(tax_app):
    tax_app.decide("synthetic#tax", {"action": "hold", "mode": "single", "reviewer": "-Synthetic reviewer", "note": "@SUM(1)"})
    wb = _book(tax_app)
    assert _rows(wb["Audit trail"])[0]["Reviewer"] == "'-Synthetic reviewer"
    assert all(c.data_type != "f" for ws in wb for row in ws for c in row)
