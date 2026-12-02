# Post-merge software and handoff check

Recorded 1 December 2026 US Eastern (2 December UTC). PR #21 merged into main as `5e7f91e`; the host installation fast-forwarded from `1afe5b4`. Runtime code was not changed during this check.

## Observed app behavior

A fresh, isolated batch was built with the existing offline demo builder: 13 synthetic source rows, 12 claims and 11 shipments; 4 passed checks, 6 human review and 2 return suggested. Its hand-written readings demonstrate software behavior, not model accuracy. Existing review batches were not overwritten.

| Check | Observed result |
|---|---|
| Updated app starts on loopback port 8766 | HTTP 200; Chrome opened the Shipments page |
| Review queue | Eight flagged claims plus one spot-check claim; nine review items |
| Save a synthetic review | Reviewer `Synthetic UI check`; a demonstration note and Hold for later action were recorded |
| Previous item and page refresh | On-hold state and note persisted; the audit log retained Opened and Put on hold entries |
| Export to Excel | Browser downloaded ledger.xlsx; openpyxl read it successfully: ledger sheet 5 rows × 10 columns, Notes sheet 3 rows × 2 columns |

This covers stored-reading review, persistence, audit and export. It does not cover a new real-data import through paid inference. The API key is not configured in this presentation environment. The [separate integration record](integration_dec02_checks.md) documents the automated suite and the unresolved automated confirmation-browser failure.

## Temporary public access

The existing ngrok startup method and private configuration were preserved. The old tunnel was no longer running. A start in the agent's execution environment failed: inherited proxy settings were rejected by ngrok; a subprocess without those proxy settings could not resolve the ngrok agent host. No public tunnel was established by this check and no paid plan was enabled.

The presenter must start `./deploy/start_temporary.command` from the repository in their normal Terminal. Use the URL and current credentials printed by that invocation and keep the Mac awake and the terminal open. See the [existing deployment instructions](../../deployment/temporary.md). The locally checked app does not itself establish public access.

## Subsequent presenter-started tunnel check

After the presenter started sharing in their normal Terminal, the public HTTPS `/healthz` endpoint visibly returned `ready` in Chrome. Local checks of the hosting gateway returned 200 for health, 401 for an unauthenticated request using the configured public Host, and 200 for an authenticated request using the existing private credentials. The credentials were not printed or committed.

The first browser tab returned authentication errors and then 403. The presenter successfully signed in through a new tab; the earlier error tab was not evidence that the current signed-in session failed. No access checks or authentication protections were weakened.

In the signed-in public HTTPS tab, the Shipments page displayed the isolated synthetic batch (11 shipments, 12 claims). The agent opened SYN-SHIP-G and refreshed it: the on-hold state, demonstration note and two audit entries persisted. Export to Excel downloaded successfully through the public page; openpyxl read the resulting workbook (ledger: 5 rows × 10 columns; Notes: 3 rows × 2 columns). No new review decision was submitted during this public check.

Public browser access, stored review visibility after refresh and Excel download therefore passed on the host Mac through ngrok. This is not an independent teammate/device test, a real-data inference test or evidence of permanent hosting.

## Documentation reconciliation

The README links the completed held-out record, integration checks and eight-item course evidence map. The paper speaking note now refers to the completed evaluation. The older local-first proposal is marked historical and links the narrower evaluated hybrid; its broader benefits remain hypotheses.

Outstanding work is presentation polish/rehearsal, an independent teammate/device access check, and client confirmation of unresolved business definitions. The earlier in-sample guardrail comparison is documented; no completed final per-guardrail ablation result is claimed. Historical cached-data removal remains a separate admin/support item.

No client rows, private annotation folders or paid model calls were accessed for this check. Generated status boards were not edited. Status files checked, no change.

## Full import entry enabled after the demonstration check

The previously served process used `--db` to open the isolated synthetic run. That mode intentionally omits importing; checking it did not validate that users could reach the full import workflow. After the presenter asked where to import new data, the agent stopped only its own fixed-run process and restarted the same current-main source on port 8766 without `--db`. Existing run databases and review files were left intact. The ngrok process, private credentials and gateway were not replaced.

The import-workspace API returned 200 with no imported batches. In the signed-in public tab, the Shipments page showed **Import an export**. Clicking it opened the five-stage import page (Choose file, Check, Confirm, Processing, Summary), with the `.xlsx` file selector, 50 MB limit and first-sheet/row-1 instructions visible. No file was uploaded or processed. The model API key remains unset, so new model processing is not yet configured. This verifies the reachable import entry, not successful end-to-end ingestion/inference on a new batch.

The old synthetic demonstration and its saved review history remain on disk; they are not automatically registered as an uploaded batch in the initially empty import workspace. Status files checked, no change.
