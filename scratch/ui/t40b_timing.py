"""Task 40b: time every entry, link type and claim-page operation of the review page in a real browser on a copy of
the full development database (908 claims, 813 shipments). Works on any checkout that has the review page (the
ledger steps are skipped where the page has no ledger card), so the same script times commit bec14f3.

  uv run python scratch/ui/t40b_timing.py --root <checkout> --db <run.sqlite> [--out result.json] [--chrome]

The database is copied to a temporary folder first; the review file is temporary too. Prints one line per step:
seconds from the click (or key) until the page reports it is drawn (`#app[aria-busy=false]` at the new address, or
the awaited element). A step that does not finish within --limit seconds is reported as STUCK and the run goes on
from a fresh page. No carrier text is printed, only ids and seconds.
"""

from __future__ import annotations

import argparse
import json
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote


JUMP_LIMIT, OP_LIMIT = 1.0, 0.3     # seconds: a move to another page; an operation inside a page


def run(argv: list[str] | None = None) -> dict:
    """Do the whole walk and return {"steps": [{"step", "kind" (jump | op), "s", "note"}], ...}. `argv` as on the
    command line. tests/test_t40b_full_data_browser.py calls this and checks every step against the two limits."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--limit", type=float, default=60.0)
    ap.add_argument("--chrome", action="store_true", help="use the installed Google Chrome instead of Playwright's Chromium")
    ap.add_argument("--width", type=int, default=1512)
    ap.add_argument("--idle-connection", action="store_true",
                    help="hold one unused connection to the server open during every step, as a browser that connects ahead does")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(a.root / "src"))
    from playwright.sync_api import sync_playwright
    from freight_lineitems.review_app import App, ReviewServer

    tmp = Path(tempfile.mkdtemp(prefix="t40b-"))
    db = tmp / "run.sqlite"
    shutil.copyfile(a.db, db)
    app = App(db, tmp / "review.sqlite", "timing")
    srv = ReviewServer(app, 0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    data = app.data
    # a shipment with three claims and (where the output has them) a suggestion; a carrier with many shipments
    ships = sorted(data.shipments.values(), key=lambda s: (-len(s.stored.get("suggestions") or []), -len(s.claim_ids), s.gid))
    sh = ships[0]
    gid, did = sh.gid, sh.claim_ids[-1]
    by_carrier: dict[str, int] = {}
    for s in data.shipments.values():
        by_carrier[s.carrier or ""] = by_carrier.get(s.carrier or "", 0) + 1
    carrier = max(by_carrier, key=by_carrier.get)
    results: list[dict] = []
    ms = int(a.limit * 1000)

    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, **({"channel": "chrome"} if a.chrome else {}))
        state = {}

        def fresh():
            if state.get("ctx"):
                state["ctx"].close()
            # bypass_csp: the waits below evaluate strings in the page, which the page's own policy forbids (it has no
            # 'unsafe-eval'); the policy has no effect on timing
            state["ctx"] = b.new_context(viewport={"width": a.width, "height": 950}, accept_downloads=True, bypass_csp=True)
            # task 40e: the reviewer's name is asked once and kept in the browser; the walk starts with one
            state["ctx"].add_init_script("try { if (!localStorage.getItem('t29.reviewer')) localStorage.setItem('t29.reviewer', JSON.stringify('Reviewer A')); } catch (e) {}")
            state["pg"] = state["ctx"].new_page()
            state["pg"].on("pageerror", lambda e: results.append({"step": "PAGE ERROR", "kind": "op", "s": None, "note": str(e)[:200]}))
            return state["pg"]

        def drawn(h=None):
            sel = '#app[aria-busy="false"]' + (f'[data-route="{h}"]' if h else "")
            state["pg"].wait_for_selector(sel, timeout=ms, state="attached")

        def step(name, action, done=None, note="", kind=None):
            """Time `action` until `done()` returns (default: the page is drawn at a new address). `kind`: jump (a
            move to another page; the default without `done`) or op (an operation inside the page)."""
            kind = kind or ("jump" if done is None else "op")
            pg = state["pg"]
            before = pg.url
            idle = socket.create_connection(("127.0.0.1", srv.server_address[1])) if a.idle_connection else None
            if idle:
                time.sleep(0.05)
            t = time.perf_counter()
            try:
                action()
                if done is None:
                    pg.wait_for_url(lambda u: u != before, timeout=ms)
                    drawn(pg.evaluate("location.hash"))
                else:
                    done()
                s = round(time.perf_counter() - t, 3)
                results.append({"step": name, "kind": kind, "s": s, "note": note})
                print(f"{s:8.3f}  {name}", flush=True)
                return True
            except Exception as e:  # noqa: BLE001
                s = round(time.perf_counter() - t, 3)
                results.append({"step": name, "kind": kind, "s": s, "note": "STUCK: " + type(e).__name__ + " " + " | ".join(str(e).splitlines())[:900]})
                print(f"{s:8.3f}  {name}   STUCK ({type(e).__name__})", flush=True)
                if idle:
                    idle.close()
                    idle = None
                recover(before)
                return False
            finally:
                if idle:
                    idle.close()

        def recover(url):
            pg = fresh()
            pg.goto(url if url.startswith(base) else base + "/#/shipments")
            drawn()

        def goto(h):
            state["pg"].goto(base + "/" + h)
            drawn(h)

        def nav(label):
            return lambda: state["pg"].locator("#nav button", has_text=label).first.click()

        pg = fresh()
        step("open the page (Shipments, cold)", lambda: pg.goto(base + "/"), lambda: drawn(), kind="jump")
        for label in ("Claims", "Carriers", "Orders", "Review", "Shipments"):
            step(f"entry: {label}", nav(label))
        # lists: next page, sort, filter, Find
        step("Shipments: next page", lambda: state["pg"].get_by_role("button", name="Next page").click(),
             lambda: state["pg"].wait_for_function("document.querySelector('.pager span') && document.querySelector('.pager span').textContent.startsWith('Page 2')", timeout=ms))
        step("Shipments: sort by New total", lambda: state["pg"].locator("button.hb", has_text="New total").click(),
             lambda: state["pg"].wait_for_selector('th[aria-sort="ascending"]', timeout=ms))
        step("Shipments: filter a column", lambda: state["pg"].locator('input[aria-label="Filter Shipment"]').fill("0019"),
             lambda: state["pg"].wait_for_function("/^\\d+ of 813 shown|of \\d+ of 813 shown/.test(document.querySelector('[aria-live=polite]').textContent) && !document.querySelector('[aria-live=polite]').textContent.startsWith('1–50 of 813')", timeout=ms))
        step("Shipments: Clear filters", lambda: state["pg"].get_by_role("button", name="Clear filters").click(),
             lambda: state["pg"].wait_for_function("document.querySelector('[aria-live=polite]').textContent.startsWith('1–50 of 813')", timeout=ms))
        step("Shipments: Find", lambda: (state["pg"].locator("#find").fill(gid), state["pg"].locator("#find").press("Enter")))
        step("link: shipment (from the list)", lambda: state["pg"].locator(f'a[href="#/shipment/{quote(gid, safe="")}"]').first.click())
        step("Back (to the list)", lambda: state["pg"].go_back())
        step("Forward (to the shipment)", lambda: state["pg"].go_forward())
        step("link: claim (from the shipment page)", lambda: state["pg"].locator('td a[href^="#/claim/"]').first.click())
        step("claim page: Next", lambda: state["pg"].get_by_role("button", name="Next", exact=True).click())
        step("claim page: Previous", lambda: state["pg"].get_by_role("button", name="Previous", exact=True).click())
        step("link: other claim of the shipment (ledger)", lambda: state["pg"].locator('.lgc a[href^="#/claim/"], section.lp a[href^="#/claim/"]').first.click())
        step("link: carrier (breadcrumb)", lambda: state["pg"].locator('a[href^="#/carrier/"]').first.click())
        step("carrier page: By claim", lambda: state["pg"].get_by_role("button", name="By claim").click())
        step("entry: Carriers", nav("Carriers"))
        step("link: carrier (largest, from the list)", lambda: state["pg"].locator(f'a[href="#/carrier/{quote(carrier, safe="")}"]').first.click())
        step("entry: Claims", nav("Claims"))
        step("Claims: flag-type chip", lambda: state["pg"].locator("button.chip").nth(3).click(),
             lambda: state["pg"].wait_for_selector('button.chip[aria-pressed="true"]', timeout=ms))
        step("Claims: next page", lambda: state["pg"].get_by_role("button", name="Next page").click(),
             lambda: state["pg"].wait_for_function("document.querySelector('.pager span') && document.querySelector('.pager span').textContent.startsWith('Page 2')", timeout=ms))
        step("link: claim (from the Claims list)", lambda: state["pg"].locator('td a[href^="#/claim/"]').first.click())
        step("entry: Orders", nav("Orders"))
        step("Dictionary", lambda: state["pg"].locator("#dict").click())
        # the claim page and its operations
        ch = "#/claim/" + quote(did, safe="")
        step("open a claim by address", lambda: state["pg"].goto(base + "/" + ch), lambda: drawn(ch), kind="jump")
        has_ledger = state["pg"].locator(".lgc").count() > 0
        pg_ = lambda: state["pg"]  # noqa: E731
        arb = lambda text: pg_().locator("button.arbb", has_text=text).first  # noqa: E731
        badge = lambda label: pg_().wait_for_function(  # noqa: E731
            "l => [...document.querySelectorAll('h1 ~ .bd')].some(b => b.textContent.trim() === l)", arg=label, timeout=ms)
        has = lambda text: pg_().wait_for_function(  # noqa: E731
            "t => [...document.querySelectorAll('#app button.tb')].some(b => b.textContent.trim() === t)", arg=text, timeout=ms)
        hasnt = lambda text: pg_().wait_for_function(  # noqa: E731
            "t => ![...document.querySelectorAll('#app button.tb')].some(b => b.textContent.trim() === t)", arg=text, timeout=ms)
        lbtn = lambda text: pg_().locator("#app button.tb", has_text=text).first  # noqa: E731
        # task 40e: everything of the claim is locked until Make changes
        step("decision: Make changes (unlock)", lambda: arb("Make changes").click(),
             lambda: pg_().wait_for_selector(".lgc .lks:has-text('Unlocked')", timeout=ms))

        def edit_amount():
            pg_().locator(".lgc tr.lr.mine .amt[data-amt]").first.dblclick()
            inp = pg_().locator(".lgc .ain").first
            inp.fill("123.45")
            inp.press("Enter")
        step("ledger: double-click an amount, type, Enter", edit_amount,
             lambda: pg_().wait_for_function("document.querySelector('.lgc').textContent.includes('123.45') && !document.querySelector('.lgc .ain')", timeout=ms))
        step("ledger: Take out", lambda: lbtn("Take out").click(), lambda: has("Restore"))
        step("ledger: Restore", lambda: lbtn("Restore").click(), lambda: hasnt("Restore"))
        if pg_().locator("#app button.tb", has_text="Dismiss").count():
            step("ledger: Dismiss a suggestion", lambda: lbtn("Dismiss").click(), lambda: has("Undo"))
            step("ledger: Undo the dismissal", lambda: lbtn("Undo").click(), lambda: hasnt("Undo"))
            step("ledger: Confirm a suggestion", lambda: lbtn("Confirm").click(), lambda: has("Undo"))

        def edit_original():
            pg_().locator(".lgc [data-row=ORIGINAL] .amt").first.dblclick()
            inp = pg_().locator(".lgc .ain").first
            inp.fill("1000")
            inp.press("Enter")
        step("ledger: double-click Original, type, Enter", edit_original,
             lambda: pg_().wait_for_function("document.querySelector('.lgc').textContent.includes('1,000.00')", timeout=ms))

        def change_value():
            inp = pg_().locator('input[aria-label^="Value of"]').last
            inp.fill("77.00")
            inp.press("Tab")
        sum0 = pg_().locator(".arbb").nth(1).inner_text()
        step("reading: change a value (shown before saving)", change_value,
             lambda: pg_().wait_for_function("t => document.querySelectorAll('.arbb')[1].innerText !== t", arg=sum0, timeout=ms))
        step("decision: Save changes", lambda: arb("Save changes").click(),
             lambda: pg_().wait_for_selector("button.arbb >> text=Changed by you", timeout=ms))
        step("decision: No changes needed (asks before undoing)", lambda: arb("No changes needed").click(),
             lambda: pg_().wait_for_selector(".undoq", timeout=ms))
        step("decision: cancel, the changes stay", lambda: pg_().locator(".undoq button", has_text="Cancel").click(),
             lambda: pg_().wait_for_selector(".undoq", state="detached", timeout=ms))
        arb("No changes needed").click()
        pg_().wait_for_selector(".undoq", timeout=ms)
        step("decision: confirm, the changes are undone", lambda: pg_().locator(".undoq button.btn").click(), lambda: badge("No changes needed"))
        step("decision: undo No changes needed (click again)", lambda: arb("No changes needed").click(),
             lambda: pg_().wait_for_function("![...document.querySelectorAll('h1 ~ .bd')].some(b => b.textContent.trim() === 'No changes needed')", timeout=ms))
        step("decision: Hold for later", lambda: pg_().locator("button.lk", has_text="Hold for later").click(), lambda: badge("On hold"))
        step("decision: undo the hold", lambda: pg_().locator("button.lk", has_text="On hold").click(),
             lambda: pg_().wait_for_function("![...document.querySelectorAll('h1 ~ .bd')].some(b => b.textContent.trim() === 'On hold')", timeout=ms))
        step("audit trail: every step above is listed", lambda: None,
             lambda: pg_().wait_for_function("document.querySelectorAll('.aud table.at tbody tr').length >= 12", timeout=ms))
        # the review queue
        step("entry: Shipments", nav("Shipments"))
        step("Start review (opens the first claim)", lambda: state["pg"].get_by_role("button", name="Start review").click())
        step("batch: No changes needed, next claim", lambda: arb("No changes needed").click())
        step("batch: Hold for later, next claim", lambda: state["pg"].locator("button.lk", has_text="Hold for later").click())
        step("entry: Review (queue and log)", nav("Review"))
        step("Review: Continue review", lambda: state["pg"].get_by_role("button", name="Continue review").click())
        step("link: Review queue (breadcrumb)", lambda: state["pg"].locator('a[href="#/review"]').first.click())
        step("entry: Shipments (after reviewing)", nav("Shipments"))
        step("entry: Claims (after reviewing)", nav("Claims"))
        step("entry: Carriers (after reviewing)", nav("Carriers"))
        # everything made to be dragged: the column edges of every list, and the dividers of the claim page
        def drag(loc, dx):
            box = loc.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + min(box["height"] / 2, 60)
            m = state["pg"].mouse
            m.move(x, y); m.down(); m.move(x + dx / 2, y, steps=3); m.move(x + dx, y, steps=3); m.up()

        def col_drag(table):
            goto("#/" + table)
            col = state["pg"].locator("table.t colgroup col").first
            w0 = col.evaluate("e => parseFloat(e.style.width)")
            step(f"drag: column edge on {table}", lambda: drag(state["pg"].locator("table.t thead .rz").first, 70),
                 lambda: state["pg"].wait_for_function("w => parseFloat(document.querySelector('table.t colgroup col').style.width) >= w + 60", arg=w0, timeout=ms))
        for table in ("shipments", "claims", "carriers", "orders", "review"):
            col_drag(table)
        goto("#/shipment/" + quote(gid, safe=""))
        w0 = state["pg"].locator("table.t colgroup col").first.evaluate("e => parseFloat(e.style.width)")
        step("drag: column edge on a shipment's claims", lambda: drag(state["pg"].locator("table.t thead .rz").first, 70),
             lambda: state["pg"].wait_for_function("w => parseFloat(document.querySelector('table.t colgroup col').style.width) >= w + 60", arg=w0, timeout=ms))
        goto(ch)                               # task 40c: one layout; its two dividers (a page before it: what it has)
        handles = state["pg"].locator("button.hd")
        n = handles.count()
        if not n:
            results.append({"step": "drag: claim page dividers", "kind": "op", "s": None, "note": "NOT DRAGGABLE: the page has no divider to drag"})
            print("          drag: claim page dividers   NOT DRAGGABLE (no divider)", flush=True)
        for k in range(n):
            panel = "section.lp" if k == 0 else "section.mid"
            if not state["pg"].locator(panel).count():
                panel = "section.lp"
            w0 = state["pg"].locator(panel).first.bounding_box()["width"]
            step(f"drag: claim page divider {k + 1} of {n}", lambda k=k: drag(handles.nth(k), 60),
                 lambda panel=panel, w0=w0: state["pg"].wait_for_function(
                     "a => Math.abs(document.querySelector(a[0]).getBoundingClientRect().width - a[1]) > 30", arg=[panel, w0], timeout=ms))
        # selecting a number: the reading, the carrier text and the ledger line are marked together
        if state["pg"].locator(".jr .src").count() and has_ledger:
            step("parse table: select a number", lambda: state["pg"].locator(".jr .src").first.click(),
                 lambda: state["pg"].wait_for_function("!!document.querySelector('.jr.sel')", timeout=ms))
        b.close()
    srv.shutdown()
    srv.server_close()
    app.store.close()
    shutil.rmtree(tmp, ignore_errors=True)
    out = {"root": str(a.root), "db_claims": len(data.claims), "db_shipments": len(data.shipments), "shipment": gid,
           "idle_connection": a.idle_connection, "steps": results}
    if a.out:
        a.out.write_text(json.dumps(out, indent=1))
    return out


def main() -> None:
    out = run()
    rs = out["steps"]
    bad = [r for r in rs if r["s"] is None or "STUCK" in (r["note"] or "") or r["s"] > (JUMP_LIMIT if r["kind"] == "jump" else OP_LIMIT)]
    print(f"steps {len(rs)}; slowest jump {max((r['s'] or 0) for r in rs if r['kind'] == 'jump')} s (limit {JUMP_LIMIT}); "
          f"slowest operation {max((r['s'] or 0) for r in rs if r['kind'] == 'op')} s (limit {OP_LIMIT}); over a limit, stuck or not draggable: {len(bad)}")
    for r in bad:
        print("  ", r["step"], r["s"], (r["note"] or "")[:160])


if __name__ == "__main__":
    main()
