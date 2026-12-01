"""Task 42: walk the import entry in a real browser (Playwright, Chromium) against a running `uv run freight-app`, and
take screenshots of every step: Shipments with no batch, the import page, a refused file, the confirmation screen,
the progress, an interrupted batch and its resume, the summary, Shipments with the new batch, Start review, the
Review page, and a second import of the same file.

The server runs separately (so it can be stopped half way for the resume check). Screenshots of real batches show real
rows: write them under data/ or CC-response/ (git-ignored), never into tracked files.

  uv run python scratch/import/t42_walk.py --port 8770 --out <dir> <step> [args]
    empty                                  Shipments with nothing imported, then the import page
    refuse  --file F                       upload F and take the refusal
    start   --file F [--until N]           upload F, confirm, start; wait until N claims are processed (default: done)
    resume  --batch B                      the interrupted batch page, Resume, wait until done, summary
    wait    --batch B                      wait until B is done, summary
    review  --batch B [--rate 10]          open B in Shipments, Start review, the first claim, the Review page
    dup     --file F                       upload F again: the duplicate message
Prints what each step saw (counts and states only).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

W, H = 1512, 945


def shot(page, out: Path, name: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out / f"{name}.png"), full_page=True)
    print("shot", name)


def ready(page) -> None:
    page.wait_for_selector("#app[aria-busy=false]", timeout=60_000)


def status(page, batch: str) -> dict:
    return page.evaluate("async (b) => (await fetch('/api/import/status?batch=' + encodeURIComponent(b))).json()", batch)


def upload(page, file: Path) -> None:
    page.goto(page.base + "/#/import")
    ready(page)
    page.set_input_files("#import-file", str(file))
    page.wait_for_function("() => !document.body.innerText.includes('Checking ')", timeout=60_000)
    page.wait_for_timeout(300)


def wait_done(page, batch: str, until: int | None, timeout_s: int = 3600) -> dict:
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout_s:
        s = status(page, batch)
        if (s["n_done"], s["state"]) != last:
            print(f"  {time.time() - t0:6.0f}s  {s['state']}  {s['n_done']} of {s['n_total']}")
            last = (s["n_done"], s["state"])
        if s["state"] != "RUNNING" or (until is not None and s["n_done"] >= until):
            return s
        time.sleep(3)
    raise SystemExit("timed out")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--file", type=Path)
    ap.add_argument("--batch")
    ap.add_argument("--until", type=int)
    ap.add_argument("--rate", type=int, default=10)
    ap.add_argument("--prefix", default="")
    a = ap.parse_args()
    out, pre = a.out, a.prefix
    with sync_playwright() as p:
        br = p.chromium.launch()
        page = br.new_page(viewport={"width": W, "height": H})
        page.base = f"http://127.0.0.1:{a.port}"
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        if a.step == "empty":
            page.goto(page.base + "/#/shipments")
            ready(page)
            shot(page, out, pre + "01-shipments-no-batch")
            page.click("text=Import an export")
            ready(page)
            shot(page, out, pre + "02-import-choose")
        elif a.step == "refuse":
            upload(page, a.file)
            shot(page, out, pre + "03-refused-" + a.file.stem)
            print(" ", page.inner_text("div.problem")[:400].replace("\n", " | "))
        elif a.step == "start":
            upload(page, a.file)
            shot(page, out, pre + "04-confirm-" + a.file.stem)
            print("  model on the confirmation screen:", page.inner_text("#import-model"))
            page.click("#import-start")
            page.wait_for_function("() => location.hash.startsWith('#/import/')", timeout=60_000)
            bid = page.evaluate("() => decodeURIComponent(location.hash.split('/')[2])")
            print("  batch", bid)
            ready(page)
            page.wait_for_timeout(4000)
            shot(page, out, pre + "05-progress-" + a.file.stem)
            s = wait_done(page, bid, a.until)
            page.wait_for_timeout(2000)
            shot(page, out, pre + ("06-summary-" if s["state"] == "DONE" else "05b-progress-") + a.file.stem)
            print(json.dumps({k: s[k] for k in ("batch_id", "state", "n_done", "n_total", "summary")}))
        elif a.step in ("resume", "wait"):
            page.goto(page.base + "/#/import/" + a.batch)
            ready(page)
            if a.step == "resume":
                shot(page, out, pre + "07-interrupted")
                page.click("#import-resume")
                page.wait_for_timeout(3000)
                ready(page)
                shot(page, out, pre + "08-resumed-progress")
            s = wait_done(page, a.batch, None)
            page.goto(page.base + "/#/import/" + a.batch)
            ready(page)
            shot(page, out, pre + "09-summary")
            print(json.dumps({k: s[k] for k in ("batch_id", "state", "n_done", "n_total", "summary")}))
        elif a.step == "review":
            page.goto(page.base + "/#/import/" + a.batch)
            ready(page)
            page.click("#import-open")
            page.wait_for_function("() => location.hash === '#/shipments'", timeout=60_000)
            ready(page)
            page.wait_for_timeout(500)
            shot(page, out, pre + "10-shipments-batch")
            page.click(f"button:text-is('{a.rate}%')")
            ready(page)
            page.click("button:text-is('Start review')")
            page.wait_for_function("() => location.hash.startsWith('#/claim/')", timeout=60_000)
            ready(page)
            page.wait_for_timeout(800)
            shot(page, out, pre + "11-first-claim")
            page.goto(page.base + "/#/review")
            ready(page)
            shot(page, out, pre + "12-review")
            rv = page.evaluate("async () => (await fetch('/api/review')).json()")
            print(json.dumps({k: rv[k] for k in ("started", "rate_pct", "n_queue", "n_mandatory", "n_spot", "plan")}))
        elif a.step == "dup":
            upload(page, a.file)
            shot(page, out, pre + "13-duplicate-" + a.file.stem)
            print(" ", page.inner_text("div.problem")[:400].replace("\n", " | "))
        else:
            raise SystemExit(f"unknown step {a.step}")
        if errors:
            print("PAGE ERRORS:", errors)
        br.close()


if __name__ == "__main__":
    main()
