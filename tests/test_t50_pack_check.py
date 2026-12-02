"""Task 50 (audit N01): the pre-run pack check (scratch/final/check_pack_numbers.py, runbook step 3a) checks the
pack, the key and the held-out split name the same claims once each, counting from the pack's own items. Synthetic
ids only; the CLI on the rehearsal clone is in test_t38_rehearsal.py."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import check_pack_numbers as P  # noqa: E402

CLAIMS = {"C1", "C2", "C3"}
KEY = {"I1": {"explanation": "C1"}, "I2": {"explanation": "C2"}, "I3": {"explanation": "C3"}}
PACK = [{"item_id": "I1"}, {"item_id": "I2"}, {"item_id": "I3"}]


def test_t50_a_whole_pack_passes():
    w = P.integrity(PACK, KEY, CLAIMS)
    assert w["ok"] and w["claims_of_the_split_no_pack_item_covers"] == 0


@pytest.mark.parametrize("pack,key,claims,field,want", [
    (PACK[1:], KEY, CLAIMS, "items_only_in_the_key", ["I1"]),
    (PACK[1:], KEY, CLAIMS, "claims_of_the_split_no_pack_item_covers", 1),
    (PACK + PACK[:1], KEY, CLAIMS, "items_in_the_pack_more_than_once", ["I1"]),
    ([], KEY, CLAIMS, "pack_is_empty", True),
    ([], {}, set(), "pack_is_empty", True),                          # empty everywhere is still refused
    (PACK, {**KEY, "I3": {"explanation": "C9"}}, CLAIMS, "key_items_whose_claim_is_not_in_the_split", ["I3"]),
    (PACK, {**KEY, "I3": {"explanation": "C9"}}, CLAIMS, "claims_of_the_split_no_pack_item_covers", 1),
    (PACK, {**KEY, "I2": {"explanation": "C1"}}, CLAIMS, "key_items_whose_claim_another_key_item_names",
     ["I1", "I2"]),
    (PACK + [{"item_id": "I4"}], KEY, CLAIMS, "items_only_in_the_pack", ["I4"]),
    (PACK, KEY, CLAIMS | {"C4"}, "claims_of_the_split_no_pack_item_covers", 1),
])
def test_t50_a_pack_that_does_not_cover_the_split_once_is_refused(pack, key, claims, field, want):
    w = P.integrity(pack, key, claims)
    assert w[field] == want and w["ok"] is False


def test_t50_coverage_is_counted_from_the_pack_not_from_the_key():
    """The key alone covers the split; with only one item in the pack two claims are uncovered."""
    w = P.integrity(PACK[:1], KEY, CLAIMS)
    assert w["claims_of_the_split_no_pack_item_covers"] == 2 and not w["ok"]


def test_t50_the_report_holds_counts_and_item_ids_only():
    w = P.integrity(PACK[1:], {**KEY, "I2": {"explanation": "C9"}}, CLAIMS)
    assert "C1" not in repr(w) and "C9" not in repr(w)
