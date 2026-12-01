"""Task 40b: the review page at the size of the full development split, in a real browser (Playwright, real clicks).

The earlier browser tests run on the 66-claim synthetic run and never met the faults a reviewer met on the full data:
links that took tens of seconds, a page that stopped answering after a click, dividers that could not be dragged,
"Processed" cut in two. This file walks the whole page (scratch/ui/t40b_timing.py, the script behind the timing table
of the task-40b report) and checks every step against the two limits: a move to another page within 1 second, an
operation inside a page within 0.3 seconds. During every step one unused connection to the server is held open, as a
browser that connects ahead does; that is what made the page hang.

Two databases: a copy of the full development run when it is on this machine (git-ignored: FL_FULL_DEV_DB, or
data/interim/eval/t40/new/run.sqlite; 908 claims on 813 shipments), and always the synthetic run built at the same
size (tests/ui_synth.py, full_size), so a clean clone runs the same walk. Nothing of the real run is printed or
asserted on except counts and seconds.
"""

import os
import shutil
import sys
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "ui"))
import t40b_timing as W  # noqa: E402
import ui_synth  # noqa: E402
from test_ui_browser import Page, Server, _enc, browser  # noqa: E402,F401

REAL = Path(os.environ.get("FL_FULL_DEV_DB") or ROOT / "data" / "interim" / "eval" / "t40" / "new" / "run.sqlite")
# what the walk must have done (prefixes of step names): every entry, every list operation, every kind of link and
# Back, everything that can be dragged, every operation of the claim page
REQUIRED = (
    "open the page", "entry: Shipments", "entry: Claims", "entry: Carriers", "entry: Orders", "entry: Review",
    "Shipments: next page", "Shipments: sort", "Shipments: filter", "Shipments: Clear filters", "Shipments: Find",
    "Claims: flag-type chip", "Claims: next page", "Dictionary",
    "link: shipment", "link: claim (from the shipment page)", "link: claim (from the Claims list)",
    "link: other claim", "link: carrier (breadcrumb)", "link: carrier (largest", "link: Review queue",
    "Back", "Forward", "claim page: Next", "claim page: Previous", "carrier page: By claim", "open a claim by address",
    "decision: Make changes (unlock)", "ledger: double-click an amount", "ledger: Take out", "ledger: Restore", "ledger: Dismiss",
    "ledger: Undo", "ledger: Confirm", "ledger: double-click Original",
    "reading: change a value", "decision: Save changes", "decision: No changes needed (asks", "decision: cancel",
    "decision: confirm", "decision: undo No changes needed", "decision: Hold for later", "decision: undo the hold",
    "audit trail",
    "Start review", "batch: No changes needed", "batch: Hold for later", "Review: Continue review",
    "drag: column edge on shipments", "drag: column edge on claims", "drag: column edge on carriers",
    "drag: column edge on orders", "drag: column edge on review", "drag: column edge on a shipment's claims",
    "drag: claim page divider 1 of 2", "drag: claim page divider 2 of 2",
    "parse table: select a number",
)


@pytest.fixture(autouse=True)
def _switches_as_in_rules_yaml(monkeypatch):
    """The page as a reviewer gets it: the roll-up switches config/rules.yaml has (tests/conftest.py puts each back
    to its first value; with those a recomputed shipment would have no suggestion rows)."""
    import yaml
    from freight_lineitems.config import CONFIG_DIR, RULES
    from freight_lineitems.rollup import SWITCH_VALUES
    on_file = yaml.safe_load((CONFIG_DIR / "rules.yaml").read_text())["rollup"]
    for k in SWITCH_VALUES:
        monkeypatch.setitem(RULES["rollup"], k, on_file[k])


def _chromium_or_skip():
    with sync_playwright() as p:
        try:
            p.chromium.launch(headless=True).close()
        except Exception:  # noqa: BLE001
            pytest.skip("no Chromium for Playwright (uv run playwright install chromium)")


def _problems(out: dict) -> dict[str, str]:
    bad = {}
    for r in out["steps"]:
        limit = W.JUMP_LIMIT if r["kind"] == "jump" else W.OP_LIMIT
        if r["s"] is None or r["note"]:
            bad[r["step"]] = r["note"] or "no time"
        elif r["s"] > limit:
            bad[r["step"]] = f"{r['s']} s, limit {limit} s"
    return bad


def _walk(db: Path) -> dict:
    """The walk with an idle connection held. A step over its limit counts only when it is over the limit again in
    a second walk (another process busy on the machine must not fail the suite); a stuck step, a page error or a
    place that cannot be dragged counts at once."""
    args = ["--db", str(db), "--limit", "10", "--idle-connection"]
    out = W.run(args)
    bad = _problems(out)
    slow_only = bad and all(v.endswith("s") and "limit" in v for v in bad.values())
    if slow_only:
        again = _problems(W.run(args))
        bad = {k: v for k, v in bad.items() if k in again}
    assert not bad, f"{len(bad)} step(s) failed on {out['db_claims']} claims / {out['db_shipments']} shipments: {bad}"
    names = [r["step"] for r in out["steps"]]
    missing = [q for q in REQUIRED if not any(n.startswith(q) for n in names)]
    assert not missing, f"the walk did not reach: {missing}"
    return out


@pytest.fixture(scope="module")
def synthetic_full(tmp_path_factory):
    return ui_synth.build(tmp_path_factory.mktemp("t40b-full") / "run.sqlite", full_size=True)


def test_every_step_within_the_limits_on_a_full_size_synthetic_run(synthetic_full):
    _chromium_or_skip()
    out = _walk(synthetic_full)
    assert (out["db_claims"], out["db_shipments"]) == (908, 813) and out["idle_connection"] is True


def test_every_step_within_the_limits_on_a_copy_of_the_full_development_run(tmp_path):
    if not REAL.is_file():
        pytest.skip(f"the full development run is not on this machine ({REAL.name}; git-ignored data)")
    _chromium_or_skip()
    copy = tmp_path / "run.sqlite"
    shutil.copyfile(REAL, copy)                       # the walk copies it again and works on that copy
    out = _walk(copy)
    assert (out["db_claims"], out["db_shipments"]) == (908, 813)


# ------------------------------------------------------------------ words are not cut
ONE_LINE_JS = """(sel) => [...document.querySelectorAll(sel)].filter(e => e.offsetParent).map(e => {
  const r = document.createRange(); r.selectNodeContents(e);
  const tops = new Set([...r.getClientRects()].filter(x => x.width > 0).map(x => Math.round(x.top)));
  return [e.textContent.trim(), tops.size]; }).filter(x => x[1] > 1)"""


@pytest.fixture
def full_server(synthetic_full, tmp_path):
    copy = tmp_path / "run.sqlite"
    shutil.copyfile(synthetic_full, copy)
    s = Server(copy, tmp_path / "review.sqlite")
    yield s
    s.close()


def _claim_with_two_processed(server) -> str:
    sh = next(s for s in server.app.data.shipments.values() if s.stored.get("suggestions"))
    return sh.claim_ids[-1]


@pytest.mark.parametrize("width", [1512, 1280])
def test_handling_is_never_cut_and_flag_labels_stay_whole(browser, full_server, width):  # noqa: F811
    p = Page(browser, full_server.base, width=width)
    did = _claim_with_two_processed(full_server)
    p.open(f"#/claim/{_enc(did)}")
    p.pg.wait_for_selector(".cl3 .lgc")
    # task 40c: an id, an amount, a balance and a number of the carrier text are never broken or hyphenated, and
    # no font of the claim page is under 12px (nothing was made smaller to fit)
    # (task 40f: the as-written text of a number is in the parse table and the issues, no longer in the ledger or the text)
    for sel in (".facts .fv", ".lgc .amt", ".lgc .bal", ".lgc .sa", "table.rt .src", ".iss .ititle"):
        assert p.pg.evaluate(ONE_LINE_JS, sel) == [], sel
    assert p.pg.locator(".facts .fv").count() >= 4 and p.pg.locator("table.rt .src").count() >= 1
    sizes = p.pg.evaluate("[...new Set([...document.querySelectorAll('.cl3 *')].filter(e => e.offsetParent && !e.classList.contains('q') && e.childNodes.length && "
                          "[...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())).map(e => parseFloat(getComputedStyle(e).fontSize)))]")
    assert min(sizes) >= 12, sizes
    assert p.pg.evaluate("[...document.querySelectorAll('.rdc table.rt td, .iss li, .iss .ititle, .lgc .ln, .ptxt')].every(e => parseFloat(getComputedStyle(e).fontSize) >= 14)")
    # task 40f: locked, Handling is the column "Counted in total" (Yes / No), one line; the ledger has no flag label at all
    assert p.pg.locator('table.rt td[data-field="counted"]').count() >= 1
    assert p.pg.evaluate("[...document.querySelectorAll('table.rt td[data-field=\"counted\"]')].every(e => getComputedStyle(e).whiteSpace === 'nowrap' && e.scrollWidth <= e.clientWidth + 1)")
    assert p.pg.locator(".lgc .fm, .lgc .bd.ft").count() == 0
    p.pg.locator("button.arbb", has_text="Make changes").first.click()
    p.pg.wait_for_selector("button.arbb >> text=Save changes")
    assert p.pg.locator(".jr .tb").count() >= 2
    assert p.pg.evaluate(ONE_LINE_JS, ".jr .tb") == []                       # the Handling and Reason buttons too
    assert p.pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert not p.errors, p.errors
    p.ctx.close()


@pytest.mark.parametrize("width", [1512, 1280])
def test_flag_labels_in_the_lists_have_no_comma_left_at_a_line_start(browser, full_server, width):  # noqa: F811
    p = Page(browser, full_server.base, width=width)
    p.open("#/claims")
    p.pg.locator("button.tab", has_text="Flagged").click()
    p.pg.wait_for_selector("td .fts .bd.ft")
    cells = p.pg.locator("td .fts")
    assert cells.count() >= 1
    # a label and the comma after it are one unit that does not break; no comma sits between two units
    assert p.pg.evaluate("[...document.querySelectorAll('td .fts')].every(c => [...c.childNodes].every(n => "
                         "n.nodeType === 1 ? n.className === 'fti' : n.textContent === ' '))")
    assert p.pg.evaluate("[...document.querySelectorAll('td .fts .fti')].every(e => !e.textContent.startsWith(',') && e.getBoundingClientRect().height < 36)")
    assert p.pg.evaluate(ONE_LINE_JS, "td .fts .bd.ft") == []
    assert p.pg.evaluate("[...document.querySelectorAll('td .fts')].every(c => !c.innerText.includes('\\n'))")
    # the cell still says the same words as the export (labels joined by a comma) in its data-full
    td = cells.first.locator("xpath=ancestor::td")
    assert td.get_attribute("data-full") == cells.first.inner_text().strip()
    assert not p.errors, p.errors
    p.ctx.close()
