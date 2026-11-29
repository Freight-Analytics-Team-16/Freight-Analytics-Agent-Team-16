# Final check on the held-out test split: method (written before any test-split step)

Task 25 section 3.2. Committed before any script for the final check is written and before the test split is opened.
**This file is not changed after it is committed.** If something turns out to be impossible as written, the
deviation is reported next to the result, with the reason; the text here stays as it is.

Scope: the system reads carrier explanations into line items and decides which ones a person should look at. It never
decides whether a charge should be paid, and nothing below measures that.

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
