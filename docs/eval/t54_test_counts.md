uv run python .worktrees/label-alignment/scratch/eval/t54_aligned_rescore.py test --work "$WORK" --reference "$WORK/import/reference_answers.csv" --groups "$WORK/groups" --corrections "$CODEX/corrections.csv" --aligned "$T54/val-aligned/answers.csv" --old-rerun "$T54/val-old/answers.csv" --group-run sonnet="$S1,$S2" --group-run local="$L1,$L2" --group-run hybrid="$H1,$H2"
post-test analysis: the annotation word table was aligned to the frozen code table after the test result was seen; the pre-registered result stands as reported

# Task 54: test split, three groups, three references

SHA-256 of the returned files: answers_aligned `46a6a9e3dcd28932822e1d05743402cd2a3c4bad3a26acc37187ee3cefd95bf4`, answers_old `91ba28241c622c5b145dbdf1c7eaffcd539bb983988f724599607a1aad7c56c8`

Team review corrections of category (people first): old-rerun: kept 35, differing from the relabel 0, aligned: kept 35, differing from the relabel 1

Step-8 groups carried over (members before / now / lost / gained; resolution):
- old-rerun: variant A computed, variant B computed; new disagreement groups not classified 1 (16 members)
  - G01: category, KEEP_REFERENCE: 48 / 27 / 21 / 0 (does not carry over)
  - G02: claim, REPORT_BOTH: 23 / 23 / 0 / 0
  - G03: claim, REPORT_BOTH: 22 / 22 / 0 / 0
  - G04: category, KEEP_REFERENCE: 6 / 0 / 6 / 0 (does not carry over)
  - G05: money, KEEP_REFERENCE: 1 / 1 / 0 / 0
- aligned: variant A computed, variant B computed; new disagreement groups not classified 0 (0 members)
  - G01: category, KEEP_REFERENCE: 48 / 0 / 48 / 0 (does not carry over)
  - G02: claim, REPORT_BOTH: 23 / 23 / 0 / 0
  - G03: claim, REPORT_BOTH: 22 / 22 / 0 / 0
  - G04: category, KEEP_REFERENCE: 6 / 0 / 6 / 0 (does not carry over)
  - G05: money, KEEP_REFERENCE: 1 / 1 / 0 / 0

Checks: sonnet A original 3a = final table True, sonnet B original 3a = final table True, local A original 3a = final table True, local B original 3a = final table True, hybrid A original 3a = final table True, hybrid B original 3a = final table True

## Category changes

- **original -> old-table relabel**: 43 of 414 counted amounts changed category, in 43 of 370 claims with counted amounts.
  - OTHER -> ACCESSORIAL: 21
  - RATE_CORRECTION -> FUEL: 16
  - NO_CHARGE_NAMED -> RATE_CORRECTION: 6
- **old-table relabel -> aligned relabel**: 43 of 414 counted amounts changed category, in 43 of 370 claims with counted amounts.
  - OTHER -> ACCESSORIAL: 27
  - FUEL -> RATE_CORRECTION: 16

## Five matrices, three references

| Row | Matrix | original: claims / pos / TP FP FN TN / recall / silent | old-rerun: claims / pos / TP FP FN TN / recall / silent | aligned: claims / pos / TP FP FN TN / recall / silent |
|---|---|---|---|---|
| sonnet A | 1 number | 380 / 24 / 24 58 0 298 / 100.0% / 0 | 380 / 24 / 24 58 0 298 / 100.0% / 0 | 380 / 24 / 24 58 0 298 / 100.0% / 0 |
| sonnet A | 2 category (certain) | 108 / 6 / 4 19 2 83 / 66.7% / 4 | 129 / 16 / 0 27 16 86 / 0.0% / 16 | 156 / 0 / 0 27 0 129 / N/A / 0 |
| sonnet A | 3a primary | 380 / 88 / 42 40 46 252 / 47.7% / 50 | 380 / 77 / 34 48 43 255 / 44.2% / 43 | 380 / 34 / 34 48 0 298 / 100.0% / 0 |
| sonnet A | 3-number | 380 / 33 / 33 49 0 298 / 100.0% / 0 | 380 / 33 / 33 49 0 298 / 100.0% / 0 | 380 / 33 / 33 49 0 298 / 100.0% / 0 |
| sonnet A | 3-category | 380 / 57 / 11 71 46 252 / 19.3% / 50 | 380 / 46 / 3 79 43 255 / 6.5% / 43 | 380 / 3 / 3 79 0 298 / 100.0% / 0 |
| sonnet B | 1 number | 380 / 1 / 1 81 0 298 / 100.0% / 0 | 380 / 1 / 1 81 0 298 / 100.0% / 0 | 380 / 1 / 1 81 0 298 / 100.0% / 0 |
| sonnet B | 2 category (certain) | 111 / 6 / 4 22 2 83 / 66.7% / 4 | 132 / 16 / 0 30 16 86 / 0.0% / 16 | 159 / 0 / 0 30 0 129 / N/A / 0 |
| sonnet B | 3a primary | 380 / 68 / 22 60 46 252 / 32.4% / 50 | 380 / 57 / 14 68 43 255 / 24.6% / 43 | 380 / 14 / 14 68 0 298 / 100.0% / 0 |
| sonnet B | 3-number | 380 / 10 / 10 72 0 298 / 100.0% / 0 | 380 / 10 / 10 72 0 298 / 100.0% / 0 | 380 / 10 / 10 72 0 298 / 100.0% / 0 |
| sonnet B | 3-category | 380 / 60 / 14 68 46 252 / 23.3% / 50 | 380 / 49 / 6 76 43 255 / 12.2% / 43 | 380 / 6 / 6 76 0 298 / 100.0% / 0 |
| local A | 1 number | 380 / 41 / 41 207 0 132 / 100.0% / 0 | 380 / 41 / 41 207 0 132 / 100.0% / 0 | 380 / 41 / 41 207 0 132 / 100.0% / 0 |
| local A | 2 category (certain) | 93 / 24 / 24 29 0 40 / 100.0% / 1 | 114 / 42 / 36 36 6 36 / 85.7% / 6 | 141 / 26 / 26 46 0 69 / 100.0% / 0 |
| local A | 3a primary | 380 / 240 / 211 37 29 103 / 87.9% / 30 | 380 / 233 / 200 48 33 99 / 85.8% / 33 | 380 / 190 / 190 58 0 132 / 100.0% / 0 |
| local A | 3-number | 380 / 50 / 50 198 0 132 / 100.0% / 0 | 380 / 50 / 50 198 0 132 / 100.0% / 0 | 380 / 50 / 50 198 0 132 / 100.0% / 0 |
| local A | 3-category | 380 / 79 / 50 198 29 103 / 63.3% / 30 | 380 / 72 / 39 209 33 99 / 54.2% / 33 | 380 / 29 / 29 219 0 132 / 100.0% / 0 |
| local B | 1 number | 380 / 39 / 39 209 0 132 / 100.0% / 0 | 380 / 39 / 39 209 0 132 / 100.0% / 0 | 380 / 39 / 39 209 0 132 / 100.0% / 0 |
| local B | 2 category (certain) | 95 / 23 / 23 32 0 40 / 100.0% / 1 | 116 / 41 / 35 39 6 36 / 85.4% / 6 | 143 / 25 / 25 49 0 69 / 100.0% / 0 |
| local B | 3a primary | 380 / 240 / 211 37 29 103 / 87.9% / 30 | 380 / 233 / 200 48 33 99 / 85.8% / 33 | 380 / 190 / 190 58 0 132 / 100.0% / 0 |
| local B | 3-number | 380 / 48 / 48 200 0 132 / 100.0% / 0 | 380 / 48 / 48 200 0 132 / 100.0% / 0 | 380 / 48 / 48 200 0 132 / 100.0% / 0 |
| local B | 3-category | 380 / 81 / 52 196 29 103 / 64.2% / 30 | 380 / 74 / 41 207 33 99 / 55.4% / 33 | 380 / 31 / 31 217 0 132 / 100.0% / 0 |
| hybrid A | 1 number | 380 / 38 / 38 154 0 188 / 100.0% / 0 | 380 / 38 / 38 154 0 188 / 100.0% / 0 | 380 / 38 / 38 154 0 188 / 100.0% / 0 |
| hybrid A | 2 category (certain) | 95 / 10 / 10 18 0 67 / 100.0% / 1 | 116 / 28 / 12 22 16 66 / 42.9% / 16 | 143 / 12 / 12 22 0 109 / 100.0% / 0 |
| hybrid A | 3a primary | 380 / 217 / 175 17 42 146 / 80.6% / 45 | 380 / 210 / 167 25 43 145 / 79.5% / 43 | 380 / 167 / 167 25 0 188 / 100.0% / 0 |
| hybrid A | 3-number | 380 / 47 / 47 145 0 188 / 100.0% / 0 | 380 / 47 / 47 145 0 188 / 100.0% / 0 | 380 / 47 / 47 145 0 188 / 100.0% / 0 |
| hybrid A | 3-category | 380 / 65 / 23 169 42 146 / 35.4% / 45 | 380 / 58 / 15 177 43 145 / 25.9% / 43 | 380 / 15 / 15 177 0 188 / 100.0% / 0 |
| hybrid B | 1 number | 380 / 35 / 35 157 0 188 / 100.0% / 0 | 380 / 35 / 35 157 0 188 / 100.0% / 0 | 380 / 35 / 35 157 0 188 / 100.0% / 0 |
| hybrid B | 2 category (certain) | 98 / 10 / 10 21 0 67 / 100.0% / 1 | 119 / 28 / 12 25 16 66 / 42.9% / 16 | 146 / 12 / 12 25 0 109 / 100.0% / 0 |
| hybrid B | 3a primary | 380 / 217 / 175 17 42 146 / 80.6% / 45 | 380 / 210 / 167 25 43 145 / 79.5% / 43 | 380 / 167 / 167 25 0 188 / 100.0% / 0 |
| hybrid B | 3-number | 380 / 44 / 44 148 0 188 / 100.0% / 0 | 380 / 44 / 44 148 0 188 / 100.0% / 0 | 380 / 44 / 44 148 0 188 / 100.0% / 0 |
| hybrid B | 3-category | 380 / 68 / 26 166 42 146 / 38.2% / 45 | 380 / 61 / 18 174 43 145 / 29.5% / 43 | 380 / 18 / 18 174 0 188 / 100.0% / 0 |

| Row | original: R2 claims / not sent / not sent with a specific category; PENDING amounts | old-rerun: R2 claims / not sent / not sent with a specific category; PENDING amounts | aligned: R2 claims / not sent / not sent with a specific category; PENDING amounts |
|---|---|---|---|
| sonnet A | 48 / 44 / 44; 244 | 27 / 27 / 27; 244 | 0 / 0 / 0; 244 |
| sonnet B | 48 / 44 / 44; 243 | 27 / 27 / 27; 243 | 0 / 0 / 0; 243 |
| local A | 48 / 29 / 29; 244 | 27 / 27 / 27; 244 | 0 / 0 / 0; 244 |
| local B | 48 / 29 / 29; 243 | 27 / 27 / 27; 243 | 0 / 0 / 0; 243 |
| hybrid A | 48 / 42 / 42; 244 | 27 / 27 / 27; 244 | 0 / 0 / 0; 244 |
| hybrid B | 48 / 42 / 42; 243 | 27 / 27 / 27; 243 | 0 / 0 / 0; 243 |

## Full tables (task 52 layout)

| Row | Matrix | Claims | Positives | TP / FP / FN / TN | Recall [Wilson 95%] | FOR (n) [95%] | Precision (n) [95%] | Silent misreads | Four cells: neg passed / neg sent / pos sent / pos passed | Sent share | Sent at number stage | Sent at category stage | Both stages | Stage not shown |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sonnet A · original | 1 number accuracy | 380 | 24 | 24 / 58 / 0 / 298 | 100.0% [86.2, 100.0] | 0.0% (n 298) [0.0, 1.3] | 29.3% (n 82) [20.5, 39.9] | 0 | 326 / 30 / 24 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · original | 2 category accuracy (certain labels) | 108 | 6 | 4 / 19 / 2 / 83 | 66.7% [30.0, 90.3] | 2.4% (n 85) [0.6, 8.2] | 17.4% (n 23) [7.0, 37.1] | 4 | 89 / 13 / 2 / 4 | 23 / 108 (21.3%) | 15 / 108 (13.9%) | 1 / 108 (0.9%) | 1 / 108 (0.9%) | 8 / 108 (7.4%) |
| sonnet A · original | 3a primary (G1-G8) | 380 | 88 | 42 / 40 / 46 / 252 | 47.7% [37.6, 58.0] | 15.4% (n 298) [11.8, 20.0] | 51.2% (n 82) [40.6, 61.7] | 50 | 276 / 16 / 38 / 50 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · original | 3-number | 380 | 33 | 33 / 49 / 0 / 298 | 100.0% [89.6, 100.0] | 0.0% (n 298) [0.0, 1.3] | 40.2% (n 82) [30.3, 51.1] | 0 | 326 / 21 / 33 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · original | 3-category | 380 | 57 | 11 / 71 / 46 / 252 | 19.3% [11.1, 31.3] | 15.4% (n 298) [11.8, 20.0] | 13.4% (n 82) [7.7, 22.4] | 50 | 276 / 47 / 7 / 50 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · old-rerun | 1 number accuracy | 380 | 24 | 24 / 58 / 0 / 298 | 100.0% [86.2, 100.0] | 0.0% (n 298) [0.0, 1.3] | 29.3% (n 82) [20.5, 39.9] | 0 | 326 / 30 / 24 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · old-rerun | 2 category accuracy (certain labels) | 129 | 16 | 0 / 27 / 16 / 86 | 0.0% [0.0, 19.4] | 15.7% (n 102) [9.9, 24.0] | 0.0% (n 27) [0.0, 12.5] | 16 | 96 / 17 / 0 / 16 | 27 / 129 (20.9%) | 17 / 129 (13.2%) | 1 / 129 (0.8%) | 1 / 129 (0.8%) | 10 / 129 (7.8%) |
| sonnet A · old-rerun | 3a primary (G1-G8) | 380 | 77 | 34 / 48 / 43 / 255 | 44.2% [33.6, 55.3] | 14.4% (n 298) [10.9, 18.9] | 41.5% (n 82) [31.4, 52.3] | 43 | 283 / 20 / 34 / 43 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · old-rerun | 3-number | 380 | 33 | 33 / 49 / 0 / 298 | 100.0% [89.6, 100.0] | 0.0% (n 298) [0.0, 1.3] | 40.2% (n 82) [30.3, 51.1] | 0 | 326 / 21 / 33 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · old-rerun | 3-category | 380 | 46 | 3 / 79 / 43 / 255 | 6.5% [2.2, 17.5] | 14.4% (n 298) [10.9, 18.9] | 3.7% (n 82) [1.3, 10.2] | 43 | 283 / 51 / 3 / 43 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · aligned | 1 number accuracy | 380 | 24 | 24 / 58 / 0 / 298 | 100.0% [86.2, 100.0] | 0.0% (n 298) [0.0, 1.3] | 29.3% (n 82) [20.5, 39.9] | 0 | 326 / 30 / 24 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · aligned | 2 category accuracy (certain labels) | 156 | 0 | 0 / 27 / 0 / 129 | N/A | 0.0% (n 129) [0.0, 2.9] | 0.0% (n 27) [0.0, 12.5] | 0 | 139 / 17 / 0 / 0 | 27 / 156 (17.3%) | 17 / 156 (10.9%) | 1 / 156 (0.6%) | 1 / 156 (0.6%) | 10 / 156 (6.4%) |
| sonnet A · aligned | 3a primary (G1-G8) | 380 | 34 | 34 / 48 / 0 / 298 | 100.0% [89.8, 100.0] | 0.0% (n 298) [0.0, 1.3] | 41.5% (n 82) [31.4, 52.3] | 0 | 326 / 20 / 34 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · aligned | 3-number | 380 | 33 | 33 / 49 / 0 / 298 | 100.0% [89.6, 100.0] | 0.0% (n 298) [0.0, 1.3] | 40.2% (n 82) [30.3, 51.1] | 0 | 326 / 21 / 33 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet A · aligned | 3-category | 380 | 3 | 3 / 79 / 0 / 298 | 100.0% [43.8, 100.0] | 0.0% (n 298) [0.0, 1.3] | 3.7% (n 82) [1.3, 10.2] | 0 | 326 / 51 / 3 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · original | 1 number accuracy | 380 | 1 | 1 / 81 / 0 / 298 | 100.0% [20.7, 100.0] | 0.0% (n 298) [0.0, 1.3] | 1.2% (n 82) [0.2, 6.6] | 0 | 326 / 53 / 1 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · original | 2 category accuracy (certain labels) | 111 | 6 | 4 / 22 / 2 / 83 | 66.7% [30.0, 90.3] | 2.4% (n 85) [0.6, 8.2] | 15.4% (n 26) [6.1, 33.5] | 4 | 89 / 16 / 2 / 4 | 26 / 111 (23.4%) | 18 / 111 (16.2%) | 4 / 111 (3.6%) | 4 / 111 (3.6%) | 8 / 111 (7.2%) |
| sonnet B · original | 3a primary (G1-G8) | 380 | 68 | 22 / 60 / 46 / 252 | 32.4% [22.4, 44.2] | 15.4% (n 298) [11.8, 20.0] | 26.8% (n 82) [18.4, 37.3] | 50 | 276 / 36 / 18 / 50 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · original | 3-number | 380 | 10 | 10 / 72 / 0 / 298 | 100.0% [72.2, 100.0] | 0.0% (n 298) [0.0, 1.3] | 12.2% (n 82) [6.8, 21.0] | 0 | 326 / 44 / 10 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · original | 3-category | 380 | 60 | 14 / 68 / 46 / 252 | 23.3% [14.4, 35.4] | 15.4% (n 298) [11.8, 20.0] | 17.1% (n 82) [10.5, 26.6] | 50 | 276 / 44 / 10 / 50 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · old-rerun | 1 number accuracy | 380 | 1 | 1 / 81 / 0 / 298 | 100.0% [20.7, 100.0] | 0.0% (n 298) [0.0, 1.3] | 1.2% (n 82) [0.2, 6.6] | 0 | 326 / 53 / 1 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · old-rerun | 2 category accuracy (certain labels) | 132 | 16 | 0 / 30 / 16 / 86 | 0.0% [0.0, 19.4] | 15.7% (n 102) [9.9, 24.0] | 0.0% (n 30) [0.0, 11.4] | 16 | 96 / 20 / 0 / 16 | 30 / 132 (22.7%) | 20 / 132 (15.2%) | 4 / 132 (3.0%) | 4 / 132 (3.0%) | 10 / 132 (7.6%) |
| sonnet B · old-rerun | 3a primary (G1-G8) | 380 | 57 | 14 / 68 / 43 / 255 | 24.6% [15.2, 37.1] | 14.4% (n 298) [10.9, 18.9] | 17.1% (n 82) [10.5, 26.6] | 43 | 283 / 40 / 14 / 43 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · old-rerun | 3-number | 380 | 10 | 10 / 72 / 0 / 298 | 100.0% [72.2, 100.0] | 0.0% (n 298) [0.0, 1.3] | 12.2% (n 82) [6.8, 21.0] | 0 | 326 / 44 / 10 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · old-rerun | 3-category | 380 | 49 | 6 / 76 / 43 / 255 | 12.2% [5.7, 24.2] | 14.4% (n 298) [10.9, 18.9] | 7.3% (n 82) [3.4, 15.1] | 43 | 283 / 48 / 6 / 43 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · aligned | 1 number accuracy | 380 | 1 | 1 / 81 / 0 / 298 | 100.0% [20.7, 100.0] | 0.0% (n 298) [0.0, 1.3] | 1.2% (n 82) [0.2, 6.6] | 0 | 326 / 53 / 1 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · aligned | 2 category accuracy (certain labels) | 159 | 0 | 0 / 30 / 0 / 129 | N/A | 0.0% (n 129) [0.0, 2.9] | 0.0% (n 30) [0.0, 11.4] | 0 | 139 / 20 / 0 / 0 | 30 / 159 (18.9%) | 20 / 159 (12.6%) | 4 / 159 (2.5%) | 4 / 159 (2.5%) | 10 / 159 (6.3%) |
| sonnet B · aligned | 3a primary (G1-G8) | 380 | 14 | 14 / 68 / 0 / 298 | 100.0% [78.5, 100.0] | 0.0% (n 298) [0.0, 1.3] | 17.1% (n 82) [10.5, 26.6] | 0 | 326 / 40 / 14 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · aligned | 3-number | 380 | 10 | 10 / 72 / 0 / 298 | 100.0% [72.2, 100.0] | 0.0% (n 298) [0.0, 1.3] | 12.2% (n 82) [6.8, 21.0] | 0 | 326 / 44 / 10 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| sonnet B · aligned | 3-category | 380 | 6 | 6 / 76 / 0 / 298 | 100.0% [61.0, 100.0] | 0.0% (n 298) [0.0, 1.3] | 7.3% (n 82) [3.4, 15.1] | 0 | 326 / 48 / 6 / 0 | 82 / 380 (21.6%) | 54 / 380 (14.2%) | 4 / 380 (1.1%) | 4 / 380 (1.1%) | 28 / 380 (7.4%) |
| local A · original | 1 number accuracy | 380 | 41 | 41 / 207 / 0 / 132 | 100.0% [91.4, 100.0] | 0.0% (n 132) [0.0, 2.8] | 16.5% (n 248) [12.4, 21.7] | 0 | 148 / 191 / 41 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · original | 2 category accuracy (certain labels) | 93 | 24 | 24 / 29 / 0 / 40 | 100.0% [86.2, 100.0] | 0.0% (n 40) [0.0, 8.8] | 45.3% (n 53) [32.7, 58.5] | 1 | 45 / 24 / 23 / 1 | 53 / 93 (57.0%) | 41 / 93 (44.1%) | 22 / 93 (23.7%) | 16 / 93 (17.2%) | 6 / 93 (6.5%) |
| local A · original | 3a primary (G1-G8) | 380 | 240 | 211 / 37 / 29 / 103 | 87.9% [83.2, 91.5] | 22.0% (n 132) [15.8, 29.8] | 85.1% (n 248) [80.1, 89.0] | 30 | 118 / 22 / 210 / 30 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · original | 3-number | 380 | 50 | 50 / 198 / 0 / 132 | 100.0% [92.9, 100.0] | 0.0% (n 132) [0.0, 2.8] | 20.2% (n 248) [15.6, 25.6] | 0 | 148 / 182 / 50 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · original | 3-category | 380 | 79 | 50 / 198 / 29 / 103 | 63.3% [52.3, 73.1] | 22.0% (n 132) [15.8, 29.8] | 20.2% (n 248) [15.6, 25.6] | 30 | 118 / 183 / 49 / 30 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · old-rerun | 1 number accuracy | 380 | 41 | 41 / 207 / 0 / 132 | 100.0% [91.4, 100.0] | 0.0% (n 132) [0.0, 2.8] | 16.5% (n 248) [12.4, 21.7] | 0 | 148 / 191 / 41 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · old-rerun | 2 category accuracy (certain labels) | 114 | 42 | 36 / 36 / 6 / 36 | 85.7% [72.2, 93.3] | 14.3% (n 42) [6.7, 27.8] | 50.0% (n 72) [38.7, 61.3] | 6 | 42 / 30 / 36 / 6 | 72 / 114 (63.2%) | 60 / 114 (52.6%) | 24 / 114 (21.1%) | 18 / 114 (15.8%) | 6 / 114 (5.3%) |
| local A · old-rerun | 3a primary (G1-G8) | 380 | 233 | 200 / 48 / 33 / 99 | 85.8% [80.8, 89.7] | 25.0% (n 132) [18.4, 33.0] | 80.6% (n 248) [75.3, 85.1] | 33 | 115 / 32 / 200 / 33 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · old-rerun | 3-number | 380 | 50 | 50 / 198 / 0 / 132 | 100.0% [92.9, 100.0] | 0.0% (n 132) [0.0, 2.8] | 20.2% (n 248) [15.6, 25.6] | 0 | 148 / 182 / 50 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · old-rerun | 3-category | 380 | 72 | 39 / 209 / 33 / 99 | 54.2% [42.7, 65.2] | 25.0% (n 132) [18.4, 33.0] | 15.7% (n 248) [11.7, 20.8] | 33 | 115 / 193 / 39 / 33 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · aligned | 1 number accuracy | 380 | 41 | 41 / 207 / 0 / 132 | 100.0% [91.4, 100.0] | 0.0% (n 132) [0.0, 2.8] | 16.5% (n 248) [12.4, 21.7] | 0 | 148 / 191 / 41 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · aligned | 2 category accuracy (certain labels) | 141 | 26 | 26 / 46 / 0 / 69 | 100.0% [87.1, 100.0] | 0.0% (n 69) [0.0, 5.3] | 36.1% (n 72) [26.0, 47.6] | 0 | 75 / 40 / 26 / 0 | 72 / 141 (51.1%) | 60 / 141 (42.6%) | 24 / 141 (17.0%) | 18 / 141 (12.8%) | 6 / 141 (4.3%) |
| local A · aligned | 3a primary (G1-G8) | 380 | 190 | 190 / 58 / 0 / 132 | 100.0% [98.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 76.6% (n 248) [71.0, 81.5] | 0 | 148 / 42 / 190 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · aligned | 3-number | 380 | 50 | 50 / 198 / 0 / 132 | 100.0% [92.9, 100.0] | 0.0% (n 132) [0.0, 2.8] | 20.2% (n 248) [15.6, 25.6] | 0 | 148 / 182 / 50 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local A · aligned | 3-category | 380 | 29 | 29 / 219 / 0 / 132 | 100.0% [88.3, 100.0] | 0.0% (n 132) [0.0, 2.8] | 11.7% (n 248) [8.3, 16.3] | 0 | 148 / 203 / 29 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · original | 1 number accuracy | 380 | 39 | 39 / 209 / 0 / 132 | 100.0% [91.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 15.7% (n 248) [11.7, 20.8] | 0 | 148 / 193 / 39 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · original | 2 category accuracy (certain labels) | 95 | 23 | 23 / 32 / 0 / 40 | 100.0% [85.7, 100.0] | 0.0% (n 40) [0.0, 8.8] | 41.8% (n 55) [29.7, 55.0] | 1 | 45 / 27 / 22 / 1 | 55 / 95 (57.9%) | 43 / 95 (45.3%) | 24 / 95 (25.3%) | 18 / 95 (18.9%) | 6 / 95 (6.3%) |
| local B · original | 3a primary (G1-G8) | 380 | 240 | 211 / 37 / 29 / 103 | 87.9% [83.2, 91.5] | 22.0% (n 132) [15.8, 29.8] | 85.1% (n 248) [80.1, 89.0] | 30 | 118 / 22 / 210 / 30 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · original | 3-number | 380 | 48 | 48 / 200 / 0 / 132 | 100.0% [92.6, 100.0] | 0.0% (n 132) [0.0, 2.8] | 19.4% (n 248) [14.9, 24.7] | 0 | 148 / 184 / 48 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · original | 3-category | 380 | 81 | 52 / 196 / 29 / 103 | 64.2% [53.3, 73.8] | 22.0% (n 132) [15.8, 29.8] | 21.0% (n 248) [16.4, 26.5] | 30 | 118 / 181 / 51 / 30 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · old-rerun | 1 number accuracy | 380 | 39 | 39 / 209 / 0 / 132 | 100.0% [91.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 15.7% (n 248) [11.7, 20.8] | 0 | 148 / 193 / 39 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · old-rerun | 2 category accuracy (certain labels) | 116 | 41 | 35 / 39 / 6 / 36 | 85.4% [71.6, 93.1] | 14.3% (n 42) [6.7, 27.8] | 47.3% (n 74) [36.3, 58.5] | 6 | 42 / 33 / 35 / 6 | 74 / 116 (63.8%) | 62 / 116 (53.4%) | 26 / 116 (22.4%) | 20 / 116 (17.2%) | 6 / 116 (5.2%) |
| local B · old-rerun | 3a primary (G1-G8) | 380 | 233 | 200 / 48 / 33 / 99 | 85.8% [80.8, 89.7] | 25.0% (n 132) [18.4, 33.0] | 80.6% (n 248) [75.3, 85.1] | 33 | 115 / 32 / 200 / 33 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · old-rerun | 3-number | 380 | 48 | 48 / 200 / 0 / 132 | 100.0% [92.6, 100.0] | 0.0% (n 132) [0.0, 2.8] | 19.4% (n 248) [14.9, 24.7] | 0 | 148 / 184 / 48 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · old-rerun | 3-category | 380 | 74 | 41 / 207 / 33 / 99 | 55.4% [44.1, 66.2] | 25.0% (n 132) [18.4, 33.0] | 16.5% (n 248) [12.4, 21.7] | 33 | 115 / 191 / 41 / 33 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · aligned | 1 number accuracy | 380 | 39 | 39 / 209 / 0 / 132 | 100.0% [91.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 15.7% (n 248) [11.7, 20.8] | 0 | 148 / 193 / 39 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · aligned | 2 category accuracy (certain labels) | 143 | 25 | 25 / 49 / 0 / 69 | 100.0% [86.7, 100.0] | 0.0% (n 69) [0.0, 5.3] | 33.8% (n 74) [24.0, 45.1] | 0 | 75 / 43 / 25 / 0 | 74 / 143 (51.7%) | 62 / 143 (43.4%) | 26 / 143 (18.2%) | 20 / 143 (14.0%) | 6 / 143 (4.2%) |
| local B · aligned | 3a primary (G1-G8) | 380 | 190 | 190 / 58 / 0 / 132 | 100.0% [98.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 76.6% (n 248) [71.0, 81.5] | 0 | 148 / 42 / 190 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · aligned | 3-number | 380 | 48 | 48 / 200 / 0 / 132 | 100.0% [92.6, 100.0] | 0.0% (n 132) [0.0, 2.8] | 19.4% (n 248) [14.9, 24.7] | 0 | 148 / 184 / 48 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| local B · aligned | 3-category | 380 | 31 | 31 / 217 / 0 / 132 | 100.0% [89.0, 100.0] | 0.0% (n 132) [0.0, 2.8] | 12.5% (n 248) [8.9, 17.2] | 0 | 148 / 201 / 31 / 0 | 248 / 380 (65.3%) | 115 / 380 (30.3%) | 160 / 380 (42.1%) | 43 / 380 (11.3%) | 16 / 380 (4.2%) |
| hybrid A · original | 1 number accuracy | 380 | 38 | 38 / 154 / 0 / 188 | 100.0% [90.8, 100.0] | 0.0% (n 188) [0.0, 2.0] | 19.8% (n 192) [14.8, 26.0] | 0 | 200 / 142 / 38 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · original | 2 category accuracy (certain labels) | 95 | 10 | 10 / 18 / 0 / 67 | 100.0% [72.2, 100.0] | 0.0% (n 67) [0.0, 5.4] | 35.7% (n 28) [20.7, 54.2] | 1 | 70 / 15 / 9 / 1 | 28 / 95 (29.5%) | 15 / 95 (15.8%) | 14 / 95 (14.7%) | 5 / 95 (5.3%) | 4 / 95 (4.2%) |
| hybrid A · original | 3a primary (G1-G8) | 380 | 217 | 175 / 17 / 42 / 146 | 80.6% [74.9, 85.4] | 22.3% (n 188) [17.0, 28.8] | 91.1% (n 192) [86.3, 94.4] | 45 | 155 / 8 / 172 / 45 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · original | 3-number | 380 | 47 | 47 / 145 / 0 / 188 | 100.0% [92.4, 100.0] | 0.0% (n 188) [0.0, 2.0] | 24.5% (n 192) [18.9, 31.0] | 0 | 200 / 133 / 47 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · original | 3-category | 380 | 65 | 23 / 169 / 42 / 146 | 35.4% [24.9, 47.5] | 22.3% (n 188) [17.0, 28.8] | 12.0% (n 192) [8.1, 17.3] | 45 | 155 / 160 / 20 / 45 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · old-rerun | 1 number accuracy | 380 | 38 | 38 / 154 / 0 / 188 | 100.0% [90.8, 100.0] | 0.0% (n 188) [0.0, 2.0] | 19.8% (n 192) [14.8, 26.0] | 0 | 200 / 142 / 38 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · old-rerun | 2 category accuracy (certain labels) | 116 | 28 | 12 / 22 / 16 / 66 | 42.9% [26.5, 60.9] | 19.5% (n 82) [12.4, 29.4] | 35.3% (n 34) [21.5, 52.1] | 16 | 72 / 16 / 12 / 16 | 34 / 116 (29.3%) | 19 / 116 (16.4%) | 14 / 116 (12.1%) | 5 / 116 (4.3%) | 6 / 116 (5.2%) |
| hybrid A · old-rerun | 3a primary (G1-G8) | 380 | 210 | 167 / 25 / 43 / 145 | 79.5% [73.6, 84.4] | 22.9% (n 188) [17.4, 29.4] | 87.0% (n 192) [81.5, 91.0] | 43 | 157 / 13 / 167 / 43 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · old-rerun | 3-number | 380 | 47 | 47 / 145 / 0 / 188 | 100.0% [92.4, 100.0] | 0.0% (n 188) [0.0, 2.0] | 24.5% (n 192) [18.9, 31.0] | 0 | 200 / 133 / 47 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · old-rerun | 3-category | 380 | 58 | 15 / 177 / 43 / 145 | 25.9% [16.3, 38.4] | 22.9% (n 188) [17.4, 29.4] | 7.8% (n 192) [4.8, 12.5] | 43 | 157 / 165 / 15 / 43 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · aligned | 1 number accuracy | 380 | 38 | 38 / 154 / 0 / 188 | 100.0% [90.8, 100.0] | 0.0% (n 188) [0.0, 2.0] | 19.8% (n 192) [14.8, 26.0] | 0 | 200 / 142 / 38 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · aligned | 2 category accuracy (certain labels) | 143 | 12 | 12 / 22 / 0 / 109 | 100.0% [75.7, 100.0] | 0.0% (n 109) [0.0, 3.4] | 35.3% (n 34) [21.5, 52.1] | 0 | 115 / 16 / 12 / 0 | 34 / 143 (23.8%) | 19 / 143 (13.3%) | 14 / 143 (9.8%) | 5 / 143 (3.5%) | 6 / 143 (4.2%) |
| hybrid A · aligned | 3a primary (G1-G8) | 380 | 167 | 167 / 25 / 0 / 188 | 100.0% [97.8, 100.0] | 0.0% (n 188) [0.0, 2.0] | 87.0% (n 192) [81.5, 91.0] | 0 | 200 / 13 / 167 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · aligned | 3-number | 380 | 47 | 47 / 145 / 0 / 188 | 100.0% [92.4, 100.0] | 0.0% (n 188) [0.0, 2.0] | 24.5% (n 192) [18.9, 31.0] | 0 | 200 / 133 / 47 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid A · aligned | 3-category | 380 | 15 | 15 / 177 / 0 / 188 | 100.0% [79.6, 100.0] | 0.0% (n 188) [0.0, 2.0] | 7.8% (n 192) [4.8, 12.5] | 0 | 200 / 165 / 15 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · original | 1 number accuracy | 380 | 35 | 35 / 157 / 0 / 188 | 100.0% [90.1, 100.0] | 0.0% (n 188) [0.0, 2.0] | 18.2% (n 192) [13.4, 24.3] | 0 | 200 / 145 / 35 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · original | 2 category accuracy (certain labels) | 98 | 10 | 10 / 21 / 0 / 67 | 100.0% [72.2, 100.0] | 0.0% (n 67) [0.0, 5.4] | 32.3% (n 31) [18.6, 49.9] | 1 | 70 / 18 / 9 / 1 | 31 / 98 (31.6%) | 18 / 98 (18.4%) | 17 / 98 (17.3%) | 8 / 98 (8.2%) | 4 / 98 (4.1%) |
| hybrid B · original | 3a primary (G1-G8) | 380 | 217 | 175 / 17 / 42 / 146 | 80.6% [74.9, 85.4] | 22.3% (n 188) [17.0, 28.8] | 91.1% (n 192) [86.3, 94.4] | 45 | 155 / 8 / 172 / 45 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · original | 3-number | 380 | 44 | 44 / 148 / 0 / 188 | 100.0% [92.0, 100.0] | 0.0% (n 188) [0.0, 2.0] | 22.9% (n 192) [17.5, 29.4] | 0 | 200 / 136 / 44 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · original | 3-category | 380 | 68 | 26 / 166 / 42 / 146 | 38.2% [27.6, 50.1] | 22.3% (n 188) [17.0, 28.8] | 13.5% (n 192) [9.4, 19.1] | 45 | 155 / 157 / 23 / 45 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · old-rerun | 1 number accuracy | 380 | 35 | 35 / 157 / 0 / 188 | 100.0% [90.1, 100.0] | 0.0% (n 188) [0.0, 2.0] | 18.2% (n 192) [13.4, 24.3] | 0 | 200 / 145 / 35 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · old-rerun | 2 category accuracy (certain labels) | 119 | 28 | 12 / 25 / 16 / 66 | 42.9% [26.5, 60.9] | 19.5% (n 82) [12.4, 29.4] | 32.4% (n 37) [19.6, 48.5] | 16 | 72 / 19 / 12 / 16 | 37 / 119 (31.1%) | 22 / 119 (18.5%) | 17 / 119 (14.3%) | 8 / 119 (6.7%) | 6 / 119 (5.0%) |
| hybrid B · old-rerun | 3a primary (G1-G8) | 380 | 210 | 167 / 25 / 43 / 145 | 79.5% [73.6, 84.4] | 22.9% (n 188) [17.4, 29.4] | 87.0% (n 192) [81.5, 91.0] | 43 | 157 / 13 / 167 / 43 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · old-rerun | 3-number | 380 | 44 | 44 / 148 / 0 / 188 | 100.0% [92.0, 100.0] | 0.0% (n 188) [0.0, 2.0] | 22.9% (n 192) [17.5, 29.4] | 0 | 200 / 136 / 44 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · old-rerun | 3-category | 380 | 61 | 18 / 174 / 43 / 145 | 29.5% [19.6, 41.9] | 22.9% (n 188) [17.4, 29.4] | 9.4% (n 192) [6.0, 14.3] | 43 | 157 / 162 / 18 / 43 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · aligned | 1 number accuracy | 380 | 35 | 35 / 157 / 0 / 188 | 100.0% [90.1, 100.0] | 0.0% (n 188) [0.0, 2.0] | 18.2% (n 192) [13.4, 24.3] | 0 | 200 / 145 / 35 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · aligned | 2 category accuracy (certain labels) | 146 | 12 | 12 / 25 / 0 / 109 | 100.0% [75.7, 100.0] | 0.0% (n 109) [0.0, 3.4] | 32.4% (n 37) [19.6, 48.5] | 0 | 115 / 19 / 12 / 0 | 37 / 146 (25.3%) | 22 / 146 (15.1%) | 17 / 146 (11.6%) | 8 / 146 (5.5%) | 6 / 146 (4.1%) |
| hybrid B · aligned | 3a primary (G1-G8) | 380 | 167 | 167 / 25 / 0 / 188 | 100.0% [97.8, 100.0] | 0.0% (n 188) [0.0, 2.0] | 87.0% (n 192) [81.5, 91.0] | 0 | 200 / 13 / 167 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · aligned | 3-number | 380 | 44 | 44 / 148 / 0 / 188 | 100.0% [92.0, 100.0] | 0.0% (n 188) [0.0, 2.0] | 22.9% (n 192) [17.5, 29.4] | 0 | 200 / 136 / 44 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |
| hybrid B · aligned | 3-category | 380 | 18 | 18 / 174 / 0 / 188 | 100.0% [82.4, 100.0] | 0.0% (n 188) [0.0, 2.0] | 9.4% (n 192) [6.0, 14.3] | 0 | 200 / 162 / 18 / 0 | 192 / 380 (50.5%) | 68 / 380 (17.9%) | 145 / 380 (38.2%) | 33 / 380 (8.7%) | 12 / 380 (3.2%) |

- **sonnet A · original**: matrix 2 per-amount category agreement 115 / 121 (95.0%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 224 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 48, not sent 44; R1 or R2 48, not sent 44. Of the 48 claims whose category the reference itself cannot settle, the system gave 44 a category without any flag (44 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 88 = positive on 3-number or 3-category 88 + only a PENDING category condition 0; positive on both sides 2.
- **sonnet A · old-rerun**: matrix 2 per-amount category agreement 126 / 142 (88.7%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 224 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 27, not sent 27; R1 or R2 27, not sent 27. Of the 27 claims whose category the reference itself cannot settle, the system gave 27 a category without any flag (27 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 77 = positive on 3-number or 3-category 77 + only a PENDING category condition 0; positive on both sides 2.
- **sonnet A · aligned**: matrix 2 per-amount category agreement 169 / 169 (100.0%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 224 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 0, not sent 0; R1 or R2 0, not sent 0. Of the 0 claims whose category the reference itself cannot settle, the system gave 0 a category without any flag (0 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 34 = positive on 3-number or 3-category 34 + only a PENDING category condition 0; positive on both sides 2.
- **sonnet B · original**: matrix 2 per-amount category agreement 118 / 124 (95.2%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 221 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 48, not sent 44; R1 or R2 48, not sent 44. Of the 48 claims whose category the reference itself cannot settle, the system gave 44 a category without any flag (44 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 68 = positive on 3-number or 3-category 68 + only a PENDING category condition 0; positive on both sides 2.
- **sonnet B · old-rerun**: matrix 2 per-amount category agreement 129 / 145 (89.0%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 221 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 27, not sent 27; R1 or R2 27, not sent 27. Of the 27 claims whose category the reference itself cannot settle, the system gave 27 a category without any flag (27 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 57 = positive on 3-number or 3-category 57 + only a PENDING category condition 0; positive on both sides 2.
- **sonnet B · aligned**: matrix 2 per-amount category agreement 172 / 172 (100.0%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 221 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 0, not sent 0; R1 or R2 0, not sent 0. Of the 0 claims whose category the reference itself cannot settle, the system gave 0 a category without any flag (0 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 14 = positive on 3-number or 3-category 14 + only a PENDING category condition 0; positive on both sides 2.
- **local A · original**: matrix 2 per-amount category agreement 81 / 106 (76.4%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 239 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 48, not sent 29; R1 or R2 48, not sent 29. Of the 48 claims whose category the reference itself cannot settle, the system gave 29 a category without any flag (29 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 240 = positive on 3-number or 3-category 126 + only a PENDING category condition 114; positive on both sides 3.
- **local A · old-rerun**: matrix 2 per-amount category agreement 84 / 127 (66.1%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 239 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 27, not sent 27; R1 or R2 27, not sent 27. Of the 27 claims whose category the reference itself cannot settle, the system gave 27 a category without any flag (27 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 233 = positive on 3-number or 3-category 119 + only a PENDING category condition 114; positive on both sides 3.
- **local A · aligned**: matrix 2 per-amount category agreement 127 / 154 (82.5%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 239 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 0, not sent 0; R1 or R2 0, not sent 0. Of the 0 claims whose category the reference itself cannot settle, the system gave 0 a category without any flag (0 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 190 = positive on 3-number or 3-category 76 + only a PENDING category condition 114; positive on both sides 3.
- **local B · original**: matrix 2 per-amount category agreement 84 / 108 (77.8%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 237 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 48, not sent 29; R1 or R2 48, not sent 29. Of the 48 claims whose category the reference itself cannot settle, the system gave 29 a category without any flag (29 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 240 = positive on 3-number or 3-category 126 + only a PENDING category condition 114; positive on both sides 3.
- **local B · old-rerun**: matrix 2 per-amount category agreement 87 / 129 (67.4%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 237 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 27, not sent 27; R1 or R2 27, not sent 27. Of the 27 claims whose category the reference itself cannot settle, the system gave 27 a category without any flag (27 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 233 = positive on 3-number or 3-category 119 + only a PENDING category condition 114; positive on both sides 3.
- **local B · aligned**: matrix 2 per-amount category agreement 130 / 156 (83.3%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 237 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 0, not sent 0; R1 or R2 0, not sent 0. Of the 0 claims whose category the reference itself cannot settle, the system gave 0 a category without any flag (0 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 190 = positive on 3-number or 3-category 76 + only a PENDING category condition 114; positive on both sides 3.
- **hybrid A · original**: matrix 2 per-amount category agreement 98 / 108 (90.7%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 237 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 48, not sent 42; R1 or R2 48, not sent 42. Of the 48 claims whose category the reference itself cannot settle, the system gave 42 a category without any flag (42 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 217 = positive on 3-number or 3-category 110 + only a PENDING category condition 107; positive on both sides 2.
- **hybrid A · old-rerun**: matrix 2 per-amount category agreement 101 / 129 (78.3%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 237 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 27, not sent 27; R1 or R2 27, not sent 27. Of the 27 claims whose category the reference itself cannot settle, the system gave 27 a category without any flag (27 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 210 = positive on 3-number or 3-category 103 + only a PENDING category condition 107; positive on both sides 2.
- **hybrid A · aligned**: matrix 2 per-amount category agreement 144 / 156 (92.3%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 237 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 0, not sent 0; R1 or R2 0, not sent 0. Of the 0 claims whose category the reference itself cannot settle, the system gave 0 a category without any flag (0 of them a specific category, not Other or No charge named). PENDING amounts 244, in 244 claims.
  Identity: 3a positives 167 = positive on 3-number or 3-category 60 + only a PENDING category condition 107; positive on both sides 2.
- **hybrid B · original**: matrix 2 per-amount category agreement 101 / 111 (91.0%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 234 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 48, not sent 42; R1 or R2 48, not sent 42. Of the 48 claims whose category the reference itself cannot settle, the system gave 42 a category without any flag (42 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 217 = positive on 3-number or 3-category 110 + only a PENDING category condition 107; positive on both sides 2.
- **hybrid B · old-rerun**: matrix 2 per-amount category agreement 104 / 132 (78.8%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 234 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 27, not sent 27; R1 or R2 27, not sent 27. Of the 27 claims whose category the reference itself cannot settle, the system gave 27 a category without any flag (27 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 210 = positive on 3-number or 3-category 103 + only a PENDING category condition 107; positive on both sides 2.
- **hybrid B · aligned**: matrix 2 per-amount category agreement 147 / 159 (92.5%); claims left after R1 and R2 with no comparable amount (not in matrix 2) 234 (of them compared at claim level 0).
  Boundary: R1 (reference Unclear) 0 claims, not sent 0; R2 (reference Other) 0, not sent 0; R1 or R2 0, not sent 0. Of the 0 claims whose category the reference itself cannot settle, the system gave 0 a category without any flag (0 of them a specific category, not Other or No charge named). PENDING amounts 243, in 243 claims.
  Identity: 3a positives 167 = positive on 3-number or 3-category 60 + only a PENDING category condition 107; positive on both sides 2.