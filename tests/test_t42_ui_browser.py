"""Task 42: the import entry in a real browser (headless Chromium through Playwright), on synthetic files with a fake
model (tests/test_t42_import.py). Skipped when Playwright or a Chromium browser is missing.

The whole flow a client goes through: Shipments with nothing imported, Import an export, a refused file with its
column and row, the confirmation screen (rows, claims after merging order copies, shipments, model, estimated time,
the scope sentence), Start processing, the summary, Open in Shipments (the batch bar), Start review on the new batch,
and the same file again (no second batch). No console error and no failed request."""

from __future__ import annotations

import threading

import pytest

pw = pytest.importorskip("playwright.sync_api")

from freight_lineitems.review_app import ReviewServer  # noqa: E402

from test_t42_import import HEADERS, rows_basic, write_xlsx, ws  # noqa: E402,F401  (ws is the fixture)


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


def test_import_flow_in_the_browser(ws, browser, tmp_path):  # noqa: F811
    srv = ReviewServer(None, 0, imports=ws)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    errors = []
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("requestfailed", lambda r: errors.append("failed " + r.url))
    ready = "#app[aria-busy=false]"
    good = write_xlsx(tmp_path / "in" / "AutoPay export.xlsx", rows_basic())
    bad = write_xlsx(tmp_path / "in" / "missing.xlsx", rows_basic(), [h for h in HEADERS if h != "Descritipion"])
    try:
        pg.goto(base + "/")
        pg.wait_for_selector(ready)
        assert "Import an export to start" in pg.inner_text("#app")
        pg.click("button:text-is('Import an export')")
        pg.wait_for_selector("#import-file")
        assert "Only claims in this export are compared" in pg.inner_text("#app")
        # a refused file names its column and row and offers another file
        pg.set_input_files("#import-file", str(bad))
        pg.wait_for_selector("div.problem")
        txt = pg.inner_text("div.problem")
        assert "the file was not imported" in txt and "Required column 'Descritipion' is missing from row 1." in txt
        pg.click("text=Choose another file")
        # the confirmation screen, then processing
        pg.set_input_files("#import-file", str(good))
        pg.wait_for_selector("#import-start")
        app = pg.inner_text("#app")
        for s in ("Rows\n5", "Claims\n4", "after merging 1 order copies", "Shipments\n4", "Estimated time",
                  "claude-sonnet-5-5 (Anthropic API)", "This export is processed as one complete batch on its own."):
            assert s in app, s
        pg.click("#import-start")
        pg.wait_for_selector("h1:text-is('Import summary')", timeout=60_000)
        app = pg.inner_text("#app")
        tiles = dict(pg.evaluate("() => [...document.querySelectorAll('.tile')].map(t => [t.querySelector('.k').firstChild.textContent, t.querySelector('strong').textContent])"))
        assert tiles["Processed"] == "4" and tiles["Processing failed"] == "0" and "not payment decisions" in app
        assert int(tiles["Passed"]) + int(tiles["Flagged"]) == 4
        pg.click("#import-open")
        pg.wait_for_function("() => location.hash === '#/shipments'")
        pg.wait_for_selector(ready)
        pg.wait_for_selector("text=4 claims processed")
        assert "AutoPay export.xlsx" in pg.inner_text("#app")
        pg.click("button:text-is('Start review')")
        pg.wait_for_function("() => location.hash.startsWith('#/claim/')", timeout=30_000)
        pg.wait_for_selector(ready)
        # the same file again: no second batch
        pg.goto(base + "/#/import")
        pg.wait_for_selector("#import-file")
        pg.set_input_files("#import-file", str(good))
        pg.wait_for_selector("text=This file was already imported")
        assert "AutoPay export.xlsx" in pg.inner_text("div.problem")
        assert len(ws.batches()) == 1
        assert errors == []
    finally:
        ctx.close()
        srv.shutdown()
        srv.server_close()
