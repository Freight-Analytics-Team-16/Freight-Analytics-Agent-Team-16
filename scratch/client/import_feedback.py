"""Task 30 section 2 (c): record the client's answers from the confirmation page.

  uv run python scratch/client/import_feedback.py <answers.json | answers.xlsx | answers.txt> [...] [--out <file>]

Reads what the client sent back (the JSON of "Download my answers", the Excel file, or the text of "Copy as text"
pasted into a file) and writes the local feedback file data/interim/client_feedback/feedback.json (git-ignored: it
holds the client's own words). Per item: status (CORRECT, NEEDS_CHANGE, NOT_SURE; for a rule question the chosen
option), comment, date and source file name. A later import of the same item replaces the earlier entry; every
import is listed under `imports`. This only records: no definition, rule or output changes. The dictionary page of
the review UI reads this file when it exists.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import confirmation_items as CI  # noqa: E402

from freight_lineitems.terms import FEEDBACK_PATH as FEEDBACK  # noqa: E402
LABEL_TO_KEY = {v: k for k, v in CI.CHOICES.items()}


def _known() -> dict[str, dict]:
    return {it["id"]: it for it in CI.items(None)}


def _status(item: dict | None, answer: str | None) -> str | None:
    """Status key of one answer: a choice key or label, or a rule question's option; None when empty. Raises
    ValueError for a value the item does not offer."""
    if answer in (None, ""):
        return None
    answer = str(answer).strip()
    if item is not None and item["section"] == "rule":
        if answer not in item["options"]:
            raise ValueError(f"{item['id']}: {answer!r} is not one of the options")
        return answer
    if answer in CI.CHOICES:
        return answer
    if answer in LABEL_TO_KEY:
        return LABEL_TO_KEY[answer]
    raise ValueError(f"{(item or {}).get('id')}: unknown answer {answer!r}")


def read_json(path: Path) -> tuple[list[dict], str | None]:
    d = json.loads(path.read_text())
    if d.get("page") != CI.PAGE_ID:
        raise ValueError(f"{path.name}: not an answer file of the confirmation page")
    when = (d.get("exported_at") or "")[:10] or None
    return [{"id": a["id"], "answer": a.get("answer"), "comment": a.get("comment") or ""} for a in d["answers"]], when


def read_xlsx(path: Path) -> tuple[list[dict], str | None]:
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["Answers"]
    rows = ws.iter_rows(values_only=True)
    head = list(next(rows))
    i_id, i_ans, i_com = head.index("Item ID"), head.index("Your answer"), head.index("Comment")
    out = [{"id": r[i_id], "answer": r[i_ans], "comment": (r[i_com] or "")} for r in rows
           if r and r[i_id] and (r[i_ans] not in (None, "") or (r[i_com] or "").strip())]
    wb.close()
    return out, None




def read_text(path: Path) -> tuple[list[dict], str | None]:
    """The text of "Copy as text": '[id] item: answer' lines, each optionally followed by '  Comment: ...'."""
    out, when = [], None
    for ln in path.read_text().splitlines():
        m = re.search(r"\((\d{4}-\d{2}-\d{2})\)\.$", ln)
        if m and when is None:
            when = m.group(1)
        if ln.startswith("  Comment: ") and out:
            out[-1]["comment"] = ln[len("  Comment: "):].strip()
            continue
        if ln.startswith("["):
            item_id = ln[1:ln.index("]")]
            ans = ln.rsplit(": ", 1)[-1].strip() if ": " in ln else ""
            out.append({"id": item_id, "answer": None if ans == "(no choice)" else ans, "comment": ""})
    return out, when


def record(paths: list[Path], out: Path = FEEDBACK) -> dict:
    """Read every answer file and update the feedback file. Returns the feedback dict that was written."""
    known = _known()
    fb = json.loads(out.read_text()) if out.is_file() else {"page": CI.PAGE_ID, "items": {}, "imports": []}
    for p in paths:
        reader = {".json": read_json, ".xlsx": read_xlsx}.get(p.suffix.lower(), read_text)
        answers, when = reader(p)
        when = when or datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).date().isoformat()
        n = 0
        for a in answers:
            it = known.get(a["id"])
            if it is None:
                raise ValueError(f"{p.name}: unknown item {a['id']!r}")
            status, comment = _status(it, a.get("answer")), str(a.get("comment") or "").strip()
            if status is None and not comment:
                continue
            fb["items"][a["id"]] = {"status": status, "comment": comment, "date": when, "source": p.name}
            n += 1
        fb["imports"].append({"source": p.name, "date": when, "imported_on": date.today().isoformat(), "items": n})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(fb, indent=1, ensure_ascii=False, sort_keys=True))
    return fb


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=FEEDBACK)
    a = ap.parse_args()
    fb = record(a.files, a.out)
    print(json.dumps({"written": str(a.out), "items": len(fb["items"]), "imports": len(fb["imports"])}))


if __name__ == "__main__":
    main()
