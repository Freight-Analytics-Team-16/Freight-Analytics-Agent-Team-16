"""Task 40 part 2: screenshots of the claim page with the rebuilt shipment ledger, in both layouts and at two widths,
before and after one interaction sequence (one amount changed, one line taken out, one suggestion confirmed).

The run database is opened read-only. Every review action goes to a temporary review file in a temporary folder
(never next to the database). The shipment is picked by rule: at least two claims and at least one suggestion; one
with a suspected duplicate (STRICT) first, else a possible relation; then one with at least two counted lines the
suggestion does not name (so an amount can be changed and another line taken out); fewest claims first, then the id.
The suggestion is confirmed first: changing an amount of a suspected duplicate would end the suggestion.
The screenshots show real rows: they are written under data/ (git-ignored) and must not be copied into tracked files.

  uv run python scratch/ui/t40_shots.py [--db data/interim/eval/t40/new/run.sqlite] [--out data/interim/eval/t40/shots]
"""

from __future__ import annotations

import argparse
import tempfile
import threading
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

import freight_lineitems.review_app as RA

ROOT = Path(__file__).resolve().parents[2]
SIZES = ((1512, 945), (1280, 800))
LAYOUTS = ("A", "B")


def pick(app: RA.App) -> tuple[str, str, dict]:
    """(shipment id, claim to open, the suggestion to confirm)."""
    best = None
    for gid, sh in app.data.shipments.items():
        sugs = sh.stored.get("suggestions") or []
        if len(sh.claim_ids) < 2 or not sugs:
            continue
        strict = [s for s in sugs if s["strength"] == "STRICT"]
        sug = (strict or sugs)[0]
        free = [ln for ln in sh.stored.get("lines") or [] if ln["status"] == "COUNTED" and ln["line_id"] not in sug["removes"]]
        key = (0 if strict else 1, 0 if len(free) >= 2 else 1, len(sh.claim_ids), gid)
        if best is None or key < best[0]:
            best = (key, gid, sug)
    if best is None:
        raise SystemExit("no shipment with two claims and a suggestion in this run")
    _, gid, sug = best
    return gid, sug["claim"], sug


def launch(p):
    for kw in ({}, {"channel": "chrome"}):
        try:
            return p.chromium.launch(headless=True, **kw)
        except Exception:  # noqa: BLE001
            continue
    raise SystemExit("no Chromium for Playwright (uv run playwright install chromium)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data/interim/eval/t40/new/run.sqlite"))
    ap.add_argument("--out", default=str(ROOT / "data/interim/eval/t40/shots"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    app = RA.App(Path(a.db), Path(tempfile.mkdtemp(prefix="t40-shots-")) / "shots.review.sqlite", "shots")
    srv = RA.ReviewServer(app, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    gid, did, sug = pick(app)
    print("shipment", gid, "claims", len(app.data.shipments[gid].claim_ids), "suggestion", sug["strength"])
    files = []

    def shoot(b, tag: str) -> None:
        for lay in LAYOUTS:
            for w, h in SIZES:
                pg = b.new_context(viewport={"width": w, "height": h}).new_page()
                pg.goto(f"{base}/#/claim/{quote(did, safe='')}?layout={lay}")
                pg.wait_for_selector('#app[aria-busy="false"] .lgc')
                wide = pg.evaluate("document.documentElement.scrollWidth > innerWidth")
                path = out / f"t40-{tag}-layout{lay}-{w}x{h}.png"
                pg.screenshot(path=str(path), full_page=True)
                files.append(path)
                print(path, "HORIZONTAL SCROLL" if wide else "")
                pg.context.close()

    with sync_playwright() as p:
        b = launch(p)
        shoot(b, "1-before")
        # one interaction sequence, with real clicks: an amount changed, a line taken out, the suggestion confirmed
        rows = [r for r in app.claim(did, False)["shipment_ledger"]["rows"] if r["row"] == "LINE" and r["in_total"]]
        free = [r for r in rows if r["line_id"] not in sug["removes"]] or rows
        edit, take = free[0], (free[1] if len(free) > 1 else None)
        pg = b.new_context(viewport={"width": 1512, "height": 945}).new_page()
        pg.goto(f"{base}/#/claim/{quote(did, safe='')}?layout=B")
        pg.wait_for_selector('#app[aria-busy="false"] .lgc')
        pg.locator(f'.lgc .ls[data-sug="{sug["key"]}"]').get_by_role("button", name="Confirm").click()
        pg.wait_for_selector(f'.lgc .ls[data-sug="{sug["key"]}"][data-state="CONFIRMED"]')
        cell = pg.locator(f'.lgc [data-line="{edit["line_id"]}"] .amt')
        cell.dblclick()
        new = format(Decimal(edit["raw"]) + Decimal("12.50"), "f")
        pg.locator(".lgc .ain").fill(new)
        pg.keyboard.press("Enter")
        pg.wait_for_selector(f'.lgc [data-line="{edit["line_id"]}"] .amt.chg')
        if take is not None:
            pg.locator(f'.lgc [data-line="{take["line_id"]}"]').get_by_role("button", name="Take out").click()
            pg.wait_for_selector(f'.lgc [data-line="{take["line_id"]}"].out')
        pg.context.close()
        shoot(b, "2-after")
        b.close()
    srv.shutdown()
    srv.server_close()
    app.store.close()
    print("ok", len(files), "files in", out)


if __name__ == "__main__":
    main()
