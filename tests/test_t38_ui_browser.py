"""Task 38: browser checks of the audit fixes (headless Chromium through Playwright, synthetic run database; skipped
like tests/test_ui_browser.py when Playwright or Chromium is missing).

T-21 / A12: in one real browser flow with Accepted, Corrected, On hold (with and without a kept correction) and
Opened claims, every business table (shipments, claims, carriers, orders, review, log) is exported with its button
and checked row by row against the run database and the review file read directly with sqlite3, not against the
functions that build the page. The claims list and the review queue span two pages; their exports are also compared
with every page shown on screen, after a sort. U-02, U-03, U-04, U-05 and U-09 are checked on the pages themselves."""

from __future__ import annotations

import io
import json
import re
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from test_ui_browser import PAGE, Page, Server, _enc, browser, run_path  # noqa: F401  (fixtures)

from openpyxl import load_workbook  # noqa: E402

FUEL, LUMPER, STORAGE, FUEL2, LIFT2 = "syn#r006", "syn#r007", "syn#r008", "syn#r009", "syn#r010"
GID = {FUEL: "SYNTM.00100010", LUMPER: "SYNTM.00100011", STORAGE: "SYNTM.00100012", FUEL2: "SYNTM.00100013",
       LIFT2: "SYNTM.00100014"}
# the page's words, written out here so that a changed label in the code is caught
# task 40e: the words of a decision: "No changes needed" / "Changed" (the codes are unchanged)
REVIEW_LABEL = {"ACCEPTED": "No changes needed", "CORRECTED": "Changed", "ON_HOLD": "On hold", "OPENED": "Opened, no decision",
                None: "Not reviewed"}
QUEUE_LABEL = {"FLAGGED": "Flagged", "NO_READING": "No reading", "SPOT_CHECK": "Spot check"}
LOG_LABEL = {"REVIEW_STARTED": "Review started", "OPENED": "Opened", "ACCEPTED": "No changes needed", "CORRECTED": "Changes saved",
             "PUT_ON_HOLD": "Put on hold", "DECISION_UNDONE": "Decision undone", "REOPENED": "Make changes chosen",
             "MAKE_CHANGES": "Make changes chosen",
             "RATE_RAISED": "Rate raised"}


@pytest.fixture
def server(run_path, tmp_path):
    s = Server(run_path, tmp_path / "review.sqlite")
    yield s
    s.close()


def _money(x) -> str:
    return f"{Decimal(str(x)):,.2f}"


def _shown_as(c) -> str:
    """An exported cell as Excel shows it with the cell's number format."""
    if c.value is None:
        return ""
    m = re.fullmatch(r"#,##0\.(0+)", c.number_format or "")
    return f"{c.value:,.{len(m.group(1))}f}" if m else str(c.value)


def _download(p: Page, button: str) -> list[dict]:
    """Click an export button; the data sheet as one dict per row (head -> shown text), in the file's order."""
    with p.pg.expect_download() as dl:
        p.pg.get_by_role("button", name=button).click()
    ws = load_workbook(io.BytesIO(Path(dl.value.path()).read_bytes())).active
    head = [str(c.value).split(" (")[0] for c in ws[1]]
    return [dict(zip(head, (_shown_as(c) for c in row))) for row in ws.iter_rows(min_row=2)]


# ------------------------------------------------------------------ the oracle: the two files read directly
def _oracle(run_db: Path, review_db: Path, corrected_change: dict[str, Decimal]) -> dict:
    """What every export must hold, from the run database and the review file (sqlite3, no project code).
    `corrected_change`: shipment -> its change under the reviewer's correction, worked out by hand in the test (one
    claim, one amount: the change is the corrected amount)."""
    run = sqlite3.connect(f"file:{run_db}?mode=ro", uri=True)
    run.row_factory = sqlite3.Row
    rev = sqlite3.connect(f"file:{review_db}?mode=ro", uri=True)
    rev.row_factory = sqlite3.Row
    ships, claims = {}, {}
    for r in run.execute("""SELECT sr.shipment_gid, sr.result, s.carrier_id FROM shipment_result sr
                            JOIN shipment s ON s.shipment_gid = sr.shipment_gid"""):
        res = json.loads(r["result"])
        gid = r["shipment_gid"]
        ids = [e["expl_id"] for e in res["explanations"]]
        change = corrected_change.get(gid, Decimal(str(res["default_change"])))
        original = Decimal(str(res["original_amount"]))
        ships[gid] = {"carrier": r["carrier_id"], "claims": ids, "original": original, "change": change,
                      "total": original + change if gid in corrected_change else Decimal(str(res["new_total"])),
                      "orders": []}
        for k, did in enumerate(ids):
            added = sum((Decimal(str(e["amount"])) for e in res["ledger"][1:] if e["claim"] == did), Decimal("0"))
            claims[did] = {"gid": gid, "name": f"{gid} · claim {k + 1}",
                           "added": corrected_change[gid] if gid in corrected_change else added}
    for r in run.execute("SELECT dispute_id, description_redacted FROM dispute"):
        if r["dispute_id"] in claims:
            claims[r["dispute_id"]]["text"] = r["description_redacted"] or ""
    orders = [dict(r) for r in run.execute("SELECT pk, invoice_bill_id, shipment_gid FROM bill_record ORDER BY pk")]
    for o in orders:
        ships[o["shipment_gid"]]["orders"].append(o)
    status = {r["dispute_id"]: r["status"] for r in rev.execute("SELECT dispute_id, status FROM review_claim")}
    log = [dict(r) for r in rev.execute("SELECT * FROM review_log ORDER BY seq")]
    opened = {e["dispute_id"] for e in log if e["action"] == "OPENED"}
    queue = [dict(r) for r in rev.execute("SELECT position, dispute_id, reason FROM review_queue ORDER BY position")]
    corrections = {r["dispute_id"]: r["status"] for r in rev.execute(
        "SELECT dispute_id, status FROM review_claim WHERE correction IS NOT NULL")}
    run.close()
    rev.close()
    for did, c in claims.items():
        st = status.get(did)
        c["review"] = REVIEW_LABEL[st if st else ("OPENED" if did in opened else None)]
        c["carrier"] = ships[c["gid"]]["carrier"]
    for gid, s in ships.items():
        s["reviewed"] = f"{sum(1 for d in s['claims'] if status.get(d))} of {len(s['claims'])}"
    return {"ships": ships, "claims": claims, "orders": orders, "log": log, "queue": queue, "status": status,
            "corrections": corrections}


def _check_shipments(rows: list[dict], o: dict) -> None:
    assert sorted(r["Shipment"] for r in rows) == sorted(o["ships"])
    for r in rows:
        s = o["ships"][r["Shipment"]]
        pks = ", ".join(x["pk"] for x in s["orders"] if x["pk"]) or "none"
        bills = ", ".join(x["invoice_bill_id"] for x in s["orders"] if x["invoice_bill_id"]) or "none"
        assert (r["Carrier"], r["Order"], r["Bill ID"], r["Claims"]) == (s["carrier"], pks, bills, str(len(s["claims"]))), r
        assert (r["Original"], r["Change"], r["New total"]) == (_money(s["original"]), _money(s["change"]),
                                                               _money(s["total"])), r
        assert r["Claims reviewed"] == s["reviewed"], r


def _check_claims(rows: list[dict], o: dict) -> None:
    assert sorted(r["Claim"] for r in rows) == sorted(c["name"] for c in o["claims"].values())
    by_name = {c["name"]: c for c in o["claims"].values()}
    for r in rows:
        c = by_name[r["Claim"]]
        assert (r["Carrier"], r["Shipment"], r["Carrier text"]) == (c["carrier"], c["gid"], c["text"]), r
        assert r["Added to total"] == _money(c["added"]), r
        assert r["Review"] == c["review"], r


def _check_carriers(rows: list[dict], o: dict) -> None:
    by = {}
    for s in o["ships"].values():
        b = by.setdefault(s["carrier"], [0, 0, Decimal("0"), Decimal("0")])
        b[0] += 1
        b[1] += len(s["claims"])
        b[2] += s["original"]
        b[3] += s["change"]
    assert sorted(r["Carrier"] for r in rows) == sorted(by)
    for r in rows:
        n, m, orig, chg = by[r["Carrier"]]
        assert (r["Shipments"], r["Claims"], r["Original total"], r["Change claimed"]) == (
            str(n), str(m), _money(orig), _money(chg)), r


def _check_orders(rows: list[dict], o: dict) -> None:
    assert [r["Order"] for r in rows] == [x["pk"] for x in o["orders"]]       # sorted by order, like the oracle
    for r, x in zip(rows, o["orders"]):
        s = o["ships"][x["shipment_gid"]]
        assert (r["Bill ID"], r["Shipment"], r["Carrier"], r["Claims"], r["Shipment new total"]) == (
            x["invoice_bill_id"] or "", x["shipment_gid"], s["carrier"], str(len(s["claims"])), _money(s["total"])), r


def _check_review(rows: list[dict], o: dict) -> None:
    assert [int(r["#"]) for r in rows] == [q["position"] for q in o["queue"]]
    for r, q in zip(rows, o["queue"]):
        c = o["claims"][q["dispute_id"]]
        assert (r["Claim"], r["Review"], r["In the queue as"], r["Carrier"], r["Added to total"]) == (
            c["name"], c["review"], QUEUE_LABEL[q["reason"]], c["carrier"], _money(c["added"])), r


def _check_log(rows: list[dict], o: dict) -> None:
    log = list(reversed(o["log"]))                                       # the log is shown newest first
    assert len(rows) == len(log) and len(log) > 10
    for r, e in zip(rows, log):
        claim = o["claims"][e["dispute_id"]]["name"] if e["dispute_id"] else ""
        assert (int(r["#"]), r["Time"], r["Reviewer"], r["Action"], r["Claim"], r["Details"], r["Mode"]) == (
            e["seq"], e["at"].replace("T", " ")[:19], e["reviewer_id"], LOG_LABEL[e["action"]], claim,
            e["detail"], e["mode"]), r
        assert r["Reviewer"] in ("tester", "Tester") and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", r["Time"])


# ------------------------------------------------------------------ the browser flow
def _correct_in_page(p: Page, did: str, value: str) -> None:
    p.open(f"#/claim/{_enc(did)}")
    p.pg.locator("button.arbb", has_text="Make changes").click()
    p.pg.wait_for_selector("input.fi.num")
    box = p.pg.locator("input.fi.num").first
    box.fill(value)
    box.dispatch_event("change")
    p.pg.wait_for_selector("input.fi.num.chg")
    p.pg.locator("button.arbb", has_text="Save changes").click()
    p.pg.wait_for_selector("text=Changed by you")


def _hold_in_page(p: Page, did: str) -> None:
    p.open(f"#/claim/{_enc(did)}")
    p.pg.get_by_role("button", name="Hold for later").click()
    p.pg.wait_for_selector("text=On hold. Click to undo")


def test_t21_every_export_after_accept_correct_and_hold_matches_the_files(browser, server, run_path):
    """guards T-21 and A12: the exports were compared with rows of the same functions, on an empty review, and the
    log export only by its row count; Review, Claims reviewed and the log's reviewer and time were never checked."""
    p = Page(browser, server.base, downloads=True)
    try:
        p.open("#/shipments")
        p.pg.get_by_role("button", name="100%").click()
        p.pg.wait_for_selector('button.on:has-text("100%")')
        p.moved(lambda: p.pg.get_by_role("button", name="Start review").click())
        first = p.hash()
        p.moved(lambda: p.pg.locator("button.arbb", has_text="No changes needed").click())      # Accepted (batch)
        assert p.hash() != first
        _correct_in_page(p, FUEL, "1,234.50")                                                   # Corrected
        _correct_in_page(p, LUMPER, "50")                                                       # Corrected, then
        _hold_in_page(p, LUMPER)                                                                # on hold: still counts
        p.open(f"#/claim/{_enc(STORAGE)}")
        p.pg.locator("button.arbb", has_text="No changes needed").click()                        # Accepted (single)
        p.pg.wait_for_selector("text=Recorded. Click again to undo.")
        _hold_in_page(p, FUEL2)                                                                 # On hold, no correction
        _correct_in_page(p, LIFT2, "96")                                                        # Corrected, held and
        _hold_in_page(p, LIFT2)                                                                 # the hold undone (U-02)
        p.pg.get_by_role("button", name="On hold. Click to undo").click()
        p.pg.wait_for_selector("text=Changed by you")
        p.open(f"#/claim/{_enc('syn#r011')}")                                                  # Opened, no decision
        o = _oracle(run_path, server.app.review_db, {GID[FUEL]: Decimal("1234.50"), GID[LUMPER]: Decimal("50"),
                                                     GID[LIFT2]: Decimal("96")})
        assert o["corrections"] == {FUEL: "CORRECTED", LUMPER: "ON_HOLD", LIFT2: "CORRECTED"}
        assert {o["status"][d] for d in (STORAGE, FUEL2)} == {"ACCEPTED", "ON_HOLD"}
        assert set(o["status"].values()) == {"ACCEPTED", "CORRECTED", "ON_HOLD"}
        # Shipments, Carriers, Orders: export what the page lists
        for h, check in (("#/shipments", _check_shipments), ("#/carriers", _check_carriers), ("#/orders", _check_orders)):
            p.open(h)
            check(_download(p, "Export to Excel"), o)
        # Claims: sorted by a column, every page on screen = the export, in order; then the export = the files
        p.open("#/claims")
        p.pg.locator("table.t thead button.hb", has_text="Added to total").click()
        p.pg.wait_for_selector('table.t thead th[aria-sort="ascending"]')
        shown = p.all_rows()
        assert len(shown) == len(o["claims"]) > PAGE
        rows = _download(p, "Export to Excel")
        assert [list(r.values()) for r in rows] == shown
        assert [Decimal(r["Added to total"].replace(",", "")) for r in rows] == \
            sorted(Decimal(r["Added to total"].replace(",", "")) for r in rows)
        _check_claims(rows, o)
        # Review: the queue on two pages = its export = the review file; the log export = the log table
        p.open("#/review")
        shown = p.all_rows()
        assert len(shown) == len(o["queue"]) > PAGE
        rows = _download(p, "Export to Excel")
        assert [list(r.values()) for r in rows] == shown
        _check_review(rows, o)
        _check_log(_download(p, "Export log"), o)
        assert p.errors == []
    finally:
        p.close()


# ------------------------------------------------------------------ U-02, U-03: a hold on the claim page
def test_u03_on_hold_the_claim_page_keeps_showing_the_correction(page, server):
    """guards U-03 (and U-02 on the page): on hold, the totals, the 'Changed by reviewer' marks and the reading state
    stay as when Corrected; undoing the hold gives Corrected back."""
    p = page
    _correct_in_page(p, FUEL, "50")
    calc = [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2
    assert calc[1] == "150.00"                                  # task 40c: [this claim adds, New total]
    marks = p.pg.locator("text=Changed by reviewer").count()
    assert marks >= 2                                           # the row note and the processing entry
    p.pg.get_by_role("button", name="Hold for later").click()
    p.pg.wait_for_selector("text=On hold. Click to undo")
    p.pg.reload()
    p.wait()
    assert [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2 == calc
    assert p.pg.locator("text=Changed by reviewer").count() == marks
    assert p.pg.locator(".bd.rst-CORRECTED", has_text="Changed by reviewer").count() == 1
    assert p.pg.locator("button.arbb", has_text="No changes needed").inner_text().find("Undo the changes of this claim") > 0
    p.open("#/shipments")
    p.pg.locator("table.t thead input[aria-label='Filter Shipment']").fill(GID[FUEL])
    p.pg.wait_for_function("() => document.querySelectorAll('table.t tbody tr').length === 1")
    p.pg.wait_for_selector(f"table.t tbody td:has-text('{GID[FUEL]}')")
    assert "150.00" in p.table_rows()[0]
    p.open(f"#/claim/{_enc(FUEL)}")
    p.pg.get_by_role("button", name="On hold. Click to undo").click()
    p.pg.wait_for_selector("text=Changed by you")
    assert [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2 == calc
    assert server.app.store.claim_state(FUEL)["status"] == "CORRECTED"
    assert server.app.store.log()[-1]["detail"].startswith("Was: on hold. Restored to: changed.")
    assert p.errors == []


# ------------------------------------------------------------------ U-04: nothing left to review, some on hold
def test_u04_claims_on_hold_keep_the_review_open_and_lead_back_to_them(page, server):
    """guards U-04: the page showed 'Review complete' with claims on hold, and no way back to them."""
    p = page
    app = server.app
    app.start(0)
    queue = [q["dispute_id"] for q in app.store.queue()]
    for d in queue[:-1]:
        app.decide(d, {"action": "accept", "mode": "batch"})
    app.decide(queue[-1], {"action": "hold", "mode": "batch"})
    p.open("#/review")
    assert p.pg.get_by_role("button", name="Review complete").count() == 0
    assert p.pg.get_by_text(f"{len(queue)} of {len(queue)} claims reviewed · 1 on hold").is_visible()
    assert p.pg.get_by_text("Not complete: 1 claim is on hold.").is_visible()
    p.moved(lambda: p.pg.get_by_role("button", name="Go to the claim on hold").click())
    assert p.hash() == f"#/claim/{_enc(queue[-1])}?batch=1"
    assert p.pg.get_by_role("button", name="On hold. Click to undo").is_visible()
    p.open("#/shipments")
    assert p.pg.get_by_role("button", name="Review complete").count() == 0
    p.moved(lambda: p.pg.get_by_role("button", name="Go to the claim on hold").click())
    assert p.hash() == f"#/claim/{_enc(queue[-1])}?batch=1"
    # deciding it ends the review
    p.moved(lambda: p.pg.locator("button.arbb", has_text=re.compile("No changes needed|Nothing to read|Leave without")).click())
    assert p.hash() == "#/review"
    assert p.pg.get_by_role("button", name="Review complete").count() == 1
    assert p.errors == []


# ------------------------------------------------------------------ U-05 and U-09 on the pages
def test_u05_u09_claims_reviewed_and_the_totals_note_on_every_page(page, server):
    """guards U-05 (the same 'claims reviewed' on the Shipments list, the shipment page and the claim page) and
    U-09 (next to the totals of the shipment page and the claim page: proposed, not payment decisions)."""
    from freight_lineitems.review_data import TERMS
    note = TERMS["proposal"]["totals_note"]
    p = page
    gid, first, later = "SYNTM.00100001", "syn#r001", "syn#r002"
    server.app.decide(first, {"action": "hold", "mode": "single"})
    p.open(f"#/shipment/{gid}")
    tiles = dict(zip(p.pg.locator(".tile .k").all_inner_texts(), p.pg.locator(".tile strong").all_inner_texts()))
    assert tiles["Claims reviewed"] == "1"
    tnote = p.pg.locator("p.totals-note")
    assert tnote.inner_text() == note and tnote.is_visible()
    assert tnote.evaluate("e => e.previousElementSibling.classList.contains('tiles')")       # next to the totals
    p.open("#/shipments")
    p.pg.locator("table.t thead input[aria-label='Filter Shipment']").fill(gid)
    p.pg.wait_for_function("() => document.querySelectorAll('table.t tbody tr').length === 1")
    heads = [h.split(" (")[0] for h in p.heads()]
    p.pg.wait_for_selector(f"table.t tbody td:has-text('{gid}')")
    assert p.table_rows()[0][heads.index("Claims reviewed")] == "1 of 2"
    for did in (first, later):
        p.open(f"#/claim/{_enc(did)}")
        sub = p.pg.locator(".lgc .rvn").inner_text()                # task 40c: in the ledger head
        assert sub == "1 of 2 claims reviewed (1 on hold)", sub
        cnote = p.pg.locator(".lgc p.totals-note")
        assert cnote.inner_text() == note and cnote.is_visible()
    # Definitions off: the note stays
    p.pg.locator("#defs").click()
    p.wait()
    assert p.pg.locator(".lgc p.totals-note").is_visible()
    p.pg.locator("#defs").click()
    p.wait()
    assert p.errors == []


@pytest.fixture
def page(browser, server):
    p = Page(browser, server.base)
    yield p
    p.close()
