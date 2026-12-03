"""Content of the annotation guide: instructions, worked examples, glossary (English primary, Chinese alongside).

One source for the Markdown guides (docs/annotation/annotation_guide.{en,zh}.md) and for the Instructions / Examples /
Glossary sheets of every pack. The example texts are SYNTHETIC: written for the guide in the style of carrier notes,
not taken from any data file, so they can live in tracked files and can never be a pack record. Each example text is
run through the real `prepare()` when the guide is rendered, so the number rows shown are exactly what the code cuts.

Usage: uv run python scratch/annotation/annot_guide.py      (rewrites the two Markdown guides)
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from annot_schema import CATEGORY, CLAIM, CONFIDENT, WHAT, label  # noqa: E402

from freight_lineitems.config import ROOT  # noqa: E402
from freight_lineitems.records import InputRecord  # noqa: E402

DOCS_DIR = ROOT / "docs" / "annotation"

# ------------------------------------------------------------------------------------------------- instructions

TASK = {
    "en": [
        "Carriers explain invoice adjustments in short free-text notes. For each note you get the text (personal names "
        "already replaced by placeholders) and a list of the numbers our code found in it, one row per number. "
        "You tell us what each number is. Your answers are the reference we use to measure whether the software reads "
        "these notes correctly.",
        "You are **not** asked whether a charge is justified or should be paid. Never judge that. You only record what "
        "the text says.",
        "One pack has 45 items and takes about 2 hours. Work alone; do not discuss items with other annotators until "
        "everyone has handed in. Fill in your annotator ID on the Instructions sheet (cell B3), then work on the "
        "Annotation sheet. Every answer is a dropdown; do not type other values. Do not sort, insert or delete rows.",
    ],
    "zh": [
        "\u627f\u8fd0\u5546\u7528\u5f88\u77ed\u7684\u81ea\u7531\u6587\u672c\u89e3\u91ca\u53d1\u7968\u8c03\u6574\u3002\u6bcf\u6761\u8bb0\u5f55\u7ed9\u4f60\u539f\u6587\uff08\u4eba\u540d\u5df2\u6362\u6210\u5360\u4f4d\u7b26\uff09\u548c\u4ee3\u7801\u5728\u539f\u6587\u91cc\u627e\u5230\u7684\u6570\u5b57\uff0c\u4e00\u884c\u4e00\u4e2a\u6570\u5b57\u3002"
        "\u4f60\u6765\u8bf4\u660e\u6bcf\u4e2a\u6570\u5b57\u662f\u4ec0\u4e48\u3002\u4f60\u7684\u7b54\u6848\u662f\u53c2\u7167\u7b54\u6848\uff0c\u7528\u6765\u8861\u91cf\u8f6f\u4ef6\u8bfb\u8fd9\u4e9b\u6587\u672c\u8bfb\u5f97\u51c6\u4e0d\u51c6\u3002",
        "**\u4e0d**\u9700\u8981\u5224\u65ad\u8d39\u7528\u6709\u6ca1\u6709\u9053\u7406\u3001\u8be5\u4e0d\u8be5\u4ed8\uff0c\u4efb\u4f55\u65f6\u5019\u90fd\u4e0d\u8981\u505a\u8fd9\u4e2a\u5224\u65ad\u3002\u53ea\u8bb0\u5f55\u539f\u6587\u600e\u4e48\u5199\u3002",
        "\u4e00\u4e2a\u5305 45 \u6761\uff0c\u5927\u7ea6 2 \u5c0f\u65f6\u3002\u72ec\u7acb\u5b8c\u6210\uff1b\u6240\u6709\u4eba\u4ea4\u56de\u4e4b\u524d\uff0c\u4e0d\u8981\u548c\u5176\u4ed6\u6807\u6ce8\u4eba\u8ba8\u8bba\u5177\u4f53\u6761\u76ee\u3002\u5148\u5728 Instructions \u8868\u7684 B3 \u683c\u586b\u4e0a\u4f60\u7684"
        "\u6807\u6ce8\u4eba\u7f16\u53f7\uff0c\u7136\u540e\u5728 Annotation \u8868\u91cc\u586b\u3002\u6bcf\u4e00\u683c\u90fd\u662f\u4e0b\u62c9\u83dc\u5355\uff0c\u4e0d\u8981\u624b\u6253\u5176\u4ed6\u5185\u5bb9\u3002\u4e0d\u8981\u6392\u5e8f\uff0c\u4e0d\u8981\u63d2\u5165\u6216\u5220\u9664\u884c\u3002",
    ],
}

ITEMS = {
    "en": [
        ("1. What is this number? (every row)",
         "Choose **Money amount** for any sum of money: a charge, a tax amount, a total, an amount paid, a credit. "
         "Otherwise choose what it is: weight; date; ZIP or ID number (BOL, PRO, invoice, reference numbers); quantity "
         "(days, hours, pallets, pieces); rate or unit price (`$75 EACH`, `@ $50 A DAY`: a price per unit, not the sum "
         "asked for); percentage. If you cannot tell whether a number is money, choose Money amount and answer "
         "Unclear in item 2."),
        ("2. Is it part of this claim? (only rows you marked Money amount)",
         "**Counted**: an amount the carrier is asking for now (also amounts described as still owed or short paid). "
         "**Not counted: already paid or billed (history)**: what was invoiced, paid or deducted before. "
         "**Not counted: total or subtotal**: the sum of other amounts listed in the same text; count the parts, not "
         "the total. **Not counted: approved amount or other reference**: an amount quoted for context (approved, "
         "quoted, per contract) that is not itself asked for. **Credit**: the carrier gives money back to the client "
         "(credit, refund, overpayment, a minus sign). **Unclear**: two readings are both defensible."),
        ("3. Charge category (only rows you marked Counted)",
         "Pick the category of the charge the text names for this amount; the Glossary sheet says which category "
         "common charge words belong to. **Text names no charge**: the text gives an amount but no charge name. "
         "**Meaning pending confirmation**: the charge word is one we have not confirmed with the client (listed in "
         "the Glossary); choose this and do not guess. **Other named charge**: a charge is named but fits no "
         "category. If one amount covers charges from two categories, pick the first one named and say so in the note."),
        ("4. Confident about this item? (first row of each item) and Note",
         "**Yes** if you would give the same answers again tomorrow; **No** if any answer for this item was a close "
         "call. The note is optional: use it to say what was ambiguous, or that a number looks wrongly cut."),
    ],
    "zh": [
        ("1. \u8fd9\u4e2a\u6570\u5b57\u662f\u4ec0\u4e48\uff1f\uff08\u6bcf\u4e00\u884c\u90fd\u586b\uff09",
         "\u51e1\u662f\u4e00\u7b14\u94b1\u90fd\u9009 **Money amount\uff08\u91d1\u989d\uff09**\uff1a\u8d39\u7528\u3001\u7a0e\u989d\u3001\u5408\u8ba1\u3001\u5df2\u4ed8\u91d1\u989d\u3001\u8d37\u8bb0\u90fd\u7b97\u3002\u4e0d\u662f\u94b1\u5c31\u9009\u5b83\u662f\u4ec0\u4e48\uff1a\u91cd\u91cf\uff1b\u65e5\u671f\uff1b"
         "\u90ae\u7f16\u6216\u7f16\u53f7\uff08BOL\u3001PRO\u3001\u53d1\u7968\u53f7\u3001\u53c2\u8003\u53f7\uff09\uff1b\u6570\u91cf\uff08\u5929\u6570\u3001\u5c0f\u65f6\u3001\u6258\u76d8\u6570\u3001\u4ef6\u6570\uff09\uff1b\u8d39\u7387\u6216\u5355\u4ef7\uff08`$75 EACH`\u3001`@ $50 A DAY`\uff0c"
         "\u662f\u6bcf\u5355\u4f4d\u7684\u4ef7\u683c\uff0c\u4e0d\u662f\u8981\u6536\u7684\u603b\u989d\uff09\uff1b\u767e\u5206\u6bd4\u3002\u5206\u4e0d\u6e05\u662f\u4e0d\u662f\u94b1\u65f6\uff0c\u9009 Money amount\uff0c\u5e76\u5728\u7b2c 2 \u9879\u9009 Unclear\u3002"),
        ("2. \u662f\u5426\u5c5e\u4e8e\u8fd9\u6b21\u4e3b\u5f20\uff1f\uff08\u53ea\u586b\u7b2c 1 \u9879\u9009\u4e86 Money amount \u7684\u884c\uff09",
         "**Counted\uff08\u8ba1\u5165\uff09**\uff1a\u627f\u8fd0\u5546\u73b0\u5728\u8981\u6536\u7684\u91d1\u989d\uff08\u5199\u660e\u4ecd\u6b20\u3001\u5c11\u4ed8\u7684\u4e5f\u7b97\uff09\u3002"
         "**Not counted: already paid or billed\uff08\u4e0d\u8ba1\u5165\uff1a\u5386\u53f2\uff09**\uff1a\u4ee5\u524d\u5f00\u8fc7\u7968\u3001\u4ed8\u8fc7\u6216\u6263\u8fc7\u7684\u91d1\u989d\u3002"
         "**Not counted: total or subtotal\uff08\u4e0d\u8ba1\u5165\uff1a\u5408\u8ba1\u6216\u5c0f\u8ba1\uff09**\uff1a\u540c\u4e00\u6bb5\u6587\u5b57\u91cc\u5176\u4ed6\u91d1\u989d\u52a0\u8d77\u6765\u7684\u6570\uff1b\u8ba1\u5165\u7684\u662f\u5404\u4e2a\u5206\u9879\uff0c\u4e0d\u662f\u5408\u8ba1\u3002"
         "**Not counted: approved amount or other reference\uff08\u4e0d\u8ba1\u5165\uff1a\u6279\u51c6\u989d\u6216\u5176\u4ed6\u5f15\u7528\uff09**\uff1a\u53ea\u662f\u62ff\u6765\u8bf4\u660e\u60c5\u51b5\u7684\u91d1\u989d\uff08\u6279\u51c6\u989d\u3001\u62a5\u4ef7\u3001\u5408\u540c\u4ef7\uff09\uff0c\u672c\u8eab\u4e0d\u662f\u8981\u6536\u7684\u94b1\u3002"
         "**Credit\uff08\u8d37\u8bb0\uff09**\uff1a\u627f\u8fd0\u5546\u9000\u7ed9 \u5ba2\u6237 \u7684\u94b1\uff08credit\u3001refund\u3001overpayment\u3001\u8d1f\u53f7\uff09\u3002"
         "**Unclear\uff08\u8bf4\u4e0d\u6e05\uff09**\uff1a\u4e24\u79cd\u8bfb\u6cd5\u90fd\u8bf4\u5f97\u901a\u3002"),
        ("3. \u8d39\u7528\u5927\u7c7b\uff08\u53ea\u586b\u7b2c 2 \u9879\u9009\u4e86 Counted \u7684\u884c\uff09",
         "\u6309\u539f\u6587\u7ed9\u8fd9\u7b14\u91d1\u989d\u5199\u7684\u8d39\u7528\u540d\u9009\u5927\u7c7b\uff1b\u5e38\u89c1\u8d39\u7528\u8bcd\u5c5e\u4e8e\u54ea\u4e00\u7c7b\u89c1 Glossary \u8868\u3002"
         "**Text names no charge\uff08\u539f\u6587\u6ca1\u5199\u8d39\u7528\u540d\uff09**\uff1a\u53ea\u6709\u91d1\u989d\uff0c\u6ca1\u6709\u8d39\u7528\u540d\u3002"
         "**Meaning pending confirmation\uff08\u542b\u4e49\u5f85\u786e\u8ba4\uff09**\uff1a\u8d39\u7528\u8bcd\u7684\u542b\u4e49\u8fd8\u6ca1\u5411\u5ba2\u6237\u786e\u8ba4\uff08\u672f\u8bed\u8868\u91cc\u5217\u51fa\uff09\uff1b\u9009\u8fd9\u4e00\u9879\uff0c\u4e0d\u8981\u731c\u3002"
         "**Other named charge\uff08\u5176\u4ed6\u6709\u540d\u79f0\u7684\u8d39\u7528\uff09**\uff1a\u5199\u4e86\u8d39\u7528\u540d\uff0c\u4f46\u54ea\u4e00\u7c7b\u90fd\u4e0d\u5408\u9002\u3002"
         "\u4e00\u7b14\u91d1\u989d\u5bf9\u5e94\u4e24\u4e2a\u5927\u7c7b\u7684\u8d39\u7528\u65f6\uff0c\u9009\u5148\u5199\u7684\u90a3\u4e2a\uff0c\u5e76\u5728\u5907\u6ce8\u91cc\u8bf4\u660e\u3002"),
        ("4. \u8fd9\u6761\u6709\u6ca1\u6709\u628a\u63e1\uff1f\uff08\u6bcf\u6761\u7684\u7b2c\u4e00\u884c\uff09\u4ee5\u53ca\u5907\u6ce8",
         "**Yes\uff08\u6709\uff09**\uff1a\u660e\u5929\u518d\u505a\u4e00\u904d\u4f1a\u7ed9\u51fa\u540c\u6837\u7684\u7b54\u6848\uff1b**No\uff08\u6ca1\u6709\uff09**\uff1a\u8fd9\u6761\u91cc\u6709\u4efb\u4f55\u4e00\u683c\u662f\u52c9\u5f3a\u9009\u7684\u3002"
         "\u5907\u6ce8\u53ef\u4e0d\u586b\uff1a\u7528\u6765\u5199\u54ea\u91cc\u6709\u6b67\u4e49\uff0c\u6216\u8005\u67d0\u4e2a\u6570\u5b57\u770b\u8d77\u6765\u5207\u9519\u4e86\u3002"),
    ],
}

RULES = {
    "en": [
        "Judge from the text only. Do not guess, and do not use what you think the carrier probably meant.",
        "If two readings are both defensible, choose **Unclear** (for every number whose role depends on which "
        "reading is right) and say why in the note. Unclear is a valid answer, not a failure.",
        "Fill every row. Leave item 2 empty for numbers that are not money, and item 3 empty for amounts that are "
        "not Counted.",
        "Dates and times the code recognised (such as `06/03`) have no row; you do not annotate them. A row whose "
        "number is `?1` is a chunk the code could not cut (letters and digits mixed): judge the number inside it.",
        "The examples below are synthetic: written for this guide in the style of the data. None of them is an item "
        "in a pack.",
    ],
    "zh": [
        "\u53ea\u6309\u539f\u6587\u5224\u65ad\u3002\u4e0d\u731c\uff0c\u4e5f\u4e0d\u8981\u6309“\u627f\u8fd0\u5546\u5927\u6982\u662f\u8fd9\u4e2a\u610f\u601d”\u6765\u586b\u3002",
        "\u4e24\u79cd\u8bfb\u6cd5\u90fd\u8bf4\u5f97\u901a\u65f6\uff0c\u9009 **Unclear\uff08\u8bf4\u4e0d\u6e05\uff09**\uff08\u51e1\u662f\u89d2\u8272\u53d6\u51b3\u4e8e\u54ea\u79cd\u8bfb\u6cd5\u7684\u6570\u5b57\u90fd\u9009\uff09\uff0c\u5e76\u5728\u5907\u6ce8\u91cc\u5199\u539f\u56e0\u3002“\u8bf4\u4e0d\u6e05”\u662f\u6b63\u5e38\u7b54\u6848\uff0c\u4e0d\u7b97\u6ca1\u505a\u597d\u3002",
        "\u6bcf\u4e00\u884c\u90fd\u8981\u586b\u3002\u4e0d\u662f\u91d1\u989d\u7684\u6570\u5b57\uff0c\u7b2c 2 \u9879\u7559\u7a7a\uff1b\u6ca1\u6709\u9009 Counted \u7684\u91d1\u989d\uff0c\u7b2c 3 \u9879\u7559\u7a7a\u3002",
        "\u4ee3\u7801\u5df2\u7ecf\u8ba4\u51fa\u7684\u65e5\u671f\u548c\u65f6\u95f4\uff08\u5982 `06/03`\uff09\u6ca1\u6709\u884c\uff0c\u4e0d\u7528\u6807\u3002\u7f16\u53f7\u662f `?1` \u7684\u884c\u662f\u4ee3\u7801\u5207\u4e0d\u5f00\u7684\u4e00\u6bb5\uff08\u5b57\u6bcd\u548c\u6570\u5b57\u6df7\u5728\u4e00\u8d77\uff09\uff1a\u5224\u65ad\u91cc\u9762\u7684\u90a3\u4e2a\u6570\u5b57\u3002",
        "\u4e0b\u9762\u7684\u4f8b\u5b50\u90fd\u662f\u5408\u6210\u7684\uff1a\u6309\u6570\u636e\u7684\u5199\u6cd5\u4e13\u95e8\u4e3a\u672c\u6307\u5357\u5199\u7684\uff0c\u4e0d\u662f\u4efb\u4f55\u5305\u91cc\u7684\u6761\u76ee\u3002",
    ],
}

# ------------------------------------------------------------------------------------------------- worked examples
# answers: number id -> (what, claim or None, category or None, why_en, why_zh)

EXAMPLES = [
    {
        "title": {"en": "A single charge", "zh": "\u5355\u7b14\u8d39\u7528"},
        "text": "LIFTGATE DELIVERY REQUIRED PER BOL 88213 - $45.00",
        "look": {"en": "The word next to each number: `BOL` before 88213, the charge name `LIFTGATE DELIVERY` and the `$` on 45.00.",
                 "zh": "\u770b\u6bcf\u4e2a\u6570\u5b57\u65c1\u8fb9\u7684\u8bcd\uff1a88213 \u524d\u9762\u662f `BOL`\uff1b45.00 \u5e26 `$`\uff0c\u5bf9\u5e94\u7684\u8d39\u7528\u540d\u662f `LIFTGATE DELIVERY`\u3002"},
        "criterion": {"en": "A number introduced by a document word (BOL, PRO, INVOICE, REF) is an ID. One charge name with one amount and no history words: the amount is counted.",
                      "zh": "\u8ddf\u5728\u5355\u636e\u8bcd\uff08BOL\u3001PRO\u3001INVOICE\u3001REF\uff09\u540e\u9762\u7684\u6570\u5b57\u662f\u7f16\u53f7\u3002\u4e00\u4e2a\u8d39\u7528\u540d\u914d\u4e00\u4e2a\u91d1\u989d\u3001\u6ca1\u6709\u4efb\u4f55\u5386\u53f2\u7528\u8bcd\uff1a\u8fd9\u4e2a\u91d1\u989d\u8ba1\u5165\u3002"},
        "answers": {
            "#1": ("ID", None, None, "Follows `BOL`: a bill of lading number, not money. Items 2 and 3 stay empty.",
                   "\u8ddf\u5728 `BOL` \u540e\u9762\uff0c\u662f\u63d0\u5355\u53f7\uff0c\u4e0d\u662f\u94b1\u3002\u7b2c 2\u30013 \u9879\u7559\u7a7a\u3002"),
            "#2": ("MONEY", "COUNTED", "ACCESSORIAL", "The only amount, asked for a liftgate delivery; liftgate is an extra delivery service, so Accessorial.",
                   "\u552f\u4e00\u7684\u91d1\u989d\uff0c\u4e3a liftgate \u9001\u8d27\u800c\u6536\uff1bliftgate \u662f\u9001\u8d27\u65f6\u7684\u989d\u5916\u670d\u52a1\uff0c\u5c5e\u4e8e\u9644\u52a0\u670d\u52a1\u8d39\u3002"),
        },
        "confident": ("YES", "Nothing in the text allows a second reading.", "\u539f\u6587\u6ca1\u6709\u7b2c\u4e8c\u79cd\u8bfb\u6cd5\u3002"),
    },
    {
        "title": {"en": "Several charges plus a total (BALANCE DUE)", "zh": "\u591a\u9879\u8d39\u7528\u52a0\u5408\u8ba1\uff08BALANCE DUE\uff09"},
        "text": "INSIDE DELIVERY $25 LIFTGATE $18.50 FUEL SURCHARGE $31.20 BALANCE DUE $74.70",
        "look": {"en": "Each charge name with the amount right after it, then check the last amount: 25 + 18.50 + 31.20 = 74.70.",
                 "zh": "\u6bcf\u4e2a\u8d39\u7528\u540d\u548c\u7d27\u8ddf\u5176\u540e\u7684\u91d1\u989d\uff1b\u518d\u6838\u5bf9\u6700\u540e\u4e00\u4e2a\u91d1\u989d\uff1a25 + 18.50 + 31.20 = 74.70\u3002"},
        "criterion": {"en": "When the listed amounts add up to the BALANCE DUE, the BALANCE DUE is their total: count the parts, mark the total Not counted. Do the addition yourself. "
                            "If it does not add up, you cannot tell from the text whether the BALANCE DUE is a total or a separate amount: choose Unclear for the numbers whose role depends on it and say so in the note.",
                      "zh": "\u5217\u51fa\u7684\u91d1\u989d\u52a0\u8d77\u6765\u6b63\u597d\u7b49\u4e8e BALANCE DUE \u65f6\uff0cBALANCE DUE \u5c31\u662f\u5408\u8ba1\uff1a\u5206\u9879\u8ba1\u5165\uff0c\u5408\u8ba1\u9009\u4e0d\u8ba1\u5165\u3002\u52a0\u6cd5\u8981\u81ea\u5df1\u7b97\u4e00\u904d\u3002"
                            "\u52a0\u4e0d\u4e0a\u65f6\uff0c\u5149\u770b\u539f\u6587\u5206\u4e0d\u51fa BALANCE DUE \u662f\u5408\u8ba1\u8fd8\u662f\u53e6\u5916\u4e00\u7b14\uff1a\u89d2\u8272\u53d6\u51b3\u4e8e\u6b64\u7684\u6570\u5b57\u90fd\u9009 Unclear\uff0c\u5e76\u5728\u5907\u6ce8\u91cc\u8bf4\u660e\u3002"},
        "answers": {
            "#1": ("MONEY", "COUNTED", "ACCESSORIAL", "Amount for inside delivery, an extra delivery service.", "inside delivery \u7684\u91d1\u989d\uff0c\u9001\u8d27\u65f6\u7684\u989d\u5916\u670d\u52a1\u3002"),
            "#2": ("MONEY", "COUNTED", "ACCESSORIAL", "Amount for liftgate, an extra delivery service.", "liftgate \u7684\u91d1\u989d\uff0c\u9001\u8d27\u65f6\u7684\u989d\u5916\u670d\u52a1\u3002"),
            "#3": ("MONEY", "COUNTED", "FUEL", "Amount for the fuel surcharge.", "\u71c3\u6cb9\u9644\u52a0\u8d39\u7684\u91d1\u989d\u3002"),
            "#4": ("MONEY", "NOT_TOTAL", None, "Equals #1 + #2 + #3, so it is their total. Counting it too would double the claim. Item 3 stays empty.",
                   "\u7b49\u4e8e #1 + #2 + #3\uff0c\u662f\u5b83\u4eec\u7684\u5408\u8ba1\u3002\u518d\u8ba1\u5165\u4e00\u6b21\u5c31\u91cd\u590d\u4e86\u3002\u7b2c 3 \u9879\u7559\u7a7a\u3002"),
        },
        "confident": ("YES", "The sum checks out exactly.", "\u52a0\u6cd5\u5b8c\u5168\u5bf9\u5f97\u4e0a\u3002"),
    },
    {
        "title": {"en": "Payment history: paid and still owed in one note", "zh": "\u4ed8\u6b3e\u5386\u53f2\uff1a\u5df2\u4ed8\u548c\u4ecd\u6b20\u5199\u5728\u4e00\u8d77"},
        "text": "BILLED LINE HAUL $ 1 250.00 AND FSC 187.50 PAID 1 250.00 SHORT PAID 187.50 PLEASE PAY BALANCE",
        "look": {"en": "The status word in front of each amount: `BILLED`, `PAID`, `SHORT PAID`. Note that `$ 1 250.00` is one number (1,250.00) written with a space.",
                 "zh": "\u6bcf\u4e2a\u91d1\u989d\u524d\u9762\u7684\u72b6\u6001\u8bcd\uff1a`BILLED`\u3001`PAID`\u3001`SHORT PAID`\u3002\u6ce8\u610f `$ 1 250.00` \u662f\u4e00\u4e2a\u6570\uff081,250.00\uff09\uff0c\u5343\u4f4d\u7528\u7a7a\u683c\u9694\u5f00\u3002"},
        "criterion": {"en": "Billed and paid amounts are history. Only the amount described as short paid or still owed is counted. The same value can appear twice with different roles: judge each occurrence by the words around it.",
                      "zh": "\u5df2\u5f00\u7968\u3001\u5df2\u4ed8\u7684\u91d1\u989d\u662f\u5386\u53f2\u3002\u53ea\u6709\u5199\u660e\u5c11\u4ed8\u6216\u4ecd\u6b20\u7684\u91d1\u989d\u8ba1\u5165\u3002\u540c\u4e00\u4e2a\u6570\u503c\u53ef\u4ee5\u51fa\u73b0\u4e24\u6b21\u3001\u89d2\u8272\u4e0d\u540c\uff1a\u6bcf\u4e00\u5904\u6309\u5b83\u5468\u56f4\u7684\u8bcd\u5224\u65ad\u3002"},
        "answers": {
            "#1": ("MONEY", "NOT_HISTORY", None, "What was billed for line haul: history.", "line haul \u7684\u5f00\u7968\u91d1\u989d\uff0c\u662f\u5386\u53f2\u3002"),
            "#2": ("MONEY", "NOT_HISTORY", None, "What was billed for the fuel surcharge (FSC): history. No `$`, but it is clearly money.", "\u71c3\u6cb9\u9644\u52a0\u8d39\uff08FSC\uff09\u7684\u5f00\u7968\u91d1\u989d\uff0c\u662f\u5386\u53f2\u3002\u6ca1\u6709 `$`\uff0c\u4f46\u663e\u7136\u662f\u94b1\u3002"),
            "#3": ("MONEY", "NOT_HISTORY", None, "Follows `PAID`: already paid.", "\u8ddf\u5728 `PAID` \u540e\u9762\uff0c\u5df2\u7ecf\u4ed8\u4e86\u3002"),
            "#4": ("MONEY", "COUNTED", "FUEL", "Follows `SHORT PAID`: still owed and asked for now. It is the unpaid 187.50 billed as FSC, so Fuel surcharge.",
                   "\u8ddf\u5728 `SHORT PAID` \u540e\u9762\uff1a\u4ecd\u6b20\u3001\u73b0\u5728\u8981\u6536\u3002\u5b83\u5c31\u662f\u6ca1\u4ed8\u7684\u90a3\u7b14 FSC 187.50\uff0c\u6240\u4ee5\u9009\u71c3\u6cb9\u9644\u52a0\u8d39\u3002"),
        },
        "confident": ("YES", "Each amount has its own status word.", "\u6bcf\u4e2a\u91d1\u989d\u90fd\u6709\u81ea\u5df1\u7684\u72b6\u6001\u8bcd\u3002"),
    },
    {
        "title": {"en": "Quantity times rate, with a weight and dates in between", "zh": "\u6570\u91cf\u4e58\u5355\u4ef7\uff0c\u4e2d\u95f4\u5939\u7740\u91cd\u91cf\u548c\u65e5\u671f"},
        "text": "ADD $225 DESTINATION PER DIEM - CONTAINER 18 450 LBS DELIVERED 06/03 RETURNED 06/08 - 2 DAYS FREE - 3 DAYS @ $75 EACH",
        "look": {"en": "Unit words after the numbers (`LBS`, `DAYS`) and price words (`@`, `EACH`); then check 3 x 75 = 225. The dates 06/03 and 06/08 have no rows.",
                 "zh": "\u6570\u5b57\u540e\u9762\u7684\u5355\u4f4d\u8bcd\uff08`LBS`\u3001`DAYS`\uff09\u548c\u5355\u4ef7\u7528\u8bcd\uff08`@`\u3001`EACH`\uff09\uff1b\u518d\u6838\u5bf9 3 x 75 = 225\u3002\u65e5\u671f 06/03\u300106/08 \u6ca1\u6709\u884c\u3002"},
        "criterion": {"en": "In `quantity @ price = amount`, only the amount is counted. The price per unit is Rate or unit price even with a `$`; the quantity is Quantity. If the text gave only `3 DAYS @ $75` with no result, whether $75 is the unit price or the whole charge is not stated: Money amount, Unclear.",
                      "zh": "“\u6570\u91cf @ \u5355\u4ef7 = \u91d1\u989d”\u91cc\u53ea\u6709\u91d1\u989d\u8ba1\u5165\u3002\u5355\u4ef7\u5373\u4f7f\u5e26 `$` \u4e5f\u9009\u8d39\u7387\u6216\u5355\u4ef7\uff1b\u6570\u91cf\u9009\u6570\u91cf\u3002\u5982\u679c\u539f\u6587\u53ea\u5199 `3 DAYS @ $75`\u3001\u6ca1\u5199\u7ed3\u679c\uff0c$75 \u662f\u5355\u4ef7\u8fd8\u662f\u6574\u7b14\u8d39\u7528\u539f\u6587\u6ca1\u8bf4\uff1a\u9009 Money amount\uff0c\u7b2c 2 \u9879\u9009 Unclear\u3002"},
        "answers": {
            "#1": ("MONEY", "COUNTED", "DETENTION_STORAGE", "`ADD $225` is the amount asked for; per diem is a daily charge for keeping a container, a time-based charge.",
                   "`ADD $225` \u662f\u8981\u6536\u7684\u91d1\u989d\uff1bper diem \u662f\u5360\u7528\u96c6\u88c5\u7bb1\u6309\u65e5\u6536\u7684\u8d39\uff0c\u5c5e\u4e8e\u6309\u65f6\u95f4\u6536\u7684\u8d39\u3002"),
            "#2": ("WEIGHT", None, None, "Followed by `LBS`. `18 450` is one number (18,450) written with a space.", "\u540e\u9762\u662f `LBS`\u3002`18 450` \u662f\u4e00\u4e2a\u6570\uff0818,450\uff09\uff0c\u5343\u4f4d\u7528\u7a7a\u683c\u9694\u5f00\u3002"),
            "#3": ("QUANTITY", None, None, "A number of days (the free days).", "\u5929\u6570\uff08\u514d\u8d39\u7684\u5929\u6570\uff09\u3002"),
            "#4": ("QUANTITY", None, None, "A number of days (the days charged).", "\u5929\u6570\uff08\u6536\u8d39\u7684\u5929\u6570\uff09\u3002"),
            "#5": ("RATE", None, None, "`@ $75 EACH` is the price per day. 3 x 75 = 225 is already in #1, so this is not a second amount.",
                   "`@ $75 EACH` \u662f\u6bcf\u5929\u7684\u4ef7\u683c\u30023 x 75 = 225 \u5df2\u7ecf\u662f #1\uff0c\u6240\u4ee5\u8fd9\u4e0d\u662f\u53e6\u4e00\u7b14\u91d1\u989d\u3002"),
        },
        "confident": ("YES", "The product matches the amount asked for.", "\u4e58\u79ef\u548c\u8981\u6536\u7684\u91d1\u989d\u5bf9\u5f97\u4e0a\u3002"),
    },
    {
        "title": {"en": "Tax mentioned without a tax amount, and a credit", "zh": "\u5199\u4e86\u7a0e\u4f46\u6ca1\u6709\u7a0e\u989d\uff0c\u4ee5\u53ca\u8d37\u8bb0"},
        "text": "REDELIVERY $150.00 + HST. LESS CREDIT $20.00 FOR OVERPAYMENT ON PRIOR INVOICE AS CONFIRMED BY [PERSON_1]",
        "look": {"en": "`+ HST` has no number after it. `LESS CREDIT` and `OVERPAYMENT` in front of $20.00. `[PERSON_1]` stands for a removed name.",
                 "zh": "`+ HST` \u540e\u9762\u6ca1\u6709\u6570\u5b57\u3002$20.00 \u524d\u9762\u6709 `LESS CREDIT` \u548c `OVERPAYMENT`\u3002`[PERSON_1]` \u662f\u88ab\u53bb\u6389\u7684\u4eba\u540d\u3002"},
        "criterion": {"en": "You annotate only the numbers that are there. A tax that is named without an amount gets no row and you do not work one out. (A tax amount that is written, such as `GST $7.50`, is an ordinary Money amount: Counted when it is asked for, category Tax.) An amount the carrier gives back (credit, refund, overpayment, minus sign) is Credit, not Counted.",
                      "zh": "\u53ea\u6807\u539f\u6587\u91cc\u6709\u7684\u6570\u5b57\u3002\u53ea\u5199\u4e86\u7a0e\u540d\u3001\u6ca1\u5199\u7a0e\u989d\u7684\uff0c\u6ca1\u6709\u884c\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u53bb\u7b97\u3002\uff08\u5199\u51fa\u6765\u7684\u7a0e\u989d\uff0c\u5982 `GST $7.50`\uff0c\u5c31\u662f\u666e\u901a\u7684\u91d1\u989d\uff1a\u662f\u8981\u6536\u7684\u5c31\u8ba1\u5165\uff0c\u5927\u7c7b\u9009\u7a0e\u3002\uff09\u627f\u8fd0\u5546\u9000\u56de\u7684\u91d1\u989d\uff08credit\u3001refund\u3001overpayment\u3001\u8d1f\u53f7\uff09\u9009\u8d37\u8bb0\uff0c\u4e0d\u9009\u8ba1\u5165\u3002"},
        "answers": {
            "#1": ("MONEY", "COUNTED", "ACCESSORIAL", "Amount for redelivery, a second delivery attempt. The category is Accessorial, not Tax: HST is only mentioned.",
                   "redelivery\uff08\u518d\u6b21\u9001\u8d27\uff09\u7684\u91d1\u989d\u3002\u5927\u7c7b\u9009\u9644\u52a0\u670d\u52a1\u8d39\uff0c\u4e0d\u9009\u7a0e\uff1aHST \u53ea\u662f\u63d0\u4e86\u4e00\u4e0b\u3002"),
            "#2": ("MONEY", "CREDIT", None, "`LESS CREDIT ... FOR OVERPAYMENT`: money going back to the client. Item 3 stays empty because it is not Counted.",
                   "`LESS CREDIT ... FOR OVERPAYMENT`\uff1a\u9000\u7ed9 \u5ba2\u6237 \u7684\u94b1\u3002\u6ca1\u6709\u9009 Counted\uff0c\u6240\u4ee5\u7b2c 3 \u9879\u7559\u7a7a\u3002"),
        },
        "confident": ("YES", "Optional note: \"HST mentioned, no amount\".", "\u5907\u6ce8\u53ef\u5199\uff1a“\u63d0\u5230 HST\uff0c\u6ca1\u6709\u7a0e\u989d”\u3002"),
    },
]

# ------------------------------------------------------------------------------------------------- glossary
# (term, English sentence, Chinese sentence)

GLOSSARY = [
    ("BALANCE DUE", "The amount the carrier says is still owed; if it equals the sum of amounts listed beside it, it is their total (Not counted: total), otherwise judge from the text or choose Unclear.",
     "\u627f\u8fd0\u5546\u8bf4\u8fd8\u6b20\u7684\u91d1\u989d\uff1b\u7b49\u4e8e\u65c1\u8fb9\u5404\u91d1\u989d\u4e4b\u548c\u65f6\u662f\u5408\u8ba1\uff08\u4e0d\u8ba1\u5165\uff1a\u5408\u8ba1\uff09\uff0c\u5426\u5219\u6309\u539f\u6587\u5224\u65ad\u6216\u9009\u8bf4\u4e0d\u6e05\u3002"),
    ("SHORT PAID", "The client paid less than the invoice; the amount after it is the unpaid part and is normally Counted.", "\u5ba2\u6237 \u4ed8\u7684\u6bd4\u53d1\u7968\u5c11\uff1b\u540e\u9762\u7684\u91d1\u989d\u662f\u6ca1\u4ed8\u7684\u90e8\u5206\uff0c\u901a\u5e38\u8ba1\u5165\u3002"),
    ("ADJUSTED OFF", "An amount that was removed or deducted from an earlier invoice or payment; history, Not counted.", "\u4ee5\u524d\u4ece\u53d1\u7968\u6216\u4ed8\u6b3e\u91cc\u51cf\u6389\u7684\u91d1\u989d\uff1b\u662f\u5386\u53f2\uff0c\u4e0d\u8ba1\u5165\u3002"),
    ("OVERPAYMENT", "The client paid more than was owed; an amount described this way goes back to the client, so Credit.", "\u5ba2\u6237 \u591a\u4ed8\u4e86\uff1b\u8fd9\u6837\u63cf\u8ff0\u7684\u91d1\u989d\u8981\u9000\u7ed9 \u5ba2\u6237\uff0c\u9009\u8d37\u8bb0\u3002"),
    ("AMOUNT APPROVED", "An amount someone agreed to earlier; quoted as a reference, Not counted (approved amount) unless the text also asks for it.", "\u4ee5\u524d\u6709\u4eba\u540c\u610f\u8fc7\u7684\u91d1\u989d\uff1b\u4f5c\u4e3a\u5f15\u7528\u51fa\u73b0\uff0c\u9009\u4e0d\u8ba1\u5165\uff08\u6279\u51c6\u989d\uff09\uff0c\u9664\u975e\u539f\u6587\u540c\u65f6\u5728\u8981\u8fd9\u7b14\u94b1\u3002"),
    ("LINE HAUL (LH, LINEHAUL)", "The basic charge for moving the freight from origin to destination; category Linehaul.", "\u628a\u8d27\u4ece\u8d77\u70b9\u8fd0\u5230\u7ec8\u70b9\u7684\u57fa\u672c\u8fd0\u8d39\uff1b\u5927\u7c7b\u9009\u5e72\u7ebf\u8fd0\u8d39\u3002"),
    ("FSC (FUEL SURCHARGE)", "Fuel surcharge, an add-on that follows fuel prices; category Fuel surcharge.", "\u71c3\u6cb9\u9644\u52a0\u8d39\uff0c\u968f\u6cb9\u4ef7\u53d8\u52a8\u7684\u9644\u52a0\u6536\u8d39\uff1b\u5927\u7c7b\u9009\u71c3\u6cb9\u9644\u52a0\u8d39\u3002"),
    ("ACCESSORIAL", "Any extra service beyond plain transportation at pickup or delivery (liftgate, inside delivery, redelivery, appointment, hazmat, lumper); category Accessorial.", "\u63d0\u8d27\u6216\u9001\u8d27\u65f6\u8fd0\u8f93\u4ee5\u5916\u7684\u989d\u5916\u670d\u52a1\uff08liftgate\u3001inside delivery\u3001redelivery\u3001\u9884\u7ea6\u3001\u5371\u9669\u54c1\u3001lumper\uff09\uff1b\u5927\u7c7b\u9009\u9644\u52a0\u670d\u52a1\u8d39\u3002"),
    ("DETENTION", "Charge for a driver or equipment kept waiting beyond the free time; category Detention, storage, per diem.", "\u53f8\u673a\u6216\u8bbe\u5907\u7b49\u5f85\u8d85\u8fc7\u514d\u8d39\u65f6\u95f4\u800c\u6536\u7684\u8d39\uff1b\u5927\u7c7b\u9009\u6ede\u7559\u3001\u4ed3\u50a8\u3001\u6309\u65e5\u8ba1\u8d39\u3002"),
    ("DWELL", "Days a container sits between arriving at the rail ramp and being delivered; category Detention, storage, per diem.", "\u96c6\u88c5\u7bb1\u4ece\u5230\u8fbe\u94c1\u8def\u573a\u7ad9\u5230\u9001\u8fbe\u4e4b\u95f4\u505c\u7559\u7684\u5929\u6570\uff1b\u5927\u7c7b\u9009\u6ede\u7559\u3001\u4ed3\u50a8\u3001\u6309\u65e5\u8ba1\u8d39\u3002"),
    ("PER DIEM (PERDIEM)", "A daily charge for keeping a container or chassis beyond the free days; category Detention, storage, per diem.", "\u5360\u7528\u96c6\u88c5\u7bb1\u6216\u5e95\u76d8\u8f66\u8d85\u8fc7\u514d\u8d39\u5929\u6570\u540e\u6309\u65e5\u6536\u7684\u8d39\uff1b\u5927\u7c7b\u9009\u6ede\u7559\u3001\u4ed3\u50a8\u3001\u6309\u65e5\u8ba1\u8d39\u3002"),
    ("STORAGE", "Charge for freight or a container kept at a terminal or rail ramp; category Detention, storage, per diem.", "\u8d27\u7269\u6216\u96c6\u88c5\u7bb1\u5b58\u653e\u5728\u573a\u7ad9\u6216\u94c1\u8def\u573a\u7ad9\u7684\u8d39\u7528\uff1b\u5927\u7c7b\u9009\u6ede\u7559\u3001\u4ed3\u50a8\u3001\u6309\u65e5\u8ba1\u8d39\u3002"),
    ("LUMPER", "Third-party labour paid to unload the truck; category Accessorial.", "\u8bf7\u7b2c\u4e09\u65b9\u5378\u8d27\u7684\u4eba\u5de5\u8d39\uff1b\u5927\u7c7b\u9009\u9644\u52a0\u670d\u52a1\u8d39\u3002"),
    ("LIFTGATE / TAILGATE", "A lift on the back of the truck used where there is no dock; the two words mean the same; category Accessorial.", "\u8f66\u5c3e\u5347\u964d\u677f\uff0c\u5728\u6ca1\u6709\u88c5\u5378\u5e73\u53f0\u7684\u5730\u65b9\u4f7f\u7528\uff1b\u4e24\u4e2a\u8bcd\u662f\u4e00\u4e2a\u610f\u601d\uff1b\u5927\u7c7b\u9009\u9644\u52a0\u670d\u52a1\u8d39\u3002"),
    ("TONU", "Truck ordered, not used: a fee when a truck is sent and the load is cancelled; category Accessorial.", "Truck ordered, not used\uff1a\u6d3e\u4e86\u8f66\u4f46\u8d27\u53d6\u6d88\u65f6\u6536\u7684\u8d39\uff1b\u5927\u7c7b\u9009\u9644\u52a0\u670d\u52a1\u8d39\u3002"),
    ("CHASSIS", "The wheeled frame a shipping container rides on; a chassis charge is category Drayage.", "\u8fd0\u96c6\u88c5\u7bb1\u7528\u7684\u5e26\u8f6e\u5e95\u76d8\u8f66\uff1b\u5e95\u76d8\u8f66\u8d39\u7528\u7684\u5927\u7c7b\u9009\u77ed\u9a73\u3002"),
    ("PRE-PULL (YARD PULL)", "Moving a container out of the port or rail yard to another yard before delivery; category Drayage.", "\u9001\u8d27\u524d\u5148\u628a\u96c6\u88c5\u7bb1\u4ece\u6e2f\u53e3\u6216\u94c1\u8def\u573a\u7ad9\u62d6\u5230\u53e6\u4e00\u4e2a\u573a\u5730\uff1b\u5927\u7c7b\u9009\u77ed\u9a73\u3002"),
    ("BOL", "Bill of lading, the shipping document; a number after BOL is an ID, and a weight quoted \"per BOL\" is a weight.", "\u63d0\u5355\uff0c\u5373\u8fd0\u8f93\u5355\u636e\uff1bBOL \u540e\u9762\u7684\u6570\u5b57\u662f\u7f16\u53f7\uff0c“per BOL”\u5f15\u7528\u7684\u91cd\u91cf\u662f\u91cd\u91cf\u3002"),
    ("GST", "Canadian federal Goods and Services Tax; a GST amount is category Tax.", "\u52a0\u62ff\u5927\u8054\u90a6\u5546\u54c1\u53ca\u670d\u52a1\u7a0e\uff1bGST \u7a0e\u989d\u7684\u5927\u7c7b\u9009\u7a0e\u3002"),
    ("HST", "Harmonized Sales Tax, used in some Canadian provinces in place of GST plus provincial tax; category Tax.", "\u5408\u5e76\u9500\u552e\u7a0e\uff0c\u52a0\u62ff\u5927\u90e8\u5206\u7701\u4efd\u7528\u5b83\u4ee3\u66ff GST \u52a0\u7701\u7a0e\uff1b\u5927\u7c7b\u9009\u7a0e\u3002"),
    ("PST", "Provincial sales tax in Canada; category Tax.", "\u52a0\u62ff\u5927\u7684\u7701\u9500\u552e\u7a0e\uff1b\u5927\u7c7b\u9009\u7a0e\u3002"),
    ("QST", "Quebec Sales Tax, the provincial tax of Quebec; category Tax.", "\u9b41\u5317\u514b\u9500\u552e\u7a0e\uff0c\u9b41\u5317\u514b\u7701\u7684\u7701\u7a0e\uff1b\u5927\u7c7b\u9009\u7a0e\u3002"),
    ("[PERSON_1], [EMAIL_1], [PHONE_1]", "Placeholders put in by our code where a personal name, an email address or a phone number was removed; the digit only tells people apart, it is not a number to annotate.", "\u4ee3\u7801\u628a\u4eba\u540d\u3001\u90ae\u7bb1\u3001\u7535\u8bdd\u53bb\u6389\u540e\u653e\u7684\u5360\u4f4d\u7b26\uff1b\u91cc\u9762\u7684\u6570\u5b57\u53ea\u7528\u6765\u533a\u5206\u4e0d\u540c\u7684\u4eba\uff0c\u4e0d\u662f\u8981\u6807\u7684\u6570\u5b57\u3002"),
    ("Space as thousands separator (`$ 8 400.00`)", "Some carriers write thousands with a space, so this is one number, 8,400.00; if the row looks like two different numbers glued together, annotate it as best you can and say so in the note.", "\u6709\u7684\u627f\u8fd0\u5546\u7528\u7a7a\u683c\u5206\u5343\u4f4d\uff0c\u6240\u4ee5\u8fd9\u662f\u4e00\u4e2a\u6570 8,400.00\uff1b\u5982\u679c\u8fd9\u4e00\u884c\u770b\u8d77\u6765\u662f\u4e24\u4e2a\u4e0d\u540c\u7684\u6570\u88ab\u62fc\u5728\u4e86\u4e00\u8d77\uff0c\u5c3d\u91cf\u6807\uff0c\u5e76\u5728\u5907\u6ce8\u91cc\u8bf4\u660e\u3002"),
    ("Leading-dot decimal (`.69`)", "A decimal written without the zero: `.69` is 0.69, i.e. 69 cents.", "\u7701\u7565\u4e86 0 \u7684\u5c0f\u6570\uff1a`.69` \u5c31\u662f 0.69\uff0c\u5373 69 \u7f8e\u5206\u3002"),
    ("PURCHASED TRANSPORTATION (PURCHASE FEE, PURCHASED TRANSP SURCHARGE, any spelling)", "Meaning not yet confirmed with the client: choose \"Meaning pending confirmation\", do not guess.", "\u542b\u4e49\u8fd8\u6ca1\u5411\u5ba2\u6237\u786e\u8ba4\uff1a\u9009“\u542b\u4e49\u5f85\u786e\u8ba4”\uff0c\u4e0d\u8981\u731c\u3002"),
    ("Other charge words you do not know", "If a charge is clearly named but you cannot place it in a category, choose \"Other named charge\" and copy the word into the note; do not guess a category.", "\u5199\u4e86\u8d39\u7528\u540d\u4f46\u4f60\u5f52\u4e0d\u4e86\u7c7b\u65f6\uff0c\u9009“\u5176\u4ed6\u6709\u540d\u79f0\u7684\u8d39\u7528”\uff0c\u628a\u8fd9\u4e2a\u8bcd\u6284\u8fdb\u5907\u6ce8\uff1b\u4e0d\u8981\u731c\u5927\u7c7b\u3002"),
]


# ------------------------------------------------------------------------------------------------- rendering

def example_rows(ex: dict) -> dict:
    """Run the synthetic example text through the real prepare(); the answers must cover exactly the numbers found."""
    from build_packs import item_from_prepared  # local import: build_packs imports this module for the sheets
    from freight_lineitems.pipeline import prepare
    rec = InputRecord(record_id="guide#example", source="synthetic", row_number=0, shipment_key="", carrier="",
                      carrier_invoice=None, pk=None, event_date=None, text_raw=ex["text"], delta=Decimal("0"),
                      invoice_amount=None, shipment_amount=None, origin_state=None, destination_state=None, reason_code=None)
    item = item_from_prepared(prepare(rec))
    ids = [n["number_id"] for n in item["numbers"]]
    if ids != list(ex["answers"]):
        raise RuntimeError(f"guide example '{ex['title']['en']}': answers {list(ex['answers'])} do not match the numbers "
                           f"the code finds {ids}; fix the example")
    if item["text"] != ex["text"]:
        raise RuntimeError(f"guide example '{ex['title']['en']}' was changed by redaction; write it with placeholders")
    for nid, (what, claim, cat, _, _) in ex["answers"].items():   # the examples must obey the fill-in rules themselves
        assert what in WHAT and (claim in CLAIM) == (what == "MONEY") and (cat in CATEGORY) == (claim == "COUNTED"), nid
    return item


def _cell(field: str, code: str | None, lang: str) -> str:
    return label(field, code, lang) if code else ("(leave empty)" if lang == "en" else "\uff08\u7559\u7a7a\uff09")


def render_markdown(lang: str) -> str:
    en = lang == "en"
    out = ["# Annotation guide: what is each number in a carrier note?" if en else "# \u6807\u6ce8\u6307\u5357\uff1a\u627f\u8fd0\u5546\u8bf4\u660e\u91cc\u7684\u6bcf\u4e2a\u6570\u5b57\u662f\u4ec0\u4e48",
           "", ("Chinese version: `annotation_guide.zh.md`. If the two differ, this English version is the reference."
                if en else "\u82f1\u6587\u7248\uff1a`annotation_guide.en.md`\u3002\u4e24\u7248\u4e0d\u4e00\u81f4\u65f6\u4ee5\u82f1\u6587\u7248\u4e3a\u51c6\u3002\u4e0b\u62c9\u83dc\u5355\u662f\u82f1\u6587\u7684\uff0c\u672c\u6587\u5728\u62ec\u53f7\u91cc\u7ed9\u51fa\u4e2d\u6587\u3002"),
           "", "## The task" if en else "## \u4efb\u52a1", ""]
    out += [p + "\n" for p in TASK[lang]]
    out += ["## What you fill in" if en else "## \u8981\u586b\u7684\u56db\u9879", ""]
    for head, body in ITEMS[lang]:
        out += [f"**{head}** {body}", ""]
    out += ["## Rules" if en else "## \u89c4\u5219", ""] + [f"- {r}" for r in RULES[lang]] + [""]
    out += ["## Worked examples" if en else "## \u5b8c\u6574\u4f8b\u5b50", ""]
    for i, ex in enumerate(EXAMPLES, 1):
        item = example_rows(ex)
        out += [f"### {'Example' if en else '\u4f8b'} {i}: {ex['title'][lang]}", "",
                ("**Text shown to you:**" if en else "**\u7ed9\u4f60\u770b\u7684\u539f\u6587\uff1a**"), "", f"> {item['text']}", "",
                f"**{'Where to look' if en else '\u770b\u54ea\u91cc'}:** {ex['look'][lang]}", "",
                f"**{'Criterion' if en else '\u5224\u65ad\u6807\u51c6'}:** {ex['criterion'][lang]}", "",
                ("| No. | Number as written | 1. What is it | 2. Part of this claim | 3. Charge category | Why |" if en else
                 "| \u7f16\u53f7 | \u539f\u6587\u91cc\u7684\u6570\u5b57 | 1. \u662f\u4ec0\u4e48 | 2. \u662f\u5426\u5c5e\u4e8e\u8fd9\u6b21\u4e3b\u5f20 | 3. \u8d39\u7528\u5927\u7c7b | \u4e3a\u4ec0\u4e48 |"),
                "|---|---|---|---|---|---|"]
        for n in item["numbers"]:
            what, claim, cat, why_en, why_zh = ex["answers"][n["number_id"]]
            out.append(f"| {n['number_id']} | `{n['number_raw']}` | {label('what', what, lang)} | {_cell('claim', claim, lang)} | "
                       f"{_cell('category', cat, lang)} | {why_en if en else why_zh} |")
        conf, c_en, c_zh = ex["confident"]
        out += ["", f"**{'4. Confident' if en else '4. \u6709\u6ca1\u6709\u628a\u63e1'}:** {label('confident', conf, lang)}. {c_en if en else c_zh}", ""]
    out += ["## Glossary" if en else "## \u672f\u8bed\u8868", "", "| Term | Meaning |" if en else "| \u672f\u8bed | \u542b\u4e49 |", "|---|---|"]
    out += [f"| {t} | {e if en else z} |" for t, e, z in GLOSSARY]
    out += ["", "## Dropdown options" if en else "## \u4e0b\u62c9\u9009\u9879\u4e00\u89c8", ""]
    for n, (field, opts) in enumerate((("what", WHAT), ("claim", CLAIM), ("category", CATEGORY), ("confident", CONFIDENT)), 1):
        out.append(f"- **{n}**: " + "; ".join(label(field, c, lang) for c in opts))
    return "\n".join(out) + "\n"


def write_guides() -> list[Path]:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for lang in ("en", "zh"):
        p = DOCS_DIR / f"annotation_guide.{lang}.md"
        p.write_text(render_markdown(lang), encoding="utf-8")
        paths.append(p)
    return paths


if __name__ == "__main__":
    for p in write_guides():
        print("wrote", p.relative_to(ROOT))
