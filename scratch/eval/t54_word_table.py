"""Task 54: the external annotator's category word table, generated mechanically from the code table as it was at the
tag `final-frozen` (rule: docs/eval/label_alignment_rule.en.md). Post-test analysis; no model call, no data read.

Source: `git show final-frozen:config/taxonomy.yaml` and `git show final-frozen:config/charge_map.yaml`. Every phrasing
of every code enters the table, PENDING included, with the category the system outputs for that code in the scored
comparison: the code's taxonomy category (`freight_lineitems.config.category`, used by scratch/eval/metrics.py
model_view and so by final_check.system_side). The code's charge_map entry (client name, relation) is listed beside
it; a code without a charge_map entry stops the generator.

The old word table is compared entry by entry (two documents, no data):
  pack    the category statements of docs/eval/external_annotator_instructions.md as of final-frozen (the INSTRUCTIONS.md
          Codex had) and its word table (claim words);
  guide   the Glossary of docs/annotation/annotation_guide.en.md as of final-frozen (named by the instructions as the
          full guide; not in the pack unless pasted).
A conflict is the same phrase (upper case, spaces collapsed) given a different category.

  uv run python scratch/eval/t54_word_table.py            write docs/eval/aligned_word_table.en.md
  uv run python scratch/eval/t54_word_table.py --check    stop unless the committed file is what the generator writes
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
TAG = "final-frozen"
OUT = ROOT / "docs" / "eval" / "aligned_word_table.en.md"
SOURCES = ("config/taxonomy.yaml", "config/charge_map.yaml")
INSTRUCTIONS = "docs/eval/external_annotator_instructions.md"
GUIDE = "docs/annotation/annotation_guide.en.md"
# codes.md category codes (scratch/annotation/annot_schema.CATEGORY) and the label each starts with in the guide
GUIDE_LABEL = {"Linehaul": "LINEHAUL", "Fuel surcharge": "FUEL", "Rate correction": "RATE_CORRECTION",
               "Accessorial": "ACCESSORIAL", "Detention, storage, per diem": "DETENTION_STORAGE", "Drayage": "DRAYAGE",
               "Tax": "TAX", "Other named charge": "OTHER", "Text names no charge": "NO_CHARGE_NAMED",
               "Meaning pending confirmation": "PENDING"}
SECTION_START = "<!-- t54 aligned word table: start -->"
SECTION_END = "<!-- t54 aligned word table: end -->"


def at_tag(path: str) -> str:
    return subprocess.run(["git", "show", f"{TAG}:{path}"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout


def tag_commit() -> str:
    return subprocess.run(["git", "rev-parse", f"{TAG}^{{commit}}"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


def norm(s: str) -> str:
    return " ".join(s.upper().split())


# --------------------------------------------------------------------------------------------------- the new table
def entries() -> list[dict]:
    """One entry per (code, phrasing), in the order of taxonomy.yaml."""
    tax = yaml.safe_load(at_tag(SOURCES[0]))
    cmap = yaml.safe_load(at_tag(SOURCES[1]))["codes"]
    out = []
    for code, v in tax["codes"].items():
        if code not in cmap:
            raise SystemExit(f"{code} has no entry in charge_map.yaml at {TAG}")
        if v["category"] not in tax["categories"]:
            raise SystemExit(f"{code}: category {v['category']} is not a taxonomy category")
        for p in v.get("phrasings") or []:
            out.append({"phrase": str(p), "code": code, "category": v["category"],
                        "client_name": cmap[code]["client_name"], "relation": cmap[code]["relation"]})
    if set(cmap) - set(tax["codes"]):
        raise SystemExit(f"charge_map.yaml has codes the taxonomy lacks: {sorted(set(cmap) - set(tax['codes']))}")
    seen: dict[str, str] = {}
    for e in out:                                         # one phrase, one category (else the table is ambiguous)
        k = norm(e["phrase"])
        if k in seen and seen[k] != e["category"]:
            raise SystemExit(f"phrase {e['phrase']!r} is in two categories in the code table")
        seen[k] = e["category"]
    return out


def containments(es: list[dict]) -> list[tuple[dict, dict]]:
    """(longer, shorter) pairs where the shorter phrase is a whole-word part of the longer one, categories different."""
    out = []
    for a in es:
        for b in es:
            if a is b or a["category"] == b["category"] or len(norm(b["phrase"])) >= len(norm(a["phrase"])):
                continue
            if re.search(r"(?<![A-Z0-9])" + re.escape(norm(b["phrase"])) + r"(?![A-Z0-9])", norm(a["phrase"])):
                out.append((a, b))
    return out


# --------------------------------------------------------------------------------------------------- the old table
def old_pack() -> tuple[list[dict], list[str]]:
    """Category statements and claim words of the instructions as of the tag."""
    text = at_tag(INSTRUCTIONS)
    cats = []
    for m in re.finditer(r"`([A-Z_]+)` for [^(\n]*? in any spelling \(([^)]*)\)", text):
        for t in m.group(2).split(","):
            t = t.strip()
            if t and t != "...":
                cats.append({"term": t, "category": m.group(1), "source": "pack: instructions, item 3"})
    claim_words = []
    block = text.split("The words below decide most cases:", 1)[1].lstrip("\n").split("\n\n", 1)[0]
    for line in block.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] not in ("Word in the text", "---") and not set(cells[0]) <= {"-"}:
            for t in re.sub(r"\([^)]*\)", "", cells[0].replace("`", "")).split(","):
                if t.strip():
                    claim_words.append(t.strip())
    return cats, claim_words


def old_guide() -> list[dict]:
    """Glossary rows of the guide that name a category: every term in the first cell (variants in parentheses and
    after a slash), with the category named in the second."""
    text = at_tag(GUIDE)
    block = text.split("## Glossary", 1)[1].split("\n## ", 1)[0]
    out = []
    for line in block.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or cells[0] in ("Term", "---"):
            continue
        cat = None
        m = re.search(r"category ([A-Z][a-z]+(?:[ ,]+[a-z]+)*)", cells[1])
        if m:
            cat = next((c for lab, c in GUIDE_LABEL.items() if m.group(1).startswith(lab)), None)
        if "Meaning pending confirmation" in cells[1]:
            cat = "PENDING"
        if not cat:
            continue
        terms = re.split(r"[(),/]", cells[0])
        for t in terms:
            t = t.strip()
            if t and t.lower() != "any spelling":
                out.append({"term": t, "category": cat, "source": "guide: Glossary"})
    return out


def compare(es: list[dict]) -> dict:
    cats, claim_words = old_pack()
    guide = old_guide()
    new = {norm(e["phrase"]): e for e in es}
    conflicts, agree, old_only = [], [], []
    for o in cats + guide:
        e = new.get(norm(o["term"]))
        if e is None:
            old_only.append(o)
        elif e["category"] != o["category"]:
            conflicts.append((o, e))
        else:
            agree.append((o, e))
    old_terms = {norm(o["term"]) for o in cats + guide}
    claim_overlap = [(w, e) for w in claim_words for e in es
                     if re.search(r"(?<![A-Z0-9])" + re.escape(norm(w)) + r"(?![A-Z0-9])", norm(e["phrase"]))]
    return {"conflicts": conflicts, "agree": agree, "old_only": old_only,
            "new_only": [e for e in es if norm(e["phrase"]) not in old_terms], "claim_overlap": claim_overlap,
            "n_pack": len(cats), "n_guide": len(guide), "claim_words": claim_words}


# --------------------------------------------------------------------------------------------------- outputs
def instruction_section(es: list[dict]) -> str:
    """The block added to the word-table part of the aligned INSTRUCTIONS.md (the only text the two versions differ in)."""
    lines = [SECTION_START, "",
             "- The charge words below come from the code table the system uses. A charge the text names with one of "
             "these phrases takes the category beside it (the `category` column, a code of `codes.md`). Where a "
             "phrase of the text matches two entries, the longer entry applies.", "",
             "| Phrase in the text | category |", "|---|---|"]
    lines += [f"| `{e['phrase']}` | `{e['category']}` |" for e in es]
    lines += ["", SECTION_END]
    return "\n".join(lines)


def render(es: list[dict]) -> str:
    cmp_ = compare(es)
    shas = {p: hashlib.sha256(at_tag(p).encode()).hexdigest() for p in SOURCES}
    cats = sorted({e["category"] for e in es}, key=[e["category"] for e in es].index)
    md = ["# Aligned word table (task 54)", "",
          "Generated by `scratch/eval/t54_word_table.py`; do not edit by hand (`--check` compares the file with what "
          "the generator writes). Rule: `docs/eval/label_alignment_rule.en.md`. Post-test analysis: written after the "
          "test result was seen; the pre-registered result stands as reported.", "",
          f"- Source: tag `{TAG}` = commit `{tag_commit()}`",
          *[f"- `{p}` at the tag: SHA-256 `{s}`" for p, s in shas.items()],
          f"- Phrasings: **{len(es)}**, in {len({e['code'] for e in es})} codes and {len(cats)} categories "
          f"({', '.join(f'{c} {sum(e['category'] == c for e in es)}' for c in cats)})",
          f"- Conflicts with the old word table: **{len(cmp_['conflicts'])}** (pack {len([c for c in cmp_['conflicts'] if c[0]['source'].startswith('pack')])}, "
          f"guide {len([c for c in cmp_['conflicts'] if c[0]['source'].startswith('guide')])}); "
          f"phrasings the old table does not name: **{len(cmp_['new_only'])}**", "",
          "## 1. The table given to the annotator", "",
          "The aligned `INSTRUCTIONS.md` carries exactly this block, after the word table of the original instructions:",
          "", "```markdown", instruction_section(es), "```", "",
          "## 2. Every phrasing with its code and client mapping", "",
          "Category = the code's taxonomy category, which the system outputs for the code in the scored comparison "
          "(`config.category`). Client name and relation: `charge_map.yaml` (shown for the record; they do not change "
          "the category).", "",
          "| # | Phrasing | Code | Category | charge_map client name | Relation |", "|---|---|---|---|---|---|"]
    md += [f"| {k} | `{e['phrase']}` | `{e['code']}` | `{e['category']}` | {e['client_name']} | {e['relation']} |"
           for k, e in enumerate(es, 1)]
    md += ["", "## 3. Against the old word table", "",
           f"Old entries read: {cmp_['n_pack']} category statements of the pack's instructions (item 3: purchased "
           f"transportation) and {cmp_['n_guide']} glossary terms of the guide that name a category. The pack's word "
           "table itself names claim words only.", "", "### 3.1 Conflicts (same phrase, different category)", ""]
    if cmp_["conflicts"]:
        md += ["| Phrase | Old category (source) | Code table category (code) |", "|---|---|---|"]
        md += [f"| `{o['term']}` | `{o['category']}` ({o['source']}) | `{e['category']}` (`{e['code']}`) |"
               for o, e in cmp_["conflicts"]]
    else:
        md.append("None: every phrase both tables name has the same category in both.")
    md += ["", "### 3.2 Phrases both name with the same category", "",
           ", ".join(f"`{o['term']}` ({o['source'].split(':')[0]})" for o, _ in cmp_["agree"]) or "None.", "",
           "### 3.3 Old terms the code table does not list (they are not in the aligned table)", "",
           ", ".join(f"`{o['term']}` → `{o['category']}` ({o['source'].split(':')[0]})" for o in cmp_["old_only"]) or "None.",
           "", f"### 3.4 Code-table phrasings the old table does not name ({len(cmp_['new_only'])})", "",
           "Under the old instructions a charge named this way was judged from the meanings in `codes.md` and was "
           "`OTHER` when the annotator found no category for it.", "",
           ", ".join(f"`{e['phrase']}` → `{e['category']}`" for e in cmp_["new_only"]), "",
           "### 3.5 Code-table phrasings that contain a claim word of the old word table", "",
           "Not a category conflict (the claim words decide the `claim` column, which this pass does not change); listed "
           "for the record.", "",
           ", ".join(f"`{e['phrase']}` contains `{w}`" for w, e in cmp_["claim_overlap"]) or "None.", "",
           "### 3.6 Phrasings inside a longer phrasing of another category", "",
           "Hence the sentence \"the longer entry applies\" in the block of section 1.", ""]
    cs = containments(es)
    md += [", ".join(f"`{a['phrase']}` (`{a['category']}`) contains `{b['phrase']}` (`{b['category']}`)" for a, b in cs)
           or "None.", ""]
    return "\n".join(md)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = render(entries())
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT.relative_to(ROOT)} is not what the generator writes; run it without --check")
        print("aligned word table: up to date")
        return
    OUT.write_text(text)
    es = entries()
    c = compare(es)
    print(f"wrote {OUT.relative_to(ROOT)}: {len(es)} phrasings, {len(c['conflicts'])} conflicts, "
          f"{len(c['new_only'])} not named by the old table")


if __name__ == "__main__":
    main()
