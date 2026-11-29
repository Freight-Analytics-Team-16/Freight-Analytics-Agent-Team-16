"""Where a shipment recomputation gets its cross-batch history (task 31 section 6). Output layer; outside rollup.py.

`pipeline.shipments_of` and `pipeline.finish_batch` take the history as a required argument, so every caller says
which history it means. Three choices:

 - `NO_HISTORY`: no history source (every shipment NOT_PROVIDED). Say it explicitly where a computation has none
   (an evaluation of one export, the reference totals of final_check).
 - the run's own source (`rollup.ResultsHistory`, `rollup.DictPriorHistory`, ...): what run_batch was given; the
   recomputation after a failed database write (pipeline.write_outputs) uses the very same object.
 - `StoredHistory`: restored from stored shipment results, for recomputing a stored run (the offline replay of a
   stored run, the review page's rebuild and its recomputation after a correction). Each stored result carries the
   history its shipment was computed with (`prior_history`: status, items, source); a shipment whose stored status
   is NOT_PROVIDED, or that has no stored result, is restored as NOT_PROVIDED. `stored_relation_suggestions` does the
   same for the relation suggestions.

Nothing here reads a file or decides anything; it hands back what was stored.
"""

from __future__ import annotations

import copy

from freight_lineitems.rollup import HISTORY_NOT_PROVIDED, NoPriorHistory, PriorHistory

NO_HISTORY: PriorHistory = NoPriorHistory()


def require_history(prior_history) -> PriorHistory:
    """The history argument of shipments_of / finish_batch, checked: a PriorHistory, never None or missing."""
    if not isinstance(prior_history, PriorHistory):
        raise TypeError("prior_history must be given explicitly: the run's own history source, "
                        "history_sources.StoredHistory for a stored run, or history_sources.NO_HISTORY "
                        f"(got {type(prior_history).__name__})")
    return prior_history


class StoredHistory(PriorHistory):
    """The history each shipment of a stored run was computed with, from its stored result (`prior_history`)."""

    def __init__(self, stored_ships: list[dict]):
        self.by_key: dict[str, dict] = {}
        for sh in stored_ships:
            h = sh.get("prior_history") or {}
            if h.get("status") and h["status"] != HISTORY_NOT_PROVIDED:
                self.by_key[sh["shipment_key"]] = copy.deepcopy(h)

    def lookup(self, shipment_key: str) -> dict:
        h = self.by_key.get(shipment_key)
        return copy.deepcopy(h) if h is not None else NO_HISTORY.lookup(shipment_key)


def stored_relation_suggestions(stored_ships: list[dict]) -> dict[str, list[dict]]:
    """Shipment key -> the relation suggestions its stored result was computed with (only the non-empty ones)."""
    return {sh["shipment_key"]: copy.deepcopy(sh["relation_suggestions"]) for sh in stored_ships
            if sh.get("relation_suggestions")}
