# Software and UI verification — 30 November 2026

## Scope and version

This is a pre-merge software regression and synthetic UI verification record. It is **not the final held-out model evaluation**, evidence of model accuracy, or a client acceptance test.

- Tested source: `tp3-on-nov29`, commit `09773f1ca65571b18a9b276a30a12407841d22c3`.
- This includes the 29 November system (`7587f3e`) and Zhaohan's two additions (`b66d831`, `09773f1`).
- Integration target: `main`. Merging the existing `main` into the integration branch was clean and left the tracked file tree identical to the tested source, before this report and its README link were added.
- Ron's separate `streamlit-demo` branch is not included. No application code, business rules, prompts, or evaluation thresholds were changed for this integration.
- Environment: macOS on Apple Silicon; Python 3.12.14; Node 24.20.0; project dependencies installed from `uv.lock`.
- All dates in this report are US Eastern. The downloaded workbook's own export timestamp is UTC.

## Test data and reference

Automated checks use the repository's existing test fixtures and simulated model responses. UI checks use exactly the offline demo described in the branch README: `scratch/demo/build_offline_demo.py`, built from the seven smoke rows and six invented rows. The model readings in this demo are hand-written.

The build produced **13 input rows, 12 claims, 11 shipments**: 6 `PASSED_CHECKS`, 4 `HUMAN_REVIEW`, 2 `RETURN_SUGGESTED`. These counts describe the synthetic demonstration only. No production data, real held-out split, or external annotation folder was read for this verification, and no paid model call was made.

Two additional UI-upload workbooks were derived from that same synthetic input: a valid workbook and a copy missing `SHIPMENT_GID`. Their browser upload check was blocked as described below; they were not used to estimate accuracy.

## Automated results

| Check | Observed result |
| --- | --- |
| Existing suite in a process without inherited proxy variables; one unavailable browser test explicitly deselected | **1,104 passed, 77 skipped, 1 deselected**, 127 warnings, 147.43 seconds |
| Diagnostic subset: local backend, Harmony backend, grouped-run checks, client-confirmation checks | 83 passed; the independent-Chrome round-trip test failed because Chrome did not start |
| Offline demo build | Passed; counts matched the README and the team update |
| Generated rule-sheet consistency | Passed: wording complete and committed sheet up to date |
| Whitespace / patch check (`git diff --check`) | Passed |

Reproduction of the completed suite run (after installing project dependencies):

```sh
env -u ALL_PROXY -u HTTPS_PROXY -u HTTP_PROXY \
    -u all_proxy -u http_proxy -u https_proxy \
    .venv/bin/python -m pytest -q --tb=short \
    --deselect=tests/test_client_confirmation.py::test_browser_round_trip_export_then_import

.venv/bin/python scratch/demo/build_offline_demo.py
.venv/bin/python scratch/rules/build_rule_sheet.py --check
git diff --check
```

The initial suite attempt inherited proxy variables from the execution environment. This caused the local HTTP client to request an unavailable SOCKS dependency and made the formal-run safety checks correctly refuse the altered environment. That attempt was interrupted and is not reported as a passing run. Removing those variables from the **offline test process** resolved those failures; the application checks were not weakened or changed.

The browser round-trip failure was reproduced separately on Node 24.20.0: `Error: chrome did not start`. It is therefore recorded as an unresolved environment limitation on this machine, rather than attributed to the older Node/WebSocket issue described in the teammate's update. The 77 skipped tests are not counted as passes; usable headless-browser coverage and optional local-data coverage remain incomplete here.

The synthetic-example fallback warnings are expected in this clone, which does not contain the private development example library. This is another reason these results cannot stand in for the final model evaluation.

## Browser interaction checks

The latest local application was opened in Chrome. The following operations were performed through the UI, on the synthetic demo only:

| Case | Expected behaviour | Observed result |
| --- | --- | --- |
| Open demo | Show 12 claims on 11 shipments | Passed |
| Filter flagged shipments | Show six flagged shipments | Passed: 6 of 11 shown |
| Start review at the default 25% spot-check rate | Queue flagged/no-reading claims plus sampled parsed claims | Passed: eight claims queued, initially zero reviewed |
| Open a flagged claim | Show original text, shipment ledger, issue reason and parse detail together | Passed |
| Choose Make changes | Ask for reviewer identity, then unlock the claim | Passed with synthetic identity `QA-SYNTHETIC` |
| Edit and save | Update the proposed total, record the change, advance the queue | Passed: deliberately changed a synthetic 126.50 amount to 130.00; total changed from 426.50 to 430.00; queue advanced to 1 of 8 |
| Reopen and reload | Keep the saved correction and note, lock the reviewed claim, show the audit record | Passed: 130.00 / 430.00 and the test note persisted; before/after values appeared in the audit trail |
| Export shipment list to Excel | Download a readable workbook containing the current reviewed values and scope notes | Passed; workbook opened with `openpyxl`, with 11 shipment rows and a `Notes` sheet. The synthetic edited shipment showed original 300, change 130, new total 430 and 1 of 1 claims reviewed |
| Browser upload of valid / missing-column synthetic workbooks | Validate input before model processing | **Blocked, not passed**: the Chrome extension would not supply a file until its file-URL access permission was enabled. Server-side import behaviour is covered by the existing automated import tests |

The deliberate amount correction is only an interaction test. It is not a claim that 130.00 is the correct interpretation of the source text, and it does not modify the evaluation reference.

## Remaining validation and deployment work

1. Run the full browser regression suite on a machine that can launch its test browser, including the independent-Chrome confirmation-page round trip.
2. Complete the browser upload check. Model processing, live progress and interrupted real-model processing were not manually exercised here because no model key is configured.
3. Confirm client meeting decisions and the private reference files; then freeze the intended model-evaluation assets and execute the existing test-day runbook on the appropriate machine. **The real held-out evaluation has not been run by this verification.**
4. Check the deployed URL, access control, persistence and resource limits separately. This record verifies the local app only; it does not certify an externally hosted deployment.

Local detailed logs and synthetic artifacts are kept under `data/interim/local-preview/` (git-ignored). Status files checked, no change; no status-card evidence level was upgraded by this record.
