"""Task 30 section 2: the client confirmation page, as one self-contained HTML file and one Excel file.

  uv run python scratch/client/build_confirmation.py --out <folder> [--db <dev run database>]

Writes <folder>/PPG-definitions-confirmation.html and <folder>/PPG-definitions-confirmation.xlsx (not tracked; the
script is). Items and order: scratch/client/confirmation_items.py. Everything comes from the configuration and the
meeting agenda; the only data is a count per charge code (`--db`, opened read-only). No carrier text.

HTML: no external request of any kind (Content-Security-Policy default-src 'none'; inline style and script only),
opens from the local disk, prints (all collapsed parts open for printing). Answers are kept in the browser's local
storage when it is available (every read and write in try/catch; without it nothing is kept and nothing fails).
"Download my answers" saves a JSON file; "Copy as text" copies plain text for an email (with a text box to copy by
hand when the browser refuses the clipboard).
Excel: one row per item in the same order; the answer column has a drop-down list (a hidden sheet holds the lists);
the 12 EXACT charges are a collapsed row group.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parent))
import confirmation_items as CI  # noqa: E402

NAME = "PPG-definitions-confirmation"
TITLE = "Team 16 · rules and words to confirm"
E = html.escape


def _choice_inputs(it: dict) -> str:
    name = E(it["id"])
    return "".join(f'<label class="ch"><input type="radio" name="{name}" value="{E(k)}"> {E(lbl)}</label>'
                   for k, lbl in CI.choices_of(it))


def _comment(it: dict) -> str:
    return (f'<label class="cm">Comment <textarea data-comment="{E(it["id"])}" rows="2" '
            f'placeholder="Optional"></textarea></label>')


def _rule(it: dict) -> str:
    head = "".join(f"<th>{E(h)}</th>" for h in it["table_header"])
    rows = "".join("<tr>" + "".join(f"<td>{E(c)}</td>" for c in r) + "</tr>" for r in it["table"])
    return (f'<section class="item rule" data-id="{E(it["id"])}"><h3>{E(it["label"])}</h3>'
            f'<p><b>The question.</b> {E(it["question"])}</p><p><b>What we do today.</b> {E(it["today"])}</p>'
            f'<p><b>Affected in the development data.</b> {E(it["affected"])}</p>'
            f'<table class="opts"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>'
            f'<div class="answer"><span class="lab">Your answer</span>{_choice_inputs(it)}</div>{_comment(it)}</section>')


def _charge(it: dict) -> str:
    cnt = "" if it["count"] is None else f'<span class="cnt">{it["count"]} amounts in our development data</span>'
    return (f'<section class="item" data-id="{E(it["id"])}"><h3>{E(it["label"])} {cnt}</h3>'
            f'<dl><dt>Our definition</dt><dd>{E(it["definition"])}</dd>'
            f'<dt>On the client\'s list</dt><dd>{E(it["ppg_names"])}</dd>'
            f'<dt>How it maps</dt><dd>{E(it["relation_text"])}</dd></dl>'
            f'<div class="answer">{_choice_inputs(it)}</div>{_comment(it)}</section>')


def _term(it: dict) -> str:
    return (f'<section class="item" data-id="{E(it["id"])}"><h3>{E(it["label"])}</h3>'
            f'<p>{E(it["definition"])}</p><div class="answer">{_choice_inputs(it)}</div>{_comment(it)}</section>')


CSS = """
:root{--fg:#1d2430;--mut:#5b6676;--line:#d7dce3;--acc:#2456a6;--bg:#fff;--soft:#f4f6f9}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;color:var(--fg);background:var(--bg)}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);padding:12px 24px;z-index:2;display:flex;gap:16px;align-items:baseline;flex-wrap:wrap}
header h1{font-size:19px;margin:0}#progress{color:var(--mut)}#progress b{color:var(--fg)}
main{max-width:980px;margin:0 auto;padding:8px 24px 48px}.intro{background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:12px 16px}
h2{font-size:17px;margin:28px 0 6px;border-bottom:2px solid var(--fg);padding-bottom:3px}h2 small{font-weight:normal;color:var(--mut)}
.item{border:1px solid var(--line);border-radius:6px;padding:10px 14px;margin:10px 0;break-inside:avoid}
.item h3{font-size:15px;margin:0 0 4px}.item p{margin:4px 0}.cnt{font-weight:normal;color:var(--mut);font-size:13px;margin-left:8px}
dl{display:grid;grid-template-columns:130px 1fr;gap:2px 12px;margin:4px 0}dt{color:var(--mut)}dd{margin:0}
.answer{display:flex;flex-wrap:wrap;gap:6px 16px;margin:8px 0 4px;align-items:center}.lab{color:var(--mut)}
.ch{cursor:pointer}.cm{display:block;color:var(--mut);font-size:13px}.cm textarea{display:block;width:100%;font:inherit;font-size:14px;color:var(--fg);border:1px solid var(--line);border-radius:4px;padding:4px 6px}
.item.done{border-left:4px solid var(--acc)}
table.opts{border-collapse:collapse;width:100%;font-size:13.5px;margin:6px 0}table.opts th,table.opts td{border:1px solid var(--line);padding:4px 6px;text-align:left;vertical-align:top}table.opts th{background:var(--soft)}
details>summary{cursor:pointer;font-weight:600;margin:10px 0}
footer{border-top:1px solid var(--line);margin-top:28px;padding-top:12px}
button{font:inherit;padding:7px 14px;border:1px solid var(--acc);background:var(--acc);color:#fff;border-radius:5px;cursor:pointer;margin-right:8px}
button.sec{background:#fff;color:var(--acc)}#msg{color:var(--mut);margin-left:6px}#copybox{display:none;width:100%;height:160px;margin-top:8px;font:13px ui-monospace,Menlo,monospace}
@media print{header{position:static}footer,.noprint{display:none}.item{border-color:#999}textarea{border:1px solid #999}}
"""

JS = r"""
(function(){
"use strict";
var DATA = JSON.parse(document.getElementById("page-data").textContent);
var KEY = "t16-confirmation:" + DATA.version;
var state = {answers:{}, comments:{}};
function load(){ try { var s = window.localStorage && window.localStorage.getItem(KEY); if (s) { var v = JSON.parse(s); if (v && typeof v === "object") state = {answers: v.answers || {}, comments: v.comments || {}}; } } catch (e) {} }
function save(){ try { if (window.localStorage) window.localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
function isDone(id){ return !!state.answers[id] || !!(state.comments[id] || "").trim(); }
function paint(){
  var n = 0;
  DATA.items.forEach(function(it){
    var sec = document.querySelector('section.item[data-id="' + CSS.escape(it.id) + '"]');
    var d = isDone(it.id); if (d) n++;
    if (sec) sec.classList.toggle("done", d);
  });
  document.getElementById("n-done").textContent = n;
}
function restore(){
  DATA.items.forEach(function(it){
    var a = state.answers[it.id];
    document.querySelectorAll('input[type=radio][name="' + CSS.escape(it.id) + '"]').forEach(function(r){ r.checked = (a !== undefined && r.value === a); });
    var t = document.querySelector('textarea[data-comment="' + CSS.escape(it.id) + '"]');
    if (t) t.value = state.comments[it.id] || "";
  });
  paint();
}
function labelOf(it, key){ for (var i = 0; i < it.choices.length; i++) if (it.choices[i][0] === key) return it.choices[i][1]; return key; }
window.buildAnswers = function(){
  var out = {page: DATA.page, version: DATA.version, generated: DATA.generated, exported_at: new Date().toISOString(),
             n_items: DATA.items.length, n_answered: 0, answers: []};
  DATA.items.forEach(function(it){
    var a = state.answers[it.id], c = (state.comments[it.id] || "").trim();
    if (!a && !c) return;
    out.n_answered++;
    out.answers.push({id: it.id, item: it.label, answer: a || null, answer_label: a ? labelOf(it, a) : null, comment: c});
  });
  return out;
};
window.buildText = function(){
  var a = window.buildAnswers();
  var lines = ["Team 16 confirmation page, version " + a.version, "Answered " + a.n_answered + " of " + a.n_items + " items (" + a.exported_at.slice(0, 10) + ").", ""];
  a.answers.forEach(function(x){
    lines.push("[" + x.id + "] " + x.item + ": " + (x.answer_label || "(no choice)"));
    if (x.comment) lines.push("  Comment: " + x.comment.replace(/\s*\n\s*/g, " / "));
  });
  return lines.join("\n");
};
document.addEventListener("change", function(ev){
  var t = ev.target;
  if (t.type === "radio") { state.answers[t.name] = t.value; save(); paint(); }
});
document.addEventListener("input", function(ev){
  var t = ev.target;
  if (t.dataset && t.dataset.comment) { state.comments[t.dataset.comment] = t.value; save(); paint(); }
});
document.getElementById("download").addEventListener("click", function(){
  var msg = document.getElementById("msg");
  try {
    var blob = new Blob([JSON.stringify(window.buildAnswers(), null, 1)], {type: "application/json"});
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "client-answers-" + new Date().toISOString().slice(0, 10) + ".json";
    document.body.appendChild(a); a.click(); a.remove();
    msg.textContent = "Saved. Please email us the file.";
  } catch (e) { msg.textContent = "This browser did not allow the download. Please use Copy as text instead."; }
});
document.getElementById("copy").addEventListener("click", function(){
  var text = window.buildText(), box = document.getElementById("copybox"), msg = document.getElementById("msg");
  box.value = text; box.style.display = "block";
  function fallback(){ try { box.focus(); box.select(); var ok = document.execCommand && document.execCommand("copy"); msg.textContent = ok ? "Copied. Paste it into an email." : "Select the text below and copy it by hand."; } catch (e) { msg.textContent = "Select the text below and copy it by hand."; } }
  try { if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(text).then(function(){ msg.textContent = "Copied. Paste it into an email."; }, fallback); } else fallback(); } catch (e) { fallback(); }
});
document.getElementById("clear").addEventListener("click", function(){
  if (!window.confirm("Clear every answer on this page?")) return;
  state = {answers:{}, comments:{}}; save(); restore();
});
window.addEventListener("beforeprint", function(){ document.querySelectorAll("details").forEach(function(d){ d.open = true; }); });
load(); restore();
})();
"""


def build_html(items: list[dict], generated: str) -> str:
    data = {"page": CI.PAGE_ID, "version": CI.VERSION, "generated": generated,
            "items": [{"id": it["id"], "label": it["label"], "section": it["section"], "choices": CI.choices_of(it)}
                      for it in items]}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    parts = []
    rules = [it for it in items if it["section"] == "rule"]
    parts.append('<h2>1. Rule questions <small>(from the meeting agenda of 29 November)</small></h2>')
    parts += [_rule(it) for it in rules]
    ch = [it for it in items if it["section"] == "charge"]
    assumed, exact = [it for it in ch if not it["collapsed"]], [it for it in ch if it["collapsed"]]
    parts.append(f'<h2>2. Charge categories <small>({len(ch)} categories; the {len(assumed)} that rest on an '
                 f'assumption first, most frequent first)</small></h2>')
    parts += [_charge(it) for it in assumed]
    parts.append(f'<details><summary>The {len(exact)} categories that match an entry on the client\'s list exactly '
                 f'(click to open)</summary>' + "".join(_charge(it) for it in exact) + "</details>")
    parts.append('<h2>3. Other words on the review page</h2>')
    for sec in ("kind", "handling", "reason", "action", "entry_state", "flag_type", "total"):
        its = [it for it in items if it["section"] == sec]
        parts.append(f'<h3 style="margin:18px 0 4px">{E(CI.SECTIONS[sec])}</h3>' + "".join(_term(it) for it in its))
    csp = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'none'; "
           "connect-src 'none'; form-action 'none'; base-uri 'none'")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(TITLE)}</title><style>{CSS}</style></head>
<body><header><h1>{E(TITLE)}</h1><span id="progress">Answered <b id="n-done">0</b> of <b>{len(items)}</b> items</span></header>
<main><p class="intro">{E(CI.INTRO)}</p>
{''.join(parts)}
<footer><button id="download" type="button">Download my answers</button><button id="copy" class="sec" type="button">Copy as text</button><button id="clear" class="sec noprint" type="button">Clear all answers</button><span id="msg" aria-live="polite"></span>
<textarea id="copybox" readonly aria-label="Your answers as text"></textarea>
<p style="color:var(--mut);font-size:13px">Page version {E(CI.VERSION)}, made {E(generated)}. This page sends nothing anywhere; it only saves a file or copies text when you ask.</p></footer>
</main>
<script type="application/json" id="page-data">{blob}</script>
<script>{JS}</script>
</body></html>
"""


HEAD = ["Item ID", "Section", "Item", "Our definition / the question", "On the client's list", "How it maps",
        "Amounts in development data", "Your answer", "Comment"]


def build_xlsx(items: list[dict], path: Path, generated: str) -> None:
    wb = Workbook()
    about = wb.active
    about.title = "Read me"
    about["A1"] = TITLE
    about["A1"].font = Font(bold=True, size=14)
    about["A3"] = CI.INTRO.replace('"Download my answers" at the bottom and email us the file, or use "Copy as text" '
                                   'and paste it into an email.', "save this file and email it back to us.")
    about["A3"].alignment = Alignment(wrap_text=True, vertical="top")
    about.column_dimensions["A"].width = 110
    about.row_dimensions[3].height = 90
    about["A5"] = "Fill in the sheet \"Answers\": choose from the list in the column \"Your answer\", comment in the next column."
    about["A6"] = "The 12 charge categories that match the client's list exactly are folded; click the + at the left to open them."
    about["A8"] = f"Version {CI.VERSION}, made {generated}."
    ws = wb.create_sheet("Answers")
    lists = wb.create_sheet("Lists")
    lists.sheet_state = "hidden"
    ws.append(HEAD)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E8ECF2")
    list_col: dict[tuple, str] = {}
    for it in items:
        if it["section"] == "rule":
            defin = f"{it['question']} What we do today: {it['today']}"
            ppg = rel = cnt = None
        elif it["section"] == "charge":
            defin, ppg, rel, cnt = it["definition"], it["ppg_names"], it["relation_text"], it["count"]
        else:
            defin, ppg, rel, cnt = it["definition"], None, None, None
        ws.append([it["id"], CI.SECTIONS[it["section"]], it["label"], defin, ppg, rel, cnt, None, None])
        r = ws.max_row
        labels = tuple(lbl for _, lbl in CI.choices_of(it))
        if labels not in list_col:
            col = len(list_col) + 1
            for k, lbl in enumerate(labels, start=1):
                lists.cell(row=k, column=col, value=lbl)
            letter = lists.cell(row=1, column=col).column_letter
            list_col[labels] = f"Lists!${letter}$1:${letter}${len(labels)}"
            dv = DataValidation(type="list", formula1=list_col[labels], allow_blank=True, showDropDown=False)
            dv.promptTitle, dv.prompt = "Your answer", "Choose from the list, or leave empty."
            dv.showInputMessage = True
            ws.add_data_validation(dv)
            list_col[(labels, "dv")] = dv
        list_col[(labels, "dv")].add(f"H{r}")
        if it.get("collapsed"):
            ws.row_dimensions[r].outlineLevel = 1
            ws.row_dimensions[r].hidden = True
        for c in ws[r]:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.sheet_properties.outlinePr.summaryBelow = False
    for col, w in zip("ABCDEFGHI", (22, 18, 34, 60, 34, 46, 14, 26, 40)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:I{ws.max_row}"
    wb.active = 1
    wb.save(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--db", type=Path, help="dev run database (read-only) for the count per charge code")
    a = ap.parse_args()
    generated = date.today().isoformat()
    its = CI.items(a.db)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{NAME}.html").write_text(build_html(its, generated))
    build_xlsx(its, a.out / f"{NAME}.xlsx", generated)
    by = {s: sum(1 for it in its if it["section"] == s) for s in CI.SECTIONS}
    print(json.dumps({"items": len(its), "by_section": by,
                      "charges_with_assumption": sum(1 for it in its if it["section"] == "charge" and not it["collapsed"]),
                      "exact_charges": sum(1 for it in its if it.get("collapsed")),
                      "counts_from_db": a.db is not None, "out": str(a.out)}, indent=1))


if __name__ == "__main__":
    main()
