# Validation report: the held-out test of the freight claim parser

PPG freight claim parser, CMU Team 16. Written 2026-12-01 (task 56). This is the full record of the validation, for
team members, teaching assistants and the client: what was tested, how, what came out and how far it can be trusted.
It is not the presentation version (that is `docs/presentation/board/`).

**Counts only.** This report holds no text, identifier or amount from the test split, and no content of the step-8
group file. Every number is copied from a file named next to it; nothing was recomputed and no model was called to
write it.

**The tested system** is the commit `88bef28` (tag `final-frozen` in the local repository), rules version 1.11
(`rules-v1.11-2026-11-29`). That commit is local; the public copy holds its file tree as part of later publish
commits.

## Sources and how they are cited

| Key | File | Where | Commit |
|---|---|---|---|
| [M §n] | `docs/eval/final_check_method.md`, section n | repository | `d1cc43e` (last change; sections 1 to 13 were fixed before the test) |
| [LA] | `docs/eval/label_alignment.en.md` | repository | `05548ab` |
| [TC] | `docs/eval/t54_test_counts.md` (owner's raw output of the task 54 test recomputation, counts only) | repository | `05548ab` |
| [EAR] | `docs/eval/external_annotation_record.md` | repository | `1b4ec08` |
| [A1] | `docs/deliverables/A1-dev-test-split/test_report.en.md` | repository | `2e4f4a1` |
| [VS §n] | `01_VAL_SUMMARY.md`, section n (summary of the test day) | validation handoff package v2 | not in the repository |
| [FT] | `final_summary_val_paste.md` (the step 9 final tables as the script printed them) | validation handoff package v2 | not in the repository |
| [T51] | `dev_vs_test.en.md` (task 51) | owner's task 51 report folder | not in the repository; its tables are repeated in [VS §9] |
| [T52] | `split_matrices.en.md` (task 52) | owner's task 52 report folder | not in the repository; its tables are repeated in [VS §10] |
| [T53] | `post_val_fix.en.md`, `dev_tables.en.md` (task 53) | owner's task 53 report folder | not in the repository; the rules are `docs/eval/post_val_fix_rules.en.md` (`7185cf2`) |
| [HO] | `HANDOFF_OPEN_ITEMS.md` (the reporting stance, points 1 to 7) | `docs/presentation/board/` | this task |

The handoff package v2 holds no test text and may be given to an AI assistant [HO, "Where things are"]. The separate
test-material zip holds the step-8 group tables, which contain test text; the step-8 task asked the classifier not to
give them to an AI tool, because the classification must be a human judgment [M §14.1 item 5]. Test text was given to
Codex (OpenAI) by design, for the first-pass reference annotation, 117 items of which a team member then checked
[M §2, §5.1; EAR].

---

## 1. Summary

**On 380 held-out claims, no wrong number passed without a flag under any of the three reference answers we used, and
under the category definitions frozen in our code table no wrong category passed either; the pre-registered targets
were not met, mostly because the category labels of the reference were unstable.**

**Main message, two sentences** [HO stance 2; LA "Summary"; M §14.7 point 2]:

1. **Numbers:** no wrongly read number passed silently, under any of the three reference answers, in all three model
   setups (number-stage FOR 0%; cloud setup n 298, 95% upper bound 1.3%; local n 132, upper bound 2.8%; hybrid
   n 188, upper bound 2.0%) [LA, test split, bullet after the tables; TC].
2. **Categories:** under the standard aligned to our frozen code table, no wrong category passed silently either. This
   part follows from the alignment rule itself: it shows that the system applies our code table; whether the code
   table is right needs the client to confirm.

**The pre-registered figure, once, with its reason** [HO stance 1]: the pre-registered mixed metric of the cloud setup
was 47.7% recall (88 positives, 95% Wilson interval 37.6% to 58.0%) [FT; VS §7.1]. It mostly reflects unstable
labels: when the same external annotator labelled the category a second time with the same word table, 43 of the 170
counted amounts outside `PENDING` changed category [LA, "Category changes"; TC].

**Validity, stage by stage** [HO stance 3; M §14.7 point 3]:
- **Number stage:** the result does not depend on the alignment. The three reference answers agree cell by cell on
  every number matrix [LA, "How to read the test result" point 3].
- **Category stage:** the result depends on the alignment, and it is not robust within this project's scope. The cloud
  setup's category-stage recall is 19.3%, 6.5% and 100% under the three reference answers [LA, same point].
- **Why the two splits disagree** [HO stance 4]: the development and test splits were labelled under different
  processes. Development labels were corrected one by one against the code table during development, with a 25-word
  glossary; the test annotator had no category word list.

**Cost** [HO stance 6; LA "How to read the test result" point 6]: under the aligned standard the cloud setup's
precision is 41.5% (34 of the 82 claims it sent to a person needed a person), and it sends 21.6% of claims (82 of 380)
to a person.

**Limits** [HO stance 7; M §14.7 point 7]:
- the alignment was decided after the test result was seen;
- the aligned reference was labelled once; how well it reproduces was not measured;
- on the development split the aligned standard still leaves 4 number-stage misses (FOR 7.0%, n 57, [2.8, 16.7])
  against 0 on the test split (FOR 0.0%, n 298, [0.0, 1.3]); the suspected reason (the development sample
  over-represents hard cases) has not been checked.

---

## 2. What was tested

**One frozen system was run once on 380 held-out claims, in three model setups, as six runs on 2026-12-01.**

### 2.1 The system

- Commit `88bef28`, tag `final-frozen`, rules version 1.11 [VS §2, 10:33; M §14.6]. The freeze also wrote the
  fingerprints of the worked examples, the skill folder and the system prompt (`docs/eval/frozen_assets.json`,
  commit `88bef28`) [M §8.7].
- The rule switches in `config/rules.yaml` `rollup` were set before the freeze and are part of what was frozen [M §1,
  §9.2].
- Rules version 1.12 (merged into `mvp-v1` after the test, commit `0c6d52d`) is **not** the tested system; see
  section 7.4 [M §14.6].

### 2.2 Three model setups

| Setup (group) | Model | Role in the test | Source |
|---|---|---|---|
| Cloud (`sonnet`) | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | The system as delivered; **the only setup judged against the targets** | [M §7.1]; [HO]; board sheet `03_R1_results.md` |
| Local (`local`) | Gemma 4 E2B, 4-bit (`gemma4:e2b-it-q4_K_M`), digest `b37049369adf`, served by Ollama 0.40.19 on one desktop GPU | Comparison only; met or not met is reported and has no consequence | [VS §1, §3]; [M §7.1] |
| Hybrid (`hybrid`) | The local model reads every claim first; a claim it leaves with "Model unsure" or "No reading", or with spaced digits it could not classify or decide, is read again by Sonnet | Comparison only | [VS §1]; [M §7.1, §8.5] |

The three groups are never merged into one number [M §7.1].

### 2.3 Data split

The data were split by shipment before development; the two sides share no shipment [A1 §6; M §9.3].

| | Rows | Claims | Shipments |
|---|---|---|---|
| Development | 953 | 908 | 813 |
| Test (held out) | 394 | 380 | 343 |
| Shared | | | 0 |

Rows and shipments: [A1 §6]. Development claims: [M §9.3] ("161 of 908 claims, 148 of 813 shipments"). Test claims
and shipments: [VS §1]. The test split holds 29.7% of shipments [A1 §6]. The largest carrier is 582 of 953
development rows, and the test split has a similar make-up, so the test result mainly reflects that carrier [A1 §7].

### 2.4 The one-time run

- The test split was cut into two halves of whole shipments by a fixed hash rule on shipment ids; each group ran each
  half once: **six runs**, all on 2026-12-01 between 10:38 and 11:20 (US Eastern), each with a manifest committed
  before the next run (`9b8bef3` to `b9e998e`) [VS §2; M §7.1].
- Each run ran once, with no failed attempt [VS §2]. Every manifest names the same frozen commit, the same test split,
  the same rules version and the same shipments per half; no claim was stopped by the cost guard [VS §3].
- Claims per half: 191 and 189; shipments per half: 175 and 168 [VS §3].

---

## 3. What was fixed in advance

**The metrics, targets, scoring rules and the order of the day were committed before the test split was run, and
nothing in the system was changed after the result was seen.** This section is a summary; the full text is the method
file, sections 1 to 13, which was not changed after the test [M §14].

### 3.1 Metrics

- **Positives** are the task-15 conditions G1 to G8 (strict version) [M §4]: G1 an Unclear cell in the reference; G2
  does not apply on the test split; G3 a counted amount whose category is "text names no charge"; G4 a counted amount
  in category Other; G5 empty or numbers-only text; G6 a tax named without a counted tax amount; G7 a missing or
  repeated PK in the source rows; G8 the reading differs from the reference (money or not; counted, not counted or
  credit; the category of an amount both sides count; the counted sum)
  (`docs/deliverables/T15-confusion-matrix/03-report.en.md`; [M §3.1, §4]).
- **Sent** = the claim or its shipment carries a flag; **passed** = the review page shows the claim as Parsed [M §7.3,
  §8.1].
- **Recall** (with its number of positives and 95% Wilson interval), **FOR** (missed among passed), **precision**
  [M §4].
- **Silent misread** = passed, and the reading differs from the reference; reported first [M §7.3]. Balance amounts
  are judged by arithmetic on the reference; a balance that does not add up and is passed is also a silent misread
  [M §7.4, §8.2].
- Number-level agreement (money / counted or not / category), counted-sum agreement and shipment New totals [M §4,
  §8.4].

### 3.2 Targets (card V7, set before the method file)

Recall at least 95% and FOR at most 2% (hard); precision at least 60% (soft). No conclusion is drawn from a group with
fewer than 20 positives. Nothing is changed to meet them [M §4].

### 3.3 Variants A and B

Disagreements between the system and the reference are grouped by where they differ, then each group is classed
(difference of interpretation, systematic error of the annotator, systematic error of the pipeline, isolated) [M §5.3].
Where the annotation guide does not settle an interpretation, both ways are reported: **variant A** is the reference
as resolved; **variant B** takes those groups the system's way. Every group is scored under both [M §5.3, §8.3].

### 3.4 Freeze and pre-run checks

- Order of the day: switches, all tests, freeze and tag, six runs with manifests, import of the reference, grouping,
  classing, final tables [M §5.4, §7.1].
- Before the freeze: the annotation pack was checked against the day's parser (380 items, 501 numbers, all equal);
  clean tree, API key, roll-up switches and all tests passed (1256 passed, 3 skipped; deviation 4 in section 6) [VS §2].
- Readiness: all three groups READY on 12 public mock claims each before the runs [VS §2].
- The runner refuses unless the worked examples are the redacted development examples and the three fingerprints
  match; the import and the scoring refuse unless the six manifests are committed and consistent [M §8.7].
- Claims whose number table the spaced-number step rebuilt would have been scored at claim level and read both ways
  [M §12, §13]; there were 0 such claims in each of the six runs, so every figure is the main figure [VS §5].

---

## 4. Reference answers

**The reference is an external annotation by a different model family, reviewed in part by one team member before the
run, with its disagreements with the system classed by group after the run.** The result holds against that reference,
and every agreement is an upper bound [M §4, §5.2].

### 4.1 External annotation

- Codex (OpenAI), a model family different from the system's, annotated every number of the redacted pack: what the
  number is, whether it is counted, its charge category, and confident or not sure per claim [M §2].
- Format self-check: **508 rows, 380 items, 77 items marked not sure** [EAR]. Its SHA-256 was checked against the
  record on import [VS §5].
- Codex saw no output of the system, no carrier, shipment or invoice field and no file of this repository [M §2].

### 4.2 Team-member review (2026-11-28, before the run)

- One team member reviewed **117 items**: all 77 not-sure items and 40 drawn at random from the confident ones
  [M §5.1; VS §5].
- Result: of the 77 not sure, 43 correct and 34 need change; of the 40 random confident, 40 correct [VS §5].
- Error of Codex when confident: 0 of 40 items (95% interval 0% to 8.8%); 0 of 45 numbers (0% to 7.9%) [VS §5].
  Limit: the reviewer changed exactly the 62 rows the workbook asked her to decide (rows Codex marked Unclear), so
  0 of 40 cannot tell "Codex was right" from "the reviewer did not look for other changes" [VS §5; M §6].
- Recorded deviations of the review: older workbook version with drop-down codes; the selection-reason sheet was
  present but very hidden; one reviewer, no timing, no second check; the coordinating Claude conversation saw the
  returned workbook [M §6, §8.6].

### 4.3 How the corrections were imported

The returned workbook was converted into codes by Codex (after the runs; deviation 1 in section 6) and imported by
`scratch/final/import_reference.py`: **97 cells in 34 items** (counted or not 59, category 35, what the number is 3);
none left unconverted [VS §5]. Fields that depend on a changed field are cleared and every corrected row must again be
a valid answer [M §5.2].

### 4.4 Step 7: disagreements grouped

**78 of the 380 claims** differ from the reference on at least one number (100 numbers), in **5 groups** [VS §6]:

| Group | Where they differ | System | Reference | Claims | Numbers |
|---|---|---|---|---|---|
| G01 | Charge category | Accessorial | Other named charge | 48 | 48 |
| G02 | Counted or not | Counted | Not counted: total or subtotal | 23 | 23 |
| G03 | Counted or not | Not counted | Counted | 21 | 22 |
| G04 | Charge category | Rate correction | Text names no charge | 6 | 6 |
| G05 | Money or not | Money | Not money: rate or unit price | 1 | 1 |

G02 and G03 share 21 claims (every claim of G03 is also in G02) and had to be classed alike [VS §6].

### 4.5 Step 8: classing by Yingxia Wu

The five groups were classed by one team member, Yingxia Wu, on 2026-12-01; the owner reviewed the classing before
step 9 [M §14.1 item 5, §14.2]:

| Group | Class | Guide settles it | Resolution |
|---|---|---|---|
| G01 | Interpretation | Yes | Keep the reference |
| G02 | Interpretation | No | Report both (variant B takes the system's way) |
| G03 | Interpretation | No | Report both |
| G04 | Isolated | | Keep the reference |
| G05 | Isolated | | Keep the reference |

The open definition for the client (variant B): is a balance that does not add up to the listed amounts the amount
asked for (G02, G03)? [VS §7.4]. The classing was not changed after step 9 [M §14.2].

---

## 5. Pre-registered results

**The cloud setup did not meet any of the three targets in either variant: recall 47.7% (A) or 32.4% (B) against 95%,
FOR 15.4% against 2%, precision 51.2% or 26.8% against 60%** [FT; VS §7.1, §7.3 point 1]. This is the result of
record; everything after section 5 is analysis added after the test.

### 5.1 Cloud setup (the system as frozen, judged against the targets)

| | Variant A | Variant B |
|---|---|---|
| Silent misreads (claims) | **50** of 380 | **50** of 380 |
| Routing TP / FP / FN / TN | 42 / 40 / 46 / 252 | 22 / 60 / 46 / 252 |
| Recall (positives) [95% Wilson] | 47.7% (88) [37.6, 58.0] | 32.4% (68) [22.4, 44.2] |
| FOR (n passed) [95%] | 15.4% (298) [11.8, 20.0] | 15.4% (298) [11.8, 20.0] |
| Precision (n sent) [95%] | 51.2% (82) [40.6, 61.7] | 26.8% (82) [18.4, 37.3] |
| Recall >= 95% (hard) | not met | not met |
| FOR <= 2% (hard) | not met | not met |
| Precision >= 60% (soft) | not met | not met |

Source: [FT, "sonnet, variant A" and "variant B"; VS §7.1].

### 5.2 Comparison setups (no consequence)

| | Local A | Local B | Hybrid A | Hybrid B |
|---|---|---|---|---|
| Silent misreads | 30 | 30 | 45 | 45 |
| Recall (positives) | 87.9% (240) | 87.9% (240) | 80.6% (217) | 80.6% (217) |
| FOR (n passed) | 22.0% (132) | 22.0% (132) | 22.3% (188) | 22.3% (188) |
| Precision | 85.1% | 85.1% | 91.1% | 91.1% |
| Targets met | precision only | precision only | precision only | precision only |

Source: [VS §7.2]. The local and hybrid setups send most claims to a person (sent share 65.3% and 50.5% against 21.6%
[VS §10.2]); their higher recall comes from sending most claims, not from reading better [VS §7.3 point 6].

### 5.3 What the pre-registered tables already show

- **The silent misreads are category disagreements, not wrong amounts:** in variant B the only claims that differ are
  the 55 claims of G01, G04 and G05, and the 50 silent misreads are the same in both variants; at least 43 of them are
  in G01. All 50 carried no flag [VS §7.3 point 2].
- **Amounts are right on almost every claim:** counted sum equal to the reference's on 356 of 380 claims (A) and 379
  of 380 (B); shipment New totals equal on 319 (A) and 342 (B) of 343 [VS §7.1, §7.3 point 3].
- **The balance rules worked as designed:** the 24 balance amounts the reference marks as a total that does not add
  up, and the 18 at 1.03 to 1.07 times the listed amounts, were all sent; none was passed [VS §7.3 point 4].
- Every agreement is an upper bound: an error the system and the external annotator share is invisible here
  [VS §7.3 point 7; M §4].

---

## 6. Deviations on the day

**Five things on the test day differed from the written plan; none touched the six runs; one is who classed the
groups in step 8, and whether an AI tool was used in step 8 is still to be confirmed.** All five are recorded in the
method file, section 14.1 [VS §8; M §14.1].

1. **The review workbook was converted after the six runs**, at about 11:28, not before the day as the runbook asked.
   The reviewer's decisions date from 2026-11-28; Codex only converted them, read nothing outside its own folder and
   saw no run output; every expected count matched (117 items, 83 correct, 34 need change, 62 corrected rows, 4
   corrected rows without a reason, 0 unconverted).
2. **The returned workbook was not where the record said** (it was in the owner's downloads); it was copied unchanged
   into the annotator's folder, with its SHA-256, size and date recorded.
3. **The conversion instruction was adjusted to the import format, not in substance** (a row without a reason names
   its place in the workbook; cells the reviewer's change makes not applicable get no row; the unconverted file is
   written even when empty).
4. **Step 3 count:** 1256 passed and 3 skipped, against 1257 and 2 in the runbook: one browser speed test was skipped
   because its git-ignored development database was not in the owner's checkout. It does not touch the runs.
5. **Step 8 was done by one team member**, Yingxia Wu, not by the owner with the team. The date column of her file
   shows an Excel fill-down artifact; every row was filled on 2026-12-01. The owner reviewed the classing before
   step 9. By design, Codex received the test texts for the first-pass reference annotation, 117 items of which a team
   member checked [M §2, §5.1]; the step-8 task asked the classifier not to give the group tables to an AI tool. **Whether an
   AI tool was used in step 8 is not recorded and is still to be confirmed** with her (open item B3 in [HO];
   [M §14.1 item 5]).

---

## 7. Post-test analyses

**Everything in this section was done after the test result was seen; none of it is an independent test, and none of
it changes the result of section 5.** The method keeps development results and test results in separate tables and
never merges them [M §4, §14].

### 7.1 Development split scored the same way (task 51)

*Post-test analysis, not an independent test.*

**Under the same scoring, the development and test splits agree; the gap between the development figures reported
before the test (recall 100%, FOR 0%) and the test figures comes from three layers of revision made to the development
annotation after the system's readings had been seen** [M §14.3; VS §9; T51].

- The 101 annotated development claims were scored with the test split's scoring code, on a new run of the frozen
  system (`20261201-145459-t51devGoldSonnet-f587`) and on the stored development run [M §14.3].
- Development without the 19 claims whose reference has an Unclear cell (D3-U) against test (variant A): recall 60.0%
  [40.7, 76.6] against 47.7% [37.6, 58.0]; FOR 18.9% against 15.4%; precision 51.7% against 51.2%; silent misreads
  12.2% against 13.2% of claims. Every interval overlaps [VS §9.2 point 4].
- With the annotation as written (D2), development recall is 72.7% and FOR 21.8%; the three revision layers (task 15
  re-judging, task 17 corrections, D-97) bring it to 100% and 0% [M §14.3; VS §9.3].
- The 61 claims not used while the rules were tuned do no worse than the 40 that were (recall 72.2%, 3 silent
  misreads, against 7 silent misreads in the 40); both samples are small [VS §9.2 point 5].

### 7.2 Three matrices (task 52)

*Post-test breakdown, not an independent test. Definitions committed before any result (`docs/eval/t52_split_definitions.en.md`,
`e2295ed`); computation `scratch/eval/t52_split_matrices.py` (`9d9cd89`).*

**The number stage lets no wrong reading through in any group; all 46 misses of the cloud setup's primary matrix are
at the category stage** [M §14.4; VS §10.3; T52].

- Matrix 1 (number accuracy) and 3-number: recall 100% and FOR 0% in every group and variant; cloud setup variant A:
  24 and 33 positives, n 298 [VS §10.2].
- 3-category (cloud A): recall 19.3% (57 positives). Of the 48 claims whose reference files an amount under Other,
  the system gave 44 a specific category without any flag (local 29, hybrid 42) [VS §10.3].
- Matrix 2 (category accuracy on certain labels, cloud A): per-amount agreement 115 of 121 (95.0%); of its 6 positive
  claims, 4 passed and 2 were sent [VS §10.3].
- Review share by stage (cloud A): 82 of 380 sent (21.6%); 54 at the number stage, 4 at the category stage. The
  category stage almost never sends a claim [VS §10.3].
- Development split (D3): the same pattern on fewer claims (3-number recall 85.2%, 3-category 54.5%) [VS §10.3].

### 7.3 Annotation definitions aligned to the code table, and the noise baseline (task 54)

*Post-test analysis, not an independent test: the alignment was decided after the test result was seen.*

**When the same annotator labels the category twice with the same word table, 43 of 170 counted amounts outside
`PENDING` change category; when the annotator's word table is aligned to the frozen code table, the number matrices do
not move at all and the category misses fall to zero** [LA; TC; M §14.7].

- **The rule** (committed `ef04b64`, 2026-12-01 17:46 -0500, before any relabel pack was generated): the category
  words of the annotator's word table are those of the code table at `final-frozen`, each with the category the system
  outputs for its code. 63 phrasings in 36 codes; 0 conflicts with the old table; 45 phrasings the old table did not
  name [LA, "The rule"; M §14.7].
- **Two relabels by Codex, category only** (`what` and `claim` prefilled and locked; categories the team's review
  corrected keep the team's value, 35 kept in each): once with the old word table (noise baseline), once with the
  aligned table [LA; TC].
- **Category changes on the test split** (414 counted amounts, 170 outside `PENDING`): original to old-table relabel
  43 (Other to Accessorial 21, Rate correction to Fuel 16, No charge named to Rate correction 6); old-table relabel to
  aligned relabel 43 (Other to Accessorial 27, Fuel to Rate correction 16) [LA].

**Cloud setup, variant A, three references** (system side the same in all three: 82 sent, 21.6%) [LA; TC]:

| | Original | Old-table relabel | Aligned relabel |
|---|---|---|---|
| Matrix 1 and 3-number FN | 0 and 0 | 0 and 0 | 0 and 0 |
| Matrix 1 FOR (n 298) [95%] | 0.0% [0.0, 1.3] | same | same |
| 3-category: positives / FN; recall | 57 / 46; 19.3% | 46 / 43; 6.5% | 3 / 0; 100.0% |
| Matrix 2 per-amount category agreement | 115 / 121 (95.0%) | 126 / 142 (88.7%) | 169 / 169 (100.0%) |
| 3a recall [95%] | **47.7%** [37.6, 58.0] (pre-registered) | 44.2% [33.6, 55.3] | 100.0% [89.8, 100.0] |
| 3a FOR (n 298) [95%] | 15.4% [11.8, 20.0] | 14.4% [10.9, 18.9] | 0.0% [0.0, 1.3] |
| 3a precision (n 82) [95%] | 51.2% [40.6, 61.7] | 41.5% [31.4, 52.3] | 41.5% [31.4, 52.3] |
| Silent misreads | 50 | 43 | 0 |

- In the local and hybrid groups too, matrix 1 and 3-number have no miss under any reference (FN 0 in all 18 rows),
  and 3a has no miss under the aligned relabel [LA].
- **On the development split**, the primary matrix's misses fall from 14 to 4: by 5 from the human annotation to
  Codex with the old table, and by 5 more from the rule. The 4 left are all at the number stage [LA, "Dev split"].
- **Why the 100% is not a claim of category accuracy:** part of the agreement is built in, since the system and the
  aligned reference follow the same code table. It shows the system applies the code table; it does not show that the
  system classifies words outside the code table correctly, nor that the code table matches what the client means
  [LA, "What the counts show" point 5; M §14.7 point 2].

### 7.4 The post-test fix, rules v1.12, and its replay on the test split (tasks 53 and 55)

*Post-test fix, designed after the test result was seen; its replay on the test split is not an independent test.*

**Rules v1.12 sends a charge category to a person when the charge name the reading cites matches none of the example
wordings of its code (rule R-b); on development it raises 3-category recall from 54.5% to 81.8% at a cost of 6.5 points
more review, and its replay on the test split sends all 6 certain-label category errors to a person but leaves 44 of
the 48 Other claims unsent** [T53; M §14.6].

- **Rules** (written and committed before any evaluation, `22855d8`; full text `docs/eval/post_val_fix_rules.en.md`):
  R-a sends a counted amount whose code's mapping to the client's charge list is not confirmed; R-b sends a counted
  amount whose cited charge name contains none of the example wordings of its code. Both use the existing flag type
  "Two possible readings" at the decision point "charge", each behind a switch. Neither changes any reading, amount or
  category [T53].
- **Choice rule, fixed in advance:** among the candidates that raise the review share on the full development split by
  at most 15 points, the highest 3-category recall on the 101 annotated development claims wins [T53].
- **Development results** (stored readings replayed, no model call) [T53]:

  | | Before | R-a | R-b | R-a + R-b |
  |---|---|---|---|---|
  | 3-category recall (22 positives) | 54.5% | 77.3% | **81.8%** | 90.9% |
  | Primary (G1 to G8) recall (44 positives) | 68.2% | 84.1% | 88.6% | 95.5% |
  | Claims sent, full development split (908) | 24.8% | 37.4% | 31.3% | 42.7% |
  | Rise | | +12.6 points | **+6.5 points** | +17.9 points (over the limit) |

  **R-b was chosen.** The number stage is unchanged: the claims sent at the number stage are identical (36 of 101;
  158 of 908) [T53].
- **Merged into `mvp-v1`** on 2026-12-01 (merge commit `0c6d52d`); the rules version there is now
  `rules-v1.12-2026-12-01`. The tag `final-frozen` was not moved [M §14.6].
- **Test-split replay** (run by the owner on 2026-12-01 at 17:09; cloud setup, variant A, against the original
  reference): review share 21.6% to 27.9%; the 6 claims with a category error on certain labels are all sent (4 were
  not before); 3a recall 47.7% to 50.0%; of the 48 claims whose reference files the amount under Other, 44 are still
  not sent [M §14.6]. Under the aligned standard of 7.3, the claims R-b adds to review are mostly unnecessary reviews
  [M §14.6].
- Limits of the fix: the example wordings were collected from development data, so R-b flags less there than it is
  likely to on new data, and the +6.5 points is likely an underestimate; 22 positives; one annotator's reference
  [T53, "Limits"].

---

## 8. What this shows and what it does not

**It shows that the number stage of the frozen system does not let a wrong number through on held-out data, under any
reference we have; it does not show that the system's charge categories are what the client means.** [HO stances 3, 4
and 7; M §14.7 points 3, 4 and 7]

**What it shows**
- **Number stage, robust:** matrix 1 and 3-number have no miss in any group, variant or reference (cloud setup FOR 0%,
  n 298, 95% upper bound 1.3%) [LA]. This does not depend on the alignment: only the category was relabelled, and the
  number matrices agree cell by cell across the three references [LA, point 3].
- **The system applies its code table:** under the aligned reference, no category error passes silently [LA].
- **The development and test results agree under the same scoring;** the earlier development figures were inflated by
  revisions to the development annotation [M §14.3].

**What it does not show**
- **Category stage, not robust within this project's scope:** the cloud setup's 3-category recall is 19.3%, 6.5% or
  100% depending on the reference [LA, point 3]. The pre-registered 47.7% mostly reflects that instability [LA,
  point 1].
- **Whether the code table is right:** this needs the client. 45 of the 63 code-table wordings were not in the test
  annotator's instructions [HO, item C3; LA, "The rule"].
- **The cause is a difference of process, not a wrong development setup:** the development and test splits were
  labelled under different processes (development labels corrected one by one against the code table, with a
  25-word glossary; the test annotator had no category word list) [HO stance 4; M §14.7 point 4].

**Limits**
- The alignment was decided after the test [M §14.7 point 7].
- The aligned reference was labelled once; its reproducibility was not measured [M §14.7 point 7].
- The noise baseline's instructions had one paragraph more than on the test day, and the model Codex used for it was
  not recorded, so the noise estimate may be high [LA, "Limits"].
- On development the aligned standard still leaves 4 number-stage misses (3a FOR 7.0%, n 57, [2.8, 16.7]) against 0
  on test (FOR 0.0%, n 298, [0.0, 1.3]); the intervals do not overlap, and the suspected reason (the development
  sample over-represents hard cases) is unchecked [LA, "Limits"].
- The reference is one external annotator with a partial review by one team member; every agreement is an upper
  bound, and Codex's error when confident is estimated only as 0 of 40 items (0% to 8.8%) [VS §5; M §5.2].
- The test result mainly reflects the largest carrier, and carriers with fewer than 4 shipments are all in the
  development split [A1 §7].
- Whether an AI tool was used in step 8 is not recorded and is still to be confirmed; the test texts were given to
  Codex by design for the reference annotation [M §14.1 item 5].

---

## 9. Next steps

**Make the category definitions the client's, measure how far people agree on them, and keep sending uncertain
categories to a person until they are settled** [HO stance 5; M §14.7 point 5].

1. **Clearer definitions confirmed by the client:** first the wordings that mattered on the test split; the 63
   code-table wordings, 45 of which were not in the test annotator's instructions, go to the client for confirmation
   (source `docs/eval/aligned_word_table.en.md`) [HO, item C3].
2. **Client labels for a sample, part of it by two people,** to measure their agreement before using it as a
   reference.
3. **Reviewer decisions update the code table and its examples** (no model training), with the decisions used for
   updates kept apart from those used for evaluation.
4. **Meanwhile, unconfirmed wordings go to a person:** rules v1.12 (R-b, section 7.4).
5. **The open definition from variant B:** is a balance that does not add up to the listed amounts the amount asked
   for? [VS §7.4].
6. Any change is measured on the development split and the mocks and reported apart from this result [VS §7.4; M §4].

---

## 10. Where every record is

**Everything below is on the local `mvp-v1` branch unless marked otherwise; in the public team repository the same
files are in the publish commit of 2026-12-02 (branch `team-update-2026-12-02`) once it is pushed.**

| Record | Path | Commit |
|---|---|---|
| Tested system | tag `final-frozen` (local only) | `88bef28` |
| Frozen fingerprints | `docs/eval/frozen_assets.json` | `88bef28` |
| Six run manifests | `docs/eval/final_run_manifest_h1_sonnet.json` to `..._h2_hybrid.json` | `9b8bef3` to `b9e998e` |
| Method, sections 1 to 13 (before the test) and 14 (after) | `docs/eval/final_check_method.md` | last change `d1cc43e` |
| Test-day runbook | `docs/eval/test_day_runbook.md` | `12b1afd` |
| External annotation record | `docs/eval/external_annotation_record.md` | `1b4ec08` |
| Scoring scripts | `scratch/final/` (`final_check.py`, `import_reference.py`, `disagreements.py`, `outcomes.py`, `report_final.py`, `manifests.py`) | |
| Development rescoring (task 51) | `scratch/eval/t51_dev_rescore.py` | `505a29c` |
| Three matrices (task 52) | `docs/eval/t52_split_definitions.en.md`; `scratch/eval/t52_split_matrices.py` | `e2295ed`; `9d9cd89` |
| Post-test fix (task 53) | `docs/eval/post_val_fix_rules.en.md`; `scratch/eval/t53_post_val_fix.py`; `src/freight_lineitems/category_review.py` | rules `22855d8`; branch merged `0c6d52d` |
| Label alignment (task 54) | `docs/eval/label_alignment_rule.en.md`, `docs/eval/aligned_word_table.en.md`, `scratch/eval/t54_word_table.py` | `ef04b64` |
| Relabel packs and recomputation (task 54) | `scratch/eval/t54_aligned_rescore.py` | `ef95871` |
| Label alignment results | `docs/eval/label_alignment.en.md`; `docs/eval/t54_test_counts.md` | `05548ab`; merged `833cf25` |
| Board package | `docs/presentation/board/` | this task |
| This report | `docs/reports/final/validation_report.en.md` | this task |
| Test-day summary, final tables, step-8 task, task 52 and 54 test outputs | handoff package v2 (`01_VAL_SUMMARY.md`, `final_summary_val_paste.md`, `t52_val_output.md`, `t54_val_output.md`) | not in the repository; from the owner |
| Per-claim outputs, the reference, the group file | `data/` (git-ignored) and the annotator's folder | never published |

---

## Appendix: full tables

All tables are copied from the files named; the test-split tables hold counts only.

### A.1 The six runs [VS §3]

| Run | Claims | Shipments | Time | Sent on to Sonnet | No reading |
|---|---|---|---|---|---|
| Cloud, half 1 | 191 | 175 | 3 min 37 s | | 3 (empty text) |
| Cloud, half 2 | 189 | 168 | 3 min 42 s | | 2 (empty text) |
| Local, half 1 | 191 | 175 | 3 min 48 s | | 19 (3 empty text, 16 reading failed the checks) |
| Local, half 2 | 189 | 168 | 4 min 56 s | | 32 (2 empty text, 30 reading failed the checks) |
| Hybrid, half 1 | 191 | 175 | 5 min 5 s | 29 | 3 (empty text) |
| Hybrid, half 2 | 189 | 168 | 5 min 58 s | 41 | 2 (empty text) |

Claims by flag type (a claim can carry several types) [VS §3]:

| Run | Missing | Model unsure | No reading | Two readings | Inconsistent |
|---|---|---|---|---|---|
| Cloud, half 1 | 4 | 13 | 3 | 2 | 0 |
| Cloud, half 2 | 7 | 16 | 2 | 1 | 1 |
| Local, half 1 | 103 | 1 | 19 | 7 | 0 |
| Local, half 2 | 79 | 2 | 32 | 14 | 2 |
| Hybrid, half 1 | 80 | 3 | 3 | 2 | 0 |
| Hybrid, half 2 | 84 | 5 | 2 | 1 | 0 |

Why claims were sent on to Sonnet in the hybrid group (a claim can have two reasons) [VS §3]: half 1, 29 claims: local
reading failed the checks 22, spaced digits not classified 7, empty text 3; half 2, 41 claims: local reading failed
the checks 29, spaced digits not classified 13, local model unsure 2, empty text 2.

### A.2 Cloud setup, full final table [FT; VS §7.1]

| | Variant A | Variant B |
|---|---|---|
| Silent misreads (claims passed with a reading that differs) | 50 of 380 | 50 of 380 |
| Reading agrees: passed / sent | 276 / 26 | 276 / 49 |
| Reading differs: passed / sent | 50 / 28 | 50 / 5 |
| Reference unclear: sent / passed | 0 / 0 | 0 / 0 |
| Claims the page shows as Parsed while their shipment carries a flag | 28 | 28 |
| Routing TP / FP / FN / TN | 42 / 40 / 46 / 252 | 22 / 60 / 46 / 252 |
| Recall (positives) [95%] | 47.7% (88) [37.6, 58.0] | 32.4% (68) [22.4, 44.2] |
| FOR (n) [95%] | 15.4% (298) [11.8, 20.0] | 15.4% (298) [11.8, 20.0] |
| Precision (n) [95%] | 51.2% (82) [40.6, 61.7] | 26.8% (82) [18.4, 37.3] |
| Counted sum equal to the reference's | 356 / 380 | 379 / 380 |
| Numbers agreeing: money / counted or not / category | 99.8% / 89.8% / 86.2% | 99.8% / 100.0% / 87.0% |
| Shipments whose New total equals the reference's | 319 / 343 | 342 / 343 |
| Claims whose number table the spaced-number step rebuilt | 0 | 0 |

Variant A by flag type [FT] (a claim with several types counted under each):

| | Agrees, passed | Agrees, sent | Differs, sent | Differs, passed (silent misread) |
|---|---|---|---|---|
| (no flag) | 276 | 0 | 0 | 50 |
| Inconsistent | 0 | 1 | 0 | 0 |
| Missing | 0 | 8 | 3 | 0 |
| Model unsure | 0 | 3 | 26 | 0 |
| No reading | 0 | 5 | 0 | 0 |
| Two possible readings | 0 | 15 | 25 | 0 |

Balance amounts, variant A [FT]: 62 (reference code COUNTED 38, NOT_TOTAL 24).

| Balance amounts | Count | Result |
|---|---|---|
| Marked COUNTED | 38 | counted sum equals the balance: 37; stated amount due recognised: 37 |
| Marked NOT_TOTAL, adds up | 0 | |
| Marked NOT_TOTAL, does not add up | 24 | sent 24; passed 0 |
| Marked UNCLEAR | 0 | |
| No addable amounts (any code) | 37 | not judged by arithmetic |
| 1.03 to 1.07 times the addable amounts | 18 | sent 18; passed 0 |

### A.3 Comparison setups [VS §7.2]

| | Local A | Local B | Hybrid A | Hybrid B |
|---|---|---|---|---|
| Claims whose reading differs | 225 | 225 | 203 | 202 |
| Silent misreads | 30 | 30 | 45 | 45 |
| Claims sent for review (page) | 232 | 232 | 180 | 180 |
| Recall (positives) | 87.9% (240) | 87.9% (240) | 80.6% (217) | 80.6% (217) |
| FOR (claims passed) | 22.0% (132) | 22.0% (132) | 22.3% (188) | 22.3% (188) |
| Precision | 85.1% | 85.1% | 91.1% | 91.1% |
| Counted sum equal to the reference's | 339 / 380 | 341 / 380 | 342 / 380 | 345 / 380 |
| Numbers agreeing on category | 46.2% | 46.9% | 52.6% | 53.0% |
| Targets met | precision only | precision only | precision only | precision only |

Hybrid by the model of the final reading (variant A): Sonnet read 70 claims, 16 of them silent misreads; the local
model read 310, 29 of them silent misreads [VS §7.2].

### A.4 Development split scored the same way (task 51) [VS §9.1; T51]

| Row | Claims | Positives | TP / FP / FN / TN | Recall [95%] | FOR (n) [95%] | Precision (n) [95%] | Silent misreads | Numbers agreeing: money / counted / category | Counted sum equal |
|---|---|---|---|---|---|---|---|---|---|
| D0 | 101 | 31 | 31 / 15 / 0 / 55 | 100.0% [89.0, 100.0] | 0.0% (55) [0.0, 6.5] | 67.4% (46) [53.0, 79.1] | 0 | 100.0% / 100.0% / 86.8% | 82 / 82 |
| D1 | 101 | 29 | 29 / 17 / 0 / 55 | 100.0% [88.3, 100.0] | 0.0% (55) [0.0, 6.5] | 63.0% (46) [48.6, 75.5] | 0 | 100.0% / 100.0% / 94.6% | 88 / 88 |
| D2 + rejudge + T17 | 101 | 31 | 29 / 17 / 2 / 53 | 93.5% [79.3, 98.2] | 3.6% (55) [1.0, 12.3] | 63.0% (46) [48.6, 75.5] | 2 | 100.0% / 100.0% / 93.1% | 88 / 88 |
| D2 + rejudge | 101 | 42 | 30 / 16 / 12 / 43 | 71.4% [56.4, 82.8] | 21.8% (55) [12.9, 34.4] | 65.2% (46) [50.8, 77.3] | 10 | 100.0% / 100.0% / 86.4% | 85 / 85 |
| D2 | 101 | 44 | 32 / 14 / 12 / 43 | 72.7% [58.2, 83.7] | 21.8% (55) [12.9, 34.4] | 69.6% (46) [55.2, 80.9] | 10 | 100.0% / 100.0% / 86.8% | 82 / 82 |
| D3 | 101 | 44 | 30 / 14 / 14 / 43 | 68.2% [53.4, 80.0] | 24.6% (57) [15.2, 37.1] | 68.2% (44) [53.4, 80.0] | 10 | 100.0% / 100.0% / 86.8% | 82 / 82 |
| D3-U | 82 | 25 | 15 / 14 / 10 / 43 | 60.0% [40.7, 76.6] | 18.9% (53) [10.6, 31.4] | 51.7% (29) [34.4, 68.6] | 10 | 100.0% / 100.0% / 86.8% | 82 / 82 |
| D3-61 | 61 | 18 | 13 / 10 / 5 / 33 | 72.2% [49.1, 87.5] | 13.2% (38) [5.8, 27.3] | 56.5% (23) [36.8, 74.4] | 3 | 100.0% / 100.0% / 94.3% | 50 / 50 |
| Test A | 380 | 88 | 42 / 40 / 46 / 252 | 47.7% [37.6, 58.0] | 15.4% (298) [11.8, 20.0] | 51.2% (82) [40.6, 61.7] | 50 | 99.8% / 89.8% / 86.2% | 356 / 380 |
| Test B | 380 | 68 | 22 / 60 / 46 / 252 | 32.4% [22.4, 44.2] | 15.4% (298) [11.8, 20.0] | 26.8% (82) [18.4, 37.3] | 50 | 99.8% / 100.0% / 87.0% | 379 / 380 |

The development and test rows sit in one table here for comparison only; the method keeps the two results apart and
the test result is still the one of section 5 [VS §9]. Rows: D0 the development figures reported earlier (old
definitions); D1 the stored development run replayed by the frozen code against the annotation after three rounds of
corrections; D2 the same run against the annotation as written (intermediate rows add one correction layer at a time);
D3 a new run of the frozen system against the annotation as written (**the development figure of record**); D3-U
without the 19 claims whose reference has an Unclear cell; D3-61 only the 61 claims not used while the rules were
tuned. D0' (D0 recomputed, identical) and D3-B (variant B, identical to D3) are omitted here; see [VS §9.1].

### A.5 Three matrices, test split, cloud setup [VS §10.2; T52]

| Row | Matrix | Claims | Positives | TP / FP / FN / TN | Recall [95%] | FOR (n) [95%] | Precision (n) [95%] | Silent misreads |
|---|---|---|---|---|---|---|---|---|
| A | 1 number accuracy | 380 | 24 | 24 / 58 / 0 / 298 | 100.0% [86.2, 100.0] | 0.0% (298) [0.0, 1.3] | 29.3% (82) [20.5, 39.9] | 0 |
| A | 2 category accuracy (certain labels) | 108 | 6 | 4 / 19 / 2 / 83 | 66.7% [30.0, 90.3] | 2.4% (85) [0.6, 8.2] | 17.4% (23) [7.0, 37.1] | 4 |
| A | 3a primary (G1 to G8) | 380 | 88 | 42 / 40 / 46 / 252 | 47.7% [37.6, 58.0] | 15.4% (298) [11.8, 20.0] | 51.2% (82) [40.6, 61.7] | 50 |
| A | 3-number | 380 | 33 | 33 / 49 / 0 / 298 | 100.0% [89.6, 100.0] | 0.0% (298) [0.0, 1.3] | 40.2% (82) [30.3, 51.1] | 0 |
| A | 3-category | 380 | 57 | 11 / 71 / 46 / 252 | 19.3% [11.1, 31.3] | 15.4% (298) [11.8, 20.0] | 13.4% (82) [7.7, 22.4] | 50 |
| B | 1 number accuracy | 380 | 1 | 1 / 81 / 0 / 298 | 100.0% [20.7, 100.0] | 0.0% (298) [0.0, 1.3] | 1.2% (82) [0.2, 6.6] | 0 |
| B | 2 category accuracy (certain labels) | 111 | 6 | 4 / 22 / 2 / 83 | 66.7% [30.0, 90.3] | 2.4% (85) [0.6, 8.2] | 15.4% (26) [6.1, 33.5] | 4 |
| B | 3a primary (G1 to G8) | 380 | 68 | 22 / 60 / 46 / 252 | 32.4% [22.4, 44.2] | 15.4% (298) [11.8, 20.0] | 26.8% (82) [18.4, 37.3] | 50 |
| B | 3-number | 380 | 10 | 10 / 72 / 0 / 298 | 100.0% [72.2, 100.0] | 0.0% (298) [0.0, 1.3] | 12.2% (82) [6.8, 21.0] | 0 |
| B | 3-category | 380 | 60 | 14 / 68 / 46 / 252 | 23.3% [14.4, 35.4] | 15.4% (298) [11.8, 20.0] | 17.1% (82) [10.5, 26.6] | 50 |

Sent share for every cloud row: 82 / 380 (21.6%); sent at the number stage 54 (14.2%), at the category stage 4 (1.1%)
[VS §10.2]. Local and hybrid rows: [VS §10.2].

Matrix 1 and 3-number for the comparison setups [VS §10.2]: local A 41 and 50 positives, hybrid A 38 and 47
positives, FN 0 in each; FOR 0.0% (n 132, upper bound 2.8%; n 188, upper bound 2.0%).

### A.6 Development split, three matrices (D3) [VS §10.1; T52]

| Matrix | Claims | Positives | TP / FP / FN / TN | Recall [95%] | FOR (n) [95%] | Silent misreads |
|---|---|---|---|---|---|---|
| 1 number accuracy | 82 | 0 | 0 / 29 / 0 / 53 | N/A | 0.0% (53) [0.0, 6.8] | 0 |
| 2 category accuracy (certain labels) | 61 | 8 | 0 / 19 / 8 / 34 | 0.0% [0.0, 32.4] | 19.0% (42) [10.0, 33.3] | 8 |
| 3a primary (G1 to G8) | 101 | 44 | 30 / 14 / 14 / 43 | 68.2% [53.4, 80.0] | 24.6% (57) [15.2, 37.1] | 14 |
| 3-number | 101 | 27 | 23 / 21 / 4 / 53 | 85.2% [67.5, 94.1] | 7.0% (57) [2.8, 16.7] | 4 |
| 3-category | 101 | 22 | 12 / 32 / 10 / 47 | 54.5% [34.7, 73.1] | 17.5% (57) [9.8, 29.4] | 10 |

### A.7 Label alignment, other group-variants, 3a [LA; TC]

| Group, variant | Reference | 3a: positives / TP FP FN TN | 3a recall [95%] | 3a FOR (n) [95%] | 3a precision (n) | Silent misreads | Sent share |
|---|---|---|---|---|---|---|---|
| cloud B | original | 68 / 22 60 46 252 | 32.4% [22.4, 44.2] | 15.4% (298) [11.8, 20.0] | 26.8% (82) | 50 | 21.6% |
| cloud B | old-table relabel | 57 / 14 68 43 255 | 24.6% [15.2, 37.1] | 14.4% (298) [10.9, 18.9] | 17.1% (82) | 43 | 21.6% |
| cloud B | aligned relabel | 14 / 14 68 0 298 | 100.0% [78.5, 100.0] | 0.0% (298) [0.0, 1.3] | 17.1% (82) | 0 | 21.6% |
| local A | original | 240 / 211 37 29 103 | 87.9% [83.2, 91.5] | 22.0% (132) [15.8, 29.8] | 85.1% (248) | 30 | 65.3% |
| local A | old-table relabel | 233 / 200 48 33 99 | 85.8% [80.8, 89.7] | 25.0% (132) [18.4, 33.0] | 80.6% (248) | 33 | 65.3% |
| local A | aligned relabel | 190 / 190 58 0 132 | 100.0% [98.0, 100.0] | 0.0% (132) [0.0, 2.8] | 76.6% (248) | 0 | 65.3% |
| hybrid A | original | 217 / 175 17 42 146 | 80.6% [74.9, 85.4] | 22.3% (188) [17.0, 28.8] | 91.1% (192) | 45 | 50.5% |
| hybrid A | old-table relabel | 210 / 167 25 43 145 | 79.5% [73.6, 84.4] | 22.9% (188) [17.4, 29.4] | 87.0% (192) | 43 | 50.5% |
| hybrid A | aligned relabel | 167 / 167 25 0 188 | 100.0% [97.8, 100.0] | 0.0% (188) [0.0, 2.0] | 87.0% (192) | 0 | 50.5% |

Local B and hybrid B equal local A and hybrid A on every 3a cell [LA]. In the local and hybrid groups 114 and 107 of
the 3a positives come only from the `PENDING` category condition under all three references; that is why their aligned
3a still has 190 and 167 positives [LA].

### A.8 Label alignment, development split (D3, 101 claims) [LA, "Dev split"]

| Matrix | Original | Old-table relabel | Aligned relabel |
|---|---|---|---|
| 1 number accuracy: claims / positives / TP FP FN TN | 82 / 0 / 0 29 0 53 | same | same |
| 2 per-amount category agreement | 61 / 69 (88.4%) | 83 / 86 (96.5%) | 86 / 86 (100.0%) |
| 3a: positives / TP FP FN TN | 44 / 30 14 14 43 | 38 / 29 15 9 48 | 33 / 29 15 4 53 |
| 3a recall [95%] | 68.2% [53.4, 80.0] | 76.3% [60.8, 87.0] | 87.9% [72.7, 95.2] |
| 3a FOR (n 57) [95%] | 24.6% [15.2, 37.1] | 15.8% [8.5, 27.4] | 7.0% [2.8, 16.7] |
| 3a silent misreads | 14 | 9 | 4 |
| 3-number: positives / TP FP FN TN / recall | 27 / 23 21 4 53 / 85.2% | same | same |
| 3-category recall [95%] | 54.5% [34.7, 73.1] | 64.3% [38.8, 83.7] | 100.0% [70.1, 100.0] |

Category changes on development (121 counted amounts in 82 claims): human to old-table relabel 14 amounts in 11
claims; old-table relabel to aligned relabel 6 amounts in 6 claims, one of them Accessorial to Other [LA].

### A.9 Post-test fix on the development split (task 53) [T53]

| | Before | R-a | R-b | R-a + R-b |
|---|---|---|---|---|
| 3-category recall (22 positives) [95%] | 54.5% [34.7, 73.1] | 77.3% [56.6, 89.9] | 81.8% [61.5, 92.7] | 90.9% [72.2, 97.5] |
| 3-category FN / FOR | 10 / 17.5% | 5 / 14.3% | 4 / 8.7% | 2 / 6.9% |
| Primary (G1 to G8) recall (44 positives) | 68.2% | 84.1% | 88.6% | 95.5% |
| Primary FOR / precision | 24.6% / 68.2% | 20.0% / 56.1% | 10.9% / 70.9% | 6.9% / 58.3% |
| Silent misreads | 14 | 7 | 5 | 2 |
| Category errors on certain labels sent (8 positives) | 0 of 8 | 5 of 8 | 6 of 8 | 8 of 8 |
| Claims sent (101) | 44 (43.6%) | 66 (65.3%) | 55 (54.5%) | 72 (71.3%) |
| Claims sent, full development split (908) | 225 (24.8%) | 340 (37.4%) | 284 (31.3%) | 388 (42.7%) |
| Sent at the number stage (908) | 158 | 158 | 158 | 158 |
| Sent at the category stage (908) | 23 (2.5%) | 161 (17.7%) | 89 (9.8%) | 212 (23.3%) |
