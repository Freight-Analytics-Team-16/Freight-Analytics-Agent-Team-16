# Open items at handoff (2026-12-01, evening)

> Historical snapshot from 1 December. For subsequent integration, validation and delivery status, see the [2 December readiness audit](../../reports/final/final_readiness_audit_2026-12-02.md). Original entries below are retained as the handoff history.

Everything still open for the board, the final report and the client handoff. Owner = the project owner, Zizhang.
Questions about any item go to him. Item codes in brackets are the project's own checklist codes.

## Subsequent client-record update — 2 December

The [completed 29 November minutes](../../client/meeting_2026-11-29/minutes.md), [contact log](../../reports/final/client_contact_log.md), [TP2 response](../../reports/final/tp2_response.md) and [client handoff](../../reports/final/client_handoff.md) now document the supplied transcript. Client direction on parse/audit/export is recorded. A tax-label/display concern is an open technical follow-up. Individual A/B/C answers, operational export completeness, the full 63-word table, identity/logo permission and final acceptance are not established by that transcript. The historical entries below are not evidence that those confirmations have occurred.

## A. Before the board can be printed

| # | Item | Why it matters | Who | Blocks |
|---|---|---|---|---|
| A1 | Date and format of the final presentation; whether a laptop can run a live demo next to the board [J6] | With a laptop, one UI sheet is enough and sheet C4 becomes "Limits and next steps" | Team asks the instructor | C3, C4, R2 length |
| A2 | Whether the client's name and logo may appear, and whether real redacted examples may be shown [J4] | Course rule: client identity is confidential by default; check with the client before sharing outside the project, TAs and instructor | Owner asks Jake | TITLE, L1, C3, C4 |
| A3 | Which database the demo and the screenshots use [U56] | Screenshots must not show client text; a synthetic database is the safe default | Owner decides | C3, C4 |
| A4 | Final guardrail comparison, each guardrail switched off in turn [G1 running; G2 decision open] | Course requirement 7. Without it, R3 prints the 10 November comparison, labelled in-sample | Owner decides whether it runs before printing | R3 |
| A5 | The public team repository still holds the client's raw Excel on the branch `archive/main-before-consolidation-2026-11-12` [F13] | Client data exposure. Until removed: no repository link or QR code on the board, and L3 cannot say client data is never committed | Owner (repository admins) | TITLE (QR), L3 |
| A6 | The development budget ledger is still in the public copy, including the 2026-12-02 publish [F11, part 1]. Taking it out makes 10 tests of `tests/test_t38_run_chain.py` fail (they read the file directly), so it stays until the code is changed: the test fixture accepts a missing ledger, and `src/freight_lineitems/budget.py` keeps the ledger outside the tracked tree (the spending figures in its comments go too) | Team decision: development spending is not product and does not appear in the deliverables or the demo | Owner, with CC for the code change; the ledger leaves in the publish after that change | TITLE (QR) |

## B. Final report and validation record

| # | Item | Who | Where to start |
|---|---|---|---|
| B1 | Results section of the final report (validation step 10) | Team (Yingxia Wu led steps 8 to 10) | Handoff package v2: `01_VAL_SUMMARY.md` sections 7, 9, 10 and 11, and its README section "How step 10 reports the result" |
| B2 | A separate report section on the validation process, in five parts: (1) what was pre-registered and the result (47.7%, targets not met); (2) what we found (the two splits were labelled under different processes; a second pass by the same annotator changed 43 of 170 category labels); (3) what we changed (one written alignment rule, committed before relabelling; three reference answers side by side); (4) what it shows (numbers robust under every reference; categories not robust); (5) how to improve (see "Reporting stance", point 5) | Team | `docs/eval/label_alignment.en.md`; `docs/eval/final_check_method.md` section 14 |
| B3 | Confirm whether an AI tool was used in step 8 with the group tables (`groups.md`, `groups.csv`); the step-8 task asked that they not be given to one. The test texts themselves were given to Codex by design for the first-pass reference annotation, 117 items of which a team member checked (method sections 2 and 5.1) [U70; method section 14.1 item 5] | Yingxia Wu confirms to the owner | |
| B4 | Local model section [F2] | Team | Local model reports (L-series) in the repository; test-split rows of the local and hybrid groups |
| B5 | The course's seven requirements table has placeholders: rubric wording, the L1b report path, the final results path (now `docs/eval/label_alignment.en.md` and method section 14), the privacy scan summary, the guardrail results [F6] | Team | `docs/reports/final/technical_requirements.md` |

## C. Before the product goes to the client (not needed for the board)

| # | Item | Who |
|---|---|---|
| C1 | Example library: location set in configuration, a command to build it, a format check, no silent fallback to synthetic examples, and the UI and exports say which set is in use [F11, part 2] | Owner, with CC |
| C2 | Local model: the refusal list for local addresses moves from code to configuration (empty by default) [F11, part 3] | Owner, with CC |
| C3 | Charge words for the client to confirm: the 63 wordings of the frozen code table, 45 of which were not in the test annotator's instructions | Owner sends to Jake; source `docs/eval/aligned_word_table.en.md` |

## Reporting stance (decided by the project owner, 2026-12-01)

Applies to the board, the report and anything said at the presentation.

1. The pre-registered mixed metric (47.7% recall, cloud setup) is stated once in the summary with its reason: a second
   pass by the same annotator changed 43 of 170 category labels, so the figure mostly reflects unstable labels. It is
   not the main message, and it is not hidden in an appendix.
2. The main message is two sentences:
   - numbers: no wrong number passed silently, under any of the three reference answers;
   - categories: none passed silently under the standard aligned to our frozen code table; this part follows from the
     rule itself, so it shows the system applies our code table; whether the code table is right needs the client.
3. Validity is stated stage by stage: the number-stage result does not depend on the alignment; the category stage
   does, and it is not robust within this project's scope.
4. The cause is written as "the development and test splits were labelled under different processes" (development
   labels corrected one by one against the code table, with a 25-word glossary; the test annotator had no category
   word list). Not "the development setup was wrong".
5. How to improve: clearer definitions confirmed by the client; client labels for a sample, part of it by two people,
   to measure their agreement; reviewer decisions update the code table and examples (no model training), with the
   decisions used for updates kept apart from those used for evaluation; meanwhile unconfirmed wordings go to a person
   (rules version 1.12).
6. The cost is stated: under the aligned standard the cloud setup's precision is 41.5%, with 21.6% of claims sent to a
   person.
7. The limits are stated: the alignment was decided after the test; the aligned reference was labelled once; on the
   development set the aligned standard still leaves 4 number misses against 0 on the test set, and the suspected
   reason (the development sample over-represents hard cases) is unchecked.

## Where things are

- Validation results and method: `docs/eval/final_check_method.md` (section 14 is the post-test record),
  `docs/eval/label_alignment.en.md`, `docs/eval/t54_test_counts.md` (counts only).
- Handoff package v2 (`PPG_val_handoff_2026-12-01_v2.zip`, from the owner): no test text; may be given to an AI
  assistant. The separate test-material zip holds the step-8 group tables (test text); the step-8 task asked that
  they not be given to an AI tool, because the classification must be a human judgment. Test text was given to
  Codex by design for the first-pass reference annotation, 117 items of which a team member checked (method
  sections 2 and 5.1).
- The tested system is tag `final-frozen` (commit `88bef28`, rules version 1.11). The local main branch now also
  carries rules version 1.12 (merged after the test); the test numbers do not include it.
