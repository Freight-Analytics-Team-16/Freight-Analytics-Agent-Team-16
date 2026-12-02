# Client handoff: prototype, evidence and remaining decisions

Updated 2 December 2026. This is a delivery-status record, not client acceptance or a production service commitment. Source for client direction: the [29 November meeting minutes](../../client/meeting_2026-11-29/minutes.md). Current capability descriptions refer to main and the [software checks](post_merge_handoff_check.md); final results refer to the [validation report](validation_report.en.md).

## Client-supported direction

The [24 September kickoff](../../client/meeting_2026-09-24/minutes.md) supplies initial scope/data-access context. The later progress meeting records the demonstrated prototype direction; neither summary is a substitute for detailed operational rule approval.

The client supported extracting discrete information from explanations, grouping claims by shipment, making issues auditable and getting a usable editable export. The system supports a human reviewer; it does not approve/deny payment. The explicit improvement raised in the final feedback exchange was the association/display of tax in the parse table. No additional feature was requested in that exchange. This directional feedback does not certify every reading, rule or current release.

## What the team can hand over

| Deliverable | Where / use | State and limit |
|---|---|---|
| Source and project report | [README](../../../README.md), implementation/configuration/skills/tests in main | Integrated. Read installation and mode instructions before starting; no client files or API credentials are delivered through GitHub |
| Full import workflow | [Import startup mode](../../../README.md#choose-a-startup-mode): upload `.xlsx`, check/confirm, process, review and export | Upload entry is reachable. The presentation workspace has no model key configured; a new synthetic-file end-to-end inference check is still required before claiming this installation is ready to process new batches |
| No-key review demonstration | Synthetic demo builder and fixed-run startup in README | Review/save/audit/export checked using stored synthetic readings. Not evidence of model accuracy or a live model call |
| Review/export outputs | [Review workflow](../../../README.md#reviewer-workflow), [CSV contract](../../../src/freight_lineitems/export_csv.py) and Excel download | Shipment workbook now includes ledger, all parsed numbers, saved audit trail and scope notes. List-page exports and pipeline CSVs remain separate outputs; confirm the client's desired downstream fields. See [tax/export check](tax_ledger_export_check.md) |
| Evaluation | [Full validation report](validation_report.en.md), method and label-alignment analysis | Completed: frozen v1.11, 380 claims, three setups/six runs. Original targets not met; category alignment is conditional. v1.12 is a post-test change, not independently validated by that test |
| Reviewer reference | [Generated rule sheet](../../rule_sheet.en.md), dictionary/configuration and [word table](../../eval/aligned_word_table.en.md) | Explain proposals and flags; 63 wordings are not recorded as client-approved. Editable dictionary was a proposed idea, not a promised UI feature |
| Hosting and support instructions | [Temporary deployment](../../deployment/temporary.md) | Presentation access relies on the host Mac and running tunnel, with private current credentials. This is not permanent hosting or a maintenance commitment |

## Rule provenance and operational assumptions

| Topic | Current behavior / evidence | Client confirmation |
|---|---|---|
| Related/repeated claims | Lines retained; relationships and suspected duplicates flagged for a person. Current settings: same_charge_later=add, balance_due_ratio=review, suspected_duplicate=flag | Demonstrated and discussed; no universal A/B rule sign-off in this transcript |
| Notification on supersession | notify_on_supersede=true in current configuration | No distinct answer recorded; do not infer approval from the configuration |
| Export scope | Only claims within the uploaded export are compared; previous exports are not automatically reconciled | Prototype scope was explained. Whether operational exports are complete or repeat old claims is unconfirmed |
| Charge definitions | Team code table and v1.12 review routing | Full 63-word table was not reviewed/approved in the supplied meeting |
| Tax display | Client flagged a tax association/display concern | A subsequent synthetic check verifies explicit Tax display, signed contribution and shipment-workbook details, including missing subtype codes. The original meeting example and client acceptance are not verified; see [check](tax_ledger_export_check.md) |

## Actions before operational use or acceptance

| Action | Who | Close when |
|---|---|---|
| Check tax category, visible parse-table label and relevant Excel/CSV fields | Core-system maintainer | Synthetic tax/display/workbook checks are recorded in [tax/export check](tax_ledger_export_check.md). Confirm the client's original example and requested downstream fields before calling the client issue accepted; pipeline CSV tests do not establish that original case |
| Confirm desired export fields, rule meanings, code-table wordings and export completeness | Client liaison + client | Actual answers are recorded and linked to settings/definitions, with unresolved items clearly routed for review |
| Establish the example-library package and explicit source indication | Core-system maintainer | Owner's C1 conditions met: configurable location/build/format check and visible source provenance; current synthetic fallback is not described as production acceptance |
| Resolve budget-ledger packaging and optional local-backend configuration | Core-system maintainer | Existing A6/C2 handoff decisions implemented with appropriate tests; budget protection preserved. A local-model change is unnecessary if only the existing cloud prototype is handed over |
| Select operator, hosting, model account/budget, data retention/backups and maintenance boundaries | Team + client | Responsibilities and a viable operating environment agreed; no account/payment/service commitment is implied by the meeting |
| Confirm permission and historical-data cleanup | Repo admin + client liaison | Identity/logo/example use permitted where needed, support cleanup completed/assessed; no assumption of full history purge from branch deletion alone |
| Verify client access, deliver the selected package and record acceptance or remaining feedback | Team + client | Actual receipt/access and feedback recorded. The meeting's offer to publish code does not establish delivery receipt |

The meeting does not add a demand to train a new model, implement cross-batch reconciliation or provide paid permanent hosting. Any such expansion needs a separate agreement. Status files checked, no change.
