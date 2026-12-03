"""Task 40 part 2: the rebuilt shipment ledger in a real browser (headless Chromium through Playwright, synthetic run
database; skipped like tests/test_ui_browser.py when Playwright or Chromium is missing). Real clicks and key presses.

Task 40c: the claim page has one layout (reference | ledger | decision); the `lay` parameter of these tests is kept
with its one value so the test ids stay comparable. Covered: an amount changed by double-click (Enter, the
check button, Esc, a click elsewhere, a refused value), the Original amount, Take out and Restore, Confirm / Dismiss /
Undo on a suggestion row, the linkage between the ledger and the reading table both ways (saved edits and the unsaved
draft), the change log with before and after, one colour per flag type in five places, the Shipments export and the
ledger export against the page, and no horizontal page scroll at 1512 and 1280."""

from __future__ import annotations

import pytest

from test_ui_browser import Page, Server, _enc, browser  # noqa: F401  (fixtures)
from test_t38_ui_browser import _download  # noqa: E402
from test_t40_ledger_ui import build_run, t40_switches  # noqa: F401  (the task-40 roll-up switches, every test)

from freight_lineitems.review_data import TERMS  # noqa: E402

LAYOUTS = ("A",)                       # task 40c: one layout
S1, S1_FIRST, S1_LATER = "SYNTM.00100001", "syn#r001", "syn#r002"     # two claims, one suggestion
L1, L2 = "syn#r001:#3", "syn#r002:#1"                                 # their ledger lines (300.00 and 1,450.00)
N2 = "#1"                                                             # number id of the later claim's amount


@pytest.fixture(scope="module")
def run_path(tmp_path_factory):
    return build_run(tmp_path_factory.mktemp("t40ui") / "run.sqlite")


@pytest.fixture
def server(run_path, tmp_path):
    s = Server(run_path, tmp_path / "review.sqlite")
    yield s
    s.close()


@pytest.fixture
def page(browser, server):  # noqa: F811
    p = Page(browser, server.base, downloads=True)
    yield p
    p.close()


def _unlock(p: Page):
    p.pg.locator("button.arbb").nth(1).click()
    p.pg.wait_for_selector(".lgc .lks:has-text('Unlocked')")


def _open(p: Page, did: str, lay: str, unlock: bool = True):
    p.open(f"#/claim/{_enc(did)}")
    p.pg.wait_for_selector(".cl3 section.mid .lgc")
    if unlock:                             # task 40e: everything of the claim is locked until Make changes
        _unlock(p)
    return p


def _amt(p: Page, key: str):
    return p.pg.locator(f'.lgc [data-amt="{key}"]')


def _shown(p: Page, key: str) -> str:
    """The amount a ledger cell shows (without the struck parser amount beside it)."""
    return p.pg.evaluate("(k) => [...document.querySelectorAll('.lgc [data-amt], .lgc [data-amtro]')].find(e => (e.dataset.amt || e.dataset.amtro) === k)"
                         ".firstChild.textContent.trim()", key)


def _total(p: Page) -> str:
    return p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()


def _calc(p: Page) -> str:
    # task 40c: the one line of the decision column that names the total (the three calculation tiles are gone)
    return p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()


def _wait_total(p: Page, value: str):
    p.pg.wait_for_function("(v) => { const e = document.querySelector('.lgc [data-row=\"TOTAL\"] .bal');"
                           " return e && e.innerText === v; }", arg=value)


def _edit(p: Page, key: str, text: str, how: str = "Enter"):
    _amt(p, key).dblclick()
    box = p.pg.locator(".lgc .ain")
    box.fill(text)
    if how == "Enter":
        box.press("Enter")
    else:
        p.pg.get_by_role("button", name="Save the amount").click()


def _saved(server) -> tuple:
    return len(server.app.store.log()), server.app.store.states(), server.app.store.shipment_states()


def _no_errors(p: Page, allow_400: int = 0):
    bad = [e for e in p.errors if "http 400" not in e and "status of 400" not in e]
    assert bad == [] and sum("http 400" in e for e in p.errors) == allow_400, p.errors


# ------------------------------------------------------------------ an amount
@pytest.mark.parametrize("lay", LAYOUTS)
def test_double_click_an_amount_type_and_enter_saves_it_everywhere(page, server, lay):
    p = _open(page, S1_LATER, lay)
    assert (_shown(p, L2), _total(p), _calc(p)) == ("1,450.00", "1,850.00", "1,850.00")
    _amt(p, L2).dblclick()
    box = p.pg.locator(".lgc .ain")
    assert box.input_value() == "1450.00"                          # the current value, selected
    assert p.pg.evaluate("(() => { const i = document.querySelector('.lgc .ain');"
                         " return document.activeElement === i && i.selectionStart === 0 && i.selectionEnd === i.value.length; })()")
    box.fill("1,400")
    box.press("Enter")
    _wait_total(p, "1,800.00")
    assert _shown(p, L2) == "1,400.00" and _calc(p) == "1,800.00"   # the total and the calculation block
    cell = _amt(p, L2)
    assert "chg" in cell.get_attribute("class")                      # the blue "changed" style
    was = cell.locator("s.was")
    assert was.inner_text() == "1,450.00"                            # the parser's value struck through beside it
    assert p.pg.evaluate("getComputedStyle(document.querySelector('.lgc s.was')).textDecorationLine") == "line-through"
    assert p.pg.evaluate("getComputedStyle(document.querySelector('.lgc .amt.chg')).backgroundColor") == "rgb(230, 240, 251)"
    # linkage: the reading table row, the status badges and the arbitration card follow the same state
    # (task 40c: the amount itself is shown in the ledger only; the reading says it was changed and what the parser read)
    note = p.pg.locator(f'tr.jn[data-note="{N2}"] .nt-blue, .jr[data-nid="{N2}"] .nt-blue').inner_text()   # under the number (a table row when locked)
    assert note.startswith("Changed by reviewer.") and "Parser read: 1,450.00" in note
    assert "1,400.00" not in p.pg.locator(f'.jr[data-nid="{N2}"]').inner_text()
    assert p.pg.locator("h1 + .bd").inner_text() == "Changed"
    assert p.pg.locator(f'.lgc .lc[data-claim="{S1_LATER}"] .bd').inner_text() == "Changed"
    assert p.pg.locator(".arbb.brn strong").inner_text() == "Save changes"      # task 40e: still unlocked; the ledger change is saved
    assert "Changed by reviewer" in p.pg.locator(".bd.rst-CORRECTED").inner_text()
    assert server.app.store.claim_state(S1_LATER)["correction"] == {"rows": {N2: {"value": "1400"}}}
    # the visible check button saves too; the keyboard opens the box (Enter and F2 on the focused amount)
    _amt(p, L2).focus()
    p.pg.keyboard.press("Enter")
    p.pg.locator(".lgc .ain").fill("1,410.5")
    p.pg.get_by_role("button", name="Save the amount").click()
    _wait_total(p, "1,810.50")
    assert _shown(p, L2) == "1,410.50"
    _amt(p, L2).focus()
    p.pg.keyboard.press("F2")
    assert p.pg.locator(".lgc .ain").input_value() == "1410.5"
    p.pg.keyboard.press("Escape")
    _no_errors(p)


@pytest.mark.parametrize("lay", LAYOUTS)
def test_esc_the_cross_and_a_click_elsewhere_cancel_and_save_nothing(page, server, lay):
    p = _open(page, S1_LATER, lay)
    before = _saved(server)
    for leave in ("Escape", "cross", "elsewhere"):
        _amt(p, L2).dblclick()
        p.pg.locator(".lgc .ain").fill("9")
        if leave == "Escape":
            p.pg.keyboard.press("Escape")
        elif leave == "cross":
            p.pg.get_by_role("button", name="Cancel").click()
        else:
            p.pg.locator("main h1").click()
        p.pg.wait_for_selector(".lgc .ain", state="detached")
        assert _shown(p, L2) == "1,450.00" and _total(p) == "1,850.00"
    # Enter without a change closes the box and saves nothing
    _amt(p, L2).dblclick()
    p.pg.locator(".lgc .ain").press("Enter")
    p.pg.wait_for_selector(".lgc .ain", state="detached")
    assert _saved(server) == before
    _no_errors(p)


@pytest.mark.parametrize("lay", LAYOUTS)
@pytest.mark.parametrize("typed,word", [("12,50", "not a valid amount"), ("1e3", "not a valid amount"),
                                        ("-5", "0 or more"), ("12.345", "not a valid amount")])
def test_an_invalid_value_shows_the_error_next_to_the_box_and_saves_nothing(page, server, lay, typed, word):
    p = _open(page, S1_LATER, lay)
    before = _saved(server)
    _edit(p, L2, typed)
    p.pg.wait_for_function("() => document.querySelector('.lgc .aerr') && document.querySelector('.lgc .aerr').textContent")
    assert word in p.pg.locator(".lgc .aerr").inner_text()
    assert p.pg.locator(".lgc .ain").input_value() == typed            # the box stays open with what was typed
    assert _saved(server) == before and _total(p) == "1,850.00"
    # the same for Original
    p.pg.keyboard.press("Escape")
    _edit(p, "ORIGINAL", typed)
    p.pg.wait_for_function("() => document.querySelector('.lgc .aerr') && document.querySelector('.lgc .aerr').textContent")
    assert word in p.pg.locator(".lgc .aerr").inner_text() and _saved(server) == before
    _no_errors(p, allow_400=2)


@pytest.mark.parametrize("lay", LAYOUTS)
def test_double_click_original_changes_every_balance_and_reset_puts_it_back(page, server, lay):
    p = _open(page, S1_LATER, lay)
    assert _shown(p, "ORIGINAL") == "100.00"
    _edit(p, "ORIGINAL", "250")
    _wait_total(p, "2,000.00")
    assert _shown(p, "ORIGINAL") == "250.00" and _calc(p) == "2,000.00"
    assert _amt(p, "ORIGINAL").locator("s.was").inner_text() == "100.00"
    assert p.pg.locator('.lgc [data-row="LINE"] .bal').all_inner_texts() == ["550.00", "2,000.00"]
    assert server.app.store.states() == {}                             # no claim's status changes
    assert p.pg.locator("h1 + .bd").inner_text() in ("Opened, no decision", "Not reviewed")
    p.pg.locator('.lgc [data-row="ORIGINAL"]').get_by_role("button", name="Reset").click()
    _wait_total(p, "1,850.00")
    assert _shown(p, "ORIGINAL") == "100.00" and _amt(p, "ORIGINAL").locator("s.was").count() == 0
    _no_errors(p)


# ------------------------------------------------------------------ take out, restore
@pytest.mark.parametrize("lay", LAYOUTS)
def test_take_out_keeps_the_line_struck_in_place_and_restore_puts_it_back(page, server, lay):
    p = _open(page, S1_LATER, lay)
    row = p.pg.locator(f'.lgc [data-line="{L2}"]')
    n_rows = p.pg.locator('.lgc [data-row="LINE"]').count()
    row.get_by_role("button", name="Take out").click()
    _wait_total(p, "400.00")
    row = p.pg.locator(f'.lgc [data-line="{L2}"]')
    assert p.pg.locator('.lgc [data-row="LINE"]').count() == n_rows                      # still in place
    assert "out" in row.get_attribute("class") and row.locator(".st").inner_text() == "Not in the total"
    assert row.locator(".amt").inner_text() == "1,450.00" and row.locator(".bal").inner_text() == ""
    assert p.pg.evaluate("(l) => getComputedStyle([...document.querySelectorAll('.lgc [data-line]')]"
                         ".find(e => e.dataset.line === l).querySelector('.amt')).textDecorationLine", L2) == "line-through"
    assert row.get_by_role("button", name="Take out").count() == 0 and _calc(p) == "400.00"
    # the reading table shows the same state: Context, taken out by the reviewer
    jr = p.pg.locator(f'.jr[data-nid="{N2}"]')
    assert "Context" in jr.inner_text() and "Taken out of the total by the reviewer" in jr.inner_text()
    assert p.pg.locator("h1 + .bd").inner_text() == "Changed"
    row.get_by_role("button", name="Restore").click()
    _wait_total(p, "1,850.00")
    row = p.pg.locator(f'.lgc [data-line="{L2}"]')
    assert "out" not in row.get_attribute("class") and row.locator(".bal").inner_text() == "1,850.00"
    assert p.pg.locator("h1 + .bd").inner_text() != "Changed"        # nothing left of the correction: no decision
    assert server.app.store.claim_state(S1_LATER)["status"] is None
    _no_errors(p)


# ------------------------------------------------------------------ suggestions
@pytest.mark.parametrize("lay", LAYOUTS)
def test_confirm_dismiss_and_undo_on_a_suggestion_row(page, server, lay):
    p = _open(page, S1_LATER, lay)
    # task 40g: the ledger has no suggestion row; the suggestion is one item of the issues on the right, in the
    # section of its amount, with its explanation and its buttons; the ledger line of that amount carries one mark
    assert p.pg.locator(".lgc .ls, .lgc [data-row=SUGGESTION]").count() == 0
    assert "Suggested" not in p.pg.locator(".lgc table.lg").inner_text()
    sug = p.pg.locator(".iss .isg")
    assert sug.count() == 1 and sug.get_attribute("data-state") == "OPEN"
    issue = p.pg.locator(".iss", has=p.pg.locator(".isg"))
    text = issue.inner_text()
    assert "Claim 2 names a charge that claim 1 already posted" in text and "It is counted in the total." in text
    assert "press Confirm to take out the earlier 300.00" in text and "Press Dismiss if it is not an update" in text
    assert sug.get_by_role("button").count() == 2 and p.pg.locator(".lgc").get_by_role("button", name="Confirm").count() == 0
    assert p.pg.locator(f'.lgc [data-line="{L2}"] a.fn').get_attribute("data-fn") == issue.get_attribute("data-issue")
    assert _total(p) == "1,850.00"                                       # not in the total
    p.pg.locator(".iss").get_by_role("button", name="Confirm").click()
    p.pg.wait_for_selector('.iss .isg[data-state="CONFIRMED"]')
    assert _total(p) == "1,550.00" == _calc(p)
    first = p.pg.locator(f'.lgc [data-line="{L1}"]')
    # task 40e: the line the confirmation took out belongs to the other claim: struck through, read only on this page
    assert "out" in first.get_attribute("class") and first.get_by_role("button").count() == 0
    assert "Not in the total" in first.inner_text()
    assert p.pg.locator(f'.lgc .lc[data-claim="{S1_FIRST}"] .bd').inner_text() == "Changed"
    sug = p.pg.locator(".iss .isg")
    assert "Confirmed by reviewer" in sug.inner_text() and p.pg.locator(".iss").get_by_role("button", name="Confirm").count() == 0
    p.pg.locator(".iss").get_by_role("button", name="Undo").click()
    p.pg.wait_for_selector('.iss .isg[data-state="OPEN"]')
    assert _total(p) == "1,850.00" and "out" not in p.pg.locator(f'.lgc [data-line="{L1}"]').get_attribute("class")
    p.pg.locator(".iss").get_by_role("button", name="Dismiss").click()
    p.pg.wait_for_selector('.iss .isg[data-state="DISMISSED"]')
    assert _total(p) == "1,850.00" and "Dismissed by reviewer" in p.pg.locator(".iss .isg").inner_text()
    assert all(x["status"] is None for x in server.app.store.states().values())   # dismissing changes no status
    p.pg.locator(".iss").get_by_role("button", name="Undo").click()
    p.pg.wait_for_selector('.iss .isg[data-state="OPEN"]')
    assert p.pg.locator(".iss").get_by_role("button", name="Confirm").count() == 1
    _no_errors(p)


# ------------------------------------------------------------------ linkage both ways
@pytest.mark.parametrize("lay", LAYOUTS)
def test_selection_links_the_ledger_the_reading_table_and_the_text(page, server, lay):
    p = _open(page, S1_LATER, lay)
    p.pg.locator(f'.lgc [data-line="{L2}"] .ln').click()
    assert "sel" in p.pg.locator(f'.jr[data-nid="{N2}"]').get_attribute("class")
    assert p.pg.locator(".rdc .jr.sel").count() == 1                    # (task 40f: the text is no longer highlighted)
    assert p.pg.locator(f'.jr[data-nid="{N2}"] .src').get_attribute("aria-pressed") == "true"
    p.pg.locator(f'.jr[data-nid="{N2}"] .src').click()                 # off again, from the reading table
    assert "sel" not in p.pg.locator(f'.lgc [data-line="{L2}"]').get_attribute("class")
    p.pg.locator(f'.jr[data-nid="{N2}"] .src').click()
    assert "sel" in p.pg.locator(f'.lgc [data-line="{L2}"]').get_attribute("class")
    assert p.pg.locator(".rdc .jr.sel").count() == 1                    # (task 40f: the text is no longer highlighted)
    # the rows of the claim being reviewed are shaded; the other claim's are not
    assert "mine" in p.pg.locator(f'.lgc [data-line="{L2}"]').get_attribute("class")
    assert "mine" not in p.pg.locator(f'.lgc [data-line="{L1}"]').get_attribute("class")
    _no_errors(p)


@pytest.mark.parametrize("lay", LAYOUTS)
def test_an_edit_in_the_unlocked_reading_changes_the_ledger_before_saving_and_back(page, server, lay):
    """Task 40e. Unlocked: a change of the reading is shown in the ledger at once and is saved by Save changes; a
    change in the ledger is saved at once and first saves what the reading had pending, so nothing is lost; a line of
    another claim cannot be changed on this page; Discard drops only what is not saved."""
    p = _open(page, S1_LATER, lay)                                   # Make changes pressed
    p.pg.wait_for_selector(".jr input.fi")
    before = _saved(server)
    # reading -> ledger: the pending change is shown in the ledger and the New total, nothing saved
    box = p.pg.locator(f'.jr[data-nid="{N2}"] input.fi')
    box.fill("1000")
    box.press("Tab")
    _wait_total(p, "1,400.00")
    assert _shown(p, L2) == "1,000.00" and _calc(p) == "1,400.00"
    assert _amt(p, L2).locator("s.was").inner_text() == "1,450.00"
    assert _saved(server) == before
    # Discard drops it: the ledger is back to the parser's amount, the claim has no decision
    p.pg.get_by_role("button", name="Discard changes and lock").click()
    _wait_total(p, "1,850.00")
    assert _shown(p, L2) == "1,450.00" and server.app.store.claim_state(S1_LATER)["status"] is None
    assert p.pg.locator(".lgc .lks").inner_text() == "Locked"
    # unlocked again: a pending reading change, then a ledger change: both are saved, in two records, none lost
    _unlock(p)
    p.pg.wait_for_selector(".jr input.fi")
    box = p.pg.locator(f'.jr[data-nid="{N2}"] input.fi')
    box.fill("1000")
    box.press("Tab")
    _wait_total(p, "1,400.00")
    n0 = len(server.app.store.log())
    _edit(p, L2, "900")
    _wait_total(p, "1,300.00")
    st = server.app.store.claim_state(S1_LATER)
    assert st["status"] == "CORRECTED" and st["correction"] == {"rows": {N2: {"value": "900"}}}
    new = [e["action"] for e in server.app.store.log()[n0:]]
    assert new == ["CORRECTED", "LEDGER_AMOUNT_CHANGED"]                # the pending change first, then the ledger change
    assert p.pg.locator(f'.jr[data-nid="{N2}"] input.fi').input_value() == "900"   # the reading follows the ledger
    # the other claim's line is read only here: no box opens, no button
    other = p.pg.locator(f'.lgc [data-line="{L1}"]')
    other.locator(".amt").dblclick()
    assert p.pg.locator(".lgc .ain").count() == 0 and other.get_by_role("button").count() == 0
    assert server.app.store.claim_state(S1_FIRST)["status"] is None
    # Save changes records a change of the reading; the claim shows Changed by you after locking
    box = p.pg.locator(f'.jr[data-nid="{N2}"] input.fi')
    box.fill("1200")
    box.press("Tab")
    _wait_total(p, "1,600.00")
    p.pg.locator("button.arbb", has_text="Save changes").click()
    p.pg.wait_for_selector(".arbb.brn:has-text('Changed by you')")
    assert server.app.store.claim_state(S1_LATER)["correction"] == {"rows": {N2: {"value": "1200"}}}
    assert _total(p) == "1,600.00" and _shown(p, L2) == "1,200.00"
    _no_errors(p)


# ------------------------------------------------------------------ the change log
@pytest.mark.parametrize("lay", LAYOUTS)
def test_the_change_log_lists_each_action_with_before_and_after(page, server, lay):
    p = _open(page, S1_LATER, lay)
    _edit(p, L2, "1,400")
    _wait_total(p, "1,800.00")
    p.pg.locator(f'.lgc [data-line="{L2}"]').get_by_role("button", name="Take out").click()
    _wait_total(p, "400.00")
    p.pg.locator(f'.lgc [data-line="{L2}"]').get_by_role("button", name="Restore").click()
    _wait_total(p, "1,800.00")
    _edit(p, "ORIGINAL", "120")
    _wait_total(p, "1,820.00")
    p.pg.locator(".iss").get_by_role("button", name="Confirm").click()
    p.pg.wait_for_selector('.iss .isg[data-state="CONFIRMED"]')
    p.pg.locator(".lgc details.lchd summary").click()                    # task 40f: the list of changes is folded
    rows = p.pg.evaluate("""[...document.querySelectorAll('.lgc .lch')].filter(e => e.dataset.action !== 'OPENED').map(e =>
        [e.dataset.action, e.querySelector('strong').innerText, (e.querySelector('.bf') || {}).innerText || '',
         (e.querySelector('.af') || {}).innerText || '', e.innerText])""")
    la = TERMS["log_action"]
    assert [(r[0], r[1], r[2], r[3]) for r in rows] == [                  # newest first
        ("SUGGESTION_CONFIRMED", la["SUGGESTION_CONFIRMED"], "Suggested", "Confirmed by reviewer"),
        ("ORIGINAL_CHANGED", la["ORIGINAL_CHANGED"], "100.00", "120.00"),
        ("LEDGER_LINE_RESTORED", la["LEDGER_LINE_RESTORED"], "Not in the total", "In the total"),
        ("LEDGER_LINE_REMOVED", la["LEDGER_LINE_REMOVED"], "In the total", "Not in the total"),
        ("LEDGER_AMOUNT_CHANGED", la["LEDGER_AMOUNT_CHANGED"], "1,450.00", "1,400.00"),
        ("MAKE_CHANGES", la["MAKE_CHANGES"], "", "")]                       # task 40e: the choice itself is recorded
    assert all("Tester" in r[4] for r in rows)                            # who (the name kept in the browser), and when
    assert "New total 1,850.00 to 1,800.00" in rows[-2][4] and "New total 1,820.00 to 1,520.00" in rows[0][4]
    assert TERMS["ledger"]["status_rule"] in p.pg.locator(".lgc .lfoot .q").get_attribute("aria-label")   # task 40f: behind the i mark
    assert p.pg.locator(".lgc .totals-note").inner_text() == TERMS["proposal"]["totals_note"]
    _no_errors(p)


# ------------------------------------------------------------------ one colour per flag type
def _rgb(hex_: str) -> str:
    return "rgb({}, {}, {})".format(*(int(hex_[i:i + 2], 16) for i in (1, 3, 5)))


COLOUR_JS = """(sel) => { const e = document.querySelector(sel); if (!e) return null; const c = getComputedStyle(e);
  return [c.backgroundColor, c.borderLeftColor, e.innerText.trim().length > 0]; }"""



@pytest.mark.parametrize("lay", LAYOUTS)
def test_the_colour_of_a_flag_type_is_the_same_in_five_places(page, server, lay):
    """One colour per flag type wherever it is shown. Task 40f: on the claim page that is the right column only (the
    issue and the cell of the parse table it points at); the ledger and the reference have no flag colour at all."""
    p = page
    t = "TWO_READINGS"
    want = TERMS["flag_types"][t]["color"]
    p.open("#/claims")
    for sel in (f"button.chip.ft-{t}", f"table.t td .bd.ft-{t}"):
        assert TERMS["flag_types"][t]["label"] in p.pg.locator(sel).first.inner_text()
    seen = {"chip": p.pg.evaluate(COLOUR_JS, f"button.chip.ft-{t}"),
            "column": p.pg.evaluate(COLOUR_JS, f"table.t td .bd.ft-{t}")}
    _open(p, S1_LATER, lay, unlock=False)
    seen |= {"issue": p.pg.evaluate(COLOUR_JS, f".iss li.ft-{t}")}
    cell = p.pg.evaluate("(c) => { const e = document.querySelector('table.rt td.flag.' + c); return e ? getComputedStyle(e).backgroundColor : null; }", f"ft-{t}")
    assert all(seen.values()), seen
    assert {tuple(v[:2]) for v in seen.values()} == {(_rgb(want["bg"]), _rgb(want["border"]))}, seen
    assert all(v[2] for v in seen.values()) and cell == _rgb(want["bg"])   # never colour alone; the marked cell has the same colour
    assert TERMS["flag_types"][t]["label"] in p.pg.locator(f".iss li.ft-{t}").first.inner_text()
    # the ledger and the reference: no flag colour, no label, no explanation
    assert p.pg.locator(".lgc .ft, .lgc .fm, .lgc .bd.ft, section.lp .ft").count() == 0
    plain = p.pg.evaluate("[...document.querySelectorAll('.lgc table.lg td')].map(e => getComputedStyle(e).backgroundColor)")
    assert _rgb(want["bg"]) not in plain and _rgb(TERMS["flag_types"]["NO_READING"]["color"]["bg"]) not in plain
    _no_errors(p)


# ------------------------------------------------------------------ exports equal the page
LEDGER_JS = """[...document.querySelectorAll('.lgc [data-row], .lgc .lc')].map(e => {
  const amt = e.querySelector('.amt') || e.querySelector('.sa') || e.querySelector(':scope > .num:not(.bal)');
  const kind = e.dataset.row || 'CLAIM';
  return [kind, amt && amt.firstChild ? amt.firstChild.textContent.trim() : '',
          (e.querySelector('.bal') || {}).innerText || ''];
})"""


@pytest.mark.parametrize("lay", LAYOUTS)
def test_the_shipments_export_and_the_ledger_export_equal_the_page_after_the_edits(page, server, lay):
    p = _open(page, S1_LATER, lay)
    _edit(p, L2, "1,400")
    _wait_total(p, "1,800.00")
    _edit(p, "ORIGINAL", "120")
    _wait_total(p, "1,820.00")
    p.pg.locator(".iss").get_by_role("button", name="Confirm").click()
    p.pg.wait_for_selector('.iss .isg[data-state="CONFIRMED"]')
    assert _total(p) == "1,520.00"
    shown = p.pg.evaluate(LEDGER_JS)
    rows = _download(p, "Export shipment ledger (.xlsx)")
    kind = {"Original amount": "ORIGINAL", "Claim": "CLAIM", "Line": "LINE", "Void": "VOID", "Suggestion": "SUGGESTION",
            "New total": "TOTAL"}
    # the same rows, in order; task 40g: the page's ledger has no suggestion row (the suggestion is in the issues on
    # the right), the export keeps it
    assert [[kind[r["Row"]], r["Amount"], r["Balance"]] for r in rows if r["Row"] != "Suggestion"] == shown
    assert [[r["Amount"], r["Status"]] for r in rows if r["Row"] == "Suggestion"] == [["-300.00", "Confirmed by reviewer"]]
    assert p.pg.locator('.iss .isg[data-state="CONFIRMED"]').count() == 1 and "300.00" in p.pg.locator(".iss", has=p.pg.locator(".isg")).inner_text()
    assert [r["#"] for r in rows] == [str(k + 1) for k in range(len(rows))]
    assert [r["In the total"] for r in rows] == ["Yes", "", "No", "", "Yes", "No", ""]
    assert rows[-1]["Balance"] == "1,520.00" and rows[0]["Parser amount"] == "100.00" and rows[4]["Parser amount"] == "1,450.00"
    assert rows[2]["Status"] == "Not in the total" and rows[5]["Status"] == "Confirmed by reviewer"
    # the Shipments list and its export
    p.open("#/shipments")
    out = {r["Shipment"]: r for r in _download(p, "Export to Excel")}
    assert (out[S1]["Original"], out[S1]["Change"], out[S1]["New total"]) == ("120.00", "1,400.00", "1,520.00")
    p.pg.locator('input[aria-label="Filter Shipment"]').fill(S1)
    p.pg.wait_for_function("() => document.querySelectorAll('table.t tbody tr').length === 1")
    cells = p.table_rows()[0]
    heads = [h.split(" (")[0] for h in p.heads()]
    assert (cells[heads.index("Original")], cells[heads.index("Change")], cells[heads.index("New total")]) == \
        ("120.00", "1,400.00", "1,520.00")
    p.open(f"#/shipment/{S1}")
    tiles = p.pg.locator(".tile strong").all_inner_texts()
    assert (tiles[1], tiles[2], tiles[3]) == ("120.00", "1,400.00", "1,520.00")
    _no_errors(p)


# ------------------------------------------------------------------ layout
@pytest.mark.parametrize("lay", LAYOUTS)
@pytest.mark.parametrize("width", (1512, 1280))
def test_no_horizontal_page_scroll_and_no_overlap(browser, server, lay, width):  # noqa: F811
    p = Page(browser, server.base, width)
    try:
        for did in (S1_LATER, server.app.data.shipments["SYNTM.00100099"].claim_ids[-1]):
            _open(p, did, lay)
            for state in ("locked", "unlocked", "amount box open"):
                if state == "unlocked":
                    p.pg.locator("button.arbb").nth(1).click()
                    p.pg.wait_for_selector(".jr input.fi")
                if state == "amount box open":
                    p.pg.locator(".lgc .amt[data-amt]").nth(1).dblclick()
                    p.pg.wait_for_selector(".lgc .ain")
                m = p.pg.evaluate("""(() => {
                  const box = (s) => { const e = document.querySelector(s); return e ? e.getBoundingClientRect() : null; };
                  const inside = [...document.querySelectorAll('.lgc .lr, .lgc .ls, .lgc .lc, .lgc .aed')].every(e => {
                    const r = e.getBoundingClientRect(), c = e.closest('.lgc').getBoundingClientRect();
                    return r.left >= c.left - 1 && r.right <= c.right + 1; });
                  const amounts = [...document.querySelectorAll('.lgc .lr > .num, .lgc .amt')].every(e => e.scrollWidth <= e.clientWidth + 1);
                  return { wide: document.documentElement.scrollWidth - innerWidth, lgc: box('.lgc'), rp: box('section.rp'),
                           lp: box('section.lp'), mid: box('section.mid'), inside, amounts }; })()""")
                assert m["wide"] <= 0, (lay, width, state, m["wide"])            # no horizontal page scroll
                assert m["inside"] and m["amounts"], (lay, width, state)          # nothing sticks out of the ledger card
                cols = [m["lp"], m["mid"], m["rp"]]
                assert all(c for c in cols)
                for a, b in zip(cols, cols[1:]):                                  # the columns stand side by side
                    assert a["right"] <= b["left"] + 1, (lay, width, state)
                assert cols[-1]["right"] <= width
                assert m["mid"]["left"] <= m["lgc"]["left"] and m["lgc"]["right"] <= m["mid"]["right"] + 1
                # task 40c: the reference is the narrowest column, the decision the widest
                w = [c["right"] - c["left"] for c in cols]
                assert w[0] < w[1] < w[2], (width, w)
            p.pg.keyboard.press("Escape")
        assert p.errors == []
    finally:
        p.close()


@pytest.mark.parametrize("lay", LAYOUTS)
def test_below_1100_the_columns_stack(browser, server, lay):  # noqa: F811
    p = Page(browser, server.base, 1000)
    try:
        _open(p, S1_LATER, lay)
        tops = p.pg.evaluate("['section.lp', '.lgc', 'section.rp'].map(s => document.querySelector(s).getBoundingClientRect().top)")
        assert tops[0] < tops[1] < tops[2]
        assert p.pg.evaluate("document.querySelector('section.rp').getBoundingClientRect().left") < 60
        assert p.errors == []
    finally:
        p.close()


def test_one_layout_no_switch_and_each_region_does_one_thing(page, server):  # (opened locked, see _open below)
    """Task 40c: no Layout button; reference | ledger | decision. The removed parts are gone (other claims of the
    shipment, the processing block, the three calculation tiles); an amount is shown in the ledger only; the
    decision column has one line that names the total, equal to the ledger's New total."""
    p = _open(page, S1_LATER, "A", unlock=False)
    assert p.pg.locator("#layout").count() == 0 and p.pg.locator(".cl3").count() == 1 and p.pg.locator(".split").count() == 0
    assert p.pg.locator("button.hd").count() == 2
    assert [p.pg.locator(f"#nav button").nth(k).inner_text().split(" ·")[0] for k in range(5)] == \
        ["Shipments", "Claims", "Carriers", "Orders", "Review"]
    assert p.pg.locator("#defs").count() == 1 and p.pg.locator("#find").count() == 1 and p.pg.locator("#dict").count() == 1
    text = p.pg.locator("#app").inner_text()
    for gone in ("Other claims on this shipment", "Proposed processing from this claim", "Processing from this claim",
                 "Calculated from the reading above", "Read in this claim"):
        assert gone not in text, gone
    assert p.pg.locator(".calc3").count() == 0 and p.pg.locator(".pb").count() == 0
    # the other claim is reached from the ledger
    assert p.pg.locator(f'.lgc a[href="#/claim/{_enc(S1_FIRST)}"]').count() == 1
    # no amount of a posted line in the decision column: its place is the ledger
    for r in server.app.claim(S1_LATER, False)["rows"]:
        if r["handling"] == "PROCESSED":
            shown = p.pg.locator(f'.jr[data-nid="{r["id"]}"]').evaluate(
                "e => { const c = e.cloneNode(true); c.querySelector('.src').remove(); return c.innerText; }")   # all but the words of the carrier
            assert r["value_text"] not in shown
    assert p.pg.locator(".sum1").count() == 0 and "This claim adds" not in text      # task 40f: that line repeated the ledger
    # the reading is locked until "Make changes"
    assert p.pg.locator(".rdc input, .rdc select").count() == 0
    p.pg.locator("button.arbb", has_text="Make changes").click()
    p.pg.wait_for_selector(".jr input.fi")
    assert p.pg.locator(".rdc select").count() >= 2
    _no_errors(p)



def _marks_wanted(v, did, lines):
    """One mark per place: on the ledger line of a number that has a section, and one on the claim's heading for the
    sections that have no line of their own."""
    on_line = [x for x in v["sections"] if f"{did}:{x['key']}" in lines]
    return len(on_line) + (1 if len(on_line) < len(v["sections"]) else 0)


def test_the_issues_of_a_claim_are_grouped_by_place_and_each_ledger_mark_leads_to_its_section(page, server):
    """Task 40g (was 40f: one numbered issue per flag): one section per place (a number, titled with the value read,
    or the claim), its issues as dots, no number per issue; the ledger shows one small mark per place; a mark of
    another claim opens that claim at the section; a mark of this claim shows it here."""
    p = _open(page, S1_LATER, "A", unlock=False)
    v = server.app.claim(S1_LATER, False)
    secs = v["sections"]
    assert secs and [x["n"] for x in secs] == list(range(1, len(secs) + 1))
    assert len({x["key"] for x in secs}) == len(secs)                     # a place has one section
    blocks = p.pg.locator(".rdc .iss")
    assert [blocks.nth(k).get_attribute("data-issue") for k in range(blocks.count())] == [str(x["n"]) for x in secs]
    rows = {r["id"]: r for r in v["rows"]}
    for k, x in enumerate(secs):
        text = blocks.nth(k).inner_text()
        assert blocks.nth(k).locator(".ititle").inner_text() == x["title"]
        assert x["title"] == (rows[x["key"]]["read_text"] if x["key"] in rows else TERMS["issues"]["this_claim"])   # where: the value read
        assert blocks.nth(k).locator("li").count() == len(x["items"]) >= 1
        for it in x["items"]:
            assert it["text"] in text and it["label"] in text             # what it is, and the type as words
        assert len({it["text"] for it in x["items"]}) == len(x["items"])  # each thing said once
        assert blocks.nth(k).locator(".inum").count() == 0                # no number per issue
    said = p.pg.locator(".rdc .issl").inner_text()
    for word in ("space-merged", "rules cannot tell", "Nothing is voided"):   # words of the mechanism
        assert word not in said
    assert {it["type"] for x in secs for it in x["items"]} <= {x["type"] for x in v["issues"]}
    # the ledger: one mark per place of this claim; no sentence of an issue anywhere in the ledger
    lines = {r.get_attribute("data-line") for r in p.pg.locator(".lgc [data-row=LINE]").all()}
    mine = p.pg.locator(f'.lgc .lc[data-claim="{S1_LATER}"] a.fn, .lgc .lr[data-line^="{S1_LATER}:"] a.fn')
    fns = [mine.nth(k).get_attribute("data-fn") for k in range(mine.count())]
    assert len(fns) == _marks_wanted(v, S1_LATER, lines) >= 1 and len(set(fns)) == len(fns)
    assert set(fns) <= {str(x["n"]) for x in secs} and {mine.nth(k).inner_text() for k in range(mine.count())} == {"!"}
    for x in secs:
        if f"{S1_LATER}:{x['key']}" in lines:
            assert p.pg.locator(f'.lgc [data-line="{S1_LATER}:{x["key"]}"] a.fn').get_attribute("data-fn") == str(x["n"])
    ledger = p.pg.locator(".lgc table.lg").inner_text()
    assert not any(it["text"] in ledger for x in secs for it in x["items"])
    assert not any(x["reason"] and x["reason"] in ledger for x in v["issues"])
    # every mark leads to its section: of this claim here, of another claim on that claim's page
    for k in range(mine.count()):
        mine.nth(k).click()
        assert "hit" in p.pg.locator(f'.iss[data-issue="{fns[k]}"]').get_attribute("class")
        assert p.pg.locator(".iss.hit").count() == 1
    vo = server.app.claim(S1_FIRST, False)
    notes = p.pg.locator(f'.lgc .lc[data-claim="{S1_FIRST}"] a.fn, .lgc .lr[data-line^="{S1_FIRST}:"] a.fn')
    assert notes.count() == _marks_wanted(vo, S1_FIRST, lines)
    if vo["sections"]:
        n = notes.first.get_attribute("data-fn")
        notes.first.click()
        p.wait(f"#/claim/{_enc(S1_FIRST)}?issue={n}")
        assert "hit" in p.pg.locator(f'.iss[data-issue="{n}"]').get_attribute("class")
    else:                                                                  # a claim without issues says so
        p.open(f"#/claim/{_enc(S1_FIRST)}")
        assert p.pg.locator(".rdc .issl").inner_text().strip() == TERMS["issues"]["none"]
    _no_errors(p)



def test_the_locked_reading_is_a_table_without_boxes_and_the_ledger_is_a_table(page, server):
    p = _open(page, S1_LATER, "A", unlock=False)
    assert p.pg.locator(".rdc .cap").first.inner_text().upper() == "CLAIM PARSE DETAIL"
    v = server.app.claim(S1_LATER, False)
    # the text as written, verbatim, nothing highlighted (twice: reference and detail)
    # task 40g: on the right the text is a block of its own above the parse detail, in a normal reading size
    assert p.pg.locator(".rp .ptc .ptxt").inner_text() == server.app.data.claims[S1_LATER].text == p.pg.locator("section.lp .reft").inner_text()
    assert p.pg.evaluate("""() => { const t = document.querySelector('.rp .ptc'), d = document.querySelector('.rp .rdc'), x = t.querySelector('.ptxt');
        return !!(t.compareDocumentPosition(d) & Node.DOCUMENT_POSITION_FOLLOWING) && parseFloat(getComputedStyle(x).fontSize) >= 16
               && !getComputedStyle(x).fontFamily.toLowerCase().includes('mono') && document.querySelectorAll('.rp .ptxt').length === 1; }""")
    assert p.pg.locator(".ptxt *, .reft *").count() == 0
    # the parse table: one row per number read; As written, What it is, Charge, Counted in total; i marks in the head only
    heads = [h.split("\n")[0].strip() for h in p.pg.locator(".rdc table.rt thead th").all_inner_texts()]
    assert [h.rstrip("i").strip() for h in heads] == ["Amount read", "What it is", "Charge", "Counted in total"]
    assert p.pg.locator(".rdc table.rt tbody tr.jr").count() == len(v["rows"]) >= 1
    assert p.pg.locator(".rdc table.rt thead .q").count() >= 3 and p.pg.locator(".rdc table.rt tbody .q").count() == 0
    # only the cells an issue points at are marked, each with the issue's number; Counted in total = a line of the ledger
    lines = {r.get_attribute("data-line") for r in p.pg.locator(".lgc [data-row=LINE]").all()}
    for r in v["rows"]:
        row = p.pg.locator(f'.rdc table.rt tr.jr[data-nid="{r["id"]}"]')
        marked = {c.get_attribute("data-field") for c in row.locator("td.flag").all()}
        assert marked == (set(r["cells"]) if "row" not in r["cells"] else {"as_written", "what", "charge", "counted"}), (r["id"], marked)
        for f, c in r["cells"].items():
            if f != "row":
                # task 40g: one small mark, without a number, that leads to the section of this number
                marks = row.locator(f'td[data-field="{f}"] a.fn').all()
                assert [a.get_attribute("data-fn") for a in marks] == ([str(r["section"])] if r["section"] else [])
                assert all(a.inner_text() == "!" for a in marks)
        # the first column is the value read (not the text as written)
        assert row.locator('td[data-field="as_written"] .src').inner_text() == r["read_text"]
        counted = row.locator('td[data-field="counted"]').inner_text().split("\n")[0].strip()
        assert counted.startswith("Yes" if r["counted"] else "No")
        assert (f"{S1_LATER}:{r['id']}" in lines) == r["counted"]
    assert any(r["cells"] for r in v["rows"])
    # the ledger: a real table, Line | Amount | Balance; a line shows the charge name only (not the text as written)
    assert [h.strip() for h in p.pg.locator(".lgc table.lg thead th").all_inner_texts()] == ["Line", "Amount", "Balance"]
    assert p.pg.evaluate("[...document.querySelectorAll('.lgc [data-row]')].every(e => e.tagName === 'TR' && e.closest('table.lg'))")
    ledger = p.pg.locator(".lgc table.lg").inner_text()
    for r in v["rows"]:
        if r["counted"] and r["as_written"] not in ("", r["value_text"]):
            assert r["as_written"] not in ledger
    assert "Proposed" not in ledger.replace("New total (proposed)", "") and "Read only here" not in ledger
    # task 40g: no suggestion row in the ledger; every cell has a line on each side (a grid)
    assert p.pg.locator(".lgc tr.ls, .lgc [data-row=SUGGESTION]").count() == 0 and p.pg.locator(".rdc .isg").count() == 1
    assert p.pg.evaluate("""() => [...document.querySelectorAll('.lgc table.lg tbody td')].every(td => { const c = getComputedStyle(td);
        return parseFloat(c.borderTopWidth) + parseFloat(c.borderBottomWidth) >= 1 && (td.cellIndex === 0 || parseFloat(c.borderLeftWidth) >= 1); })""")
    _no_errors(p)


def test_after_saving_an_amount_the_cell_is_plain_again_with_no_focus_outline(page, server):
    p = _open(page, S1_LATER, "A")
    _edit(p, L2, "1,400")
    _wait_total(p, "1,800.00")
    assert p.pg.locator(".lgc .ain").count() == 0                         # the box is gone
    state = p.pg.evaluate("(() => { const a = document.activeElement; const c = document.querySelector('.lgc [data-line=\"%s\"] .amt');"
                          " const o = getComputedStyle(c); return [a === document.body || a === null, c.contains(a), o.outlineStyle, c.dataset.editing || '']; })()" % L2)
    assert state[0] is True and state[1] is False and state[2] == "none" and state[3] == "", state
    assert p.pg.locator(f'.lgc [data-line="{L2}"]').get_attribute("class").count("ed") == 0 or " ed" not in p.pg.locator(f'.lgc [data-line="{L2}"]').get_attribute("class")
    _no_errors(p)
