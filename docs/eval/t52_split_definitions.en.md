# Task 52: the mixed routing matrix split into three (definitions, written before any result)

Status: **post-test supplement.** The pre-registered mixed matrix (G1 to G8, `final_check.gates`) stays the primary
result of the test split, and whether a target was met is judged on it alone. The matrices below are a breakdown added
after the test, shown next to the primary result and labelled "post-test supplement". This file is committed before
any of them is computed, on the dev split or the test split (brief `docs/tasks/claude_brief_t52_split_matrices.md`;
owner's decisions of 2026-12-01).

## Principles (owner, 2026-12-01 15:38)

- **Accuracy is measured on certain labels only.** Where the reference itself is not certain, it is not taken as the
  truth and is left out.
- **For "should a person see it", uncertainty is itself a reason to send it.** A reference that is Unclear, files an
  amount under Other, or says the text names no charge, makes the claim one that should be sent.
- **The two stages are expected to need people differently.** The number stage should rarely need a person. The
  category stage may send more until real labels accumulate. So the routing matrix is also reported by stage.

## Exclusion rules

They look at the reference only, never at whether the system read the claim right, and are the same on the dev split
and the test split.

- **R1.** A claim whose reference has an Unclear cell is left out of matrices 1 and 2. It stays in matrix 3, because
  Unclear is itself a reason to send it (G1).
- **R2.** A claim whose reference has a counted amount with category Other (`OTHER`, "another named charge") is left
  out of matrix 2. It stays in matrix 3, because that is exactly the G4 "should be sent" case. Basis: the guide's
  definition (a charge is named but fits no category; do not guess).
- **R3.** An amount whose reference category is Pending (`PENDING`, "meaning pending confirmation") is not used in
  any category comparison; its claim is not left out because of it. Basis: the guide's definition (the meaning has not
  yet been confirmed with the client).
- **No charge named (`NO_CHARGE_NAMED`) is not excluded.** The reference is certain about it: the text names no
  charge.

## Common terms

- **Claim**: one item of the annotation pack (one explanation), as in the primary result.
- **Reference cell**: the reference for one number in the comparison vocabulary of `final_check.external_view`
  (is money; claim COUNTED / NOT_COUNTED / CREDIT / UNCLEAR; category of a counted amount). On the test split it is
  the resolved reference of variant A or B exactly as `disagreements.py final` builds it (`resolve_with_codes`;
  B = the REPORT_BOTH groups of `classification_filled.csv` taken the system's way). On the dev split it is the
  annotation as written (`final_gold.csv`), as task 51's D3.
- **System cell**: `disagreements.sys_cell` of the run's stored reading (is money; claim; set of categories).
- **Sent (routing)**: the primary result's definition, unchanged: the claim or its shipment is not PASSED_CHECKS
  (`final_check.system_side`, field `sent`). Every matrix below uses it for TP / FP / FN / TN.
- **Page state**: `outcomes.sent_for_review` (the claim is not "Parsed" on the review page). The four cells and the
  silent misreads use it, as in the primary outcome table.
- **Four cells** of a matrix: (matrix positive or not) x (page passed or page sent): not positive and passed /
  not positive and sent / positive and sent / positive and passed. **Silent misreads** = positive and passed on the
  page.
- **G8 conditions** are the entries `final_check.differences` returns for a claim:
  - number conditions: `<number>:money` (money or not), `<number>:claim` (counted / not counted / credit), `sum`
    (the counted sum);
  - category condition: `<number>:category` (both count the amount and the reference's category is not among the
    system's).
  The function is not rewritten; its entries are split by their suffix. Unclear reference cells are skipped by it, as
  in the primary result.
- **Claim-level claims** (method section 12): a claim whose number table the spaced-number step rebuilt, or (dev
  only, task 51) whose annotated numbers differ from the run's table, is compared by its counted sum only;
  `differences` returns at most `sum` for it. It therefore has no number-by-number category comparison: it has no
  eligible amount for matrix 2 and no category condition in matrix 3. Its `sum` entry counts as a number condition.
- **Wilson 95% intervals** by `final_check.wilson` for recall, FOR and precision.

## Matrix 1: number accuracy

- Claims: every claim except those under R1.
- Positive (misread): the claim has at least one G8 number condition (money, claim, sum).
- TP / FP / FN / TN on the routing definition; four cells and silent misreads on the page state.

## Matrix 2: category accuracy, certain labels only

- Claims: those left after R1 and R2 that have at least one **eligible amount**: a number whose reference cell is
  counted with a category that is neither empty nor `PENDING` (R3), and whose system cell is counted (claim COUNTED).
- Positive (misread): one of its eligible amounts has a reference category that is not among the system's
  categories (= a G8 category condition on an eligible amount).
- TP / FP / FN / TN, four cells, silent misreads as in matrix 1.
- Also: the per-amount category agreement over all eligible amounts of these claims (agreeing / eligible amounts).

## Matrix 3: was what should be sent, sent

No claim is excluded: uncertainty is itself a reason to send.

- **3a, primary definition.** G1 to G8 (`final_check.gates`), unchanged; on the test split it is quoted from (and
  checked against) the final table.
- **3-number: what the number stage should send.** Positive: G1 (the reference has an Unclear cell), G5 (the text is
  empty or has digits only), G6 (tax is mentioned but no tax amount is counted), G7 (a PK is empty or repeated), or a
  G8 number condition.
- **3-category: what the category stage should send.** Positive: G3 (the reference says no charge named), G4 (the
  reference files a counted amount under Other), or a G8 category condition on an amount whose reference category is
  neither `OTHER` nor `PENDING`.
- Sent: the primary definition for both. A claim can be positive on both sides.
- **Identity, checked in the code:** the claims positive on 3-number or 3-category are exactly the claims positive on
  3a, except the claims whose only reason on 3a is a G8 category condition on a `PENDING` amount. (A G8 category
  condition on an `OTHER` amount needs a counted `OTHER` amount, so G4 holds and the claim is positive on
  3-category.) That count is reported.

## Review share (every matrix)

- **Sent share**: sent claims / all claims of the matrix (routing definition).
- **By stage**: the stage of a sent claim is read from the decision points (`point`, `config/flag_types.yaml`) of the
  targets of the flags with a review type that the page shows on that claim (its own flags and the shipment flags
  `ledger.flag_claims` assigns to it):
  - number stage: point `value`, `what`, `counted`, `claim` or `order`;
  - category stage: point `charge`.
  A claim can be sent at both stages. A sent claim with no such flag shown on it (for example its shipment's flag is
  shown on another claim, or a flag has no target point) is counted as "stage not shown". Reported: sent at the number
  stage / all claims, sent at the category stage / all claims, at both, stage not shown.
- This is the number that is compared with the expectation "the number stage sends few, the category stage may send
  more".

## Boundary counts (not a matrix)

- Claims under R1; claims under R2; claims under R1 or R2 (left out of an accuracy matrix).
- Of each, the claims the system did not flag at all and let pass (routing definition: not sent).
- The claims under R2 not sent are the G4 misses of 3-category. The report writes: "Of the N claims whose category the
  reference itself cannot settle (Other), the system gave M a category without any flag." M is also split by whether
  the system's categories for those `OTHER` amounts include a specific category (anything but `OTHER` and
  `NO_CHARGE_NAMED`).
- The number of `PENDING` amounts (R3) and of their claims.

## Rows

- Dev split (task 51's D3): run `t51devGoldSonnet-f587`, reference = the annotation as written, the 101 annotated
  claims; and D3-61, the 61 of them not used while tuning the rules (task 51's definition).
- Test split (run by the owner): the three groups (sonnet, local, hybrid) x variants A and B, the same definitions.
