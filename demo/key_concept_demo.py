"""Key-concept demo: the model can only point at numbers that code found in the text; it cannot write an amount.

Original code of this project (CMU Team 16, freight claim parser). It uses only synthetic text, needs no API key,
makes no model call and reads no file under data/.

What it shows, in three parts, using the product's own functions (nothing is re-implemented here):

1. `pipeline.prepare` redacts the text and builds the numbered table of every number in it (`numbers.parse`). The
   model receives this table; each number has an id such as #1.
2. Two submissions a model might make are passed to `Session.submit`, the handler behind the `submit_line_items`
   tool, which runs the checks in `checks.check_submission`:
   a. an amount that is not in the text: the only way to name money is an id, so the model can only cite an id
      the table does not have, and the tool refuses it;
   b. an amount marked as a credit when the text has no credit wording: refused as well.
   Each refusal prints the message that goes back to the model.
3. A correct submission is accepted, and `pipeline.assemble` builds the record the reviewer sees: line items whose
   amounts come from the number table, and a claim total computed by code.

Run it from the repository root:

    uv run python demo/key_concept_demo.py
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal

from freight_lineitems.agent import Session
from freight_lineitems.pipeline import assemble, prepare
from freight_lineitems.records import InputRecord

# Synthetic carrier wording, written for this demo; not a client row.
TEXT = "DRIVER DETENTION $150.00, TAILGATE DELIVERY $50.00. PLEASE PROCESS."

RULE = "-" * 78


def synthetic_record(text: str) -> InputRecord:
    """One invented claim. Carrier, invoice and shipment fields are placeholders; none of them reaches the model."""
    return InputRecord(record_id="demo#1", source="mock", row_number=1, shipment_key="DEMO-SHIPMENT",
                       carrier="DEMO-CARRIER", carrier_invoice="DEMO-INVOICE", pk="DEMO-PK",
                       event_date=datetime(2026, 1, 15), text_raw=text, delta=None, invoice_amount=None,
                       shipment_amount=Decimal("1000.00"), origin_state="AB", destination_state="AB", reason_code=None)


def number(i: str, code: str, evidence: str, credit: bool = False) -> dict:
    """One number judgment in the `submit_line_items` format: the model cites an id, never a value."""
    return {"id": i, "kind": "CHARGE_AMOUNT", "status": "CLAIMED", "is_credit": credit, "charge_codes": [code],
            "other_phrase": None, "evidence_phrase": evidence, "exclusion_phrase": None}


def item(ref: str, label: str) -> dict:
    return {"amount_ref": ref, "charge_codes": [], "raw_charge_label": label, "carrier_stated_reason": None,
            "carrier_stated_basis_type": "NONE", "carrier_stated_basis": None}


def submission(numbers: list[dict], items: list[dict], response_type: str = "FIRST", reason: str | None = None) -> dict:
    return {"response_type": response_type, "reason": reason, "numbers": numbers, "line_items": items,
            "relations": [], "unrecognized_reads": []}


def show_refusal(title: str, result: dict) -> None:
    print(f"\n{title}")
    print(f"  accepted: {result['accepted']}")
    for e in result.get("errors", []):
        print(f"  error {e['code']} at {e['path']}")
        print(f"    evidence: {json.dumps(e['evidence'], default=str)}")
        for fix in e.get("allowed_fixes", []):
            print(f"    allowed fix: {fix}")


def main() -> dict:
    """Run the three parts and print them. Returns what each part produced (used by the test)."""
    prep = prepare(synthetic_record(TEXT))
    table = {n.id: n for n in prep["llm_input"].numbers}

    print(RULE)
    print("Part 1. Code finds every number in the text and gives it an id")
    print(RULE)
    print(f"Carrier text (synthetic):  {TEXT}")
    print(f"What the model is shown:   {prep['llm_input'].marked_text}")
    for n in prep["llm_input"].numbers:
        print(f"  {n.id}  {n.raw:>9}  value {n.value}")
    print("The submit tool has no field for an amount: the model can only cite one of these ids.")

    sess = Session(ctx=prep["ctx"], llm_input=prep["llm_input"])

    print("\n" + RULE)
    print("Part 2. Two readings the submit tool refuses")
    print(RULE)
    # 2a. The model wants to claim an amount that is not in the text (say $175.00). It has no way to write the
    #     value, so the best it can do is cite an id that code never assigned.
    invented = submission([number("#1", "DETENTION_STORAGE.DRIVER_DETENTION", "DRIVER DETENTION"),
                           number("#2", "ACCESSORIAL.LIFTGATE", "TAILGATE DELIVERY"),
                           number("#3", "ACCESSORIAL.LIFTGATE", "TAILGATE DELIVERY")],
                          [item("#1", "DRIVER DETENTION"), item("#2", "TAILGATE DELIVERY"), item("#3", "TAILGATE DELIVERY")])
    r_invented = sess.submit(invented)
    show_refusal("2a. The model cites #3, an amount that is not in the text:", r_invented)

    # 2b. The model marks the $50.00 as a credit, but the text has no credit wording around it.
    credit = submission([number("#1", "DETENTION_STORAGE.DRIVER_DETENTION", "DRIVER DETENTION"),
                         number("#2", "ACCESSORIAL.LIFTGATE", "TAILGATE DELIVERY", credit=True)],
                        [item("#1", "DRIVER DETENTION"), item("#2", "TAILGATE DELIVERY")],
                        response_type="REVISED", reason="used only ids from the table")
    r_credit = sess.submit(credit)
    show_refusal("2b. The model marks #2 as a credit; the text has no credit wording:", r_credit)

    print("\n" + RULE)
    print("Part 3. A reading that passes the checks")
    print(RULE)
    good = submission([number("#1", "DETENTION_STORAGE.DRIVER_DETENTION", "DRIVER DETENTION"),
                       number("#2", "ACCESSORIAL.LIFTGATE", "TAILGATE DELIVERY")],
                      [item("#1", "DRIVER DETENTION"), item("#2", "TAILGATE DELIVERY")],
                      response_type="REVISED", reason="#2 is a charge, not a credit")
    r_good = sess.submit(good)
    print(f"accepted: {r_good['accepted']}")
    record = assemble(prep, {"session": sess, "transcript": {"calls": [], "events": [], "first_user_message": None},
                             "routing": {"layout": "offline"}})
    facts, judgment = record["facts"], record["judgment"]
    codes = {j["id"]: j["charge_codes"] for j in facts["reading"]["numbers"]}
    evidence = {j["id"]: j["evidence_phrase"] for j in facts["reading"]["numbers"]}
    print("Line items (amount taken from the number table, not from the model):")
    for li in facts["reading"]["line_items"]:
        ref = li["amount_ref"]
        print(f"  {ref}  {table[ref].value:>8}  {', '.join(codes[ref]):<36}  evidence: \"{evidence[ref]}\"")
    print(f"Claim total computed by code: {facts['claim']['signed_sum']}")
    print(f"Parse status: {facts['parse_status']}; review handling: {judgment['recommendation']}; "
          f"flags: {len(judgment['flags'])}")
    print("(Review handling is about the reading, not a payment decision; a person still decides.)")
    return {"table": {k: str(v.value) for k, v in table.items()}, "invented": r_invented, "credit": r_credit,
            "good": r_good, "parse_status": facts["parse_status"], "signed_sum": facts["claim"]["signed_sum"],
            "recommendation": judgment["recommendation"]}


if __name__ == "__main__":
    main()
