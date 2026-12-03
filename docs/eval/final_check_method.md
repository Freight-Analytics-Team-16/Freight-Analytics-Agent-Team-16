# Final check on the held-out test split: method (written before any test-split step)

Task 25 section 3.2. Committed before any script for the final check is written and before the test split is opened.
**This file is not changed after it is committed.** If something turns out to be impossible as written, the
deviation is reported next to the result, with the reason; the text here stays as it is.

Scope: the system reads carrier explanations into line items and decides which ones a person should look at. It never
decides whether a charge should be paid, and nothing below measures that.

> Meeting-evidence clarification (documentation only, 2 December): the planned references below to obtaining client answers are not proof that individual A/B/C answers were recorded on 29 November. The [completed minutes](../client/meeting_2026-11-29/minutes.md) record the demonstrated scope and distinguish it from unconfirmed operational rules. Current/frozen switch values are configuration facts; no rules, metrics, assets or results were changed for this clarification.

## 1. Order of steps

Each step starts only after the previous one is finished. The project owner runs every step that touches the test
split; nobody else opens it.

1. **Freeze.** Commit the system (code, `config/`, `skill/`, model settings) and tag the commit `final-frozen`. The
   rule switches in `config/rules.yaml` `rollup` are set to the client's answers from the 2026-11-29 meeting (the
   defaults where there is no answer) before the tag, and are part of what is frozen.
2. **One test run.** Run the frozen system once on every explanation of `data/processed/test.csv`
   (`scratch/final/run_test_once.py`). Record in a manifest: the tag and commit, the run id, the number of
   explanations, the cost, and the SHA-256 of `records.jsonl`, `shipments.jsonl` and the test CSV. Commit the
   manifest (it holds no text). A second run is refused by the script; if the run fails part-way, the failed
   explanations are rerun once in the same run directory and the manifest says how many.
3. **Import the external annotation** (section 2). It is produced from the redacted pack only and may be made before
   or after step 2, but it is imported only after the manifest of step 2 is committed.
4. **Compute the disagreements** between the system and the external annotation (section 3.1).
5. **One adjudication round** by team members (section 3).
6. **Final tables** (section 4).

**No rule, prompt, skill text, threshold or switch is changed after the test result is seen.** Problems found on the
test split are written up as findings for future work, with their counts, and are not fixed in the reported system.

## 2. External annotation

- **Who.** Codex (OpenAI), a model family different from the one the system uses. One annotation pass; no retries
  chosen by looking at results.
- **What it sees.** Only the pack written by `scratch/final/pack_for_annotator.py`: for each explanation an opaque
  item id, the redacted text (names, emails and phone numbers replaced, as in the pipeline) and the numbers our code
  found in it; the annotation instructions (`docs/eval/external_annotator_instructions.md`); the charge-category list
  and glossary; the fill-in format. It sees no reading, flag, recommendation or total of our system, no Delta,
  Invoice Amount, shipment, invoice or carrier field, and no file of this repository. It runs in a directory that
  contains the pack only, without network access.
- **How.** Number by number, following the existing annotation guide (`docs/annotation/annotation_guide.en.md`):
  what the number is; for money, whether it is part of this claim; for counted amounts, the charge category; per
  explanation, **confident** or **not sure**, and an optional note.
- **Checks on import.** Every item and every number of the pack has exactly one answer, every value is one of the
  allowed codes; otherwise the import stops and the missing or invalid rows are listed. The pack's item ids are
  mapped back to explanations with a key file that is never placed in the pack.

## 3. Adjudication by team members (one round)

### 3.1 Which items, in this priority

Unit: one explanation. Both answers are put into the vocabulary of the annotation (what / part of the claim /
category) using the same mapping as the development evaluation (`scratch/eval/metrics.py` `model_view`).

1. **Disagreement**: the system and the external annotation differ on any number (money or not; counted, not counted
   or credit; the category of an amount both count), or on the sum of the counted amounts. These are the conditions
   of G8 in the task-15 definitions (`docs/deliverables/T15-confusion-matrix/01-preregistration.zh.md` section 1.1).
2. **External not sure**: the two agree, and the external annotation marked the item not sure or has an Unclear cell.
3. **Random agreed**: 15 items drawn at random from the rest (seed 20261129).

### 3.2 Size

Designed for 1.5 hours at about one minute per item: **90 items**, hard upper limit **2 hours (120 items)**.

- The 15 random agreed items are always included.
- If disagreements plus not-sure items are at most 75, all are included.
- Else, if disagreements are at most 75: all disagreements, and not-sure items drawn at random to reach 90.
- Else, if disagreements are at most 105: all disagreements and no not-sure items (this exceeds 1.5 hours and stays
  within the 2-hour limit).
- Else: 105 disagreements drawn at random (seed 20261129). The report states how many disagreements there were and
  how many were adjudicated.

Adjudicators record the time they actually spent.

### 3.3 How

- Each item is adjudicated by one team member; items are split between members by a fixed rule (item order modulo
  the number of members), not by choice. Members do not discuss items until all are handed in.
- The workbook shows, per item, the redacted text, every number, and the two answers side by side as **Answer 1**
  and **Answer 2**. Which one is the system's is drawn at random per item (seed 20261129) and kept in a key file
  outside the workbook, so the adjudicator does not know which answer is ours.
- The adjudicator chooses **Answer 1**, **Answer 2**, or **Own answer** and then writes the corrected values for the
  numbers that differ (what / part of the claim / category). A short reason is required for Own answer.
- There is no second round. A reading still disputed after the round keeps the adjudicator's answer and is listed in
  the report.

### 3.4 The reference that results

| Item | Reference |
|---|---|
| Adjudicated | the adjudicator's choice (or own answer) |
| Not adjudicated, system and external agree | the agreed answer |
| Not adjudicated, external not sure (only when the not-sure group was sampled) | the external answer |
| Not adjudicated disagreement (only when disagreements were sampled) | the external answer; these items are also reported apart |

## 4. Reporting

- **Two tables, never merged.** (1) Development results: what was measured on the development split and the public
  mocks during development (in-sample: the rules were tuned on them). (2) Independent check: the test split against
  the reference of section 3.4.
- **Metrics of the independent check**, with the definitions of task 15 (strict version, G1 to G8; G1 here is an
  Unclear cell in the reference; G2 does not apply):
  - routing: TP, FP, FN, TN; **recall** with its number of positives and the 95% Wilson interval; FOR; precision;
  - reading: share of explanations whose counted sum equals the reference; number-level agreement on
    money / claim / category;
  - shipment totals: the share of shipments whose default new total equals the total the same roll-up code computes
    from the reference readings. This is stated as not independent of our roll-up rules.
- **Targets** (card V7, set before this file): recall at least 95% and FOR at most 2% (hard); precision at least 60%
  (soft). The report states met or not met. Nothing is changed to meet them.
- **Every recall is written with its number of positives and its interval.** With few positives the interval is
  wide and the report says so; no conclusion is drawn from a group with fewer than 20 positives.
- **Wording of the limit.** The result holds "against an external annotation with one round of adjudication by team
  members". An explanation that the system and the external annotator both read wrongly in the same way, and that
  was not drawn into the random agreed sample, is invisible to this check. The reported accuracy is therefore an
  **upper bound**. The report gives the error rate found in the random agreed sample, with its interval, as the only
  available estimate of that hidden error.
- Counts only in tracked files; per-item rows (with text) stay under `data/` (git-ignored).

## 5. Changes made on 2026-11-27, before the freeze and before the test run (task 26)

Written and committed on 2026-11-27 (US Eastern), after the external annotation was recorded
(`docs/eval/external_annotation_record.md`, commit `1b4ec08`) and before the system is frozen, before the test split
is run, and before any developer has opened the external answers. No result on the test split exists yet. Sections 1
to 4 above stay as written; where this section differs, this section applies, and the final report names the
difference. **This section is not changed after the test run.**

### 5.1 The team-member review moves before the test run (replaces sections 3.1 to 3.4)

- **What changed.** The one round of review by team members no longer looks at disagreements between the system and
  the external annotation after the run. Instead, one team member reviews the external annotation itself before the
  test run: all **77** items the external annotator (Codex) marked **not sure**, plus **40** items drawn at random
  (seed 20261129) from the items it marked **confident**, **117** items in all, in shuffled order. The reviewer is
  not told why an item was chosen. For each item the reviewer picks **Correct** or **Needs change**; for Needs change,
  one sentence says what is wrong. Codex then turns each sentence into codes (the corrections file, 5.2). The
  selection list and the review workbook stay in the external annotator's folder outside the repository; the
  developers do not see them.
- **Why.** (a) The reference is then fixed before any system output on the test split exists, so no review judgement
  can depend on the system's answer; the blind Answer 1 / Answer 2 order of section 3.3 is no longer needed. (b) The
  review no longer waits on the test run, so the day of the test run holds only scripted steps. (c) One reviewer
  instead of a split by item order: there are 117 items, which one person can do in one sitting, and one person
  applies the guide the same way throughout.
- **What this costs.** The review sees only Codex's answers, so it cannot point at items where the system is right
  and Codex is wrong except by catching Codex's error directly; disagreements after the run are handled by 5.3
  instead.

### 5.2 The reference and the estimate of the external annotator's error

- **Reference** = Codex's `answers.csv` (its SHA-256 checked against the record first; the import stops on a mismatch)
  with the reviewer's corrections applied. Corrections file (CSV, one row per changed cell): `item_id`, `number_id`,
  `field` (`what`, `claim` or `category`), `corrected_code` (a code of that field), `source` (the reviewer's sentence
  or where it is). Fields that depend on a changed field are cleared (`claim` and `category` when `what` is no longer
  MONEY; `category` when `claim` is no longer COUNTED), and every corrected row must again be a valid answer. A
  review outcome file lists the 117 items with why each was chosen (NOT_SURE or RANDOM_CONFIDENT) and the verdict
  (CORRECT or NEEDS_CHANGE); items whose sentence could not be turned into codes are listed apart and reported. The
  import is `scratch/final/import_reference.py`.
- **Error rate of Codex when confident** = the share of the 40 random confident items the reviewer marked Needs
  change, with the 95% Wilson interval; the number-level share (changed numbers over the numbers of those 40 items)
  is given beside it. This replaces the hidden-error estimate from the random agreed sample of section 4: it is now the
  only estimate of the errors left in the ~263 confident items nobody reviewed.
- The wording of the limit in section 4 becomes: the result holds "against an external annotation by a different
  model family, with its not-sure items and a random sample of its confident items reviewed by one team member".

### 5.3 Disagreements after the run: grouped first, then judged (replaces the item-by-item adjudication)

The disagreements between the system and the reference (the G8 conditions of section 3.1, item 1) are not judged one
by one. Script: `scratch/final/disagreements.py`.

1. **Group by where they differ.** Each differing number goes to exactly one group, by the first condition that
   holds: whether it is money; whether it is counted in the claim (counted, not counted with the reference's reason,
   or credit); which charge category; and, for explanations where every number agrees, a different counted sum. The
   group is that condition with the system's value and the reference's value. Within each group, the phrasings it
   gathers on are listed (the words just before the number), with the number of items and example item ids.
2. **Each group is put in one of four classes:** a difference of interpretation; a systematic error of Codex; a
   systematic error of our pipeline; isolated cases.
3. **What each class does to the reference.**
   - Difference of interpretation: if the annotation guide (`docs/annotation/annotation_guide.en.md`) settles it,
     the guide decides (the reference keeps its value or takes the system's); if the guide does not settle it, both
     ways are reported, and the question is listed as a definition the client must confirm.
   - Systematic error of Codex: the reference is corrected as the guide says.
   - Systematic error of our pipeline: only the number of items and the effect are reported; the pipeline is not
     changed (section 1: no change after the test result is seen).
   - Isolated cases: counted apart; the reference is kept.
4. **The final accuracy** is computed against the reference after this step, with each group's number of
   differences and class listed beside it. Where a definition is open, both values are given.

The classing is done by the project owner with the team, from the group table only, before the final tables are
computed; it is recorded in the classification file that `disagreements.py final` reads.

### 5.4 The order on the day of the test run (replaces section 1, steps 3 to 6)

1. Set the rule switches in `config/rules.yaml` `rollup` to the client's answers (defaults where there is none).
2. Run every test (`uv run pytest`).
3. Freeze: commit and tag `final-frozen` (section 1, step 1).
4. Run the test split once (`scratch/final/run_test_once.py`) and commit the manifest.
5. Import the reference (`scratch/final/import_reference.py`), which first checks the SHA-256 of `answers.csv`
   against the record.
6. Compute the disagreements and their groups (`scratch/final/disagreements.py group`).
7. Class each group (5.3).
8. Final tables (`scratch/final/disagreements.py final`).

### 5.5 Corrections of the text above

- Section 2 names the pack script `scratch/final/pack_for_annotator.py`. That was a slip: the pack is written by
  `scratch/final/final_check.py pack`.
- Section 1, step 2 says that explanations that fail part-way are rerun in the same run directory. The script
  (`run_test_once.py`) instead allows one more whole run when an attempt died before writing its manifest, keeps the
  earlier attempt's directory and names it in the manifest, and refuses a third attempt (reported in task 25).
  Explanations whose model call failed inside a finished run are not rerun; they are sent to a person, and the
  manifest counts them.

## 6. Record of deviations (2026-11-28, before the test-split run)

Written and committed on 2026-11-28, after the team-member review of section 5.1 came back and before the test split
is run. It records where the review differed from section 5 and what was done about it. Sections 1 to 5 stay as
written.

- **a. Workbook and corrections.** The team member did the review in the older version of the review workbook and
  picked the corrected codes directly from its drop-down lists. There were therefore no one-sentence corrections to
  turn into codes (section 5.1); Codex only read the chosen codes directly.
- **b. Selection-reason sheet.** The workbook still contains the sheet that gives why each item was chosen. The sheet is
  set to veryHidden, so it cannot be unhidden from the Excel interface. We judge that the blind review was not broken,
  but this cannot be fully ruled out.
- **c. One reviewer, no timing, no second check.** All 117 items were reviewed by one team member. The time taken was
  not recorded, and no second person checked the review.
- **d. The coordinating Claude conversation saw the returned workbook.** On 2026-11-28 the Claude conversation that
  coordinates the project read the returned workbook, including the original text of the 117 items, Codex's answers
  and the team member's changes. What we do about it: that conversation does only the import check; any later
  discussion of the rules takes place in other conversations; and any rule change before the freeze rests only on the
  client's answers and the dev split.
- **e. Counts recorded by the coordinating conversation** (the output of the import script `import_reference.py`
  governs where they differ): 83 items Correct, 34 items Needs change; 62 rows corrected, all of them rows Codex had
  marked UNCLEAR. No other row was changed, and none of the 40 random confident items was corrected.

## 7. Changes made on 2026-11-28, before the freeze and before the test run (task 37)

Written and committed on 2026-11-28 (US Eastern), before the system is frozen and tagged, before any part of the
test split is run, and before any developer has opened the external answers or the reviewed workbook. No result on
the test split exists. Sections 1 to 6 stay as written; where this section differs, this section applies, and the
final report names the difference. **This section is not changed after the test run.**

### 7.1 Three groups, two halves, six runs (adds to section 1 step 2 and section 5.4 step 4)

- **Groups.** The same frozen commit is run in three groups (`src/freight_lineitems/run_groups.py`):
  - **sonnet**: the default path (Sonnet, `config/model.yaml`). This is the system as frozen; its behaviour is the one
    of every earlier run.
  - **local**: only the local model gemma4:e2b-it-q4_K_M (task L5, chosen by the pre-registered rule), served by
    Ollama on the GPU machine.
  - **hybrid**: the local model reads every claim first. A claim whose result carries a flag of type "Model unsure" or
    "No reading" (this includes a format failure, a server error and a timeout) is read again by Sonnet, with exactly
    the input of the sonnet group; Sonnet's result replaces the local one. Every other claim keeps the local reading.
  - Every claim of a group run records the model of its final reading and, in the hybrid group, whether and why it was
    sent on to Sonnet.
- **How a group is chosen.** By the argument `--group` of `scratch/final/run_test_once.py`, never by an environment
  variable. The thirteen behaviour variables of `pipeline.BEHAVIOUR_ENV` are refused for every group, also when they
  are only in `.env`. The local backend's settings are fixed in code (`run_groups.LOCAL_SETTINGS` and the model's
  entry in `config/local_models.yaml`). Before the test split is read, the local server must pass the start-up check
  (version, constrained-output probe) and the model's digest must equal the one locked in `config/local_models.yaml`;
  otherwise the run is refused.
- **Halves.** The test split is cut into two halves by a fixed rule that reads only shipment ids and the grouping of
  rows into claims: whole shipments (every row of a shipment in the same half), taken in the order of
  SHA-256(`test-half-v1:` + shipment id); each shipment goes to the half that has fewer claims so far (half 1 on a
  tie) (`run_test_once.test_half`).
- **Runs.** Each half is run once by each group: six runs, each with its own manifest
  (`docs/eval/final_run_manifest_h<half>_<group>.json`) committed before the next run. The rerun rule of section 5.5
  applies to each half and group on its own. Between runs, the repository may differ from the tagged commit only in
  these manifests. The order is the one of `docs/eval/test_day_runbook.md`.
- **Import.** The reference (section 5.2) is imported only after all six manifests are committed.
- **Which result is the system's.** The sonnet group is the system as frozen; its result is the one compared with
  the targets of section 4 (card V7). The local and hybrid groups are reported beside it, on the same claims and
  against the same reference, as a comparison; their met or not met is reported and has no consequence. The three
  groups are never merged into one number.

### 7.2 One reference for all three groups (adds to section 5.3)

- The disagreements are grouped and classed once (section 5.3), on the sonnet group's disagreements (both halves
  together). The reference after that step (variant A, and variant B where a group was reported both ways) is the
  reference for every group. A disagreement of the local or hybrid group that is not in a sonnet group keeps the
  reference value; it is not classed on its own.
- Why: one reference, fixed by the classing of the frozen system's disagreements; the comparison between groups is
  then on equal terms.

### 7.3 Passed or sent for review, and the four outcome cells (adds to section 4)

- **The system's result is never called right or wrong.** For each claim it is either **passed** or **sent for
  review**:
  - passed: the review page shows the claim as "Parsed": a usable reading and no flag a person must look at;
  - sent for review: the page shows "Parsed, flagged" or "No reading": at least one flag a person must look at, on the
    claim or on its shipment. A claim the model itself reported not being sure about carries a "Model unsure" flag and
    is **sent for review**.
- **Compared with the reference**, each claim falls in one of four cells:

  | | Passed | Sent for review |
  |---|---|---|
  | Reading agrees with the reference | reading agrees, passed | reading agrees, sent for review |
  | Reading differs from the reference | **reading differs, passed: a silent misread** | reading differs, sent for review |

  "Reading agrees" means none of the G8 conditions of section 3.1 holds (money or not; counted, not counted or credit;
  the category of an amount both count; the counted sum). A claim whose reference has an Unclear cell has no reading
  to agree with; it is counted on its own line, as sent for review or passed.
- **Silent misreads are reported first**, with their number of claims, for every group.
- **Each group is reported on its own.** Within a group, the cells are also given **by flag type** (the six types of
  `config/flag_types.yaml` as the page names them: No reading, Suspected malicious, Model unsure, Two possible readings,
  Missing, Inconsistent; a claim with several types is counted under each; a claim with no flag under "(no flag)"),
  and, in the hybrid group, by the model of the final reading.
- **Recall** stays as in section 4 (task-15 positives G1 to G8): every recall is written with its number of positives
  and its 95% Wilson interval, for every group.

### 7.4 Balance amounts (adds to section 4)

- **Which amounts.** A number of a claim whose three preceding words (as `disagreements.py` shows them) contain one of
  BALANCE, BAL, DUE, OWED, OWING or OWE.
- **What the reference says it is**, by the reference's code for that number:
  - **NOT_TOTAL** (marked by the team member, or by Codex, as "total or subtotal": the balance equals the amounts
    listed with it). This is the role "stated amount due" of the reading. **The report states how many balance
    amounts are marked NOT_TOTAL.**
  - **UNCLEAR**: the balance does not add up with the amounts listed and the text does not say which is asked for.
  - **COUNTED**: the balance itself is what is asked for.
- **What is checked:**
  - **role recognised**: the reading names this number as its stated amount due (NOT_TOTAL and COUNTED);
  - **total reflects it**: the claim's counted sum, which is what the processing ledger adds for this claim, equals the
    balance amount (NOT_TOTAL and COUNTED);
  - **sent for review when it does not add up**: for UNCLEAR the correct result is sent for review; **passed counts as
    a silent misread** and is added to the silent misreads of 7.3 (a claim is counted once).
- These are reported per group, with their counts.

### 7.5 Words

The tables and the report use the words of the review page: **claim** (not explanation), **passed** (the page's
"Parsed") and **sent for review** (the page's "Parsed, flagged" or "No reading"), the flag-type names above, and
**New total**.

### 7.6 Scripts

- `scratch/final/run_test_once.py --group <sonnet|local|hybrid> --half <1|2>`; `scratch/final/readiness_check.py
  --group <...>` (layers 3 and 4 for each group).
- `scratch/final/import_reference.py`: refuses until all six manifests are committed.
- `scratch/final/disagreements.py group --run <sonnet half 1>,<sonnet half 2>` and `final` with the same `--run` and
  `--group-run sonnet=<run>,<run> --group-run local=<run>,<run> --group-run hybrid=<run>,<run>`; the tables of 7.3 and
  7.4 are computed by `scratch/final/outcomes.py`.

## 8. Changes made on 2026-11-28, before the freeze and before the test run (task 38, after the two audits)

Written and committed on 2026-11-28 (US Eastern), after the two independent audits of commit `32bc9b9` (Codex and
Claude Fable) and before the system is frozen and tagged, before any part of the test split is run. No result on the
test split exists. Sections 1 to 7 stay as written; where this section differs, this section applies, and the final
report names the difference. **This section is not changed after the test run.**

### 8.1 Passed or sent for review: the state the page shows (replaces the definition of 7.3)

- Section 7.3 says both "passed: the review page shows the claim as Parsed" and "sent for review: at least one flag a
  person must look at, on the claim or on its shipment". The two differ for a claim the page shows as Parsed while a
  flag of its shipment is shown on another claim (on the development split, 64 of 908 claims). The page decides:
  - **the four cells** use each claim's state as the run stored it and the page shows it (`judgment.parse_state`,
    written by `ledger.parse_state`, the function the review page uses): **Parsed** is passed; **Parsed, flagged**
    and **No reading** are sent for review. A shipment flag counts for a claim only when the page shows it on that
    claim. The scoring computes the state again with the page's own function from the stored flags and stops if the
    two differ;
  - **recall, FOR and precision** keep the task-15 definition of section 4 (a claim is sent when it or its shipment
    is not PASSED_CHECKS);
  - one more line is reported: **the claims the page shows as Parsed while their shipment carries a flag**.

### 8.2 Balance amounts judged by arithmetic (replaces "what the reference says it is" and "what is checked" of 7.4)

The selection of balance amounts (7.4, "which amounts") stays. What is checked:

1. **"Adds up" is computed from the reference only**, never from the system's reading: the balance amount equals
   the signed sum of the other amounts of the same claim that the reference marks COUNTED or CREDIT (a credit
   subtracts), with a tolerance of 0.005.
2. **COUNTED** (the balance itself is what is asked for): only whether the claim's counted sum equals the balance
   ("total reflects it"); the arithmetic is not used.
3. **NOT_TOTAL**: decided by the arithmetic. If it adds up, "role recognised" (the reading names it as the stated
   amount due) and "total reflects it" are checked. If it does not add up, the correct result is **sent for
   review**; **passed counts as a silent misread** (added to the silent misreads of 7.3, a claim counted once).
4. **UNCLEAR**: as 7.4 says (the correct result is sent for review; passed is a silent misread).
5. **No addable amounts** (the balance is the only amount, or the reference counts none of the others): the
   arithmetic cannot decide; these are reported on their own line and not merged with "does not add up".
6. The report gives **the number of balance amounts marked NOT_TOTAL whose arithmetic does not add up**: a direct
   measure of inconsistency in the reference.
7. **A balance of 1.03 to 1.07 times the addable amounts** (an amount plus tax) does not add up by pure arithmetic.
   The system has a rule for it and flags it "Two possible readings", so it is sent for review and is not a silent
   misread; these are counted on their own line, so the result is not explained after the fact.
- A claim without a reading has no counted sum; "total reflects it" is false for it.
- The reference here is the **reference after the resolution of 5.3** (variant A, and variant B where a group is
  reported both ways): a code the resolution changed takes the code of its new value.

### 8.3 Both variants for every group (adds to 7.2)

Where a group of disagreements is reported both ways (5.3, variant B), **every group** (sonnet, local, hybrid) is
scored against variant A and against variant B, with every table and metric of sections 4, 7 and 8: silent misreads,
the four cells, by flag type, by model, the balance amounts, recall with positives and interval, FOR, precision, met
or not met.

### 8.4 The reference New total (method 4, shipment totals)

The reference reading of a claim is built from the reference and the claim's full number table only: whether each
number is money, counted, not counted (with the reference's reason: history, total, reference) or a credit, its kind
from that, one line item per counted or credit amount, and charge codes from the reference category at category level
(a category with one code takes it, TAX takes TAX.UNSPECIFIED, a category with several codes takes OTHER with the
category as its phrase, "no charge named" takes none). Nothing of the system's reading is used, not even its failure
or its kind. A shipment whose reference reading cannot be built (a number without a reference cell, a cell for a
number the table does not have, an Unclear cell, or a claim without a reference) is left out and counted by why.

### 8.5 The model of the final reading, and screening failures in the hybrid group (adds to 7.1)

- A failed **screening call** of the local model gives "RUN.SCREEN.FAILED" (type Suspected malicious). That type does
  not send a claim on to Sonnet: the claim keeps its local reading and is sent for review. The words "No reading
  (this includes a format failure, a server error and a timeout)" of 7.1 refer to the reading call only.
- A claim for which no model was called (its preparation crashed, or the run's budget reservation was used up before
  it started) records **no model** for its final reading, not Sonnet; in the table "by the model of the final
  reading" it is counted under "(no model called)". Every attempt in the run database records the model that made it.

### 8.6 Correction of facts (sections 6.d and 7)

- The exposure recorded in **section 6.d is true**: on 2026-11-28 the coordinating Claude conversation read the
  returned review workbook, including the text of the 117 items, Codex's answers and the team member's changes.
- The first sentence of section 7 ("before any developer has opened the external answers or the reviewed workbook")
  is **not accurate**: it does not hold for that conversation (6.d). The measures of 6.d stand: that conversation did
  only the import check, and no rule change before the freeze rests on anything but the client's answers and the dev
  split.
- During the Codex audit of 2026-11-28, Excel's list of recent files showed the path and file name of the annotation
  workbook; the auditor did not open it and did not read its content.

### 8.7 Scripts and the binding of the scoring to the runs (adds to 7.6)

- `scratch/final/freeze_assets.py --write` at the freeze writes `docs/eval/frozen_assets.json`, the SHA-256 of the
  worked examples, the skill folder and the system prompt; `run_test_once.py` refuses unless the examples are the
  redacted dev examples and the three fingerprints match, and every manifest records them.
- `scratch/final/manifests.py` checks, before the import and before the scoring, that the six manifests are
  committed, name their group and half, share the frozen commit, the test split and the rules version, ran the same
  shipments per half, that the run outputs have the recorded checksums and every record its group, and that each
  claim of the annotation pack is in exactly one half; `--run` must be the sonnet group's two runs and `--group-run`
  must name the three groups with their runs; the pack's number ids must equal every run's number table.
- The final table is `scratch/final/report_final.py` (called by `disagreements.py final`), in the order and words of
  sections 4, 7 and 8.

## 9. Changes made on 2026-11-29, before the freeze and before the test run (task 40)

Written and committed on 2026-11-29 (US Eastern), before the system is frozen and tagged, before any part of the test
split is run. No result on the test split exists. Sections 1 to 8 stay as written; where this section differs, this
section applies, and the final report names the difference. **This section is not changed after the test run.**

### 9.1 The rule: the system never takes an amount out of a shipment total for the reviewer

The default New total of a shipment is the original amount plus every amount the claims of the export ask for; a
credit is subtracted. Code no longer voids, replaces or leaves out an amount because of its relation to another
claim: not for the same charge claimed again, not for a later amount 1.03 to 1.07 times an earlier one, not for an
equal amount, not for a restatement, not for an exact repeat (same time, same wording, same amount). Two things are
as before: what each number of a claim is comes from the reading of that claim (a rate, a quantity, a reference, a
total written in the text, an amount the text says was billed or paid are not amounts asked for), and rows of one
dispute repeated on several order rows (same shipment, same Event Date, same wording) are one claim, read once.

### 9.2 The switch values set before the freeze (config/rules.yaml `rollup`, rules version rules-v1.10-2026-11-29)

| Switch | Value at the freeze | Value before | What it does |
|---|---|---|---|
| `same_charge_later` | `add` | `supersede` | a later claim naming the same charge is added; `SHIP.ROLLUP.SAME_CHARGE_ADDED` (attention, Two possible readings). A replacement word in the later text no longer replaces the earlier amount |
| `balance_due_ratio` | `review` | `update` | a 1.03 to 1.07 times amount replaces nothing: between two claims both count; inside one claim the reading stands and code neither removes nor adds an amount; `SHIP.ROLLUP.RATIO_FOR_REVIEW` (attention, Two possible readings) |
| `suspected_duplicate` | `flag` | (new; `off`) | a later claim with the same wording and the same counted amounts as an earlier claim, entered within `duplicate_window_minutes`, raises `SHIP.ROLLUP.SUSPECTED_DUPLICATE` (attention, Two possible readings); both count |
| `duplicate_window_minutes` | `10` | (new) | from the development split: the 4 pairs of claims with the same wording and amounts are 1, 2, 144 and 17,469 minutes apart; 10 minutes separates the first two from the rest. Four pairs are a small basis |
| `notify_on_supersede` | `true` | `true` | unchanged; nothing is replaced any more, so it has no effect |

These values are part of the frozen commit. They are not changed between the freeze and the scoring. The six review
types are unchanged; two flag codes use the existing type Two possible readings.

Every relation whose other reading leaves counted lines out is also written to the shipment output as a suggestion
(`suggestions`). No total includes a suggestion. On the review page a reviewer may confirm one; that is the
reviewer's correction, outside this check.

### 9.3 What changes in the measures

- **Shipment totals (section 4, section 8.4).** The system's New total and the reference New total are both computed
  by the same roll-up code with the same switch values of 9.2: the reference readings go through `rollup` exactly as
  the system's readings do. Both are therefore gross totals: the original amount plus every amount the reading counts.
- **The category-level reference (section 8.4, open point A03).** Before this section the charge code decided whether
  a later amount replaced an earlier one, so reference codes at category level could change a reference total. With
  the values of 9.2 no charge code decides whether an amount is in a total; codes decide only which flag is raised.
  The effect of the category-level codes on the reference New total is therefore gone, except through rule 6c
  (`amount_plus_tax`), which reads the kind TAX_AMOUNT and raises a flag only. The limitation stays in the final
  table's list for the flags, not for the totals.
- **A consequence to expect.** A replacement used to hide a difference between two readings of the earlier claim (both
  totals dropped the earlier amount). It no longer does: when the system counts an amount the reference does not, the
  two totals differ. In the rehearsal with synthetic claims this moved one shipment from equal to not equal in each
  group (6 of 8 to 5 of 8 for the sonnet and local groups, 7 of 8 to 6 of 8 for the hybrid group); that shipment is
  the one whose first claim the system counts and the reference reads as history.
- **Passed or sent for review, the four cells, recall, FOR, precision, balance amounts (sections 7.3, 7.4, 8.1,
  8.2).** Definitions unchanged. On the development split the claims and shipments sent for review are the same sets
  as before (161 of 908 claims, 148 of 813 shipments), because every relation that was a replacement flag is a flag
  now.
- **Balance amounts (8.2).** Unchanged: judged by arithmetic on the text. "Reflected in the total" now compares with a
  total from which code has removed nothing.

### 9.4 What was checked on the development split before this section was written

The stored readings of the development run replayed with commit `bec14f3` and with the rules of this section (no
model call; `scratch/eval/t40_replay_compare.py`): 59 of 813 shipments have a different New total, every one higher,
and every difference equals the amounts `bec14f3` took out; all 68 lines that were not counted there (66 replaced, 2
covered inside a claim) are counted; each of the 66 replaced lines has a typed flag and a suggestion; no field of any
claim's reading, checks or own flags differs; the fingerprints of the examples, the skill folder and the system
prompt are the same.

## 10. Changes made on 2026-11-29, before the freeze and before the test run (task 41, after the two re-checks)

Written and committed on 2026-11-29 (US Eastern), after the two re-checks of commit `bec14f3` (Codex: R01 to R05;
Claude Fable: N-01 to N-16) and before the system is frozen and tagged, before any part of the test split is run. No
result on the test split exists. Sections 1 to 8 stay as written; where this section differs, this section applies,
and the final report names the difference. **This section is not changed after the test run.**

### 10.1 The budget stop during a test-split run (replaces the stop at the reservation of task 38, 8.5)

- **When a run starts**, it reserves its estimate (`--est` x its claims) and is refused, before anything of the test
  split is read, if what the ledgers hold (the tracked ledger and the formal ledger of the earlier test-split runs)
  plus the reservations of other runs plus this reservation would pass the budget cap. As before.
- **During the run**, the reservation no longer stops anything. A new model call (screening or reading, by either
  model of the group) starts only while this run's measured cost plus a margin stays within the room left under the
  cap: room = cap - what the ledgers held when the run started - the reservations of other runs; margin = the
  largest single call measured so far in this run x the number of workers (the calls that can be under way at once).
  The calls under way then keep the cumulative spending within the cap as long as none costs more than the largest
  so far. It is not a hard limit: a call larger than every earlier one can pass the cap by the difference.
- **`--est`**: the sonnet and hybrid groups refuse an estimate below $0.01 per claim; the runbook uses $0.03. The local
  group books $0.
- **A claim stopped by the budget** is sent for review with RUN.MODEL.ERROR, stage `budget`:
  - stopped before any model call for it (at the start of the claim, or at its first call): `model_calls` 0, and no
    model for its final reading (counted under "(no model called)"); in the hybrid group this holds for a claim sent
    on to Sonnet and stopped before its Sonnet call (its local reading stays only as the summary of the first
    reading);
  - stopped part-way (after its screening call, or between two reading calls): the calls it made are kept, and the
    model it called is the model of its final reading, which has no reading.
  A stopped screening call is a budget stop, never a screening failure (RUN.SCREEN.FAILED). Each manifest records
  `claims_stopped_by_budget` and its two parts (`..._before_any_call`, `..._part_way`), apart from
  `claims_with_screening_failed`, and the stop's facts (room, measured cost, largest call, workers, whether it was
  reached, the calls and claims stopped).
- At the ledger of 2026-11-29 ($117.65 spent, cap $140) and about 190 claims per half, each sonnet and hybrid run
  reserves about $5.70; the six runs are expected to cost $6 to $7 in all. The stop is not expected to trigger; if it
  does, the number of claims it stopped is reported with the results.

### 10.2 The binding of the import and the scoring to the runs (adds to 8.7)

- **The frozen tree.** The import and the scoring make the two checks the run makes: the tag exists, the tracked
  tree has no changes, and HEAD differs from the tagged commit only in run manifests, so the scoring code is the
  frozen code. `final_tables.json` records the commit it ran on and the frozen commit.
- **Identity fields first.** Each manifest's run id, frozen commit and head (40 hex digits), rules version, the four
  SHA-256 values (64 hex digits) and the claim and shipment counts (whole numbers) must be present and well formed
  before they are compared; the frozen commit must be the tag's, and the rules version the frozen configuration's.
- **Exact coverage.** For each group, the claims of its two runs together equal the claims of the annotation pack's
  key exactly: none missing, none extra, none twice (also not twice within one run); the two halves share no claim
  and no shipment; each manifest's claim and shipment counts equal its run's; the pack and the key hold the same
  items, each once. The pack is the whole test split: a part of it is never scored by leaving files out.

### 10.3 Shipments left out of the reference New total (adds to 8.4)

The shipments compared are those of the run, not those of the references: a shipment none of whose claims has a
reference is left out and counted under "not every claim has a reference", the same reason as a shipment only part
of whose claims have one (the result tells the two apart).

### 10.4 Where the annotation pack lies, and how it was kept apart (adds to section 6)

- The annotation pack's work directory (`key.json`, `pack/`) is `data/interim/final/test/`, relative to the
  repository root (git-ignored), since 2026-11-27.
- Before 2026-11-29 no tool-level rule kept Claude Code sessions out of it; only the written rule of `CLAUDE.md` did.
  From 2026-11-29 this machine also has deny rules in `.claude/settings.local.json`; task 38 added deny rules for the
  same folder, the annotation folder and the test-split run outputs to `.claude/settings.json` (in the branch of task
  38 until it is merged).
- No session was found to have read it.

## 11. Deviations and corrections recorded on 2026-11-30, before the freeze and before the test run (tasks 48, 49)

Written before the system is frozen and tagged, before any part of the test split is run. No result on the test
split exists. Sections 1 to 10 stay as written; this section corrects them where it says so. **This section is not
changed after the test run.**

- **The budget cap.** Section 10.1 gives the cap of the ledger of 2026-11-29 as $140 (the default), and the runbook of
  task 48 used $145 (agreed on 2026-11-15, task 19). By the owner's decision of 2026-11-30 this validation spends at
  most $50 in all. The cap for every test-split run is **$180** (`FL_BUDGET_CAP_USD=180`; task 49, owner and Claude):
  the tracked ledger's $131.18 plus $50, less the readiness trials, which are booked apart in the trial ledger and
  which the formal runs do not count ($0.38 so far, about $0.2 more in the runbook's step 4b). The six runs can book
  at most $48.82. `run_test_once.py` refuses to run without the variable, and the six manifests must name the same
  cap (task 49, audit E-05).
- **The stop rule itself is unchanged**: the reservation check when a run starts and the cumulative stop during a run
  work as in section 10.1, against the new cap; `--est` stays $0.03 per claim; a claim stopped by the budget is
  reported as in 10.1. **The call of the spaced-number step** (task 43: a claim with digits separated by spaces is
  classified by the group's reading model before the reading) is a model call like screening and reading: it is
  booked in the same ledgers and stopped by the same rule; 10.1's "screening or reading" reads "screening, the
  spaced-number step or reading" (task 49, audit E-07).
- **Hybrid (adds to 7.1 and 8.5).** Besides "Model unsure" and "No reading", a claim whose places of digits separated
  by spaces the local model left undecided (`NUM.SPACE.UNDECIDED`) or could not classify (`NUM.SPACE.NOT_CLASSIFIED`)
  is read again by Sonnet, from the same prepared record as the sonnet group (decision of the owner and Claude,
  2026-11-30: the hybrid group sends on what the local model was not sure about, and these two are that). The third
  flag of the step, `NUM.SPACE.READING_DISAGREES`, and every other flag of review type "Two readings" do not send a
  claim on.
- **Correction of 10.1, "when a run starts".** The reservation check is not made "before anything of the test split
  is read": `run_test_once.py` reads the test split and takes its half first; the reservation is then checked inside
  the run, before any model call. What is checked before the read is the estimate (`--est`, the sonnet and hybrid
  floor) and, since task 49, that the cap variable is set. The arithmetic of 10.1 is unchanged (Codex's record of the
  final audit).
- **Correction of 10.1, the last item.** "$117.65 spent, cap $140" is out of date: on 2026-11-30 the tracked ledger
  holds $131.18 (180 entries) and the cap is $180; each sonnet and hybrid run still reserves about $5.70, and the six
  runs are expected to cost $5 to $6.5 in all (runbook, "Before the day").
- **Correction of 9.2, its heading.** The frozen rules version is `rules-v1.11-2026-11-29` (task 43 added the
  `spaced_numbers` section and the NUM.SPACE.* flags to v1.10 on the same day); the four switch values of 9.2 are the
  same in v1.11.

## 12. Claims whose number table the spaced-number step rebuilt (task 49, recorded on 2026-11-30, before the freeze and before the test run)

Written before the system is frozen and tagged, before any part of the test split is run; no result on the test split
exists, and no run output was used to write it. Sections 1 to 11 stay as written. **This section is not changed after
the test run.**

**Why.** Section 8.7 (and 10.2) requires the annotation pack's number ids to equal every run's number table. It was
written before task 43. The pack was made on 2026-11-27 from the parser's own table; since task 43 the model of each
group may rebuild a claim's table during a run: two neighbouring numbers read as one (one number written across a
space over two numbers, a decimal point typed as a space, the same amount written twice), or one number the parser
joined across a space read as two (two amounts, a quantity and an amount, a number and an amount). The ids after
such a place move, and the three groups may build different tables for the same claim. The import and the scoring
then stopped after the six runs (both auditors, F01 = E-01). Neither the pack nor the reference is changed for it,
from any run output.

**The check (replaces the last clause of 8.7 for these claims).** A run's table of a claim may differ from the pack
only as that claim's own decisions of the spaced-number step, stored with the run (`facts.spaced_numbers`), explain
it: for every place whose category joins or splits, the pack's numbers of the place (the parser's ids the decision
names) are replaced by the run's numbers of the place (the run's ids it names), with the same digits; everything
outside these places is the same, in the same order; and the pack equals the parser's own table of the claim. Any
other difference stops the import and the scoring, as before. The check is not removed.

**Which claims.** Each group and each half decides from its own records which of its claims have a table the step
rebuilt (its table is not the parser's). A claim can be rebuilt in one group and not in another.

**How they are scored (claim level).** These claims are not compared number by number (the reference is keyed to the
pack's ids):
- the counted sum: the signed sum of the amounts the run counts, against the signed sum of the amounts the reference
  counts on the parser's table (the pack's numbers); equal or not; a reference with an Unclear cell is counted apart;
- sent for review or passed: the state the page shows (8.1);
- together: **a silent misread** is a claim whose sum differs and which is passed. It is counted in the silent
  misreads of 7.3 and 8.1; a claim whose sum differs is "reading differs" in the four cells and G8 in the routing
  table (section 4); a claim whose sum is equal "reading agrees".

The final table lists, for every group and variant, the number of these claims, how many have an equal sum, how
many differ and are sent for review, how many differ and are passed (silent misreads), how many have an Unclear
reference, and how many are sent for review. They are left out of the number-by-number agreement (counted apart) and
out of the balance table of 8.2 (counted apart). The shipment New total of the reference (8.4, 10.3) is built on the
parser's table for them. In the disagreement groups of 5.3 (runbook steps 7 and 8) such a claim appears only at claim
level, in the group with condition `sum` and system value "sum differs (table rebuilt by the spaced-number step)",
which can only be KEEP_REFERENCE. Every other claim is compared as before.

**What this cannot show.** For a place the parser joined (one number in the pack) that the model splits, the
reference has one value for the whole place, so the sums can agree only when the reference does not count that
number or marks it Unclear; such a claim will mostly count as "sum differs". This is reported as it falls; the
reference is not changed.

**Before the freeze (runbook step 3a).** `scratch/final/check_pack_numbers.py`, run by the owner (it reads the test
split), checks that the pack's (number id, as written) pairs equal the parser's tables today. It cannot see a table
the step rebuilds during a run; it finds a change of the parser itself before any model call is paid for.

**Scripts.** `scratch/final/spaced_tables.py` (the parser's table, the explained difference),
`scratch/final/manifests.py` (`pack_numbers_match`), `final_check.py` (`differences`, `shipment_totals`),
`disagreements.py`, `outcomes.py`, `report_final.py`. The rehearsal (`tests/test_t38_rehearsal.py`) has one claim of
each kind and one the two models read differently; the two auditors' probes of the final audit were run on it.

## 13. Section 12 completed: the biases, both readings reported, and how the conclusion is worded (task 50, recorded on 2026-12-01, before the freeze and before the test run)

Written after the two re-checks of task 49 (Codex N02, Fable R-01 and R-07), before the system is frozen and tagged
and before any part of the test split is run; no result on the test split exists, and no run output was used to
write it. Sections 1 to 12 stay as written; the scoring code is not changed. **This section is not changed after the
test run.** "These claims" below are the claims of section 12: those whose number table the spaced-number step
rebuilt, as each group and half decides them.

### 13.1 The biases section 12 leaves out, in both directions

Against the system (a right reading can count as wrong):
- In the disagreement groups (5.3) these claims can only keep the reference. If the same way of writing is judged,
  on other claims, a mistake of the reference (Codex's systematic error) or an open definition (variant B), the
  reference of these claims does not follow; they keep counting as "sum differs".
- The parser read one number and the model splits it into two: the reference has one value for the whole place
  (section 12), and cannot say which of the two parts counts.
- The parser read two numbers and the model joins them into one: the reference has two cells and cannot hold the
  joined value; the sums agree only when the reference happens to count the same total.

For the system (a wrong reading can count as right): only the claim's counted sum is compared. On the places of the
claim the step did not touch, a wrong category, a wrong "counts or not" that leaves the sum unchanged, and two errors
that cancel out are not found, and do not appear in the disagreement groups either (Codex N02, third example).

The three groups are not exactly comparable on these claims: each group rebuilds its own claims (section 12, "Which
claims"), so the claim-level part of each group is a different set of claims.

Correction (Fable R-07): the last paragraph of section 12 says the sums "can agree only when the reference does not
count that number or marks it Unclear". A reference with an Unclear cell is not "sum equal": it is counted apart
("Reference unclear" in the table of these claims, the unclear line of the four cells), as the rest of section 12
and the code say.

What is known of the size, before the run: on the development split, 0 claims rebuilt by Sonnet and 0 by the local
model (tasks 48 and 49); on the public mock, 2 and 7 by Sonnet and 5 by the local model, all of them joins; in all
stored runs, no table was changed by a split. The test split is expected to have 0 to 3 such claims per group.

### 13.2 Both readings are reported (fixed now)

For every group and variant, the final report gives:

1. **The main figures**, computed as they are now (these claims included, scored at claim level). The targets are
   judged on these, as before.
2. **The figures without these claims**, computed only from columns the final table already prints. Per group and
   variant, write from the final table: the silent misreads `S` (claims); the routing cells `TP`, `FP`, `FN`, `TN`;
   the reading sum agreement `k / n`; and from the table of these claims: `N` (claims), `E` (sum equal), `Ds` (sum
   differs, sent for review), `Dp` (sum differs, passed: silent misread), `U` (reference unclear), `R` (sent for
   review). Let `P = N - R` (these claims passed on the page) and `D = Ds + Dp`.
   - Silent misreads without these claims: `S - Dp`. This is exact: these claims reach the silent misreads only
     through "Reading differs, passed", since the balance table leaves them out (section 12).
   - Reading sum agreement without these claims: `(k - E) / (n - (N - U))`. Exact.
   - FOR without these claims: `(FN - Dp) / (FN + TN - P)`. It is exact when each of these claims passed on the
     page is also passed in the routing table (its shipment carries no flag) and none of them that is passed is
     positive by a gate other than G8. The routing state of each claim is not printed, so the report also gives the
     interval that always holds: from `(FN - a) / (FN + TN - a)` to `FN / (FN + TN - b)`, with `a = min(FN, P)` and
     `b = min(TN, P)` (a claim passed in the routing table is passed on the page, 8.1; at most `P` of these claims
     are passed in the routing table).
3. **Bounds for what the printed columns cannot give exactly** (recall, precision, FOR with these claims kept): one end
   counts every one of these claims as read right (G8 dropped), the other as read wrong (G8 on every one); each
   claim keeps its routing state, which is not printed, so the ends are taken over every routing state the printed
   counts allow:
   - read wrong: up to `b' = min(FP, E)` of these claims move from FP to TP and up to `d' = min(TN, P, E)` from TN to
     FN, together at most `E` (only the claims with an equal sum can be negative now). Recall from
     `TP / (TP + FN + d')` to `(TP + b') / (TP + b' + FN)`; precision up to `(TP + b') / (TP + FP)`; FOR up to
     `(FN + d') / (FN + TN)`.
   - read right: up to `u = min(TP, D)` move from TP to FP and up to `v = min(FN, D, P)` from FN to TN, together at
     most `D` (only the claims whose sum differs carry G8). Recall from `(TP - u) / (TP - u + FN)` to
     `TP / (TP + FN - v)`; precision down to `(TP - u) / (TP + FP)`; FOR down to `(FN - v) / (FN + TN)`.
   - The bound reported for each measure is the lowest and the highest value of the main figure, the figure
     without these claims and both ends.
4. **The number of these claims of the three groups together**: the sum of the three groups' `N` (variant A; `N` is
   the same in both variants, since which claims were rebuilt depends on the run, not on the reference).

With `N = 0` in a group, all of these are the main figures of that group.

### 13.3 How the conclusion is worded (fixed now)

- If, for any target, "met" or "not met" is not the same under the main figure, the figure without these claims and
  the bounds of 13.2, the report says: "this conclusion depends on these N claims", and gives every figure.
- After the test run these claims are not judged again, the reference is not changed, and the method is not
  changed: no reading is chosen because it gives the better result.

## 14. Record after the test (2026-12-01)

Written on 2026-12-01 after step 11 (the six runs' costs merged into the ledger, commit `8b02a12`). It records what
happened on the test day and what was added afterwards. Sections 1 to 13 stay as they are. The primary result of the
test split is the final table of step 9 (`scratch/final/disagreements.py final`, written to
`data/interim/final/test/groups/final_tables.json`); nothing below changes it, and whether a target was met is
judged on it alone.

### 14.1 Deviations on the day

These come in addition to the deviations recorded above before the run.

1. **The review workbook was converted after the six runs.** The runbook asks for the conversion (by Codex, into
   `corrections.csv`, `review.csv` and `unconverted.csv`) before the test day; it had not been done, and it was done
   at about 11:28, after the runs. The reviewer's decisions date from 2026-11-28 (the returned file is dated
   2026-11-28 10:30); Codex only converted them, read nothing outside its own folder and saw no run output. Every
   expected count matched: 117 items, 83 correct, 34 need change, 62 corrected rows (all of them rows Codex had
   marked Unclear), 4 corrected rows without a reason, 0 unconverted.
2. **The returned workbook was not where the record said.** It was in the owner's WeChat downloads, not in the
   annotator's folder. It was copied unchanged into the annotator's folder, `team_review_returned/` (SHA-256
   `7c536f0c...`, 190,400 bytes, dated 2026-11-28 10:30).
3. **The conversion instruction was adjusted to the import format, not in substance.** A corrected row without a
   reason names its place in the workbook instead of an empty source; cells that the reviewer's own change makes not
   applicable get no row (the import clears them); `unconverted.csv` is written with its header even when empty.
4. **Step 3 count.** 1256 passed and 3 skipped, against 1257 and 2 in the runbook: one browser speed test was
   skipped because its git-ignored development database is not in the owner's main checkout. It does not touch the
   runs.
5. **Step 8 was done by one team member.** Section 5.3 has the owner classify the groups with the team. The five
   groups were classified by one team member, Yingxia Wu, on 2026-12-01. The date column of her returned file reads
   01/12/2026 to 01/12/2030: an Excel fill-down artifact (the date was dragged down and incremented); every row was
   filled on 2026-12-01. The owner reviewed her classification before running step 9.
   Test material and AI tools, as recorded. By design, the redacted test texts were given to Codex (OpenAI) for the
   first-pass reference annotation (section 2; `docs/eval/external_annotation_record.md`), and one team member then
   checked 117 of its items (sections 5.1 and 6). Codex also converted the returned review workbook (item 1 above)
   and relabelled the categories after the test (section 14.7). The coordinating Claude conversation read the returned
   review workbook (section 6.d). The step-8 task in the validation handoff package asked the classifier not to give
   the group tables (`groups.md`, `groups.csv`) to an AI tool, because the classification must be a human judgment.
   Whether an AI tool was used in step 8 is not recorded: **to be confirmed** with her.

### 14.2 Result of step 8

| Group | Where the system and the reference differ | Class | Guide settles it | Resolution |
|---|---|---|---|---|
| G01 | Category: system Accessorial, reference Other named charge (48 claims) | INTERPRETATION | Yes | KEEP_REFERENCE |
| G02 | Counted or not: system Counted, reference Not counted, total or subtotal (23 claims) | INTERPRETATION | No | REPORT_BOTH |
| G03 | Counted or not: system Not counted, reference Counted (21 claims) | INTERPRETATION | No | REPORT_BOTH |
| G04 | Category: system Rate correction, reference Text names no charge (6 claims) | ISOLATED | | KEEP_REFERENCE |
| G05 | Money or not: system money, reference a rate or unit price (1 claim) | ISOLATED | | KEEP_REFERENCE |

G02 and G03 share 21 claims and were classified alike, as section 5.3 requires of linked groups. Variant A is the
reference as resolved; variant B takes G02 and G03 the system's way. The classification was not changed after step 9.

### 14.3 The development split scored the same way (task 51)

The 101 annotated development claims were scored with the test split's scoring code (`scratch/final/final_check.py`,
`disagreements.py`, `outcomes.py`), on a new run of the frozen system (`20261201-145459-t51devGoldSonnet-f587`) and on the stored development run. Script: `scratch/eval/t51_dev_rescore.py`; the table (rows D0 to D3-61
beside test A and B) is in the task 51 report, `dev_vs_test.en.md` (owner's report folder
`<task 51 report folder>`, git-ignored; counts only).

Conclusion: **under the same scoring, the development and test splits agree.** With the annotation as written and the
frozen system (D3, without the 19 claims whose reference has an Unclear cell), recall is 60.0% [40.7, 76.6] against
47.7% [37.6, 58.0] on test, FOR 18.9% against 15.4%, precision 51.7% against 51.2%, silent misreads 12.2% against
13.2% of claims; every interval overlaps, and in both splits the silent misreads are category disagreements on claims
whose counted sum is right. The gap between the development figures reported before the test (recall 100%, FOR 0%)
and the test figures comes from three layers of revision made to the development annotation during development, after
the system's readings had been seen: the re-judging of task 15, the corrections of task 17, and D-97. Without them
(D2), development recall is 72.7% and FOR 21.8%.

### 14.4 Three matrices (task 52, post-test supplement)

Definitions: `docs/eval/t52_split_definitions.en.md` (commit `e2295ed`, before any result); computation:
`scratch/eval/t52_split_matrices.py` (commit `9d9cd89`). The mixed routing matrix (G1 to G8) is split into matrix 1
(number accuracy), matrix 2 (category accuracy on certain labels only) and matrix 3 (should a person see it), the
last one also split into what the number stage and what the category stage should send.

**This is a breakdown added after the test.** The primary result stays the final table, and whether a target was met
is judged on the final table alone.

What the three matrices show (Sonnet group, test split, variant A):
- **The number stage lets no wrong reading through:** matrix 1 and 3-number recall 100% (24 and 33 positives), FOR 0%
  (n 298).
- **All 46 misses of the primary matrix are at the category stage:** 3-category recall 19.3% (57 positives). Of the 48
  claims whose reference files an amount under Other, the system gave 44 a specific category without any flag.
- **On certain labels the categories are mostly right:** per-amount category agreement 115 / 121 (95.0%) in matrix 2.
- On the development split (D3) the same pattern holds on a smaller sample: matrix 1 has no positive; 3-number recall
  85.2%; 3-category recall 54.5%; matrix 2 recall 0% (8 positives, none sent).

So the low recall of the primary result is a matter of how the system handles an uncertain category, not of wrong
amounts: no check routes a claim to a person when the system files a charge word it does not know under a specific
category.

### 14.5 Fix after the test

A fix for the category stage ("send uncertain categories to a person") is developed on branch `post-val-fix`, apart
from the frozen system: the tag `final-frozen` and the branch `mvp-v1` do not contain it. **The fix was designed after
the test result was seen.** It is chosen and measured on the development split; a replay of the stored test-split
readings with the fix is a post-test replay and **not an independent test**. It is reported apart from the primary
result (section 4: the two tables are never merged).

### 14.6 The fix after the test merged into `mvp-v1` (task 55)

On 2026-12-01 the branch `post-val-fix` (task 53 B) was merged into `mvp-v1` (merge commit `0c6d52d`). From this merge
the rules version on `mvp-v1` is `rules-v1.12-2026-12-01`, with R-b on (`category_review.outside_examples: true`):
an uncertain category is sent to a person, flags only; the number stage is unchanged.

- **The system tested on the held-out split is `final-frozen` (rules v1.11).** The primary result (the final table of
  step 9) belongs to that system alone; the tag `final-frozen` was not moved.
- **v1.12 was not tested independently on the held-out split.** It was chosen on the development split after the
  test result was seen; on the test split it can only be replayed on the stored readings, and such a replay is not an
  independent test. Anything reported for it stays apart from the primary result (section 4).
- Section 14.5 says that `mvp-v1` does not contain the fix; that was true when it was written and stops being true
  with this merge.

**The test-split replay of v1.12 was done** (task 53 B's replay command, run by the owner on 2026-12-01 at 17:09; the
counts below are the ones the owner reported). Sonnet group, variant A, scored against the original reference (the
reference of the primary result): review share 21.6% → 27.9%; the 6 claims with a category error on certain labels
(matrix 2) are now all sent to a person (4 were not sent before); 3a recall 47.7% → 50.0%; of the 48 claims whose
reference files the amount under Other, 44 are still not sent. These figures are computed against the original
reference only, and the replay is not an independent test: the fix was designed and chosen after the test result was
seen. Under the aligned standard of task 54 (14.7), the claims R-b adds to review are mostly unnecessary reviews.

### 14.7 Annotation definitions aligned with the code table (task 54, post-test analysis)

**The rule.** The category words of the external annotator's word table are those of the code table as of the tag
`final-frozen`: every phrasing of every code, with the category the system outputs for that code (its taxonomy
category). Rule, generator and generated table were committed in `ef04b64` (2026-12-01 17:46:36 −0500,
`docs/eval/label_alignment_rule.en.md`, `scratch/eval/t54_word_table.py`, `docs/eval/aligned_word_table.en.md`),
**before any relabel pack was generated**: when it was committed the pack folder did not exist; the dev packs were
generated afterwards by the script of `ef95871`, the test packs later by the owner. Only the category was labelled
again; `what` and `claim` were prefilled and could not be changed, and a category the team's review corrected kept
the team's value. The branch `label-alignment` was merged into `mvp-v1` on 2026-12-01 (merge commit `833cf25`); it
changes nothing under `src/` or `config/`.

**The three references.**

| Reference | What it is |
|---|---|
| original | the reference of the primary result: Codex's labels of the test day with the team's review corrections |
| old-table relabel | Codex labels the category again with the old word table: the noise baseline |
| aligned relabel | Codex labels the category again with the word table aligned to the code table |

**Main numbers of the test split** (Sonnet group, variant A, 380 claims; system side the same in all three columns:
82 sent, 21.6%):

| | original | old-table relabel | aligned relabel |
|---|---|---|---|
| 3a recall [95%] | 47.7% [37.6, 58.0] | 44.2% [33.6, 55.3] | 100.0% [89.8, 100.0] |
| 3a FOR (n 298) | 15.4% | 14.4% | 0.0% [0.0, 1.3] |
| 3a precision (n 82) | 51.2% | 41.5% | 41.5% |
| Matrix 1 and 3-number FN | 0 and 0 | 0 and 0 | 0 and 0 |
| 3-category recall | 19.3% | 6.5% | 100.0% (3 positives) |

Category changes: original → old-table relabel 43 of the 170 counted amounts outside `PENDING` (414 counted amounts in
all); old-table relabel → aligned relabel 43. In the local and hybrid groups too, matrix 1 and 3-number have no miss
under any reference, and 3a has no miss under the aligned relabel.

**What it shows and what it does not.**

1. The pre-registered 47.7% stands as reported and is stated in the summary of any report. It mostly reflects an
   unstable reference: the same annotator, with the same word table, changed the category of 43 of the 170 counted
   amounts outside `PENDING`. It is not the main message, and it is not left to an appendix.
2. Main message, two sentences. The number stage has no misses under any of the three references (FOR 0% in every
   group; Sonnet group n 298, upper bound 1.3%). The category stage has no misses under the standard aligned to the
   frozen code table; that part is constructed by the rule and shows only that the system applies the code table.
   Whether the code table is right needs the client to confirm.
3. Validity by stage: the number-stage validation does not depend on the alignment; the category stage does, and it
   is not robust within the current scope.
4. Cause: the annotation processes of the dev and test splits differed. The dev labels were corrected one by one
   against the code table during development and the dev human annotator had a 25-word glossary; the test annotator
   had no category word table. This is not an error in the dev setup.
5. How to improve: clearer definitions, first asking the client to confirm the wordings that mattered on the test split;
   annotation by the client, part of it by two people, measuring their agreement first; in operation, reviewer decisions
   update the code table and its examples (not model training), with the decisions used for updates kept apart from
   those used for evaluation; in operation, "send it to a person when unsure", implemented by R-b in rules v1.12.
6. Cost: under the aligned standard the Sonnet group's precision is 41.5% and it sends 21.6% of claims for review.
7. Limits: the alignment was decided after the test; the aligned relabel was done once and its reproducibility was
   not measured; the noise baseline's instructions had one paragraph more than on the test day ("fill in the category
   only") and the model Codex used was not recorded, so the noise estimate may be high; under the aligned standard the
   dev split still has 4 number-stage misses (3a FOR 7.0%, n 57, [2.8, 16.7]) while the test split has 0 (FOR 0.0%,
   n 298, [0.0, 1.3]), intervals that do not overlap, and the explanation that the dev split was sampled with quotas
   of hard cases has not been checked.

**Result files:** `docs/eval/label_alignment.en.md` (summary, dev and test tables, reading, limits) and
`docs/eval/t54_test_counts.md` (the owner's raw output of the test-split recomputation, counts only).
