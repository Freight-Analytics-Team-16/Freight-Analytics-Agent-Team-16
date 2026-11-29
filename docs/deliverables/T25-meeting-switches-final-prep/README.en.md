# T25: meeting material, rule switches, final-check preparation, cross-batch history (test report)

Date 2026-11-27. Machine <host>. No model call: every number below is a replay of stored readings
(dev `devFullT19routed-055d`, 908 explanations on 813 shipments; public mock round 4 = round-3 part
`mockR3T19routed-4079`, 564 explanations, and new part `20261115-192714-mockR4newT20-ab8a`, 122 explanations), with the
replay path of tasks 20-23c (`pipeline.finish_batch`). The test split was not opened. Counts only; per-item rows are
under `data/interim/` (git-ignored). **Evidence level: in-sample.** No threshold was set in advance for any replay
below; they describe effects, they are not pass/fail checks.

## 1. Rule switches (`config/rules.yaml` `rollup`)

| Switch | Values (first = default, the behaviour before task 25) | What the other values do |
|---|---|---|
| `same_charge_later` | `supersede`, `add` | add: a later explanation with the same charge is added; `SAME_CHARGE_ADDED` (info) gives the replaced total as the other reading. A replacement word in the later text still supersedes |
| `notify_on_supersede` | `true`, `false` | false: `SUPERSEDED_SAME_CHARGE`, `RATIO_SUPERSEDED` and `REPLACES_EARLIER_EXPORT` become info and no longer send the shipment to a person |
| `balance_due_ratio` | `update`, `review`, `add` | review: nothing replaced, the model's reading stands, `RATIO_FOR_REVIEW` (attention) with the other reading; add: both amounts count, `RATIO_ADDED` (info). `add` is beyond the two values the task asked for, so that an "additional amount" answer is one value too |

Replay of all 12 combinations (`scratch/eval/t25_switch_replay.py`, on the final code of this task). "Sent" counts
explanations sent to a person (the explanation's own recommendation, or its shipment's flags). Round-4 matrices use
reading A (mock answers) and B (written standard) of the task-20 pre-registration; "multi" = shipments with several
events.

| same charge / notify / ratio | dev sent (of 908) | dev shipments sent (of 813) | dev shipment totals changed | r3 A: TP FP FN TN | new A: TP FP FN TN | r3 B: TP FP FN TN | r3 multi totals equal (of 76) | new multi (of 32) |
|---|---|---|---|---|---|---|---|---|
| supersede / on / update (default) | 225 | 148 | 0 | 248 144 12 164 | 6 79 0 37 | 339 53 12 164 | 64 | 25 |
| supersede / on / review | 225 | 148 | 2 | 248 144 12 164 | 6 79 0 37 | 339 53 12 164 | 64 | 25 |
| supersede / on / add | 225 | 148 | 31 | 248 144 12 164 | 6 79 0 37 | 339 53 12 164 | 64 | 25 |
| supersede / off / update | 153 | 122 | 0 | 215 134 45 174 | 6 50 0 66 | 306 43 45 174 | 64 | 25 |
| supersede / off / review | 172 | 122 | 2 | 221 134 39 174 | 6 50 0 66 | 312 43 39 174 | 64 | 25 |
| supersede / off / add | 170 | 122 | 31 | 221 134 39 174 | 6 50 0 66 | 312 43 39 174 | 64 | 25 |
| add / on / update | 185 | 128 | 57 | 228 134 32 174 | 6 56 0 60 | 319 43 32 174 | 42 | 9 |
| add / on / review | 185 | 128 | 59 | 228 134 32 174 | 6 56 0 60 | 319 43 32 174 | 42 | 9 |
| add / on / add | 185 | 128 | 69 | 228 134 32 174 | 6 56 0 60 | 319 43 32 174 | 42 | 9 |
| add / off / update | 166 | 128 | 57 | 217 134 43 174 | 6 56 0 60 | 308 43 43 174 | 42 | 9 |
| add / off / review | 185 | 128 | 59 | 223 134 37 174 | 6 56 0 60 | 314 43 37 174 | 42 | 9 |
| add / off / add | 185 | 128 | 69 | 223 134 37 174 | 6 56 0 60 | 314 43 37 174 | 42 | 9 |

Readings of the table:
- Turning the replacement reminder off loses positives on the round-3 part (FN 12 -> 45 under A): several mock
  positives reached a person only through a replacement flag. On the new part TP stays 6 and FP falls 79 -> 50.
- `add` for the same charge breaks most multi-event mock totals (r3 64 -> 42 of 76, new 25 -> 9 of 32): the mock truth
  was written with "supersede" (decision A3). Agreement here is not independent evidence for either answer.
- `review` and `add` for the 3-7% rule change who is sent nowhere on dev: all 32 affected shipments are already sent
  by this rule or by others. `review` changes 2 dev totals, `add` 31.

Dev counts for the client questions (defaults): A (later explanation, same charge) 57 shipments / 115 explanations;
by the later amount: 37 shipments 3-7% higher, 16 equal, 4 other. B (3-7% replacement) 32 shipments / 55
explanations, 20 also in A. C: 91 shipments with several explanations (186), 68 on different days, 11 in different
months; 27 explanations appear in more than one row (45 extra rows); Event Dates May 2021 to August 2022.

Tests: `tests/test_rollup_t25_switches.py` (15), contract test extended (`flags[].severity_before_switch`,
`flags[].switch`).

## 2. Final-check preparation

Method: `docs/eval/final_check_method.md` (committed before any script, not changed since). Scripts:
`scratch/final/final_check.py` (pack / simulate / build / final), `scratch/final/run_test_once.py`; instructions for
the external annotator: `docs/eval/external_annotator_instructions.md`. Tests: `tests/test_final_check.py` (19,
synthetic). None was run on the test split; `run_test_once.py --check` refuses today (no `final-frozen` tag).

Trials (mechanics only; the "external" side is not independent here):

| Trial | Items | External side | Disagree / not sure / agreed | Adjudicated (rule) | Notes |
|---|---|---|---|---|---|
| dev, annotated explanations | 101 (198 numbers) | the dev human annotations | 14 / 23 / 64 | 52 (all disagreements and not-sure + 15 agreed) | all 14 disagreements are category only; counted sums equal 82 / 82 |
| mock round-4 new part | 122 (176 numbers) | the system's own reading, 30% of items changed on purpose | 27 / 29 / 66 | 71 | every path exercised; numbers meaningless |
| same, no change | 122 | the system's own reading | 0 / 0 / 122 | 15 | sums 122 / 122 and shipment totals 90 / 90 equal: the comparison is consistent |

The adjudication was filled automatically in the trials (`--auto-fill`); the OWN path is covered by the unit tests.

## 3. Cross-batch history and replacement words

`rollup.ResultsHistory` (earlier exports' stored results) through `prior_history`; `run_batch` and `finish_batch`
take it. Flags (`rules.yaml` v1.9): `SHIP.HISTORY.REPEATED_EXPLANATION`, `REPLACES_EARLIER_EXPORT`,
`SAME_CHARGE_EARLIER_EXPORT`, `REPLACEMENT_WITHOUT_EARLIER`, each with its other reading; the default total stays the
export's own. Replacement words: `history.replacement_words` (generic English; CORRECTION and REPLACE left out on
purpose). Tests: `tests/test_rollup_t25_history.py` (15).

Simulated exports (`scratch/eval/t25_batches.py`, dev cut by Event Date):

| Cut | Exports | Shipments in more than one export | Their summed export totals differ from the single export | Flagged by history | Netted other reading equals the single export |
|---|---|---|---|---|---|
| tertiles (cuts 2022-06-14, 2022-06-30) | 3 | 39 | 35 | 35 (`SAME_CHARGE_EARLIER_EXPORT`) | 31 / 31 (the 4 others have several events) |
| calendar quarters | 6 | 5 | 0 | 0 | - |

Single export (no history), effect of the replacement-word flag: dev 0 shipments (no dev text has a replacement
word); round-3 mock 12 shipments, all already sent; round-4 matrices unchanged.

## 4. Known gaps (not fixed in this task)

- Rule 5 (same amount, another code) compares non-tax lines only: an unnamed amount equal to a tax line of another
  explanation on the same day is added with no shipment-level reminder (one dev case, shown on a meeting card; it
  is sent to a person for its unnamed amount).
- The 3-7% rule compares BALANCE DUE with single amounts, not with the sum of the listed charges (one dev card).
- Same internal code is "same charge" even when the text names different stops (origin vs destination per diem);
  under `supersede` the earlier amount is replaced (one dev card).
