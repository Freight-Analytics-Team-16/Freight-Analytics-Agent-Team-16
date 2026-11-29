"""Task 30 section 5: the ledger fields in the pipeline outputs and in SQLite (the offline run on the tracked synthetic
batch; no model call, no real data), and an older database still opens."""

import json
import sqlite3
from pathlib import Path

from freight_lineitems import db, ledger
from freight_lineitems.offline import run_offline
from freight_lineitems.records import load_csv
from freight_lineitems.history_sources import NO_HISTORY

FIX = Path(__file__).parent / "fixtures" / "smoke"


def _run(tmp_path):
    records = load_csv(FIX / "batch.csv", prefix="smoke")
    readings = {f"smoke#r{k}": v for k, v in json.loads((FIX / "readings.json").read_text()).items()}
    *_, out = run_offline(records, readings, "t30", tmp_path, prior_history=NO_HISTORY)
    return out


def test_outputs_and_database_carry_the_ledger_fields(tmp_path):
    out = _run(tmp_path)
    recs = [json.loads(x) for x in (out / "records.jsonl").read_text().splitlines()]
    ships = [json.loads(x) for x in (out / "shipments.jsonl").read_text().splitlines()]
    assert all(r["judgment"]["parse_state"] in ("PARSED", "PARSED_FLAGGED", "NO_READING") for r in recs)
    assert all(isinstance(r["facts"]["number_handling"], list) for r in recs)
    for s in ships:
        assert s["ledger"][0]["row"] == "OPENING" and s["ledger_complete"] and ledger.check(s) == []
        assert all({"handling", "reason", "what"} <= set(ln) for ln in s["lines"])
        assert all({"review_claim", "ledger_entry", "targets"} <= set(f) for f in s["flags"])
    con = sqlite3.connect(out / "run.sqlite")
    n_lines = con.execute("SELECT count(*) FROM shipment_line").fetchone()[0]
    assert con.execute("SELECT count(*) FROM shipment_line WHERE handling IS NOT NULL").fetchone()[0] == n_lines
    assert con.execute("SELECT count(*) FROM shipment_result WHERE ledger_complete = 1").fetchone()[0] == len(ships)
    assert con.execute("SELECT count(*) FROM dispute_assessment WHERE parse_state IS NULL").fetchone()[0] == 0
    final = con.execute("""SELECT count(*) FROM number_reading nr JOIN parse_run pr ON pr.final_attempt_id = nr.attempt_id
                           WHERE nr.handling IS NULL""").fetchone()[0]
    assert final == 0
    stored = json.loads(con.execute("SELECT result FROM shipment_result LIMIT 1").fetchone()[0])
    assert "ledger" in stored


def test_an_older_database_opens_and_gets_the_new_columns(tmp_path):
    out = _run(tmp_path)
    old = tmp_path / "old.sqlite"
    con = sqlite3.connect(out / "run.sqlite")
    con.execute(f"VACUUM INTO '{old}'")
    con.close()
    con = sqlite3.connect(old)
    for t, c in (("shipment_line", "handling"), ("shipment_line", "reason"), ("shipment_line", "what"),
                 ("shipment_result", "ledger_complete"), ("dispute_assessment", "parse_state"),
                 ("number_reading", "handling"), ("number_reading", "reason"), ("number_reading", "what")):
        con.execute(f'ALTER TABLE "{t}" DROP COLUMN "{c}"')
    n = con.execute("SELECT count(*) FROM shipment_result").fetchone()[0]
    con.commit()
    con.close()
    con = db.connect(old)                                   # an earlier database: columns are added, rows kept
    assert con.execute("SELECT count(*) FROM shipment_result").fetchone()[0] == n
    assert con.execute("SELECT count(*) FROM shipment_line WHERE handling IS NULL").fetchone()[0] > 0
    assert db.add_missing_columns(con) == []
