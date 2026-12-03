# Label alignment: the annotation word table aligned to the frozen code table (post-test analysis)

**Status:** done. The rule, the packs and the dev comparison were completed in task 54 (Codex's dev relabels returned
on 2026-12-01); the test-split recomputation was run by the project owner on 2026-12-01 at 18:12 and its counts are
added here (task 55). The raw output holds counts only and is kept as `docs/eval/t54_test_counts.md`.

## Summary (test split, how to report it)

- **Pre-registered result, stated as it stands.** The pre-registered primary metric (matrix 3a, Sonnet group,
  variant A) is 47.7% recall. It mostly reflects an unstable reference: when the same annotator relabelled the
  category with the same word table, 43 of the 170 counted amounts outside `PENDING` changed category. It is not the
  main message, and it belongs in the summary, not only in an appendix.
- **Main message, in two sentences.**
  - The number stage has no misses under any of the three references: FOR 0% in every group (Sonnet group n 298,
    upper bound 1.3%).
  - The category stage has no misses under the standard aligned to our frozen code table. That part is built by the
    rule: it shows that the system applies our code table; whether the code table itself is right needs the client to
    confirm.
- **Validity, stage by stage.** The number-stage validation does not depend on the alignment. The category stage
  does, and it is not robust within the current scope.
- **Why.** The annotation processes of the dev and test splits differed: the dev labels were corrected one by one
  against the code table during development, and the dev human annotator had a 25-word glossary, while the test
  annotator had no category word table. This is a difference between two processes, not an error in the dev setup.
- **Cost.** Under the aligned standard, the Sonnet group's precision is 41.5% and 21.6% of claims are sent for
  review.

## Why

On the held-out test split, almost every miss of the primary routing matrix was a claim the reference labelled
`OTHER` while the system, without a flag, gave a specific charge category: Sonnet group variant A 44 claims, local 29,
hybrid 42 (task 52, Boundary rows). The two sides follow two of the project's own documents, and those documents define
the same charge words differently:

- the system classifies with its frozen code table: the phrasings of `config/taxonomy.yaml`, with `config/charge_map.yaml`;
- the external annotator (Codex) followed the word table of the annotator instructions. A charge word the table did not
  name was judged from the short category meanings in `codes.md`, and labelled `OTHER` when none fitted.

## The rule (committed `ef04b64`, 2026-12-01 17:46 −0500, before any relabel pack was generated)

The category words of the annotator's word table are those of the code table as of the tag `final-frozen`: every
phrasing of every code enters the table, with the category the system outputs for that code.

- **Which category.** It is the code's taxonomy category, the value the scoring compares with the reference, and a
  value the annotator may write. `charge_map.yaml` only has to cover every code; its client names are listed for the
  record and do not change the category.
- **Size.** 63 phrasings in 36 codes and 8 categories, including the four spellings of purchased transportation
  (`PENDING`).
- **Conflicts with the old table: 0.** Every phrase that both the old instructions and the annotation guide's glossary
  name has the same category in the code table.
- **New coverage.** 45 code-table phrasings were named nowhere in the old table, for example `BOND CHARGES`,
  `SORTATION FEE`, `CONGESTION`, `HEAT CHARGE`, `RATED AS` and `MIN FEE`.
- **Generated, not hand-written.** `scratch/eval/t54_word_table.py` builds the table from `git show
  final-frozen:config/...`; the output is `docs/eval/aligned_word_table.en.md`.
- **Every other rule of the instructions is kept**, for example: purchased transportation is `PENDING`; an amount that
  covers two charges takes the first one named; `NO_CHARGE_NAMED`; `UNCLEAR`.

Only the category column is labelled again. `what` and `claim` are prefilled from the existing reference and may not
be changed. On the test split, a category the team's review corrected keeps the team's value.

## Design

| Reference | What it is |
|---|---|
| original | the reference used for the pre-registered result: on test, Codex's labels with the team's review corrections; on dev, the human annotation as written |
| old-table relabel | Codex labels the category again with the **old** word table: the noise baseline (Codex's own second-pass variation; on dev also human → Codex) |
| aligned relabel | Codex labels the category again with the **aligned** word table |

- **The two comparisons.** original → old-table relabel measures annotator noise. old-table relabel → aligned relabel
  measures the effect of the rule itself.
- **What is scored.** Five matrices, as defined in task 52: 1 number accuracy, 2 category accuracy on certain labels,
  3a primary, 3-number and 3-category. They are scored per group (Sonnet, local, hybrid) and per variant, with the
  step-8 classification carried over unchanged and never redone.
- **Packs.** The two packs differ only in the word-table block; this was checked with `diff`: 72 lines added and
  nothing else. Each pack holds the instructions, the original items, the codes and a template, and nothing of the
  earlier labels or of the system's output.

**The pre-registered result stands as reported. These results are a second standard, set after the test.**

## Dev split (task 51's D3: 101 claims, run t51devGoldSonnet-f587)

**Self-check.** With the original categories passed in as both relabels, the three columns are identical, and the
original column equals task 52's D3 exactly.

**Codex's two relabels passed the import checks.** Both have 198 rows. `what`, `claim` and `as_written` equal the
prefilled values in every cell, and every one of the 121 counted amounts has a valid category. SHA-256: old table
`a0e635b9…`, aligned `065b3baa…`.

### Category changes (121 counted amounts in 82 claims)

| Comparison | Amounts changed | Claims | Changes |
|---|---|---|---|
| original (human) → old-table relabel (Codex) | 14 | 11 | OTHER → ACCESSORIAL 4, OTHER → DRAYAGE 4, FUEL → RATE_CORRECTION 2, NO_CHARGE_NAMED → OTHER 2, NO_CHARGE_NAMED → RATE_CORRECTION 2 |
| old-table relabel → aligned relabel (the rule) | 6 | 6 | OTHER → ACCESSORIAL 3, ACCESSORIAL → OTHER 1, FUEL → RATE_CORRECTION 1, NO_CHARGE_NAMED → RATE_CORRECTION 1 |

### Five matrices side by side

The system side is the same in all three columns: 44 claims sent for review (43.6%).

| Matrix | original | old-table relabel | aligned relabel |
|---|---|---|---|
| 1 number accuracy: claims / positives / TP FP FN TN | 82 / 0 / 0 29 0 53 | 82 / 0 / 0 29 0 53 | 82 / 0 / 0 29 0 53 |
| 2 category accuracy (certain labels): claims / positives / TP FP FN TN | 61 / 8 / 0 19 8 34 | 64 / 3 / 1 22 2 39 | 66 / 0 / 0 22 0 44 |
| 2 per-amount category agreement | 61 / 69 (88.4%) | 83 / 86 (96.5%) | 86 / 86 (100.0%) |
| 3a primary: positives / TP FP FN TN | 44 / 30 14 14 43 | 38 / 29 15 9 48 | 33 / 29 15 4 53 |
| 3a recall [Wilson 95%] | 68.2% [53.4, 80.0] | 76.3% [60.8, 87.0] | 87.9% [72.7, 95.2] |
| 3a FOR (n 57) [95%] | 24.6% [15.2, 37.1] | 15.8% [8.5, 27.4] | 7.0% [2.8, 16.7] |
| 3a silent misreads | 14 | 9 | 4 |
| 3-number: positives / TP FP FN TN / recall | 27 / 23 21 4 53 / 85.2% | same | same |
| 3-category: positives / TP FP FN TN | 22 / 12 32 10 47 | 14 / 9 35 5 52 | 9 / 9 35 0 57 |
| 3-category recall [95%] | 54.5% [34.7, 73.1] | 64.3% [38.8, 83.7] | 100.0% [70.1, 100.0] |
| Boundary R2 (reference Other): claims / not sent / of them a specific category | 8 / 2 / 2 | 5 / 3 / 3 | 3 / 0 / 0 |

### What the counts show

1. **The number side is identical in all three columns**, as designed, since only the category was relabelled.
2. **No category-stage misses remain on dev under the aligned relabel.** The 4 remaining misses of the primary matrix
   are all at the number stage (3-number FN 4).
3. **About half of the drop comes from switching annotators, not from the rule.** The primary matrix's misses fall
   from 14 to 4: by 5 from human to Codex with the old table, and by 5 more from the rule. On dev the first step mixes
   two things that cannot be separated: disagreement between annotators and Codex's own variation. On the test split
   the original reference is Codex's own, so the same comparison there measures Codex's variation alone.
4. **The rule does not only turn Other into a specific category.** One of its six changes goes the other way
   (ACCESSORIAL → OTHER).
5. **Read the 100% with care.** The 3-category recall of 100% rests on 9 positives (95% interval 70.1% to 100%), and
   part of the agreement is built in: the system and the aligned reference follow the same code table. The result
   says the dev category misses were almost all a definitional mismatch between two documents. It does not show that
   the system classifies words outside the code table correctly.

## Test split (380 claims, three groups, run by the project owner on 2026-12-01 18:12)

The numbers below are taken from the counts-only output (`docs/eval/t54_test_counts.md`); the output folder was not
opened. Its first line is the post-test label: the word table was aligned after the test result was seen, and the
pre-registered result stands as reported.

**Checks.**

- SHA-256 of the returned files: aligned `46a6a9e3…`, old table `91ba2824…` (full values in the counts file).
- In all six rows (three groups × variants A and B) the original reference's 3a equals `final_tables.json`.
- Team review corrections of category (people first): 35 kept in each relabel; 0 differ from the old-table relabel,
  1 from the aligned relabel.
- Step 8 carried over: variants A and B are computed under both relabels. The two `REPORT_BOTH` groups (claim) and the
  money group carry over. The two category groups (`KEEP_REFERENCE`) do not carry over, which does not change the
  reference. The old-table relabel creates 1 new unclassified group (16 members), the aligned relabel none; new
  disagreements keep the reference value.

### Category changes (414 counted amounts, 170 of them outside `PENDING`, in 370 claims)

| Comparison | Amounts changed | Claims | Changes |
|---|---|---|---|
| original (Codex on the test day, with the team's corrections) → old-table relabel (noise baseline) | 43 | 43 | OTHER → ACCESSORIAL 21, RATE_CORRECTION → FUEL 16, NO_CHARGE_NAMED → RATE_CORRECTION 6 |
| old-table relabel → aligned relabel (the rule) | 43 | 43 | OTHER → ACCESSORIAL 27, FUEL → RATE_CORRECTION 16 |

### Sonnet group, variant A: three references side by side

The system side is the same in all three columns: 82 of 380 claims sent for review (21.6%).

| Matrix | original | old-table relabel | aligned relabel |
|---|---|---|---|
| 1 number accuracy: positives / TP FP FN TN | 24 / 24 58 0 298 | same | same |
| 1 FOR (n 298) [95%] | 0.0% [0.0, 1.3] | same | same |
| 2 category accuracy (certain labels): claims / positives / TP FP FN TN | 108 / 6 / 4 19 2 83 | 129 / 16 / 0 27 16 86 | 156 / 0 / 0 27 0 129 |
| 2 per-amount category agreement | 115 / 121 (95.0%) | 126 / 142 (88.7%) | 169 / 169 (100.0%) |
| 3a primary: positives / TP FP FN TN | 88 / 42 40 46 252 | 77 / 34 48 43 255 | 34 / 34 48 0 298 |
| 3a recall [Wilson 95%] | **47.7%** [37.6, 58.0] (pre-registered) | 44.2% [33.6, 55.3] | 100.0% [89.8, 100.0] |
| 3a FOR (n 298) [95%] | 15.4% [11.8, 20.0] | 14.4% [10.9, 18.9] | 0.0% [0.0, 1.3] |
| 3a precision (n 82) [95%] | 51.2% [40.6, 61.7] | 41.5% [31.4, 52.3] | 41.5% [31.4, 52.3] |
| 3a silent misreads | 50 | 43 | 0 |
| 3-number: positives / TP FP FN TN / recall | 33 / 33 49 0 298 / 100.0% | same | same |
| 3-category: positives / TP FP FN TN | 57 / 11 71 46 252 | 46 / 3 79 43 255 | 3 / 3 79 0 298 |
| 3-category recall [95%] | 19.3% [11.1, 31.3] | 6.5% [2.2, 17.5] | 100.0% [43.8, 100.0] |
| Boundary R2 (reference Other): claims / not sent | 48 / 44 | 27 / 27 | 0 / 0 |
| R1 (reference Unclear): claims | 0 | 0 | 0 |
| `PENDING` amounts | 244 | 244 | 244 |

### The other five group-variants

Variant B of the Sonnet group, and the local and hybrid groups. The sent share depends on the system only.

| Group · variant | Reference | 3a: positives / TP FP FN TN | 3a recall [95%] | 3a FOR (n) [95%] | 3a precision (n) | Silent misreads | Sent share |
|---|---|---|---|---|---|---|---|
| sonnet B | original | 68 / 22 60 46 252 | 32.4% [22.4, 44.2] | 15.4% (n 298) [11.8, 20.0] | 26.8% (n 82) | 50 | 82 / 380 (21.6%) |
| sonnet B | old-table relabel | 57 / 14 68 43 255 | 24.6% [15.2, 37.1] | 14.4% (n 298) [10.9, 18.9] | 17.1% (n 82) | 43 | 82 / 380 (21.6%) |
| sonnet B | aligned relabel | 14 / 14 68 0 298 | 100.0% [78.5, 100.0] | 0.0% (n 298) [0.0, 1.3] | 17.1% (n 82) | 0 | 82 / 380 (21.6%) |
| local A | original | 240 / 211 37 29 103 | 87.9% [83.2, 91.5] | 22.0% (n 132) [15.8, 29.8] | 85.1% (n 248) | 30 | 248 / 380 (65.3%) |
| local A | old-table relabel | 233 / 200 48 33 99 | 85.8% [80.8, 89.7] | 25.0% (n 132) [18.4, 33.0] | 80.6% (n 248) | 33 | 248 / 380 (65.3%) |
| local A | aligned relabel | 190 / 190 58 0 132 | 100.0% [98.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 76.6% (n 248) | 0 | 248 / 380 (65.3%) |
| local B | original | 240 / 211 37 29 103 | 87.9% [83.2, 91.5] | 22.0% (n 132) [15.8, 29.8] | 85.1% (n 248) | 30 | 248 / 380 (65.3%) |
| local B | old-table relabel | 233 / 200 48 33 99 | 85.8% [80.8, 89.7] | 25.0% (n 132) [18.4, 33.0] | 80.6% (n 248) | 33 | 248 / 380 (65.3%) |
| local B | aligned relabel | 190 / 190 58 0 132 | 100.0% [98.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 76.6% (n 248) | 0 | 248 / 380 (65.3%) |
| hybrid A | original | 217 / 175 17 42 146 | 80.6% [74.9, 85.4] | 22.3% (n 188) [17.0, 28.8] | 91.1% (n 192) | 45 | 192 / 380 (50.5%) |
| hybrid A | old-table relabel | 210 / 167 25 43 145 | 79.5% [73.6, 84.4] | 22.9% (n 188) [17.4, 29.4] | 87.0% (n 192) | 43 | 192 / 380 (50.5%) |
| hybrid A | aligned relabel | 167 / 167 25 0 188 | 100.0% [97.8, 100.0] | 0.0% (n 188) [0.0, 2.0] | 87.0% (n 192) | 0 | 192 / 380 (50.5%) |
| hybrid B | original | 217 / 175 17 42 146 | 80.6% [74.9, 85.4] | 22.3% (n 188) [17.0, 28.8] | 91.1% (n 192) | 45 | 192 / 380 (50.5%) |
| hybrid B | old-table relabel | 210 / 167 25 43 145 | 79.5% [73.6, 84.4] | 22.9% (n 188) [17.4, 29.4] | 87.0% (n 192) | 43 | 192 / 380 (50.5%) |
| hybrid B | aligned relabel | 167 / 167 25 0 188 | 100.0% [97.8, 100.0] | 0.0% (n 188) [0.0, 2.0] | 87.0% (n 192) | 0 | 192 / 380 (50.5%) |

| Group · variant | Reference | Matrix 1: positives / FN; FOR (n) | 3-number: positives / FN | 3-category: positives / FN; recall | Matrix 2: claims / positives / FN | Matrix 2 per-amount category agreement |
|---|---|---|---|---|---|---|
| sonnet B | original | 1 / 0; 0.0% (n 298) | 10 / 0 | 60 / 46; 23.3% | 111 / 6 / 2 | 118 / 124 (95.2%) |
| sonnet B | old-table relabel | 1 / 0; 0.0% (n 298) | 10 / 0 | 49 / 43; 12.2% | 132 / 16 / 16 | 129 / 145 (89.0%) |
| sonnet B | aligned relabel | 1 / 0; 0.0% (n 298) | 10 / 0 | 6 / 0; 100.0% | 159 / 0 / 0 | 172 / 172 (100.0%) |
| local A | original | 41 / 0; 0.0% (n 132) | 50 / 0 | 79 / 29; 63.3% | 93 / 24 / 0 | 81 / 106 (76.4%) |
| local A | old-table relabel | 41 / 0; 0.0% (n 132) | 50 / 0 | 72 / 33; 54.2% | 114 / 42 / 6 | 84 / 127 (66.1%) |
| local A | aligned relabel | 41 / 0; 0.0% (n 132) | 50 / 0 | 29 / 0; 100.0% | 141 / 26 / 0 | 127 / 154 (82.5%) |
| local B | original | 39 / 0; 0.0% (n 132) | 48 / 0 | 81 / 29; 64.2% | 95 / 23 / 0 | 84 / 108 (77.8%) |
| local B | old-table relabel | 39 / 0; 0.0% (n 132) | 48 / 0 | 74 / 33; 55.4% | 116 / 41 / 6 | 87 / 129 (67.4%) |
| local B | aligned relabel | 39 / 0; 0.0% (n 132) | 48 / 0 | 31 / 0; 100.0% | 143 / 25 / 0 | 130 / 156 (83.3%) |
| hybrid A | original | 38 / 0; 0.0% (n 188) | 47 / 0 | 65 / 42; 35.4% | 95 / 10 / 0 | 98 / 108 (90.7%) |
| hybrid A | old-table relabel | 38 / 0; 0.0% (n 188) | 47 / 0 | 58 / 43; 25.9% | 116 / 28 / 16 | 101 / 129 (78.3%) |
| hybrid A | aligned relabel | 38 / 0; 0.0% (n 188) | 47 / 0 | 15 / 0; 100.0% | 143 / 12 / 0 | 144 / 156 (92.3%) |
| hybrid B | original | 35 / 0; 0.0% (n 188) | 44 / 0 | 68 / 42; 38.2% | 98 / 10 / 0 | 101 / 111 (91.0%) |
| hybrid B | old-table relabel | 35 / 0; 0.0% (n 188) | 44 / 0 | 61 / 43; 29.5% | 119 / 28 / 16 | 104 / 132 (78.8%) |
| hybrid B | aligned relabel | 35 / 0; 0.0% (n 188) | 44 / 0 | 18 / 0; 100.0% | 146 / 12 / 0 | 147 / 159 (92.5%) |

- Matrix 1 and 3-number have FN 0 in all 18 rows. FOR upper bounds: Sonnet 1.3% (n 298), local 2.8% (n 132), hybrid
  2.0% (n 188).
- In every not-sent R2 claim the system gave a specific category (not Other, not No charge named). Boundary R2 by
  reference (claims / not sent): Sonnet 48 / 44, 27 / 27, 0 / 0; local 48 / 29, 27 / 27, 0 / 0; hybrid 48 / 42,
  27 / 27, 0 / 0. R1 is 0 throughout.
- The identity rows hold everywhere. In the local and hybrid groups 114 and 107 of the 3a positives come only from the
  `PENDING` category condition, under all three references; that is why their aligned 3a still has 190 and 167
  positives.

### How to read the test result

1. **The pre-registered 47.7%** is reported as it stands, with one sentence in the summary. It mostly reflects an
   unstable reference: the same annotator, with the same word table, changed the category of 43 of the 170 counted
   amounts outside `PENDING`. It is not the main message, and it is not left to an appendix.
2. **Main message.**
   - Number stage: no misses under any of the three references (matrix 1 and 3-number FN 0 in every group; FOR 0%,
     Sonnet group n 298, upper bound 1.3%).
   - Category stage: no misses under the standard aligned to our frozen code table (3-category FN 0, 3a FN 0). This
     part is constructed by the rule, since the system and the aligned reference follow the same code table. It shows
     the system applies our code table; whether the code table is right needs the client to confirm.
3. **Validity by stage.** The number-stage validation is unaffected by the alignment (the three columns agree cell by
   cell). The category stage is affected and is not robust within the current scope: the Sonnet group's 3-category
   recall is 19.3%, 6.5% and 100% under the three references.
4. **Cause: the annotation processes of the dev and test splits differed.** The dev labels were corrected one by one
   against the code table during development, and the dev human annotator had a 25-word glossary; the test annotator
   was given no category word table. The dev setup was not wrong; the two processes were different.
5. **How to improve.**
   - Clearer definitions: first ask the client to confirm the wordings that mattered on the test split.
   - Annotation by the client, with part of it labelled by two people, to measure their agreement first.
   - In operation, reviewer decisions update the code table and its examples (this is not model training); the
     decisions used for updates are kept apart from those used for evaluation.
   - In operation, "send it to a person when unsure", implemented by R-b in rules v1.12.
6. **Cost.** Under the aligned standard the Sonnet group (variant A) has 3a precision 41.5% (n 82) and sends 21.6% of
   claims (82 / 380) for review.
7. **Limits.** See below.

## Limits

- **Post-test standard.** The alignment was decided after the test result was seen, so it is not an independent test.
- **Codex's judgement.** The aligned relabel is still Codex's judgement: words outside the 63 phrasings are judged as
  before.
- **Number matrices.** Numbers (`what`, `claim`) are not relabelled, so the number matrices are expected to stay the
  same. Only the category matrices can move.
- **Small sample.** The dev split has 101 claims, and only 14 and 6 amounts changed category; every interval is wide.
- **No new classification.** New disagreements that the new reference creates are not classified (they keep the
  reference value).
- **Aligned relabel done once.** The aligned relabel was run once; how often it reproduces was not measured.
- **The noise baseline may be high.** Its instructions had one paragraph more than on the test day ("fill in the
  category only"), and the model Codex used this time was not recorded, so the noise estimate may be too high.
- **Dev and test disagree on the number stage.** Under the aligned standard the dev split still has 4 number-stage
  misses (3a FOR 7.0%, n 57, [2.8, 16.7]) and the test split has 0 (Sonnet group variant A, 3a FOR 0.0%, n 298,
  [0.0, 1.3]); the intervals do not overlap. The explanation that the dev split was sampled with quotas of hard cases
  has not been checked.
