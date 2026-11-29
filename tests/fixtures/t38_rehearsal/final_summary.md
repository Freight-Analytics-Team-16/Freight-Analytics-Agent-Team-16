# Independent check: final tables (counts only)

Reference: external annotation by a different model family (Codex), its not-sure items and a random sample of its confident items reviewed by one team member, disagreements resolved by group (method 5.3).

## Silent misreads (reported first)

A silent misread: the claim is passed (the page shows it as Parsed) and its reading is not the reference's, or a balance the reference marks Unclear, or marks NOT_TOTAL while the amounts do not add up to it, is passed. Each claim is counted once.

| Group | Variant | Claims | Silent misreads (claims) | Reading differs, passed | Balance NOT_TOTAL not adding up, passed | Balance Unclear, passed |
|---|---|---|---|---|---|---|
| sonnet | A | 9 | **1** | 1 | 0 | 0 |
| sonnet | B | 9 | **0** | 0 | 0 | 0 |
| local | A | 9 | **1** | 1 | 0 | 0 |
| local | B | 9 | **0** | 0 | 0 | 0 |
| hybrid | A | 9 | **1** | 1 | 0 | 0 |
| hybrid | B | 9 | **0** | 0 | 0 | 0 |

## Group sonnet (Sonnet only; the system as frozen, compared with the targets)

Runs: <finalTest1Sonnet>, <finalTest2Sonnet>.

### sonnet, variant A (reference as resolved)

Silent misreads: **1** claims.

| | Passed | Sent for review |
|---|---|---|
| Reading agrees | 4 | 2 |
| Reading differs | **1** (silent misread) | 2 |
| Reference unclear | 0 | 0 |

Claims the page shows as Parsed while their shipment carries a flag: 1.

By flag type (a claim with several types is counted under each; claims with no flag under (no flag)):

| | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| (no flag) | 4 | 0 | 0 | 1 | 0 | 0 |
| Inconsistent | 0 | 1 | 0 | 0 | 0 | 0 |
| Missing | 0 | 0 | 1 | 0 | 0 | 0 |
| No reading | 0 | 0 | 1 | 0 | 0 | 0 |
| Two possible readings | 0 | 1 | 0 | 0 | 0 | 0 |

Balance amounts: 2 (by the reference's code: NOT_TOTAL 2).

| Balance amounts | Count | Result |
|---|---|---|
| Marked COUNTED | 0 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, adds up | 1 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, does not add up | 1 | sent for review 1; passed (silent misread) 0 |
| Marked NOT_TOTAL, no addable amounts | 0 | not judged; sent for review 0 |
| Marked UNCLEAR | 0 | sent for review 0; passed (silent misread) 0 |
| No addable amounts (any code) | 0 | not judged by arithmetic |
| 1.03 to 1.07 times the addable amounts (amount plus tax) | 1 | sent for review 1; passed 0 |

| Metric | Value |
|---|---|
| Claims | 9 |
| Routing TP / FP / FN / TN (task-15 positives G1 to G8; sent = the claim or its shipment carries a flag) | 3 / 2 / 0 / 4 |
| Recall | 100.0% (3 positives; 95% Wilson [43.8%, 100.0%]) |
| FOR (missed among passed) | 0.0% (n 4; 95% Wilson [0.0%, 49.0%]) |
| Precision | 60.0% (n 5; 95% Wilson [23.1%, 88.2%]) |
| Claims whose counted sum equals the reference's | 6 / 9 (95% Wilson [35.4%, 87.9%]) |
| Numbers agreeing: money / counted, not counted or credit / category | 86.7% / 69.2% / 100.0% |
| Shipments whose New total equals the New total of the reference readings | 5 / 8 (95% Wilson [30.6%, 86.3%]); left out: none |
| Claims whose reading differs from the reference | 3 |

Targets: **no conclusion** (3 positives, fewer than 20; method 4).

### sonnet, variant B (open definitions taken the system's way)

Silent misreads: **0** claims.

| | Passed | Sent for review |
|---|---|---|
| Reading agrees | 5 | 2 |
| Reading differs | **0** (silent misread) | 2 |
| Reference unclear | 0 | 0 |

Claims the page shows as Parsed while their shipment carries a flag: 1.

By flag type (a claim with several types is counted under each; claims with no flag under (no flag)):

| | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| (no flag) | 5 | 0 | 0 | 0 | 0 | 0 |
| Inconsistent | 0 | 1 | 0 | 0 | 0 | 0 |
| Missing | 0 | 0 | 1 | 0 | 0 | 0 |
| No reading | 0 | 0 | 1 | 0 | 0 | 0 |
| Two possible readings | 0 | 1 | 0 | 0 | 0 | 0 |

Balance amounts: 2 (by the reference's code: NOT_TOTAL 2).

| Balance amounts | Count | Result |
|---|---|---|
| Marked COUNTED | 0 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, adds up | 1 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, does not add up | 1 | sent for review 1; passed (silent misread) 0 |
| Marked NOT_TOTAL, no addable amounts | 0 | not judged; sent for review 0 |
| Marked UNCLEAR | 0 | sent for review 0; passed (silent misread) 0 |
| No addable amounts (any code) | 0 | not judged by arithmetic |
| 1.03 to 1.07 times the addable amounts (amount plus tax) | 1 | sent for review 1; passed 0 |

| Metric | Value |
|---|---|
| Claims | 9 |
| Routing TP / FP / FN / TN (task-15 positives G1 to G8; sent = the claim or its shipment carries a flag) | 2 / 3 / 0 / 4 |
| Recall | 100.0% (2 positives; 95% Wilson [34.2%, 100.0%]) |
| FOR (missed among passed) | 0.0% (n 4; 95% Wilson [0.0%, 49.0%]) |
| Precision | 40.0% (n 5; 95% Wilson [11.8%, 76.9%]) |
| Claims whose counted sum equals the reference's | 7 / 9 (95% Wilson [45.3%, 93.7%]) |
| Numbers agreeing: money / counted, not counted or credit / category | 86.7% / 76.9% / 100.0% |
| Shipments whose New total equals the New total of the reference readings | 6 / 8 (95% Wilson [40.9%, 92.9%]); left out: none |
| Claims whose reading differs from the reference | 2 |

Targets: **no conclusion** (2 positives, fewer than 20; method 4).

## Group local (local model only; a comparison, its met or not met has no consequence)

Runs: <finalTest1Local>, <finalTest2Local>.

### local, variant A (reference as resolved)

Silent misreads: **1** claims.

| | Passed | Sent for review |
|---|---|---|
| Reading agrees | 3 | 3 |
| Reading differs | **1** (silent misread) | 2 |
| Reference unclear | 0 | 0 |

Claims the page shows as Parsed while their shipment carries a flag: 1.

By flag type (a claim with several types is counted under each; claims with no flag under (no flag)):

| | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| (no flag) | 3 | 0 | 0 | 1 | 0 | 0 |
| Inconsistent | 0 | 1 | 0 | 0 | 0 | 0 |
| Missing | 0 | 0 | 1 | 0 | 0 | 0 |
| Model unsure | 0 | 1 | 0 | 0 | 0 | 0 |
| No reading | 0 | 0 | 1 | 0 | 0 | 0 |
| Two possible readings | 0 | 1 | 0 | 0 | 0 | 0 |

Balance amounts: 2 (by the reference's code: NOT_TOTAL 2).

| Balance amounts | Count | Result |
|---|---|---|
| Marked COUNTED | 0 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, adds up | 1 | the claim's counted sum equals the balance: 1; stated amount due recognised: 1 |
| Marked NOT_TOTAL, does not add up | 1 | sent for review 1; passed (silent misread) 0 |
| Marked NOT_TOTAL, no addable amounts | 0 | not judged; sent for review 0 |
| Marked UNCLEAR | 0 | sent for review 0; passed (silent misread) 0 |
| No addable amounts (any code) | 0 | not judged by arithmetic |
| 1.03 to 1.07 times the addable amounts (amount plus tax) | 1 | sent for review 1; passed 0 |

| Metric | Value |
|---|---|
| Claims | 9 |
| Routing TP / FP / FN / TN (task-15 positives G1 to G8; sent = the claim or its shipment carries a flag) | 3 / 3 / 0 / 3 |
| Recall | 100.0% (3 positives; 95% Wilson [43.8%, 100.0%]) |
| FOR (missed among passed) | 0.0% (n 3; 95% Wilson [0.0%, 56.2%]) |
| Precision | 50.0% (n 6; 95% Wilson [18.8%, 81.2%]) |
| Claims whose counted sum equals the reference's | 6 / 9 (95% Wilson [35.4%, 87.9%]) |
| Numbers agreeing: money / counted, not counted or credit / category | 80.0% / 76.9% / 100.0% |
| Shipments whose New total equals the New total of the reference readings | 5 / 8 (95% Wilson [30.6%, 86.3%]); left out: none |
| Claims whose reading differs from the reference | 3 |

Targets: **no conclusion** (3 positives, fewer than 20; method 4).

### local, variant B (open definitions taken the system's way)

Silent misreads: **0** claims.

| | Passed | Sent for review |
|---|---|---|
| Reading agrees | 4 | 3 |
| Reading differs | **0** (silent misread) | 2 |
| Reference unclear | 0 | 0 |

Claims the page shows as Parsed while their shipment carries a flag: 1.

By flag type (a claim with several types is counted under each; claims with no flag under (no flag)):

| | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| (no flag) | 4 | 0 | 0 | 0 | 0 | 0 |
| Inconsistent | 0 | 1 | 0 | 0 | 0 | 0 |
| Missing | 0 | 0 | 1 | 0 | 0 | 0 |
| Model unsure | 0 | 1 | 0 | 0 | 0 | 0 |
| No reading | 0 | 0 | 1 | 0 | 0 | 0 |
| Two possible readings | 0 | 1 | 0 | 0 | 0 | 0 |

Balance amounts: 2 (by the reference's code: NOT_TOTAL 2).

| Balance amounts | Count | Result |
|---|---|---|
| Marked COUNTED | 0 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, adds up | 1 | the claim's counted sum equals the balance: 1; stated amount due recognised: 1 |
| Marked NOT_TOTAL, does not add up | 1 | sent for review 1; passed (silent misread) 0 |
| Marked NOT_TOTAL, no addable amounts | 0 | not judged; sent for review 0 |
| Marked UNCLEAR | 0 | sent for review 0; passed (silent misread) 0 |
| No addable amounts (any code) | 0 | not judged by arithmetic |
| 1.03 to 1.07 times the addable amounts (amount plus tax) | 1 | sent for review 1; passed 0 |

| Metric | Value |
|---|---|
| Claims | 9 |
| Routing TP / FP / FN / TN (task-15 positives G1 to G8; sent = the claim or its shipment carries a flag) | 2 / 4 / 0 / 3 |
| Recall | 100.0% (2 positives; 95% Wilson [34.2%, 100.0%]) |
| FOR (missed among passed) | 0.0% (n 3; 95% Wilson [0.0%, 56.2%]) |
| Precision | 33.3% (n 6; 95% Wilson [9.7%, 70.0%]) |
| Claims whose counted sum equals the reference's | 7 / 9 (95% Wilson [45.3%, 93.7%]) |
| Numbers agreeing: money / counted, not counted or credit / category | 80.0% / 84.6% / 100.0% |
| Shipments whose New total equals the New total of the reference readings | 6 / 8 (95% Wilson [40.9%, 92.9%]); left out: none |
| Claims whose reading differs from the reference | 2 |

Targets: **no conclusion** (2 positives, fewer than 20; method 4).

## Group hybrid (local model first, Model unsure and No reading claims read again by Sonnet; a comparison, its met or not met has no consequence)

Runs: <finalTest1Hybrid>, <finalTest2Hybrid>.

### hybrid, variant A (reference as resolved)

Silent misreads: **1** claims.

| | Passed | Sent for review |
|---|---|---|
| Reading agrees | 5 | 2 |
| Reading differs | **1** (silent misread) | 1 |
| Reference unclear | 0 | 0 |

Claims the page shows as Parsed while their shipment carries a flag: 1.

By flag type (a claim with several types is counted under each; claims with no flag under (no flag)):

| | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| (no flag) | 5 | 0 | 0 | 1 | 0 | 0 |
| Inconsistent | 0 | 1 | 0 | 0 | 0 | 0 |
| Missing | 0 | 0 | 1 | 0 | 0 | 0 |
| Two possible readings | 0 | 1 | 0 | 0 | 0 | 0 |

By the model of the final reading:

| Model | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 2 | 0 | 0 | 0 | 0 | 0 |
| local:gemma4:e2b-it-q4_K_M | 3 | 2 | 1 | 1 | 0 | 0 |

Balance amounts: 2 (by the reference's code: NOT_TOTAL 2).

| Balance amounts | Count | Result |
|---|---|---|
| Marked COUNTED | 0 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, adds up | 1 | the claim's counted sum equals the balance: 1; stated amount due recognised: 1 |
| Marked NOT_TOTAL, does not add up | 1 | sent for review 1; passed (silent misread) 0 |
| Marked NOT_TOTAL, no addable amounts | 0 | not judged; sent for review 0 |
| Marked UNCLEAR | 0 | sent for review 0; passed (silent misread) 0 |
| No addable amounts (any code) | 0 | not judged by arithmetic |
| 1.03 to 1.07 times the addable amounts (amount plus tax) | 1 | sent for review 1; passed 0 |

| Metric | Value |
|---|---|
| Claims | 9 |
| Routing TP / FP / FN / TN (task-15 positives G1 to G8; sent = the claim or its shipment carries a flag) | 2 / 2 / 0 / 5 |
| Recall | 100.0% (2 positives; 95% Wilson [34.2%, 100.0%]) |
| FOR (missed among passed) | 0.0% (n 5; 95% Wilson [0.0%, 43.4%]) |
| Precision | 50.0% (n 4; 95% Wilson [15.0%, 85.0%]) |
| Claims whose counted sum equals the reference's | 7 / 9 (95% Wilson [45.3%, 93.7%]) |
| Numbers agreeing: money / counted, not counted or credit / category | 100.0% / 84.6% / 100.0% |
| Shipments whose New total equals the New total of the reference readings | 6 / 8 (95% Wilson [40.9%, 92.9%]); left out: none |
| Claims whose reading differs from the reference | 2 |

Targets: **no conclusion** (2 positives, fewer than 20; method 4).

### hybrid, variant B (open definitions taken the system's way)

Silent misreads: **0** claims.

| | Passed | Sent for review |
|---|---|---|
| Reading agrees | 6 | 2 |
| Reading differs | **0** (silent misread) | 1 |
| Reference unclear | 0 | 0 |

Claims the page shows as Parsed while their shipment carries a flag: 1.

By flag type (a claim with several types is counted under each; claims with no flag under (no flag)):

| | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| (no flag) | 6 | 0 | 0 | 0 | 0 | 0 |
| Inconsistent | 0 | 1 | 0 | 0 | 0 | 0 |
| Missing | 0 | 0 | 1 | 0 | 0 | 0 |
| Two possible readings | 0 | 1 | 0 | 0 | 0 | 0 |

By the model of the final reading:

| Model | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) | Unclear, sent for review | Unclear, passed |
|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 2 | 0 | 0 | 0 | 0 | 0 |
| local:gemma4:e2b-it-q4_K_M | 4 | 2 | 1 | 0 | 0 | 0 |

Balance amounts: 2 (by the reference's code: NOT_TOTAL 2).

| Balance amounts | Count | Result |
|---|---|---|
| Marked COUNTED | 0 | the claim's counted sum equals the balance: 0; stated amount due recognised: 0 |
| Marked NOT_TOTAL, adds up | 1 | the claim's counted sum equals the balance: 1; stated amount due recognised: 1 |
| Marked NOT_TOTAL, does not add up | 1 | sent for review 1; passed (silent misread) 0 |
| Marked NOT_TOTAL, no addable amounts | 0 | not judged; sent for review 0 |
| Marked UNCLEAR | 0 | sent for review 0; passed (silent misread) 0 |
| No addable amounts (any code) | 0 | not judged by arithmetic |
| 1.03 to 1.07 times the addable amounts (amount plus tax) | 1 | sent for review 1; passed 0 |

| Metric | Value |
|---|---|
| Claims | 9 |
| Routing TP / FP / FN / TN (task-15 positives G1 to G8; sent = the claim or its shipment carries a flag) | 1 / 3 / 0 / 5 |
| Recall | 100.0% (1 positives; 95% Wilson [20.7%, 100.0%]) |
| FOR (missed among passed) | 0.0% (n 5; 95% Wilson [0.0%, 43.4%]) |
| Precision | 25.0% (n 4; 95% Wilson [4.6%, 69.9%]) |
| Claims whose counted sum equals the reference's | 8 / 9 (95% Wilson [56.5%, 98.0%]) |
| Numbers agreeing: money / counted, not counted or credit / category | 100.0% / 92.3% / 100.0% |
| Shipments whose New total equals the New total of the reference readings | 7 / 8 (95% Wilson [52.9%, 97.8%]); left out: none |
| Claims whose reading differs from the reference | 1 |

Targets: **no conclusion** (1 positives, fewer than 20; method 4).

## Disagreements by group (before resolution)

3 of 9 claims differed from the reference before the resolution.

| Group | Condition | System | Reference | Items | Numbers | Class | Guide settles | Resolution |
|---|---|---|---|---|---|---|---|---|
| G01 | claim | COUNTED | NOT_HISTORY | 1 | 1 | INTERPRETATION | NO | REPORT_BOTH |
| G02 | claim | NOT_COUNTED | COUNTED | 1 | 1 | ISOLATED |  | KEEP_REFERENCE |
| G03 | money | no answer | money:COUNTED | 1 | 1 | ISOLATED |  | KEEP_REFERENCE |
| G04 | money | no answer | money:NOT_TOTAL | 1 | 1 | ISOLATED |  | KEEP_REFERENCE |

Per class: INTERPRETATION 1 groups / 1 items, ISOLATED 3 groups / 3 items

Definitions the client must confirm (both ways reported, variant B): G01

## Limits (method sections 4, 5.2, 6, 7, 8)

- The result holds against an external annotation by a different model family (Codex), its not-sure items and a random sample of its confident items reviewed by one team member, disagreements resolved by group (method 5.3).
- A claim that the system and the external annotator both read wrongly in the same way, and that the team member's random sample did not catch, is invisible to this check. Every agreement and every accuracy above is therefore an **upper bound**. The only estimate of that hidden error is the error rate of the external annotator when confident (random sample): 0/2 items (95% Wilson [0.0%, 65.8%]), 0/3 numbers.
- The shipment New total comparison is computed by our own roll-up code from reference readings built from the reference and the number table only (charges compared at category level); it is not independent of the roll-up rules.
- Only the sonnet group is the system as frozen and is compared with the targets; the local and hybrid groups are a comparison on the same claims and the same reference. The groups are never merged into one number.
- Every recall is given with its number of positives and its interval; no conclusion is drawn from a group with fewer than 20 positives.
- Deviations recorded before the run: method section 6 (a to e) and the corrections of section 8.
- The system never decides whether a charge should be paid; nothing here measures that.
