"""Shared definitions for the annotation packs (task 10 section 6): dropdown options, sheet layout, import format.

Everything an annotator can choose is defined here once, so the workbook, the guide, the import script, the
agreement computation and the metric script (scratch/eval/metrics.py) cannot drift apart.
Nothing here decides whether a charge should be paid; the options only describe what the text says.
"""

from __future__ import annotations

from freight_lineitems.config import TAXONOMY

# ---- item 1: what is this number --------------------------------------------------------------------------------
WHAT = {   # code -> (English label shown in the dropdown, Chinese label used in the Chinese guide)
    "MONEY": ("Money amount", "\u91d1\u989d"),
    "WEIGHT": ("Not money: weight", "\u4e0d\u662f\u91d1\u989d\uff1a\u91cd\u91cf"),
    "DATE": ("Not money: date", "\u4e0d\u662f\u91d1\u989d\uff1a\u65e5\u671f"),
    "ID": ("Not money: ZIP or ID number", "\u4e0d\u662f\u91d1\u989d\uff1a\u90ae\u7f16\u6216\u7f16\u53f7"),
    "QUANTITY": ("Not money: quantity", "\u4e0d\u662f\u91d1\u989d\uff1a\u6570\u91cf"),
    "RATE": ("Not money: rate or unit price", "\u4e0d\u662f\u91d1\u989d\uff1a\u8d39\u7387\u6216\u5355\u4ef7"),
    "PERCENT": ("Not money: percentage", "\u4e0d\u662f\u91d1\u989d\uff1a\u767e\u5206\u6bd4"),
}

# ---- item 2: is the money amount part of this claim -------------------------------------------------------------
CLAIM = {
    "COUNTED": ("Counted in this claim", "\u8ba1\u5165"),
    "NOT_HISTORY": ("Not counted: already paid or billed (history)", "\u4e0d\u8ba1\u5165\uff1a\u5df2\u4ed8\u6216\u5df2\u5f00\u7968\u7684\u5386\u53f2"),
    "NOT_TOTAL": ("Not counted: total or subtotal", "\u4e0d\u8ba1\u5165\uff1a\u5408\u8ba1\u6216\u5c0f\u8ba1"),
    "NOT_REFERENCE": ("Not counted: approved amount or other reference", "\u4e0d\u8ba1\u5165\uff1a\u6279\u51c6\u989d\u6216\u5176\u4ed6\u5f15\u7528"),
    "CREDIT": ("Credit (carrier gives back to PPG)", "\u8d37\u8bb0\uff08\u627f\u8fd0\u5546\u9000\u7ed9 PPG\uff09"),
    "UNCLEAR": ("Unclear", "\u8bf4\u4e0d\u6e05"),
}
CLAIM_COARSE = {"COUNTED": "COUNTED", "NOT_HISTORY": "NOT_COUNTED", "NOT_TOTAL": "NOT_COUNTED",
                "NOT_REFERENCE": "NOT_COUNTED", "CREDIT": "CREDIT", "UNCLEAR": "UNCLEAR"}
NOT_MONEY = "NOT_MONEY"      # filled in by code for the claim field of a number that is not money

# ---- item 3: coarse charge category (taxonomy categories + two extra answers) -----------------------------------
_CATEGORY_LABELS = {   # taxonomy category -> labels; the list of categories itself comes from config/taxonomy.yaml
    "LINEHAUL": ("Linehaul (the transportation charge itself)", "\u5e72\u7ebf\u8fd0\u8d39\uff08\u8fd0\u8f93\u672c\u8eab\u7684\u8d39\u7528\uff09"),
    "FUEL": ("Fuel surcharge", "\u71c3\u6cb9\u9644\u52a0\u8d39"),
    "RATE_CORRECTION": ("Rate correction (rate, tier, weight or factor applied wrongly)", "\u8d39\u7387\u66f4\u6b63\uff08\u8d39\u7387\u3001\u6863\u4f4d\u3001\u91cd\u91cf\u6216\u7cfb\u6570\u7528\u9519\uff09"),
    "ACCESSORIAL": ("Accessorial (extra service at pickup or delivery)", "\u9644\u52a0\u670d\u52a1\u8d39\uff08\u63d0\u8d27\u6216\u9001\u8d27\u65f6\u7684\u989d\u5916\u670d\u52a1\uff09"),
    "DETENTION_STORAGE": ("Detention, storage, per diem (time-based)", "\u6ede\u7559\u3001\u4ed3\u50a8\u3001\u6309\u65e5\u8ba1\u8d39\uff08\u6309\u65f6\u95f4\u6536\u7684\u8d39\uff09"),
    "DRAYAGE": ("Drayage (port or rail container moves)", "\u77ed\u9a73\uff08\u6e2f\u53e3\u6216\u94c1\u8def\u96c6\u88c5\u7bb1\u76f8\u5173\uff09"),
    "TAX": ("Tax", "\u7a0e"),
    "OTHER": ("Other named charge", "\u5176\u4ed6\u6709\u540d\u79f0\u7684\u8d39\u7528"),
    "PENDING": ("Meaning pending confirmation", "\u542b\u4e49\u5f85\u786e\u8ba4"),
}
NO_CHARGE_NAMED = "NO_CHARGE_NAMED"
_missing = set(TAXONOMY["categories"]) ^ set(_CATEGORY_LABELS)
if _missing:   # a taxonomy change must be followed here, loudly
    raise RuntimeError(f"annotation categories out of step with config/taxonomy.yaml: {sorted(_missing)}")
CATEGORY = {c: _CATEGORY_LABELS[c] for c in TAXONOMY["categories"] if c not in ("OTHER", "PENDING")}
CATEGORY["OTHER"] = _CATEGORY_LABELS["OTHER"]
CATEGORY[NO_CHARGE_NAMED] = ("Text names no charge", "\u539f\u6587\u6ca1\u5199\u8d39\u7528\u540d")
CATEGORY["PENDING"] = _CATEGORY_LABELS["PENDING"]

# ---- item 4: one cell per record ---------------------------------------------------------------------------------
CONFIDENT = {"YES": ("Yes", "\u6709"), "NO": ("No", "\u6ca1\u6709")}

FIELDS = {"what": WHAT, "claim": CLAIM, "category": CATEGORY, "confident": CONFIDENT}
LABEL_TO_CODE = {f: {v[0]: k for k, v in opts.items()} for f, opts in FIELDS.items()}


def label(field: str, code: str, lang: str = "en") -> str:
    en, zh = FIELDS[field][code]
    return en if lang == "en" else f"{en}\uff08{zh}\uff09"


# ---- workbook layout ---------------------------------------------------------------------------------------------
SHEETS = ["Instructions", "Examples", "Glossary", "Annotation"]
ANNOTATION_COLUMNS = [   # (header, key, width)
    ("Item", "item_id", 10),
    ("Text of the item", "text", 70),
    ("No.", "number_id", 6),
    ("Number as written", "number_raw", 16),
    ("Where it is (number between » «)", "context", 46),
    ("1. What is this number?", "what", 28),
    ("2. Money only: part of this claim?", "claim", 40),
    ("3. Counted only: charge category", "category", 44),
    ("4. Confident about this item? (first row)", "confident", 16),
    ("Note (optional)", "note", 40),
]
COL = {key: i + 1 for i, (_, key, _) in enumerate(ANNOTATION_COLUMNS)}
PACK_ID_CELL = "B2"         # on the Instructions sheet
ANNOTATOR_CELL = "B3"       # on the Instructions sheet, filled in by the annotator

# ---- import (long) format: one row per annotator x number -------------------------------------------------------
IMPORT_COLUMNS = ["annotator", "pack", "item_id", "record_id", "is_common", "number_id", "number_raw",
                  "what", "claim", "category", "confident", "note", "source_file", "source_row"]
