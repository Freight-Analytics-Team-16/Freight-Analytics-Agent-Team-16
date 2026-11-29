# Response to the TP2 feedback (draft, F5)

**Source of the comments.** The verbatim TP2 feedback is not in the repository. The four comments below are an
English rendering of the team's own Chinese summary in `docs/tasks/cc_task_25_meeting_switches_final_prep.md`
section 0. `[TO FILL: the verbatim text of each comment from the course feedback.]`

## 1. Separate development results from the independent check; six positives cannot support a recall claim; run the held-out test split first and have the client look at the judgment cases before reporting final accuracy

What changed:
- The final check on the held-out test split was written down before any script and before the test split was
  opened: order of steps, one test run, external annotation, report format (`docs/eval/final_check_method.md`,
  commit `6a599f1`). Section 5 was added on 27 November, before the freeze and the test run (commit `f89bda2`): one
  team member reviews the external annotation before the run (all not-sure items and 40 random confident ones), and
  disagreements after the run are grouped and classed before the final tables. The report rule: development results
  and the independent check in separate tables; every recall with its positive count and interval; Codex's error
  rate when confident, from the random sample, as the estimate of the errors left in the reference.
- External annotation by another model family, from the redacted pack only, without any system output; its SHA-256
  was committed before the test run (`docs/eval/external_annotation_record.md`, commit `1b4ec08`;
  `docs/eval/external_annotator_instructions.md`).
- Scripts and tests: `scratch/final/final_check.py`, `scratch/final/run_test_once.py` (refuses a second run and any
  run without the freeze tag), `tests/test_final_check.py` (commits `5c45432`, `82eb7a5`); the import of the reviewed
  reference and the grouped disagreements, `scratch/final/import_reference.py` and `scratch/final/disagreements.py`,
  `tests/test_t26_final.py` (commits `afe3a69`, `5f2a9e6`); the runbook for the day, rehearsed on dev and the mock
  (`docs/eval/test_day_runbook.md`).
- Judgment cases for the client: about ten development cases prepared as cards for the 29 November meeting (cards
  in a git-ignored folder, built by `scratch/eval/t25_meeting_cards.py`, commit `867ced7`).
- The midterm report already marked the six round-4 positives as too few (`docs/reports/midterm_report.md`,
  "Results so far").

Still open: `[TO FILL: test-split results in the two-table format, after the run.]`

## 2. The review page should show the original text, the extracted charges, the evidence and the reason for each flag together

What changed: `[TO FILL: the review-page redesign is done in a separate session and is not in this branch's
history when this draft was written; add its commits, files and a screenshot.]`
Starting point: the local review page `src/freight_lineitems/review_ui.py` (`docs/deliverables/U2-review-ui/`),
whose header reads the stored shipment result since task 20b (commit `5ea20e9`) and whose review list counts
shipment-level reminders since task 23 (commit `4a09c4c`). A synthetic Streamlit demo by a team member is on a
separate branch, `[TO FILL: reference if used]`.

## 3. Cross-batch rules and replacement rules must be confirmed with the client before they are presented as settled in the final demo

What changed:
- The three contested rules are now switches in `config/rules.yaml` (`rollup`), each with both behaviours
  implemented and tested; defaults unchanged (`tests/test_rollup_t25_switches.py`, commits `fabd660`, `ae3ba18`). All
  12 combinations were replayed on stored readings, so an answer becomes one changed value
  (`docs/deliverables/T25-meeting-switches-final-prep/README.en.md` section 1, `scratch/eval/t25_switch_replay.py`).
- Cross-batch history is built as an optional input (`prior_history`), with its own flags; the default total stays
  the export's own (`tests/test_rollup_t25_history.py`, `docs/flow.md`, commits `13096e7`, `2014d5f`).
- The three questions are asked by definition, not by case, at the 29 November meeting
  (`docs/client/meeting_2026-11-29/agenda_and_rule_questions.md`); the minutes template maps each answer to a
  switch value (`docs/client/meeting_2026-11-29/minutes_template.md`); the switches are set to the answers before the
  freeze tag (`docs/eval/final_check_method.md` section 1, step 1).

Still open: `[TO FILL: the client's answers and the frozen switch values.]`

## 4. Client meetings: points lost because no progress meeting was held

What changed: a progress check-in with the client was set for 29 November, with a written agenda that starts with
progress since the midterm, and a minutes template (`docs/client/meeting_2026-11-29/`). All contacts are listed in
`docs/reports/final/client_contact_log.md`.

Still open: `[TO FILL: the filled minutes of 29 November.]`
