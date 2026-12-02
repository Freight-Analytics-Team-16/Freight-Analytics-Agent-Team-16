# Tax display and shipment-ledger export check

Recorded 2 December 2026. This is a software check with invented examples, not a new held-out evaluation or client
acceptance. No client source rows, private annotation files, model credentials or paid inference were used.

## Change and scope

The review data already distinguishes `TAX_AMOUNT` from other numbers. A specific tax code, however, is not always
present. Previously the ledger display relied on the charge-code name alone, so a tax-kind amount with no code
could appear as an unnamed charge. The parse table's Charge cell now explicitly labels such a reading **Tax (type
not specified)**, and the ledger does the same. A recorded subtype code is retained. No subtype is guessed; no
amount, inclusion decision, model rule, payment decision or held-out result is changed by this display fallback.

The claim-page download button is now **Export shipment ledger (.xlsx)**. Its adjacent explanation says that the
export covers one shipment and all its claims in this batch and includes saved state only. It is separate from
list-page Excel exports and pipeline facts/review CSVs. The filename remains `ledger.xlsx` and the existing route
remains `/api/export/ledger?scope=<shipment>`.

The shipment workbook contains:

| Sheet | Contents |
|---|---|
| `ledger` | Existing original/claim/adjustment/reversal/suggestion/total rows, with added Amount type and Charge code columns |
| `Notes` | Existing batch-scope/time/run information plus shipment identity, saved-state warning, sheet contents and calculation guidance |
| `Parse details` | All parsed numbers for the shipment, including context excluded from totals; parser/current values, amount type, charge/code, handling/reason, signed contribution and review status |
| `Audit trail` | Saved shipment/claim events, reviewer/time/action and before/after details |

Credits are negative. Only rows marked Yes in In the total contribute. Suggestions are not separately added,
including after confirmation (their effect is represented by ledger entries). Balances are running totals, not a
column to sum. Parsed quantities/context are not all monetary values to add. Unsaved reading previews are excluded;
ledger changes already saved immediately by the app are included. The workbook is not the original input file or
the model conversation, and it does not approve payment. Spreadsheet formula neutralization applies to untrusted
text in the added sheets.

## Verification

Command:

```sh
.venv/bin/python -m pytest -q tests/test_tax_ledger_export.py tests/test_t40_ledger_ui.py tests/test_review_app.py tests/test_t40e_server.py tests/test_export_csv.py
```

Result: **163 passed in 37.88 seconds**. Coverage includes existing reviewer/ledger/export behavior and new synthetic
tax cases: no subtype, explicit subtype, signed credit, saved amount change, excluded context tax, unsaved preview,
all claims of a shipment, audit export and spreadsheet-safe text. An earlier new-test input used a reviewer name
already refused by the app; it was corrected to an allowed name with a formula-like prefix. A regression also
caught deprecated product wording in Notes; the wording was updated before the passing run. No access validation
or existing assertion was weakened.

After reusing one request context across workbook generation, the final focused tax/export rerun also passed
(7 passed, 67 deselected). The existing automated browser test's button selector was updated to the new explicit
label; that headless suite was not rerun. The actual browser check below used the connected browser.

Browser check: a separate synthetic run on local port 8767 showed fuel 40.00 and tax 6.00 on original 100.00, with
proposed total 146.00. Both the ledger and parse table visibly labelled the 6.00 as Tax (type not specified), while
quantity 2 remained outside the total. The renamed button downloaded a readable four-sheet workbook. Inspection
found ledger 6 rows × 12 columns, Notes 12 × 2, Parse details 4 × 14 and Audit trail 2 × 7; the tax amount remained 6
and the running balance 146. No formula cells were present. The final wording-only change was covered by the passing
regression run. Inline JavaScript syntax and `git diff --check` also passed. The separate check server was stopped.

## Remaining limits

- This demonstrates a concrete tax display/export case. It does not identify or verify the client's exact November
  meeting example or establish correctness of every tax reading. A person with access should verify that example
  and record whether the client accepts the result and downstream fields.
- Model tax interpretation, tax-without-amount behavior and arithmetic rules were not redesigned. No new tax amount
  is synthesized. The added detail sheet lists parsed numbers, not every nonnumeric tax mention.
- No new-file browser/model-processing run, public-tunnel retest or final benchmark was performed for this change.
  The existing validation metrics and tested-version limitations remain unchanged.

The README, client handoff and meeting action follow-up link this record. Status files checked, no change: no
generated card colour or workflow structure changed. GitHub Kanban completion of final demo/handoff remains open.
