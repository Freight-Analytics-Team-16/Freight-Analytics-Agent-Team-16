"""Task 49 (audits F01 / E-01; method section 12): the claims of a run whose number table the spaced-number step of
task 43 rebuilt, and whether the difference from the annotation pack is explained by that step. No model call; counts
and ids only.

The annotation pack was made before the runs from the parser's own number table (final_check.numbers_of on
pipeline.prepare: numbers.parse of the redacted text, no forced spans). In a run, the spaced-number step may rebuild
the table: two neighbouring numbers read as one (ONE_NUMBER over two numbers, DECIMAL_POINT_AS_SPACE,
SAME_AMOUNT_TWICE), or one number the parser joined across spaces read as two (TWO_AMOUNTS, QUANTITY_AND_AMOUNT,
NUMBER_AND_AMOUNT); the ids after it then move. Such a claim is compared at claim level (method section 12): its
counted sum against the reference's, and whether it was sent for review; not number by number.

`difference_explained(pack_pairs, record)` allows exactly the differences the record's own `facts.spaced_numbers`
explains: for every place whose category joins or splits, the pack's numbers of that place (the parser's ids the
decision names) are replaced by the run's numbers of that place (the ids the decision names), and the digits of the
place are the same on both sides; everything outside these places is the same, in the same order. Any other
difference is refused.
"""

from __future__ import annotations

import json
import re

from freight_lineitems.numbers import parse
from freight_lineitems.spaced import JOINS, SPLITS

REBUILDS = (*JOINS, *SPLITS)


def pairs(nt: dict) -> list[tuple[str, str]]:
    """(id, as written) of a stored number table, numbers and unrecognized regions, in text order (as the pack and
    metrics.table_rows list them)."""
    return [(i, raw) for _, i, raw in sorted([(tuple(n["span"]), n["id"], n["raw"]) for n in nt["numbers"]] +
                                             [(tuple(u["span"]), u["id"], u["raw"]) for u in nt["unrecognized"]])]


def parser_table(record: dict) -> dict:
    """The parser's own number table of a stored record (numbers.parse of its redacted text, no forced span): the
    table the annotation pack was made from. Same format as facts.number_table."""
    return json.loads(parse(record["facts"].get("text_redacted") or "").model_dump_json())


def table_changed(record: dict) -> bool:
    """The run's number table of this claim is not the parser's own table."""
    return pairs(record["facts"]["number_table"]) != pairs(parser_table(record))


def _digits(parts: list[str]) -> str:
    return re.sub(r"\D", "", "".join(parts))


def difference_explained(want: list[tuple[str, str]], record: dict) -> str | None:
    """None when the run's table of `record` equals `want` (the pack's (number id, as written) pairs) or differs only
    as its spaced-number decisions explain; else the reason (ids and counts only, no text)."""
    have = pairs(record["facts"]["number_table"])
    if have == want:
        return None
    decs = [d for d in record["facts"].get("spaced_numbers") or [] if d.get("category") in REBUILDS]
    if not decs:
        return "the tables differ and no place of the spaced-number step was joined or split"
    w, h = dict(want), dict(have)
    drop_w = [i for d in decs for i in d.get("parser_number_ids") or []]
    drop_h = [i for d in decs for i in d.get("number_ids") or []]
    lost = [i for i in drop_w if i not in w] + [str(i) for i in drop_h if i is None or i not in h]
    if lost or any(not d.get("parser_number_ids") or not d.get("number_ids") for d in decs):
        return f"a spaced-number place names numbers that are not in the tables ({lost})"
    for d in decs:
        a, b = _digits([w[i] for i in d["parser_number_ids"]]), _digits([h[i] for i in d["number_ids"]])
        if not a == b == _digits([d.get("raw") or ""]):
            return f"place {d.get('id')}: the digits of the pack's {d['parser_number_ids']} and the run's " \
                   f"{d['number_ids']} differ"
    rest_w = [(i if i.startswith("?") else "#", raw) for i, raw in want if i not in set(drop_w)]
    rest_h = [(i if i.startswith("?") else "#", raw) for i, raw in have if i not in set(drop_h)]
    if rest_w != rest_h:
        return "the tables differ outside the places the spaced-number step joined or split"
    return None
