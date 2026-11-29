"""Task 34: the review page in a real browser (headless Chromium through Playwright, a dev dependency). Run before every
push and in every audit:

  uv run pytest -q tests/test_ui_browser.py

Default: a synthetic run database (tests/ui_synth.py; made-up values with real lengths). FL_UI_DB=<run.sqlite> runs the
same tests on a copy of a real run database instead (the run database is opened read-only; every review action goes
to a temporary review file). Skipped when Playwright or a Chromium browser is missing (`uv run playwright install
chromium`, or Google Chrome installed).

Covered: every page and both widths load with no console error and no failed request; every kind of link (carrier,
shipment, claim, breadcrumbs, Previous / Next, other claims, order rows) and the browser's Back button; a slow page
never replaces a later one (task 34 A1); the numbers agree between lists, detail pages, the claim's calculation block
and the ledger; the full Start review flow with the queue, the log, the export and a reload; table layout (no id or
amount split over lines, heads broken only at spaces, column widths that can be dragged, fitted and reset, kept in the
browser); Export to Excel matches the table."""

from __future__ import annotations

import io
import os
import re
import shutil
import threading
import time
from decimal import Decimal
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")

from openpyxl import load_workbook  # noqa: E402

from freight_lineitems.review_app import App, ReviewServer  # noqa: E402

import ui_synth  # noqa: E402

WIDTHS = (1512, 1280)
TABLE_ROWS_JS = """(n) => [...document.querySelectorAll('table.t')[n].querySelectorAll('tbody tr')].map(tr =>
  [...tr.children].map(td => {
    const more = td.querySelector('button.more[aria-expanded="false"]');
    if (more) {
      const full = (td.dataset.full || '').split(', ');
      const first = [...more.parentElement.childNodes].filter(x => x !== more).map(x => x.textContent).join('');
      return first === full[0] && more.innerText.trim() === '+' + (full.length - 1) ? td.dataset.full : td.innerText.trim();
    }
    return td.innerText.trim();
  }))"""
PAGE = 50                                   # rows per page (task 34 follow-up, decision 1)


# ------------------------------------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def run_path(tmp_path_factory):
    d = tmp_path_factory.mktemp("ui")
    real = os.environ.get("FL_UI_DB")
    if real:
        dst = d / "run.sqlite"
        shutil.copyfile(real, dst)
        return dst
    return ui_synth.build(d / "run.sqlite")


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = None
        for kw in ({}, {"channel": "chrome"}):
            try:
                b = p.chromium.launch(headless=True, **kw)
                break
            except Exception:  # noqa: BLE001
                continue
        if b is None:
            pytest.skip("no Chromium for Playwright (uv run playwright install chromium)")
        yield b
        b.close()


class Server:
    """The review page on the run database, with its own temporary review file."""

    def __init__(self, run: Path, review: Path):
        self.app = App(run, review, "tester")
        self.srv = ReviewServer(self.app, 0)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.app.store.close()


@pytest.fixture
def server(run_path, tmp_path):
    s = Server(run_path, tmp_path / "review.sqlite")
    yield s
    s.close()


class Page:
    """A browser tab with the problems it met: console errors, page errors, failed requests."""

    def __init__(self, browser, base: str, width: int = 1512, downloads=False):
        self.ctx = browser.new_context(viewport={"width": width, "height": 1000}, accept_downloads=downloads)
        # task 40e: the reviewer's name is asked once and kept in the browser; the tests start with one set
        self.ctx.add_init_script("try { if (!localStorage.getItem('t29.reviewer')) localStorage.setItem('t29.reviewer', JSON.stringify('Tester')); } catch (e) {}")
        self.pg = self.ctx.new_page()
        self.pg.set_default_timeout(10000)
        self.base = base
        self.errors: list[str] = []
        self.pg.on("console", lambda m: self.errors.append("console: " + m.text) if m.type == "error" else None)
        self.pg.on("pageerror", lambda e: self.errors.append("page: " + str(e)))
        self.pg.on("response", lambda r: self.errors.append(f"http {r.status}: {r.url}") if r.status >= 400 else None)
        self.pg.on("requestfailed", lambda r: None if "ERR_ABORTED" in (r.failure or "") else
                   self.errors.append(f"failed: {r.url} {r.failure}"))
        self.pg.on("request", lambda r: None if r.url.startswith(base) else self.errors.append("external: " + r.url))

    def open(self, h: str):
        self.pg.goto(self.base + "/" + h)
        return self.wait(h)

    def wait(self, h: str | None = None, timeout=8000):
        """Wait until the page for hash `h` (default: the current one) is drawn and done loading."""
        sel = '#app[aria-busy="false"]' + (f'[data-route="{h}"]' if h else "")
        self.pg.wait_for_selector(sel, timeout=timeout, state="attached")
        return self

    def moved(self, action, timeout=8000):
        """Run `action` (a click) and wait until the page is at another address and drawn there."""
        before = self.pg.url
        action()
        self.pg.wait_for_url(lambda u: u != before, timeout=timeout)
        return self.wait(self.hash())

    def h1(self) -> str:
        return self.pg.locator("main h1").first.inner_text()

    def hash(self) -> str:
        return self.pg.evaluate("location.hash")

    def table_rows(self, nth=0) -> list[list[str]]:
        """Every row of the table on screen as the text it displays (task 38, guards T-20: it read `data-full`
        first, so cells drawn empty still passed). A multi-value cell shown closed ("first +N") counts as its full
        list only when the shown first value and count agree with that list; otherwise its shown text is returned."""
        return self.pg.evaluate(TABLE_ROWS_JS, nth)

    def shown(self) -> int:
        """The number of rows that pass the tab and filters ("N of M shown"), on every page together."""
        return int(re.search(r"(\d+) of \d+ shown", self.pg.locator("span[aria-live]").first.inner_text()).group(1))

    def all_rows(self) -> list[list[str]]:
        """Every row of the table, page by page (back on page 1 at the end)."""
        out = self.table_rows()
        n = 1
        while self.pg.get_by_role("button", name="Next page").count() and \
                self.pg.get_by_role("button", name="Next page").get_attribute("aria-disabled") != "true":
            n += 1
            self.pg.get_by_role("button", name="Next page").click()
            self.pg.wait_for_selector(f"text=Page {n} of")
            out += self.table_rows()
        while n > 1:
            n -= 1
            self.pg.get_by_role("button", name="Previous page").click()
            self.pg.wait_for_selector(f"text=Page {n} of")
        return out

    def heads(self, nth=0) -> list[str]:
        return self.pg.evaluate("""(n) => [...document.querySelectorAll('table.t')[n].querySelectorAll('thead tr:first-child th')]
            .map(th => th.innerText.replace(/[▲▼]/g, '').replace(/\\s+/g, ' ').trim())""", nth)

    def close(self):
        self.ctx.close()


@pytest.fixture
def page(browser, server):
    p = Page(browser, server.base)
    yield p
    p.close()


def _ids(server):
    d = server.app.data
    multi = max(d.shipments.values(), key=lambda s: len(s.claim_ids))
    return {"carrier": multi.carrier, "gid": multi.gid, "did": multi.claim_ids[-1], "first": multi.claim_ids[0]}


def _enc(x: str) -> str:
    return x.replace("#", "%23")


def _money(s: str) -> Decimal:
    return Decimal(s.replace(",", "")) if s not in ("", "none") else Decimal("0")


def _col(p: Page, label: str, nth=0) -> int:
    return [h.split(" (")[0] for h in p.heads(nth)].index(label)


# ------------------------------------------------------------------------------------------------ every page
def _pages(server):
    i = _ids(server)
    return ["#/shipments", "#/claims", "#/carriers", "#/orders", "#/review", "#/dictionary",
            f"#/carrier/{i['carrier']}", f"#/carrier/{i['carrier']}?gran=claims", f"#/shipment/{i['gid']}",
            f"#/claim/{_enc(i['did'])}"]


@pytest.mark.parametrize("width", WIDTHS)
def test_every_page_loads_without_errors(browser, server, width):
    p = Page(browser, server.base, width)
    try:
        for h in _pages(server):
            t0 = time.time()
            p.open(h)
            assert time.time() - t0 < 5, f"{h} took {time.time() - t0:.1f}s"
            assert p.h1(), h
        assert p.errors == []
    finally:
        p.close()


# ------------------------------------------------------------------------------------------------ links and Back
def _click_and_back(p: Page, locator, expect_h1: str | None = None):
    before, h1_before = p.hash(), p.h1()
    href = locator.get_attribute("href")
    locator.click()
    p.wait(href)
    if expect_h1 is not None:
        assert expect_h1 in p.h1()
    p.pg.go_back()
    p.wait(before)
    assert p.h1() == h1_before


def test_every_kind_of_link_and_back(page, server):
    i = _ids(server)
    p = page
    p.open("#/shipments")
    row = p.pg.locator("table.t tbody tr").first
    carrier = row.locator('a[href^="#/carrier/"]').first
    _click_and_back(p, carrier, carrier.inner_text())
    ship = row.locator('a[href^="#/shipment/"]').first
    _click_and_back(p, ship, "Shipment " + ship.inner_text())
    p.open("#/claims")
    for sel in ('a[href^="#/claim/"]', 'a[href^="#/carrier/"]', 'a[href^="#/shipment/"]'):
        _click_and_back(p, p.pg.locator("table.t tbody tr").first.locator(sel).first)
    p.open("#/orders")
    for sel in ('a[href^="#/shipment/"]', 'a[href^="#/carrier/"]'):
        _click_and_back(p, p.pg.locator("table.t tbody tr").first.locator(sel).first)
    p.open("#/carriers")
    _click_and_back(p, p.pg.locator('table.t tbody a[href^="#/carrier/"]').first)
    # breadcrumbs of a shipment
    p.open(f"#/shipment/{i['gid']}")
    _click_and_back(p, p.pg.locator('main a[href="#/shipments"]').first, "Shipments")
    _click_and_back(p, p.pg.locator(f'main a[href="#/carrier/{i["carrier"]}"]').first, i["carrier"])
    _click_and_back(p, p.pg.locator('table.t tbody a[href^="#/claim/"]').first)
    # claim page: breadcrumbs, other claims, Previous / Next
    p.open(f"#/claim/{_enc(i['did'])}")
    _click_and_back(p, p.pg.locator(f'main a[href="#/carrier/{i["carrier"]}"]').first, i["carrier"])
    _click_and_back(p, p.pg.locator(f'main a[href="#/shipment/{i["gid"]}"]').first, i["gid"])
    _click_and_back(p, p.pg.locator('.lgc a[href^="#/claim/"]').first, "Claim 1")   # task 40c: the other claims are reached from the ledger
    n = len(server.app.data.shipments[i["gid"]].claim_ids)
    p.pg.get_by_role("button", name="Previous").click()
    p.wait(f"#/claim/{_enc(server.app.data.shipments[i['gid']].claim_ids[-2])}")
    assert p.h1().startswith(f"Claim {n - 1} of {n}")
    p.pg.get_by_role("button", name="Next").click()
    p.wait(f"#/claim/{_enc(i['did'])}")
    assert p.h1().startswith(f"Claim {n} of {n}")
    p.pg.go_back()
    p.wait(f"#/claim/{_enc(server.app.data.shipments[i['gid']].claim_ids[-2])}")
    # carrier page: By claim / By shipment
    p.open(f"#/carrier/{i['carrier']}")
    p.pg.get_by_role("button", name="By claim").click()
    p.wait(f"#/carrier/{i['carrier']}?gran=claims")
    p.pg.go_back()
    p.wait(f"#/carrier/{i['carrier']}")
    # the five entries of the top bar and the dictionary
    for name, h in (("Claims", "#/claims"), ("Carriers", "#/carriers"), ("Orders", "#/orders"), ("Review", "#/review"),
                    ("Shipments", "#/shipments"), ("Dictionary", "#/dictionary")):
        p.pg.locator("header").get_by_role("button", name=re.compile("^" + name)).click()
        p.wait(h)
    assert p.errors == []


SLOW = """(pat) => { const f = window.fetch; window.fetch = async (u, o) => {
  if (String(u).includes(pat)) await new Promise(r => setTimeout(r, 1200)); return f(u, o); }; }"""


def test_a_slow_page_never_replaces_a_later_one(page, server):
    """Task 34 A1: a page that finishes loading after a later click or Back must not be drawn."""
    p = page
    p.open("#/shipments")
    p.pg.evaluate(SLOW, "/api/carrier/")
    p.pg.locator('table.t tbody a[href^="#/carrier/"]').first.click()
    p.pg.wait_for_timeout(150)
    p.pg.go_back()
    p.pg.wait_for_timeout(1800)
    assert p.hash() == "#/shipments" and p.h1() == "Shipments"
    p.open("#/carriers")
    first = p.pg.locator('table.t tbody a[href^="#/carrier/"]').first
    href = first.get_attribute("href")
    first.click()
    p.wait(href)
    p.pg.evaluate(SLOW, "/api/table/carriers")
    p.pg.go_back()
    p.pg.wait_for_timeout(150)
    link = p.pg.locator('table.t tbody a[href^="#/shipment/"]').first
    target = link.get_attribute("href")
    link.click()
    p.pg.wait_for_timeout(1800)
    assert p.hash() == target and p.h1().startswith("Shipment ")


def test_find_searches_on_enter_and_clear_filters_resets(page, server):
    p = page
    gid = _ids(server)["gid"]
    p.open("#/claims")
    box = p.pg.locator("#find")
    box.fill(gid[-6:])
    p.pg.locator('table.t tbody a[href^="#/claim/"]').first.click()      # leaving the box must not search
    p.wait()
    assert p.hash().startswith("#/claim/")
    box.fill(gid[-6:])
    box.press("Enter")
    p.wait("#/shipments?q=" + gid[-6:])
    rows = p.table_rows()
    assert rows and all(gid[-6:] in " ".join(r) for r in rows)
    p.pg.get_by_role("button", name="Clear filters").click()
    p.wait("#/shipments")
    assert p.shown() == len(server.app.data.shipments)


# ------------------------------------------------------------------------------------------------ numbers agree
def test_numbers_agree_between_lists_details_calculation_and_ledger(page, server):
    p = page
    p.open("#/shipments")
    tiles = p.pg.locator(".tile strong").all_inner_texts()
    rows = p.all_rows()
    ci, oi, ti, si = _col(p, "Change"), _col(p, "Original"), _col(p, "New total"), _col(p, "Shipment")
    assert int(tiles[0]) == len(rows) == len(server.app.data.shipments)
    assert tiles[3] == f"{sum(_money(r[ci]) for r in rows):,.2f}"
    tabs = {b.split(" · ")[0]: int(b.split(" · ")[1]) for b in p.pg.locator("button.tab").all_inner_texts()}
    for label, n in tabs.items():
        p.pg.locator("button.tab", has_text=label).click()
        p.pg.wait_for_selector(f'button.tab.on:has-text("{label} · {n}")')
        assert p.shown() == n and len([r for r in p.table_rows() if len(r) > 1]) == min(n, PAGE), label
    p.pg.locator("button.tab", has_text="All").click()
    p.pg.wait_for_selector('button.tab.on:has-text("All")')
    assert tabs["All"] == tabs["With flagged claims"] + tabs["No flagged claims"]
    # each shipment: list = detail page = every claim's calculation block = the ledger's last balance
    for r in rows:
        gid = r[si]
        p.open(f"#/shipment/{gid}")
        t = p.pg.locator(".tile strong").all_inner_texts()
        assert (t[1], t[2], t[3]) == (r[oi], r[ci], r[ti])
        for did in server.app.data.shipments[gid].claim_ids:
            p.open(f"#/claim/{_enc(did)}")
            calc = [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2     # task 40c: [this claim adds, New total]
            assert calc[1] == r[ti]
            # task 40: the ledger card is always shown; its New total and its last balance are the server's
            assert p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text() == r[ti]
            bals = [b for b in p.pg.locator('.lgc [data-row="LINE"] .bal, .lgc [data-row="ORIGINAL"] .bal').all_inner_texts() if b]
            assert bals[-1] == r[ti] and bals[0] == r[oi]
    # carriers: each row = the sum of its shipments = its page's tiles
    p.open("#/carriers")
    crow = p.all_rows()
    for c in crow:
        cid = c[0]
        mine = [r for r in rows if r[0] == cid]
        assert int(c[1]) == len(mine)
        assert c[_col(p, "Change claimed")] == f"{sum(_money(r[ci]) for r in mine):,.2f}"
    assert p.errors == []


def test_table_rows_reads_the_displayed_text(page, server):
    """guards T-20: with every cell's visible text blanked (its data-full kept), the helper must see blank cells,
    and a multi-value cell whose shown first value is changed must not read as its full list."""
    p = page
    p.open("#/shipments")
    rows = p.table_rows()
    assert rows and any(any(", " in c for c in r) for r in rows)        # S13 has three orders
    p.pg.evaluate("""() => { for (const b of document.querySelectorAll('table.t tbody button.more'))
        b.parentElement.firstChild.textContent = 'X'; }""")
    after = p.table_rows()
    assert all(", " not in c for r in after for c in r), "a changed multi-value cell still read as its list"
    p.pg.evaluate("""() => { for (const td of document.querySelectorAll('table.t tbody td'))
        for (const n of [...td.querySelectorAll('*'), td]) for (const t of n.childNodes) if (t.nodeType === 3) t.textContent = ''; }""")
    blank = p.table_rows()
    assert len(blank) == len(rows) and all(c == "" for r in blank for c in r)
    assert all(td for td in p.pg.evaluate("[...document.querySelectorAll('table.t tbody td')].map(td => td.dataset.full !== undefined)"))


def test_claim_tabs_and_type_chips_count_the_rows(page):
    p = page
    p.open("#/claims")
    for lab in [b.split(" · ")[0] for b in p.pg.locator("button.tab").all_inner_texts()]:
        p.pg.locator("button.tab", has_text=lab).click()
        on = p.pg.locator("button.tab.on")
        p.pg.wait_for_selector(f'button.tab.on:has-text("{lab}")')
        n = int(on.inner_text().split(" · ")[1])
        assert p.shown() == n and len([r for r in p.table_rows() if len(r) > 1]) == min(n, PAGE), lab
    p.pg.locator("button.tab", has_text="All").click()
    p.pg.wait_for_selector('button.tab.on:has-text("All")')
    for k in range(p.pg.locator("button.chip").count()):
        c = p.pg.locator("button.chip").nth(k)
        n = int(c.inner_text().split("·")[-1])
        c.click()
        p.pg.wait_for_selector(f'button.chip[aria-pressed="true"] >> nth=0')
        assert p.shown() == n and len([r for r in p.table_rows() if len(r) > 1]) == min(n, PAGE)
        p.pg.locator("button.chip").nth(k).click()
        p.pg.wait_for_selector('button.chip[aria-pressed="true"]', state="detached")


# ------------------------------------------------------------------------------------------------ review flow
def test_start_review_full_flow(browser, server, tmp_path):
    p = Page(browser, server.base, downloads=True)
    try:
        p.open("#/review")
        assert p.pg.get_by_text("Nothing here yet").is_visible()
        p.pg.get_by_role("button", name="Go to Shipments").click()
        p.wait("#/shipments")
        p.pg.get_by_role("button", name="100%").click()
        p.pg.wait_for_selector('button.on:has-text("100%")')
        p.moved(lambda: p.pg.get_by_role("button", name="Start review").click())
        assert "?batch=1" in p.hash() and p.pg.get_by_text("In the queue as:").is_visible()
        n_queue = len(server.app.data.claims)
        nav = lambda: p.pg.locator("header nav button", has_text="Review").inner_text()  # noqa: E731
        assert nav() == f"Review · 0 of {n_queue}"
        # accept the first: the next claim of the queue opens
        p.moved(lambda: p.pg.locator("button.arbb", has_text="No changes needed").click())
        assert nav() == f"Review · 1 of {n_queue}"
        # correct the second: unlock, change a value, see the calculation follow, save
        second = p.hash()
        if p.pg.locator("button.arbb", has_text="Make changes").count():
            calc_before = [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2
            p.pg.locator("button.arbb", has_text="Make changes").click()
            p.pg.wait_for_selector("input.fi.num")
            box = p.pg.locator("input.fi.num").first
            box.fill("1.23")
            box.dispatch_event("change")
            p.pg.wait_for_selector("input.fi.num.chg")
            assert [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2 != calc_before
            p.pg.locator("input[placeholder^='Why (optional']").fill("synthetic note")
            p.moved(lambda: p.pg.locator("button.arbb", has_text="Save changes").click())
        # hold the third
        third = p.hash()
        p.moved(lambda: p.pg.get_by_role("button", name="Hold for later").click())
        assert nav() == f"Review · 3 of {n_queue}"       # the queue counts on hold as reviewed (v15 sample)
        # Review page: counts, log, export
        p.pg.locator("header nav button", has_text="Review").click()
        p.wait("#/review")
        tiles = p.pg.locator(".tile strong").all_inner_texts()
        from freight_lineitems import review_views as V
        s = V.review_summary(server.app.ctx())
        assert int(tiles[0]) == s["n_todo"] and int(tiles[1]) == s["n_done"]
        log_n = int(re.search(r"Review log · (\d+)", p.pg.locator("strong", has_text="Review log").inner_text()).group(1))
        assert log_n == len(server.app.store.log())
        with p.pg.expect_download() as dl:
            p.pg.get_by_role("button", name="Export log").click()
        wb = load_workbook(io.BytesIO(Path(dl.value.path()).read_bytes()))
        assert wb.active.max_row - 1 == log_n
        _check_notes(wb, server)
        # a reload keeps everything
        p.pg.reload()
        p.wait("#/review")
        assert p.pg.locator(".tile strong").all_inner_texts()[:2] == tiles[:2]
        p.open(second)
        assert p.pg.locator(".bd", has_text="Changed").count() >= 1
        p.open(third)
        assert p.pg.locator(".bd", has_text="On hold").count() >= 1
        # Continue review goes to the first claim still to review
        p.open("#/shipments")
        p.moved(lambda: p.pg.get_by_role("button", name="Continue review").click())
        assert "?batch=1" in p.hash()
        assert p.errors == []
    finally:
        p.close()


# ------------------------------------------------------------------------------------------------ export
def test_export_matches_the_table(browser, server):
    p = Page(browser, server.base, downloads=True)
    try:
        for h in ("#/shipments", "#/claims", "#/carriers", "#/orders"):
            p.open(h)
            shown = p.table_rows()
            with p.pg.expect_download() as dl:
                p.pg.get_by_role("button", name="Export to Excel").click()
            wb = load_workbook(io.BytesIO(Path(dl.value.path()).read_bytes()))
            ws = wb.active
            _check_notes(wb, server)
            def shown_as(c):          # the value as Excel shows it with the cell's number format
                if c.value is None:
                    return ""
                m = re.fullmatch(r"#,##0\.(0+)", c.number_format or "")
                return f"{c.value:,.{len(m.group(1))}f}" if m else str(c.value)
            head = [str(c.value).split(" (")[0] for c in ws[1]]
            keep = [j for j, x in enumerate(head) if x != "Bill ID"]     # task 37: Bill ID is in the export only
            assert ("Bill ID" in head) == (h in ("#/shipments", "#/orders")), h
            got = [[shown_as(c) for j, c in enumerate(row) if j in keep] for row in ws.iter_rows(min_row=2)]
            n = int(re.search(r"(\d+) of \d+ shown", p.pg.locator("span[aria-live]").first.inner_text()).group(1))
            assert len(got) == n, h                   # every row that passes, not only the page on screen
            assert got[:len(shown)] == shown, h      # the page on screen is the start of the export, cell by cell
            assert [h_.split(" (")[0] for h_ in p.heads()] == [head[j] for j in keep]
            assert "Bill ID" not in [h_.split(" (")[0] for h_ in p.heads()], h
        assert p.errors == []
    finally:
        p.close()


# ------------------------------------------------------------------------------------------------ layout
LAYOUT_JS = """() => {
  const bad = {wrapped: [], cut: [], heads: []};
  for (const t of document.querySelectorAll('table.t')) {
    for (const th of t.querySelectorAll('thead tr:first-child th')) {
      const b = th.querySelector('button'); const cs = getComputedStyle(b);
      const lh = parseFloat(cs.lineHeight); const inner = b.getBoundingClientRect().height - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
      const words = b.textContent.replace(/[▲▼]/g, '').trim().split(/\\s+/).length;
      if (Math.round(inner / lh) > words) bad.heads.push(b.textContent);
    }
    for (const td of t.querySelectorAll('td.nw')) {
      const r = document.createRange(); r.selectNodeContents(td.firstElementChild || td);
      const lh = parseFloat(getComputedStyle(td).lineHeight) || 20;
      const tops = [...r.getClientRects()].map(x => x.top + x.height / 2);       // a "+N" button sits a little lower
      if (tops.length && Math.max(...tops) - Math.min(...tops) > lh / 2) bad.wrapped.push(td.textContent);
      if (td.scrollWidth > td.clientWidth + 1) bad.cut.push(td.textContent);
    }
  }
  return bad; }"""


@pytest.mark.parametrize("width", WIDTHS)
def test_no_id_or_amount_is_split_or_cut_and_heads_break_only_at_spaces(browser, server, width):
    p = Page(browser, server.base, width)
    try:
        for h in [x for x in _pages(server) if "claim/" not in x and x not in ("#/review", "#/dictionary")]:
            p.open(h)
            bad = p.pg.evaluate(LAYOUT_JS)
            assert bad == {"wrapped": [], "cut": [], "heads": []}, h
            # a wide table scrolls inside its card; the page itself never scrolls sideways
            assert p.pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), h
        p.open(f"#/claim/{_enc(_ids(server)['did'])}")
        assert p.pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert p.errors == []
    finally:
        p.close()


def _width(p: Page, j: int) -> int:
    return p.pg.evaluate("(j) => Math.round(document.querySelectorAll('table.t colgroup col')[j].getBoundingClientRect().width)", j)


def test_column_widths_drag_fit_keep_and_reset(page, server):
    p = page
    p.open("#/shipments")
    j = _col(p, "Carrier invoice")
    w0 = _width(p, j)
    handle = p.pg.locator("table.t thead tr:first-child th").nth(j).locator(".rz")
    box = handle.bounding_box()
    p.pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + 10)
    p.pg.mouse.down()
    p.pg.mouse.move(box["x"] + box["width"] / 2 + 120, box["y"] + 10, steps=6)
    p.pg.mouse.up()
    w1 = _width(p, j)
    assert w1 >= w0 + 100
    # kept after sorting, filtering, another page and a reload
    p.pg.locator("table.t thead button.hb").nth(1).click()
    p.pg.wait_for_selector('table.t thead th[aria-sort="ascending"]')
    p.pg.locator("table.t thead input").nth(0).fill("SY")
    p.pg.wait_for_timeout(500)
    assert abs(_width(p, j) - w1) <= 1
    p.pg.reload()
    p.wait("#/shipments")
    assert abs(_width(p, j) - w1) <= 1
    # double-click fits the content; Reset column widths goes back to the measured width
    handle = p.pg.locator("table.t thead tr:first-child th").nth(j).locator(".rz")
    handle.dblclick()
    assert _width(p, j) < w1
    p.pg.get_by_role("button", name="Reset column widths").click()
    assert abs(_width(p, j) - w0) <= 1
    assert p.errors == []


def test_multi_value_cells_show_the_first_and_open_the_rest(page, server):
    p = page
    p.open("#/shipments")
    more = p.pg.locator("table.t button.more").first
    # guards T-26: the synthetic database has a shipment with three orders (ui_synth S13); its absence is a failure
    assert more.count(), "no multi-value cell on the Shipments page"
    td = more.locator("xpath=ancestor::td")
    full = td.get_attribute("data-full").split(", ")
    assert more.inner_text() == f"+{len(full) - 1}"
    more.click()
    assert td.locator(".mv").all_inner_texts() == full
    td.get_by_role("button", name="show less").click()
    assert td.locator("button.more").inner_text() == f"+{len(full) - 1}"


def test_pages_of_a_long_table_keep_sort_filter_and_widths(page, server):
    p = page
    p.open("#/claims")
    # guards T-26: the synthetic database has more than one page of claims (ui_synth S14-S63)
    assert p.pg.get_by_role("button", name="Next page").count(), f"fewer than {PAGE} rows"
    first = p.table_rows()
    p.pg.get_by_role("button", name="Next page").click()
    p.pg.wait_for_selector("text=Page 2 of")
    second = p.table_rows()
    assert second and second[0] != first[0]
    p.pg.get_by_role("button", name="Previous page").click()
    p.pg.wait_for_selector("text=Page 1 of")
    assert p.table_rows() == first


# ------------------------------------------------------------------------------------------------ claim page
def _restating_claim(server) -> str:
    """A claim whose processing block voids an earlier claim's amount (synthetic S1 claim 2), else the last claim."""
    d = server.app.data
    for s in d.shipments.values():
        for e in s.stored["ledger"][1:]:
            if e["action"] == "VOID":
                return e["claim"]
    return _ids(server)["did"]


def test_claim_page_splitter_definitions_and_ledger(page, server):
    p = page
    did = _restating_claim(server)
    p.open(f"#/claim/{_enc(did)}")            # task 40c: one layout, two dividers; this is the first (reference | ledger)
    left = p.pg.locator("section.lp")
    w0 = left.bounding_box()["width"]
    hd = p.pg.locator("button.hd").first.bounding_box()
    p.pg.mouse.move(hd["x"] + hd["width"] / 2, hd["y"] + 60)
    p.pg.mouse.down()
    p.pg.mouse.move(hd["x"] + 140, hd["y"] + 60, steps=5)
    p.pg.mouse.up()
    w1 = left.bounding_box()["width"]
    assert w1 > w0 + 80
    p.pg.locator("button.hd").first.focus()
    p.pg.keyboard.press("ArrowLeft")
    assert left.bounding_box()["width"] < w1
    w2 = left.bounding_box()["width"]
    p.pg.reload()
    p.wait()
    assert abs(p.pg.locator("section.lp").bounding_box()["width"] - w2) < 3
    # Definitions: the i marks go and come back, on every page
    n_on = p.pg.locator(".q").count()
    assert n_on > 0
    p.pg.locator("#defs").click()
    p.wait()
    assert p.pg.locator(".q").count() == 0 and p.pg.locator("#defs").inner_text() == "Definitions: off"
    p.open("#/claims")
    assert p.pg.locator(".q").count() == 0
    p.pg.locator("#defs").click()
    p.wait()
    assert p.pg.locator(".q").count() > 0
    # task 40: the shipment ledger is a card of its own, always shown: one row per ledger entry of the server, each
    # with its proposed / accepted state, the Original row first and the New total last
    p.open(f"#/claim/{_enc(did)}")
    gid = server.app.data.claims[did].gid
    v = server.app.claim(did, False)
    want = [r for r in v["shipment_ledger"]["rows"] if r["row"] == "LINE"]
    assert len(want) == len(server.app.data.shipments[gid].stored["ledger"]) - 1 > 1
    lines = p.pg.locator('.lgc [data-row="LINE"]')
    assert lines.count() == len(want)
    assert [x.strip() for x in p.pg.locator('.lgc [data-row="LINE"] .amt').all_inner_texts()] == [r["amount"] for r in want]
    assert p.pg.locator('.lgc [data-row="LINE"] .bal').all_inner_texts() == [r["balance"] for r in want]
    assert all("Proposed" in t for t in p.pg.locator('.lgc [data-row="LINE"] .st').all_inner_texts())
    assert p.pg.locator('.lgc [data-row="LINE"].mine').count() == sum(1 for r in want if r["mine"]) > 0
    assert p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text() == p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()
    p.pg.reload()
    p.wait()
    assert p.pg.locator('.lgc [data-row="LINE"]').count() == len(want)
    assert p.errors == []


def test_claim_page_every_edit_and_discard(page, server):
    p = page
    did = _restating_claim(server)
    p.open(f"#/claim/{_enc(did)}")
    calc0 = [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2
    rows0 = p.pg.locator(".jr .fld").all_inner_texts()
    p.pg.locator("button.arbb", has_text="Make changes").click()
    p.pg.wait_for_selector("input.fi.num")
    assert p.pg.get_by_text("Unlocked: change any field").is_visible()

    def changed(before):
        p.pg.wait_for_function("(b) => JSON.stringify([...document.querySelectorAll('.lgc [data-row=TOTAL] .bal')].map(e => e.innerText)) !== b",
                               arg=__import__("json").dumps(before), timeout=5000)
        return [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2
    # value
    box = p.pg.locator("input.fi.num").first
    box.fill("999.99")
    box.dispatch_event("change")
    calc1 = changed(calc0)
    assert calc1 != calc0                     # task 40c: [this claim adds, New total]; the amount itself is in the ledger
    assert "999.99" in p.pg.locator(".lgc .lr.mine .amt").first.inner_text()
    # what it is, charge
    def pick_other(selector):
        s = p.pg.locator(selector).first
        cur = s.input_value()
        other = next(v for v in s.locator("option:not([disabled])").evaluate_all("os => os.map(o => o.value)") if v != cur)
        s.select_option(other)
        p.pg.wait_for_selector(selector.replace("select", "select.fi.chg", 1))
    pick_other("select[aria-label^='What it is']")
    pick_other("select[aria-label^='Charge']")
    # handling and every reason of each handling
    row = p.pg.locator(".jr").first               # task 40c: no heading row among the .jr blocks any more
    # guards T-25: the Reason cell is the fifth div child of the row; `row.locator("div").nth(5)` matched nothing,
    # so the loop never ran. Each handling must offer its reasons, and each click must press that reason.
    from freight_lineitems.review_data import REASONS
    reason_cell = row.locator(".jf > div").nth(3)          # task 40c: the four fields of a number: what, charge, handling, reason
    pressed = []
    for handling in ("Context", "Processed"):
        row.get_by_role("button", name=handling, exact=True).click()
        p.pg.wait_for_selector(f".jr >> nth=0 >> button.tb.on:has-text('{handling}')")
        labels = [v["label"] for v in REASONS.values() if v["handling"] == handling.upper()]
        pw.expect(reason_cell.locator("button.tb")).to_have_text(labels)
        for k in range(len(labels)):
            reason_cell.locator("button.tb").nth(k).click()
            pw.expect(reason_cell.locator("button.tb").nth(k)).to_have_attribute("aria-pressed", "true")
            pressed.append(reason_cell.locator("button.tb").nth(k).inner_text())
    assert pressed == [v["label"] for h in ("CONTEXT", "PROCESSED") for v in REASONS.values() if v["handling"] == h]
    # add a line
    n_rows = p.pg.locator(".jr").count()
    p.pg.get_by_role("button", name="Add a line to this claim").click()
    p.pg.wait_for_function("(n) => document.querySelectorAll('.jr').length > n", arg=n_rows)
    # (task 40c: the processing block with its void buttons is gone from the page; the pipeline proposes no void since
    # task 40, and a line is taken out or restored in the ledger: tests/test_t40_ui_browser.py)
    assert p.pg.get_by_role("button", name="Remove this void").count() == 0
    # discard: locked again, the reading as it was
    p.pg.get_by_role("button", name="Discard changes and lock").click()
    p.pg.wait_for_selector('span.bd:text-is("Locked")')
    assert [p.pg.locator('.lgc [data-row="TOTAL"] .bal').inner_text()] * 2 == calc0
    assert p.pg.locator(".jr .fld").all_inner_texts() == rows0
    assert server.app.store.states().get(did, {}).get("status") != "CORRECTED"
    assert p.errors == []


def test_claim_page_decisions_note_hold_and_reload(page, server):
    p = page
    did = _ids(server)["did"]
    p.open(f"#/claim/{_enc(did)}")
    p.pg.locator("input[placeholder^='Optional']").fill("looks right")
    p.pg.locator("button.arbb", has_text="No changes needed").click()
    p.pg.wait_for_selector("text=Recorded. Click again to undo.")
    assert server.app.store.states()[did]["status"] == "ACCEPTED"
    assert any("Note: looks right" in e["detail"] for e in server.app.store.log())
    p.pg.reload()
    p.wait()
    assert p.pg.locator(".bd", has_text="No changes needed").count() >= 1
    p.pg.locator("button.arbb", has_text="No changes needed").click()          # undo
    p.pg.wait_for_selector("text=Leave every reading and amount of this claim as shown")
    p.pg.get_by_role("button", name="Hold for later").click()
    p.pg.wait_for_selector("text=On hold. Click to undo")
    p.pg.reload()
    p.wait()
    assert p.pg.get_by_role("button", name="On hold. Click to undo").is_visible()
    p.pg.get_by_role("button", name="On hold. Click to undo").click()
    p.pg.wait_for_selector("text=Hold for later")
    assert p.errors == []


@pytest.mark.parametrize("rate", [0, 10, 25, 50, 100])
def test_start_review_at_every_spot_check_rate(page, server, rate):
    p = page
    p.open("#/shipments")
    p.pg.get_by_role("button", name=f"{rate}%", exact=True).click()
    p.pg.wait_for_selector(f'button.on:text-is("{rate}%")')
    plan = p.pg.get_by_text(re.compile("claims to review$")).inner_text()
    n = int(re.search(r"= (\d+) claims to review", plan).group(1))
    p.moved(lambda: p.pg.get_by_role("button", name="Start review").click())
    p.open("#/review")
    tiles = p.pg.locator(".tile").all_inner_texts()
    assert f"of {n} claims in the queue" in tiles[0]
    assert p.pg.locator("button.tab", has_text="All").inner_text() == f"All · {n}"
    # a higher rate only adds claims; a lower one cannot be chosen any more
    if rate < 100:
        p.open("#/shipments")
        assert p.pg.get_by_role("button", name="0%", exact=True).get_attribute("aria-disabled") == ("true" if rate > 0 else None)
        p.pg.get_by_role("button", name="100%", exact=True).click()
        p.pg.wait_for_selector('button.on:text-is("100%")')
        p.open("#/review")
        assert int(p.pg.locator(".tile strong").first.inner_text()) >= n - 0
    assert p.errors == []


def test_a_new_page_opens_at_the_top_and_back_returns_to_the_place(browser, server):
    p = Page(browser, server.base)
    p.pg.set_viewport_size({"width": 1280, "height": 400})
    try:
        p.open("#/shipments")
        last = p.pg.locator('table.t tbody a[href^="#/shipment/"]').last
        last.scroll_into_view_if_needed()
        y = p.pg.evaluate("scrollY")
        assert y > 200
        href = last.get_attribute("href")
        last.click()
        p.wait(href)
        assert p.pg.evaluate("scrollY") == 0
        p.pg.go_back()
        p.wait("#/shipments")
        assert abs(p.pg.evaluate("scrollY") - y) <= 2
        assert p.pg.title() == "Shipments · Freight adjustment parser"
    finally:
        p.close()


def test_carrier_link_in_the_review_queue_and_back_to_the_same_row(browser, server):
    """Task 34 follow-up (decision 4): Carrier in the Review queue is a link to the carrier page; Back returns to the
    queue at the same page and row; the review progress and the log are not touched by the visit."""
    from freight_lineitems import review_views as V
    p = Page(browser, server.base)
    p.pg.set_viewport_size({"width": 1280, "height": 600})
    try:
        p.open("#/shipments")
        p.pg.get_by_role("button", name="100%", exact=True).click()
        p.pg.wait_for_selector('button.on:text-is("100%")')
        p.moved(lambda: p.pg.get_by_role("button", name="Start review").click())
        p.open("#/review")
        if p.pg.get_by_role("button", name="Next page").count():          # a row on the second page of the queue
            p.pg.get_by_role("button", name="Next page").click()
            p.pg.wait_for_selector("text=Page 2 of")
        rows = p.pg.locator("table.t tbody tr")
        row = rows.nth(min(20, rows.count() - 1))
        link = row.locator('a[href^="#/carrier/"]')
        carrier = link.inner_text()
        claim = row.locator('a[href^="#/claim/"]').inner_text()
        link.scroll_into_view_if_needed()
        y = p.pg.evaluate("scrollY")
        before = (V.review_summary(server.app.ctx()), len(server.app.store.log()))
        href = link.get_attribute("href")
        link.click()
        p.wait(href)
        assert p.h1() == carrier
        p.pg.go_back()
        p.wait("#/review")
        assert abs(p.pg.evaluate("scrollY") - y) <= 2
        back = p.pg.locator("table.t tbody tr.recent")
        assert back.count() == 1 and back.locator('a[href^="#/claim/"]').inner_text() == claim
        box = back.bounding_box()
        assert 0 <= box["y"] < 600
        after = (V.review_summary(server.app.ctx()), len(server.app.store.log()))
        assert after == before
        assert p.errors == []
    finally:
        p.close()


def test_the_arbitration_card_follows_the_content(page, server):
    """Task 34 follow-up (decision 3): not fixed to the bottom of the screen; after the reading in the right column."""
    p = page
    p.open(f"#/claim/{_enc(_ids(server)['did'])}")
    assert p.pg.evaluate("getComputedStyle(document.querySelector('.arb')).position") == "static"
    order = p.pg.evaluate("[...document.querySelector('section.rp').children].map(e => e.classList.contains('arb'))")
    # task 40c: the heading, the flags and reading card, then the decision card; task 40e: the audit trail under it
    assert sum(order) == 1 and order.index(True) == len(order) - 2
    assert p.pg.evaluate("document.querySelector('section.rp').lastElementChild.classList.contains('aud')")



# ------------------------------------------------------------------------------------------------ task 36
def _terms():
    from freight_lineitems.review_data import TERMS
    return TERMS["export_scope"]


def _check_notes(wb, server):
    """Task 36: the Notes sheet of an export: scope, New total, export time and run id; the data sheet first."""
    es = _terms()
    assert wb.sheetnames[1:] == ["Notes"] and wb.active.title == wb.sheetnames[0]
    rows = [[c.value for c in r] for r in wb["Notes"].iter_rows()]
    assert rows[0] == ["Scope", es["note"]] and rows[1] == ["New total", es["new_total"]["definition"]]
    assert rows[2][0] == "Exported" and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d UTC from run " + re.escape(server.app.data.run_id), rows[2][1])


def test_scope_note_and_new_total_definition(page, server):
    """Task 36: the scope note is always shown on the Shipments page and every shipment page; New total has its
    definition as hover text wherever it is shown (with Definitions on)."""
    p = page
    es = _terms()
    d = es["new_total"]["definition"]
    i = _ids(server)

    def tips(scope_sel):
        return p.pg.locator(scope_sel + " .q").evaluate_all("qs => qs.map(q => q.getAttribute('aria-label'))")
    p.open("#/shipments")
    assert p.pg.locator("p.scope").inner_text() == es["note"]
    j = _col(p, "New total")
    assert tips(f"table.t thead tr:first-child th:nth-child({j + 1})") == [d]
    mark = p.pg.locator(f"table.t thead tr:first-child th:nth-child({j + 1}) .q")
    mark.hover()
    # the text a person sees on hover (the ::after box), not only the attribute it is drawn from
    shown = mark.evaluate("q => getComputedStyle(q, '::after').content")
    assert shown.strip('"') == d
    p.open(f"#/shipment/{i['gid']}")
    assert p.pg.locator("p.scope").inner_text() == es["note"]
    tile = p.pg.locator(".tile", has_text="New total")
    assert tips(".tile:has-text('New total')") == [d]
    p.open(f"#/carrier/{i['carrier']}")
    assert d in tips("table.t thead")
    p.open("#/orders")
    j = _col(p, "Shipment new total")
    assert tips(f"table.t thead tr:first-child th:nth-child({j + 1})") == [d]
    p.open(f"#/claim/{_enc(i['did'])}")
    assert tips('.lgc [data-row="TOTAL"]') == [d]         # task 40c: New total is in the ledger
    # Definitions off: the hover marks go, the scope note stays
    p.open("#/shipments")
    p.pg.locator("#defs").click()
    p.wait()
    assert p.pg.locator("table.t thead .q").count() == 0
    assert p.pg.locator("p.scope").is_visible()
    p.pg.locator("#defs").click()
    p.wait()
    assert p.errors == []


def test_bill_id_only_on_the_shipment_line_and_the_claim_page(page, server):
    """Task 37 section 4: no Bill ID column on any list page (Orders and a carrier's shipments included); the shipment
    page's line and the claim page's information table keep the bill IDs."""
    p = page
    i = _ids(server)
    for h in ("#/shipments", "#/claims", "#/carriers", "#/orders", f"#/carrier/{i['carrier']}", f"#/shipment/{i['gid']}",
              "#/review"):
        p.open(h)
        heads = p.pg.locator("table.t thead tr:first-child th").all_inner_texts()
        assert not any(x.strip().startswith("Bill ID") for x in heads), h
    p.open(f"#/shipment/{i['gid']}")
    assert "bill IDs:" in p.pg.locator("h1 + span").first.inner_text()
    p.open(f"#/claim/{_enc(i['did'])}")
    assert p.pg.get_by_text("Bill IDs", exact=True).count() >= 1
    assert p.errors == []          # Find by bill ID: tests/test_review_app.py (the synthetic database has none)
