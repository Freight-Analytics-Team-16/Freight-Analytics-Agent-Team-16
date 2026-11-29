"""Task 30 section 2: the client confirmation page (HTML and Excel) and the import of the answers. Configuration and
synthetic answers only; no run database (counts are left empty), no carrier text."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "client"))
import build_confirmation as B  # noqa: E402
import confirmation_items as CI  # noqa: E402
import import_feedback as IF  # noqa: E402

CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("confirm")
    its = CI.items(None)
    (out / "page.html").write_text(B.build_html(its, "2026-11-28"))
    B.build_xlsx(its, out / "page.xlsx", "2026-11-28")
    return out, its


def test_items_and_order(built):
    _, its = built
    assert [it["id"] for it in its[:3]] == ["rule:A", "rule:B", "rule:C"]
    ch = [it for it in its if it["section"] == "charge"]
    assert len(ch) == 37
    assert [it["collapsed"] for it in ch] == [False] * 25 + [True] * 12
    assert {it["relation"] for it in ch[25:]} == {"EXACT"} and "EXACT" not in {it["relation"] for it in ch[:25]}
    assert len(its) == 3 + 37 + 8 + 2 + 7 + 2 + 3 + 6 + 4   # task 31: three entry states; task 40: the reason
    # `removed`, and New total, Suggestion and the two strengths
    assert [it["id"] for it in its[-4:]] == ["total:new_total", "total:suggestion", "total:strength:STRICT", "total:strength:POSSIBLE"]
    assert "never takes an amount out" in its[-4]["definition"]


def test_rule_questions_come_from_the_agenda_file():
    text = CI.AGENDA.read_text()
    for q in CI.rule_questions():
        assert q["question"] and q["question"] in " ".join(text.split())
        assert len(q["options"]) == 3 and all(f"| {o} |" in text for o in q["options"])


def test_html_has_no_external_address_and_no_raw_text(built):
    out, its = built
    page = (out / "page.html").read_text()
    assert not re.search(r"https?://|//[a-z0-9-]+\.[a-z]{2,}|\bsrc=|<link|@import", page, re.I)
    assert "url(" not in page                       # no CSS resource (the JS URL.createObjectURL is a local blob)
    assert "default-src 'none'" in page and "connect-src 'none'" in page
    for word in ("Descritipion", "description_redacted", "SHIPMENT_GID", "Carrier text"):
        assert word not in page
    data = json.loads(re.search(r'<script type="application/json" id="page-data">(.*?)</script>', page, re.S)
                      .group(1).replace("<\\/", "</"))
    assert [i["id"] for i in data["items"]] == [it["id"] for it in its]
    assert page.count('type="radio"') == sum(len(CI.choices_of(it)) for it in its)
    assert page.count("<textarea data-comment=") == len(its)


def test_no_explanation_reader_or_model_instruction_in_either_file(built):
    """Task 31 section 2: the page and the Excel file say claim and parser, and carry no instruction to the model."""
    import zipfile
    out, _ = built
    xl = zipfile.ZipFile(out / "page.xlsx")
    texts = {"html": (out / "page.html").read_text(),
             "xlsx": " ".join(xl.read(n).decode("utf-8", "ignore") for n in xl.namelist() if n.endswith(".xml"))}
    for name, t in texts.items():
        for w in (r"explanation", r"\breader", r"do not explain"):
            assert not re.search(w, t, re.I), (name, w)


def test_excel_reads_back_with_a_drop_down_on_every_answer_cell(built):
    out, its = built
    wb = load_workbook(out / "page.xlsx")
    ws = wb["Answers"]
    head = [c.value for c in ws[1]]
    assert head == B.HEAD and not any("text" in h.lower() for h in head)
    assert [ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)] == [it["id"] for it in its]
    covered = set()
    for dv in ws.data_validations.dataValidation:
        assert dv.type == "list" and dv.formula1.startswith("Lists!")
        for rng in dv.sqref.ranges:
            for row in range(rng.min_row, rng.max_row + 1):
                covered.add(row)
    assert covered == set(range(2, ws.max_row + 1))
    assert wb["Lists"].sheet_state == "hidden"
    hidden = [r for r in range(2, ws.max_row + 1) if ws.row_dimensions[r].hidden]
    assert len(hidden) == 12


def _page_like_export(answers):
    """The JSON the page's "Download my answers" writes (window.buildAnswers), for synthetic answers."""
    return {"page": CI.PAGE_ID, "version": CI.VERSION, "generated": "2026-11-28",
            "exported_at": "2026-11-29T15:00:00.000Z", "n_items": 64, "n_answered": len(answers),
            "answers": [{"id": i, "item": "x", "answer": a, "answer_label": a, "comment": c} for i, a, c in answers]}


SYN = [("rule:B", "It depends; a reviewer decides", "Synthetic: depends on the carrier contract."),
       ("charge:LINEHAUL.BASE", "CORRECT", ""), ("reason:covered", "NEEDS_CHANGE", "Synthetic wording comment"),
       ("flag_type:MISSING", None, "Comment only")]


def test_json_import_records_status_comment_date_and_source(tmp_path):
    f = tmp_path / "answers.json"
    f.write_text(json.dumps(_page_like_export(SYN)))
    fb = IF.record([f], tmp_path / "feedback.json")
    assert fb["items"]["rule:B"] == {"status": "It depends; a reviewer decides", "comment": SYN[0][2],
                                     "date": "2026-11-29", "source": "answers.json"}
    assert fb["items"]["charge:LINEHAUL.BASE"]["status"] == "CORRECT"
    assert fb["items"]["flag_type:MISSING"] == {"status": None, "comment": "Comment only", "date": "2026-11-29",
                                                "source": "answers.json"}
    assert json.loads((tmp_path / "feedback.json").read_text()) == fb


def test_excel_import_reads_the_drop_down_labels(built, tmp_path):
    out, _ = built
    wb = load_workbook(out / "page.xlsx")
    ws = wb["Answers"]
    rows = {ws.cell(row=r, column=1).value: r for r in range(2, ws.max_row + 1)}
    ws.cell(row=rows["charge:TAX.PST"], column=8, value="Needs change")
    ws.cell(row=rows["charge:TAX.PST"], column=9, value="Synthetic: QST is separate")
    ws.cell(row=rows["rule:C"], column=8, value=CI.rule_questions()[2]["options"][0])
    wb.save(tmp_path / "back.xlsx")
    fb = IF.record([tmp_path / "back.xlsx"], tmp_path / "feedback.json")
    assert set(fb["items"]) == {"charge:TAX.PST", "rule:C"}
    assert fb["items"]["charge:TAX.PST"]["status"] == "NEEDS_CHANGE"
    assert fb["items"]["rule:C"]["source"] == "back.xlsx"


def test_unknown_items_and_answers_are_refused(tmp_path):
    f = tmp_path / "a.json"
    f.write_text(json.dumps(_page_like_export([("charge:NOPE", "CORRECT", "")])))
    with pytest.raises(ValueError, match="unknown item"):
        IF.record([f], tmp_path / "fb.json")
    f.write_text(json.dumps(_page_like_export([("rule:A", "Maybe", "")])))
    with pytest.raises(ValueError, match="not one of the options"):
        IF.record([f], tmp_path / "fb.json")


@pytest.mark.skipif(not (CHROME.exists() and shutil.which("node")), reason="needs Google Chrome and node")
def test_browser_round_trip_export_then_import(built, tmp_path):
    """Click answers in headless Chrome, reload (kept), export JSON and text, import both: the same items."""
    out, _ = built
    res = tmp_path / "rt.json"
    subprocess.run(["node", str(ROOT / "scratch" / "client" / "browser_roundtrip.mjs"), str(out / "page.html"),
                    str(CHROME), str(res)], check=True, timeout=90)
    r = json.loads(res.read_text())
    assert r["errors"] == [] and r["noStorage"] == "ok"
    assert r["afterAnswer"] == r["afterReload"] == "5"
    assert all(u.startswith("file://") for u in r["requests"])
    (tmp_path / "a.json").write_text(json.dumps(r["exported"]))
    (tmp_path / "a.txt").write_text(r["text"])
    fj = IF.record([tmp_path / "a.json"], tmp_path / "fj.json")["items"]
    ft = IF.record([tmp_path / "a.txt"], tmp_path / "ft.json")["items"]
    strip = lambda d: {k: (v["status"], v["comment"]) for k, v in d.items()}  # noqa: E731
    assert strip(fj) == strip(ft) and len(fj) == 5
    exp = {a["id"]: (a["answer"], a["comment"]) for a in r["exported"]["answers"]}
    assert strip(fj) == exp
