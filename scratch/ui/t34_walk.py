"""Task 34: walk every page of the review page in headless Chromium on one run database and record what a person
would hit: console errors, failed requests, time to a painted page, table cells whose ids or amounts wrap, column
heads broken inside a word, horizontal overflow. Screenshots per page and width. The run database is opened
read-only by the app; review actions go to a temporary review file. Prints counts only.

  uv run python scratch/ui/t34_walk.py --db <run.sqlite> --out <folder> [--widths 1512 1280] [--tag before]
"""

from __future__ import annotations

import argparse
import json
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from freight_lineitems.review_app import App, ReviewServer

WRAP_JS = """() => {
  const out = {cells: 0, wrapped_id: 0, wrapped_amount: 0, examples: [], heads_midword: [], overflow: 0};
  for (const t of document.querySelectorAll('table.t')) {
    const heads = [...t.querySelectorAll('thead tr:first-child th')];
    heads.forEach((th) => {
      const b = th.querySelector('button') || th; const txt = b.textContent.replace(/[▲▼]/g, '').trim();
      const lh = parseFloat(getComputedStyle(b).lineHeight) || 18;
      // a head that wraps although none of its words is wider than the column was broken inside a word if a
      // single word needs more than one line
      const words = txt.split(/\\s+/); const r = document.createRange(); r.selectNodeContents(b);
      const lines = r.getClientRects().length;
      const cs = getComputedStyle(b); const inner = b.getBoundingClientRect().height - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
      // a head broken inside a word: some line holds only part of a word (more lines than the words need)
      if (Math.round(inner / lh) > words.length) out.heads_midword.push(txt);
    });
    const num = heads.map((th) => th.classList.contains('num'));
    for (const tr of t.querySelectorAll('tbody tr')) {
      [...tr.children].forEach((td, j) => {
        out.cells++;
        const el = td.querySelector('a, span.bd') || td; const txt = td.textContent.trim();
        const r = document.createRange(); r.selectNodeContents(el);
        const tops = new Set([...r.getClientRects()].map((x) => Math.round(x.top)));
        if (tops.size > 1) {
          const isAmount = num[j] || /^-?[\\d,]+\\.\\d\\d$/.test(txt);
          const isId = /^[A-Z]+\\.[\\w.-]+$|^\\d{6,}$|^[\\w-]{8,}$/.test(txt) && !/\\s/.test(txt);
          if (isAmount) out.wrapped_amount++; if (isId) out.wrapped_id++;
          if ((isAmount || isId) && out.examples.length < 6) out.examples.push(heads[j] ? heads[j].textContent.trim() + ': ' + txt : txt);
        }
      });
    }
  }
  out.truncated = 0; out.trunc_examples = [];
  for (const td of document.querySelectorAll('table.t td.nw')) {
    if (td.scrollWidth > td.clientWidth + 1) { out.truncated++; if (out.trunc_examples.length < 4) out.trunc_examples.push(td.textContent.trim()); }
  }
  out.overflow = document.documentElement.scrollWidth > innerWidth + 1 ? document.documentElement.scrollWidth - innerWidth : 0;
  return out;
}"""

PAGES = ["#/shipments", "#/claims", "#/carriers", "#/orders", "#/review", "#/dictionary",
         "#/carrier/{carrier}", "#/carrier/{carrier}?gran=claims", "#/shipment/{gid}", "#/claim/{did}"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--widths", nargs="+", type=int, default=[1512, 1280])
    ap.add_argument("--tag", default="walk")
    ap.add_argument("--did", default=None)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    app = App(Path(a.db), tmp / "walk.review.sqlite", "walker")
    srv = ReviewServer(app, 0); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    sh = next(iter(app.data.shipments.values()))
    multi = max(app.data.shipments.values(), key=lambda s: len(s.claim_ids))
    did = a.did or multi.claim_ids[-1]
    fill = {"carrier": sh.carrier, "gid": multi.gid, "did": did}
    report = []
    with sync_playwright() as p:
        try:
            br = p.chromium.launch(headless=True)
        except Exception:  # noqa: BLE001
            br = p.chromium.launch(channel="chrome", headless=True)
        for w in a.widths:
            ctx = br.new_context(viewport={"width": w, "height": 1000})
            pg = ctx.new_page()
            errs, failed = [], []
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
            pg.on("requestfailed", lambda r: failed.append(r.url))
            pg.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            for ph in PAGES:
                h = ph.format(**{k: v.replace("#", "%23") for k, v in fill.items()})
                e0, f0 = len(errs), len(failed)
                t0 = time.time()
                pg.goto(base + "/" + h)
                pg.reload()                       # a hash-only change does not reload; each page is measured from a full load
                pg.wait_for_load_state("networkidle")
                pg.wait_for_selector("main h1")
                dt = time.time() - t0
                info = pg.evaluate(WRAP_JS)
                name = h.strip("#/").replace("/", "_").replace("?", "_").replace("%23", "") or "home"
                pg.screenshot(path=str(out / f"{a.tag}-{w}-{name}.png"), full_page=False)
                report.append({"width": w, "page": ph, "seconds": round(dt, 2), "console_errors": errs[e0:], "failed": failed[f0:],
                               **{k: v for k, v in info.items()}})
            ctx.close()
        br.close()
    srv.shutdown(); app.store.close()
    (out / f"{a.tag}-walk.json").write_text(json.dumps(report, indent=1))
    for r in report:
        print(f"{r['width']} {r['page']:34s} {r['seconds']:5.2f}s cells {r['cells']:5d} wrapped id {r['wrapped_id']:4d} "
              f"amount {r['wrapped_amount']:4d} cut {r.get('truncated', 0)} heads-midword {len(r['heads_midword'])} overflow {r['overflow']} "
              f"errors {len(r['console_errors'])} failed {len(r['failed'])} {r['examples'][:2]}")


if __name__ == "__main__":
    main()
