"""Task 40c: every number of the claim page against the run database, by program.

For every claim of the run (a copy of the database, a temporary review file, a real browser): the ledger's Original
row, every line's amount and running balance, the New total row, and the one line of the decision column ("This claim
adds ... New total ..."). The expected values are read from the stored shipment result in the database
(`shipment_result.result`: `original_amount`, `ledger`, `new_total`), not from the page's own server code.

  uv run python scratch/ui/t40c_numbers.py --db <run.sqlite> [--out result.json] [--limit N]

Prints counts only: claims compared, numbers compared, differences (with the claim id and the two values).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
import threading
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]

READ_JS = """() => {
  const txt = (e) => { if (!e) return null; const c = e.cloneNode(true); c.querySelectorAll('s,.q').forEach(x => x.remove()); return c.textContent.trim(); };
  const q = (s) => document.querySelector(s);
  return {
    original: [txt(q('.lgc [data-row=ORIGINAL] .amt')), txt(q('.lgc [data-row=ORIGINAL] .bal'))],
    lines: [...document.querySelectorAll('.lgc [data-row=LINE]')].map(r => [r.dataset.line, txt(r.querySelector('.amt')), txt(r.querySelector('.bal'))]),
    total: txt(q('.lgc [data-row=TOTAL] .bal')),
    adds: txt(q('.sum1 [data-sum=adds]')), sum_total: txt(q('.sum1 [data-sum=total]')),
    // task 40g: a suggestion is shown once, in the issues of the claim it belongs to (no row in the ledger)
    suggestions: [...new Set([...document.querySelectorAll('.issl .isg[data-sug]')].map(r => r.dataset.sug))].sort(),
    ledger_suggestion_rows: document.querySelectorAll('.lgc [data-row=SUGGESTION]').length,
  }; }"""


def money(x) -> str:
    return f"{Decimal(str(x)):,.2f}"


def expected(result: dict, did: str) -> dict:
    led = result["ledger"]
    mine = sum((Decimal(e["amount"]) for e in led[1:] if e["claim"] == did and e["action"] == "PROCESS"), Decimal(0))
    return {"original": [money(result["original_amount"]), money(led[0]["balance"])],
            "lines": [[e["line_id"], money(e["amount"]), money(e["balance"])] for e in led[1:]],
            "total": money(result["new_total"]),
            "adds": ("+" if mine > 0 else "") + money(mine), "sum_total": money(result["new_total"]),
            # two findings can suggest the same thing (same flag, same lines to take out: one key); the page shows it once
            "suggestions": sorted({s["key"] for s in result.get("suggestions") or [] if s["claim"] == did}),
            "ledger_suggestion_rows": 0}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    from playwright.sync_api import sync_playwright
    from freight_lineitems.review_app import App, ReviewServer
    tmp = Path(tempfile.mkdtemp(prefix="t40c-"))
    db = tmp / "run.sqlite"
    shutil.copyfile(a.db, db)
    con = sqlite3.connect(db)
    stored = {gid: json.loads(res) for gid, res in con.execute("SELECT shipment_gid, result FROM shipment_result")}
    con.close()
    app = App(db, tmp / "review.sqlite", "numbers")
    srv = ReviewServer(app, 0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    todo = [(gid, did) for gid, r in stored.items() if r.get("original_amount") not in (None, "", "None")
            for did in [e["expl_id"] for e in r["explanations"]]]
    skipped = sum(len(r["explanations"]) for r in stored.values()) - len(todo)
    if a.limit:
        todo = todo[: a.limit]
    diffs, n_numbers = [], 0
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_context(viewport={"width": 1512, "height": 950}).new_page()
        for gid, did in todo:
            h = "#/claim/" + quote(did, safe="")
            pg.goto(base + "/" + h)
            pg.wait_for_selector(f'#app[aria-busy="false"][data-route="{h}"]', state="attached", timeout=20000)
            got, want = pg.evaluate(READ_JS), expected(stored[gid], did)
            if got["adds"] is None and got["sum_total"] is None:      # task 40f: the line of the decision column is gone
                want.pop("adds"), want.pop("sum_total")               # (the same numbers are the ledger's, compared above)
                # instead: the numbers the parse table counts in the total are exactly this claim's ledger lines
                want["counted"] = sorted(e["line_id"] for e in stored[gid]["ledger"][1:] if e["claim"] == did and e["action"] == "PROCESS")
                got["counted"] = sorted(did + ":" + x for x in pg.evaluate(
                    "[...document.querySelectorAll('table.rt tr.jr')].filter(r => r.querySelector('td[data-field=counted]').textContent.trim().startsWith('Yes')).map(r => r.dataset.nid)"))
            for k in want:
                n_numbers += 2 * len(want[k]) if k in ("lines", "suggestions") else (2 if k == "original" else len(want[k]) if k == "counted" else 1)
                if got[k] != want[k]:
                    diffs.append({"claim": did, "shipment": gid, "what": k, "page": got[k], "database": want[k]})
        b.close()
    srv.shutdown()
    out = {"claims_compared": len(todo), "claims_without_an_original_amount": skipped, "numbers_compared": n_numbers,
           "differences": len(diffs), "items": diffs[:50]}
    if a.out:
        a.out.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "items"}), *[json.dumps(d)[:300] for d in diffs[:6]], sep="\n")


if __name__ == "__main__":
    main()
