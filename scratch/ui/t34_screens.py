"""Task 34: screenshots of the main screens for the report (before / after a fix). The run database is opened
read-only; review actions (Start review, Parsed incorrectly) go to a temporary review file.

  uv run python scratch/ui/t34_screens.py --db <run.sqlite> --out <folder> --tag after [--page <review_app.html>]
"""

from __future__ import annotations

import argparse
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

import freight_lineitems.review_app as RA

SHOTS = [  # name, width, hash, action
    ("shipments", 1512, "#/shipments", None), ("shipments", 1280, "#/shipments", None),
    ("claims", 1280, "#/claims", None), ("orders", 1280, "#/orders", None), ("carriers", 1512, "#/carriers", None),
    ("carrier", 1512, "#/carrier/{carrier}", None), ("shipment", 1512, "#/shipment/{gid}", None),
    ("claim", 1280, "#/claim/{did}", None), ("claim", 1512, "#/claim/{did}", None),
    ("claim-edit", 1280, "#/claim/{did}", "edit"), ("review", 1512, "#/review", "start"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="after")
    ap.add_argument("--page", default=None)
    ap.add_argument("--did", default="dev#r220")
    a = ap.parse_args()
    if a.page:
        RA.PAGE_PATH = Path(a.page)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    app = RA.App(Path(a.db), Path(tempfile.mkdtemp()) / "shots.review.sqlite", "shots")
    srv = RA.ReviewServer(app, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    c = app.data.claims[a.did]
    fill = {"carrier": app.data.shipments[c.gid].carrier, "gid": c.gid, "did": a.did.replace("#", "%23")}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        for name, w, h, action in SHOTS:
            pg = b.new_context(viewport={"width": w, "height": 1000}).new_page()
            if action == "start":
                pg.goto(base + "/#/shipments"); pg.wait_for_timeout(1500)
                pg.get_by_role("button", name="Start review").click(); pg.wait_for_timeout(1500)
            pg.goto(base + "/" + h.format(**fill)); pg.reload(); pg.wait_for_timeout(1800)
            if action == "edit":
                pg.locator("button.arbb", has_text="Parsed incorrectly").click(); pg.wait_for_timeout(1200)
            pg.screenshot(path=str(out / f"{a.tag}-{name}-{w}.png"))
            pg.context.close()
        b.close()
    srv.shutdown(); app.store.close()
    print("ok", out)


if __name__ == "__main__":
    main()
