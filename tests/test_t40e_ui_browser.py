"""Task 40e: the decision on a claim is "No changes needed" or "Make changes"; everything of the claim is locked until
Make changes; lines of other claims are read only; going back to No changes needed asks before it undoes anything;
the Audit trail shows every record of the claim, one line per stored record. Real browser, synthetic run."""

from __future__ import annotations

import json

import pytest

from test_ui_browser import Page, Server, _enc, browser  # noqa: F401  (fixtures)
from test_t40_ledger_ui import build_run, t40_switches  # noqa: F401
from test_t40_ui_browser import L1, L2, N2, S1_FIRST, S1_LATER, _amt, _edit, _no_errors, _total, _unlock, _wait_total, page, run_path, server  # noqa: F401


def _state(server):
    return len(server.app.store.log()), server.app.store.states(), server.app.store.shipment_states()


def _open_locked(p: Page, did: str = S1_LATER):
    p.open(f"#/claim/{_enc(did)}")
    p.pg.wait_for_selector(".cl3 section.mid .lgc")
    return p


def test_locked_by_default_nothing_of_the_claim_can_be_changed(page, server):
    p = _open_locked(page)
    assert p.pg.locator(".lgc .lks").inner_text() == "Locked"
    assert "Locked" in p.pg.locator(".rdc .bd", has_text="Locked").first.inner_text()
    before = _state(server)
    # the reading has no control at all
    assert p.pg.locator(".rdc input, .rdc select").count() == 0
    # the ledger: no amount opens a box (this claim's, the other claim's, Original), by double-click or by keyboard
    for cell in p.pg.locator(".lgc .amt").all():
        cell.dblclick()
        assert p.pg.locator(".lgc .ain").count() == 0
    assert p.pg.locator(".lgc .amt[data-amt]").count() == 0 and p.pg.locator(".lgc .amt.ro").count() >= 3
    # every button of the ledger is marked as locked, and a click does nothing
    # (task 40f: locked, the ledger has no button at all; the suggestion's Confirm and Dismiss are in its issue)
    assert p.pg.locator(".lgc table.lg button").count() == 0
    buttons = p.pg.locator(".rdc .iss button.tb")
    assert buttons.count() >= 2                                           # Confirm, Dismiss
    for k in range(buttons.count()):
        b = buttons.nth(k)
        assert b.get_attribute("aria-disabled") == "true" and "Make changes" in b.get_attribute("title")
        b.click(force=True)
    p.pg.wait_for_timeout(200)
    assert _state(server) == before and _total(p) == "1,850.00"
    # and the server refuses a request from a locked page, whatever the page does
    r = p.pg.evaluate("""async (a) => { const r = await fetch('/api/shipment/' + encodeURIComponent(a[0]) + '/ledger', { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ op: 'exclude', line_id: a[1], claim: a[2], mode: 'single' }) });
        return [r.status, (await r.json()).error]; }""", [server.app.data.claims[S1_LATER].gid, L2, S1_LATER])
    assert r[0] == 400 and "locked" in r[1].lower()
    assert _state(server) == before
    _no_errors(p, allow_400=1)


def test_make_changes_unlocks_this_claim_only_and_is_recorded(page, server):
    p = _open_locked(page)
    n0 = len(server.app.store.log())
    _unlock(p)
    log = server.app.store.log()
    assert [e["action"] for e in log[n0:]] == ["MAKE_CHANGES"] and log[-1]["reviewer_id"] == "Tester"
    assert p.pg.locator(".lgc .lks").inner_text() == "Unlocked: this claim"
    assert p.pg.locator(".rdc input.fi").count() >= 1 and p.pg.locator(".rdc select").count() >= 2
    # this claim: amount, Take out, its suggestion
    mine = p.pg.locator(f'.lgc [data-line="{L2}"]')
    assert mine.locator(".amt[data-amt]").count() == 1 and mine.get_by_role("button", name="Take out").get_attribute("aria-disabled") is None
    assert p.pg.locator(".iss").get_by_role("button", name="Confirm").get_attribute("aria-disabled") is None
    # the other claim's line: read only, with the link to its own page in its heading
    other = p.pg.locator(f'.lgc [data-line="{L1}"]')
    assert other.locator(".amt[data-amt]").count() == 0 and other.get_by_role("button").count() == 0
    assert p.pg.locator(f'.lgc .lc[data-claim="{S1_FIRST}"] a[href="#/claim/{_enc(S1_FIRST)}"]').count() == 1
    r = p.pg.evaluate("""async (a) => { const r = await fetch('/api/shipment/' + encodeURIComponent(a[0]) + '/ledger', { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ op: 'exclude', line_id: a[1], claim: a[2], unlocked: true, mode: 'single' }) });
        return [r.status, (await r.json()).error]; }""", [server.app.data.claims[S1_LATER].gid, L1, S1_LATER])
    assert r[0] == 400 and "another claim" in r[1]
    # each claim has its own lock: the other claim's page opens locked
    p.pg.locator(f'.lgc .lc[data-claim="{S1_FIRST}"] a').click()
    p.wait(f"#/claim/{_enc(S1_FIRST)}")
    assert p.pg.locator(".lgc .lks").inner_text() == "Locked"
    _no_errors(p, allow_400=1)


def test_no_changes_needed_after_changes_asks_first_cancel_keeps_confirm_undoes_and_records(page, server):
    p = _open_locked(page)
    _unlock(p)
    _edit(p, L2, "1,400")
    _wait_total(p, "1,800.00")
    p.pg.locator(".iss").get_by_role("button", name="Confirm").click()
    p.pg.wait_for_selector('.iss .isg[data-state="CONFIRMED"]')
    assert _total(p) == "1,500.00"
    before = _state(server)
    p.pg.locator("button.arbb", has_text="No changes needed").click()
    box = p.pg.locator(".undoq")
    assert "This will undo the 2 changes on this claim" in box.inner_text()
    assert box.locator("li").count() == 2
    assert _state(server) == before                                       # nothing happened yet
    box.get_by_role("button", name="Cancel, keep the changes").click()
    assert p.pg.locator(".undoq").count() == 0 and _state(server) == before and _total(p) == "1,500.00"
    p.pg.locator("button.arbb", has_text="No changes needed").click()
    p.pg.locator(".undoq").get_by_role("button", name="Undo the 2 changes and record No changes needed").click()
    p.pg.wait_for_selector("h1 + .bd:has-text('No changes needed')")
    _wait_total(p, "1,850.00")                                            # the parser's amounts again
    st = server.app.store.claim_state(S1_LATER)
    assert st["status"] == "ACCEPTED" and not st["correction"]
    new = [e for e in server.app.store.log()[before[0]:]]
    assert [e["action"] for e in new] == ["SUGGESTION_REOPENED", "ACCEPTED"]     # the undo is recorded, record by record
    assert "The 2 changes on this claim were undone." in new[-1]["detail"]
    assert server.app.store.claim_state(S1_FIRST)["status"] is None       # the other claim's line is back, nothing left on it
    assert p.pg.locator(".lgc .lks").inner_text() == "Locked"
    _no_errors(p)


def test_the_audit_trail_has_one_line_per_stored_record_with_who_before_and_after(page, server):
    p = _open_locked(page)
    _unlock(p)
    _edit(p, L2, "1,400")
    _wait_total(p, "1,800.00")
    p.pg.locator(f'.lgc [data-line="{L2}"]').get_by_role("button", name="Take out").click()
    _wait_total(p, "400.00")
    p.pg.locator(f'.lgc [data-line="{L2}"]').get_by_role("button", name="Restore").click()
    _wait_total(p, "1,800.00")
    p.pg.locator(".iss").get_by_role("button", name="Dismiss").click()
    p.pg.wait_for_selector('.iss .isg[data-state="DISMISSED"]')
    p.pg.locator(".iss").get_by_role("button", name="Undo").click()
    p.pg.wait_for_selector('.iss .isg[data-state="OPEN"]')
    p.pg.get_by_role("button", name="Hold for later").click()
    p.pg.wait_for_selector("text=On hold. Click to undo")
    rows = p.pg.evaluate("[...document.querySelectorAll('.aud table.at tbody tr')].map(r => [Number(r.dataset.seq), r.dataset.action,"
                         " ...[...r.children].map(td => td.innerText.trim())])")
    assert p.pg.evaluate("(() => { const a = document.querySelector('.aud').getBoundingClientRect(), r = document.querySelector('section.rp').getBoundingClientRect(),"
                         " d = document.querySelector('.arb').getBoundingClientRect(); return a.left >= r.left - 1 && a.top >= d.bottom - 1; })()")   # bottom of the right column
    log = {e["seq"]: e for e in server.app.store.log()}
    gid = server.app.data.claims[S1_LATER].gid
    about = [s for s, e in log.items() if e["dispute_id"] == S1_LATER
             or (json.loads(e["payload"] or "{}").get("gid") == gid and e["action"].startswith(("LEDGER_", "SUGGESTION_")))]
    assert [r[0] for r in rows] == sorted(about, reverse=True)            # every record about the claim, newest first, none twice
    assert [r[1] for r in rows] == [log[r[0]]["action"] for r in rows]
    assert [r[1] for r in rows] == ["PUT_ON_HOLD", "SUGGESTION_REOPENED", "SUGGESTION_DISMISSED", "LEDGER_LINE_RESTORED",
                                    "LEDGER_LINE_REMOVED", "LEDGER_AMOUNT_CHANGED", "MAKE_CHANGES", "OPENED"]
    for r in rows:
        e = log[r[0]]
        assert r[3] == e["reviewer_id"] and " ".join(r[2].split()) == str(e["at"]).replace("T", " ")[:19]
    by = {r[1]: r for r in rows}
    assert (by["LEDGER_AMOUNT_CHANGED"][5], by["LEDGER_AMOUNT_CHANGED"][6]) == ("1,450.00", "1,400.00")
    assert (by["LEDGER_LINE_REMOVED"][5], by["LEDGER_LINE_REMOVED"][6]) == ("In the total", "Not in the total")
    assert (by["LEDGER_LINE_RESTORED"][5], by["LEDGER_LINE_RESTORED"][6]) == ("Not in the total", "In the total")
    assert all(r[3] == "Tester" for r in rows if r[1] != "OPENED")
    text = p.pg.locator(".aud").inner_text()
    for word in ("Parsed correctly", "Parsed incorrectly", "accepted", "corrected", "correction"):
        assert word not in text
    _no_errors(p)


def test_the_name_is_asked_once_before_the_first_change_and_goes_with_every_record(browser, server):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 1512, "height": 1000})
    pg = ctx.new_page()
    pg.goto(server.base + f"/#/claim/{_enc(S1_LATER)}")
    pg.wait_for_selector(".cl3 .lgc")
    n0 = len(server.app.store.log())
    assert "not set" in pg.locator(".arb .rvw").inner_text()
    pg.locator("button.arbb").nth(1).click()                              # Make changes: the name first
    pg.wait_for_selector("#rvname")
    assert len(server.app.store.log()) == n0 and pg.locator(".lgc .lks").inner_text() == "Locked"
    pg.locator("#rvname").fill("<b>x</b>")
    pg.get_by_role("button", name="Save name").click()
    assert pg.locator(".namef .err").count() == 1 and len(server.app.store.log()) == n0     # refused, nothing recorded
    pg.locator("#rvname").fill("Reviewer A")
    pg.get_by_role("button", name="Save name").click()
    assert "Reviewer A" in pg.locator(".arb .rvw").inner_text()
    pg.locator("button.arbb").nth(1).click()
    pg.wait_for_selector(".lgc .lks:has-text('Unlocked')")
    assert server.app.store.log()[-1]["reviewer_id"] == "Reviewer A"
    pg.reload()
    pg.wait_for_selector(".cl3 .lgc")
    assert "Reviewer A" in pg.locator(".arb .rvw").inner_text()            # kept in the browser
    pg.locator(".arb .rvw button").click()                                # and it can be changed
    pg.locator("#rvname").fill("Reviewer B")
    pg.get_by_role("button", name="Save name").click()
    pg.get_by_role("button", name="Hold for later").click()
    pg.wait_for_selector("text=On hold. Click to undo")
    assert server.app.store.log()[-1]["reviewer_id"] == "Reviewer B"
    assert "Reviewer B" in pg.locator(".aud table.at tbody tr").first.inner_text()
    ctx.close()


def test_no_word_on_any_page_judges_the_parse(page, server):
    p = _open_locked(page)
    _unlock(p)
    _edit(p, L2, "1,400")
    _wait_total(p, "1,800.00")
    seen = []
    for h in (f"#/claim/{_enc(S1_LATER)}", "#/shipments", "#/claims", "#/review", "#/carriers", "#/orders"):
        p.open(h)
        seen.append(p.pg.locator("body").inner_text())
    text = "\n".join(seen)
    # ("correction" alone is part of charge names such as "base rate correction": the phrases about a reviewer's correction are checked)
    for word in ("Parsed correctly", "Parsed incorrectly", "Accepted", "accepted", "Corrected", "corrected", "saved correction",
                 "Save correction", "a correction", "your correction", "its correction", "arbitration"):
        assert word not in text, word
    assert "No changes needed" in text and "Make changes" in text or "Changed by you" in text


def test_a_field_the_model_was_unsure_about_says_unsure_with_its_best_guess_and_only_that_cell_is_marked(page, server):
    """Task 40f. The model's own doubt about what a number is marks What it is and Charge (not the amount, not Counted
    in total), each reading "Unsure (best guess: ...)"; a doubt about the value marks As written only. The flag is put
    on the synthetic claim by hand (the synthetic run has no model report)."""
    c = server.app.data.claims[S1_LATER]
    v0 = server.app.claim(S1_LATER, False)
    row = v0["rows"][0]
    c.flags.append({"type": "MODEL_UNSURE", "code": "RUN.AGENT.UNCERTAINTY_REPORTED", "reason": "The model was unsure here: synthetic note",
                    "level": "claim", "targets": [{"number_id": row["id"], "point": "counted", "scope": None}], "entries": [], "other": None})
    try:
        p = _open_locked(page)
        tr = p.pg.locator(f'.rdc table.rt tr.jr[data-nid="{row["id"]}"]')
        what, charge = tr.locator('td[data-field="what"]'), tr.locator('td[data-field="charge"]')
        assert what.inner_text().startswith(f"Unsure (best guess: {row['kind_label']})")
        assert charge.inner_text().startswith(f"Unsure (best guess: {row['charge_name'] or '(none)'})")
        cls = lambda td: td.get_attribute("class") or ""  # noqa: E731
        assert "ft-MODEL_UNSURE" in cls(what) and "ft-MODEL_UNSURE" in cls(charge)
        for f in ("as_written", "counted"):
            td = tr.locator(f'td[data-field="{f}"]')
            assert "ft-MODEL_UNSURE" not in cls(td) and "Unsure" not in td.inner_text()
        # task 40g: the issue is in the section of that number (titled with the value read), with the fields and the model's note
        n = next(x["n"] for x in server.app.claim(S1_LATER, False)["sections"] if x["key"] == row["id"])
        issue = p.pg.locator(f'.iss[data-issue="{n}"]').inner_text()
        assert "What it is" in issue and "Charge" in issue and "synthetic note" in issue and row["read_text"] in issue
        assert "Model unsure" in issue
        assert what.locator("a.fn").get_attribute("data-fn") == str(n) and what.locator("a.fn").inner_text() == "!"
        # a doubt about the value itself marks the first cell only; task 40g: that cell shows the value read
        c.flags[-1]["targets"] = [{"number_id": row["id"], "point": "value", "scope": None}]
        p.pg.reload()
        p.pg.wait_for_selector(".cl3 .lgc")
        tr = p.pg.locator(f'.rdc table.rt tr.jr[data-nid="{row["id"]}"]')
        marked = [td.get_attribute("data-field") for td in tr.locator("td.flag.ft-MODEL_UNSURE").all()]
        assert marked == ["as_written"] and tr.locator('td[data-field="as_written"] .src').inner_text().split("\n")[0].strip() == row["read_text"]
        _no_errors(p)
    finally:
        c.flags.pop()
