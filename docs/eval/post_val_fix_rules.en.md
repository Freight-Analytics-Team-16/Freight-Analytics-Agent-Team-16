# Fix after the test: send uncertain categories to a person (task 53, rules written before any evaluation)

Status: **post-test fix.** It was designed on 2026-12-01 after the test-split result had been seen (method file
section 14). It lives on branch `post-val-fix`, apart from the frozen system: the tag `final-frozen` and the branch
`mvp-v1` do not contain it, and whether it is merged is the owner's decision. This file is committed before any
evaluation of the fix is run, on the development split or on the stored test-split readings. A replay of the stored
test-split readings with the fix is a post-test replay and **not an independent test**.

## 1. Principles (owner, 2026-12-01)

- The number stage should rarely need a person.
- At the category stage, until real labels have built up, an uncertain category goes to a person.
- This fix only hands the uncertain cases to a person. It does not make them right: no reading, no amount and no
  category is changed.

Why (task 52, post-test supplement): on the test split the number stage passed no wrong reading (3-number recall
100%, FOR 0%, n 298), and all 46 misses of the primary matrix are at the category stage. Of the 48 claims whose
reference files an amount under Other, the system gave 44 a specific category without any flag.

## 2. The two candidate rules

Both look only at the system's own reading and the configuration. Neither looks at a reference, a client estimate
(`Delta`, `Invoice Amount`, `Invoice Dups Removed`) or a carrier name. Both add a flag and nothing else: **they do not
change the reading, any amount, or any category.**

**Which amounts.** Each line item of the accepted reading that has an amount (`amount_ref` names a number of the
reading); its codes are that number's `charge_codes`. These are the counted amounts. An amount mentioned but not
counted has no line item and is not looked at. A claim without an accepted reading already goes to a person (No
reading) and is not looked at.

**Codes left out of both rules.**
- `OTHER`: it already raises `ITEM.CODE.OTHER` (attention, sent to a person); a second flag on the same place would
  change nothing.
- Any code of category `PENDING` ("meaning pending confirmation", today `PENDING.PURCHASED_TRANSPORTATION`): see
  section 3.

An amount with several codes is looked at code by code; one code that meets a rule is enough.

### R-a: the mapping is not confirmed

The amount carries a code whose `relation` in `config/charge_map.yaml` is `APPROX`, `ONE_TO_MANY`, `EXTENSION` or
`TOP_LEVEL`, that is, the client name this internal code stands for is not confirmed. `EXACT` and `CHILD` do not
raise it. A code missing from the charge map (none today) raises it as well.

Today this covers 18 of the 37 codes (5 APPROX, 8 ONE_TO_MANY, 4 EXTENSION, and `TAX.UNSPECIFIED` of the 2
TOP_LEVEL; the other TOP_LEVEL code is `OTHER`).

### R-b: outside the example wordings

The charge name the reading cites for this amount (the line item's `raw_charge_label`), once normalized, contains
none of the `phrasings` that `config/taxonomy.yaml` lists for the code, also normalized. That is, the system filed a
wording outside the examples under this code.

- **Normalized:** upper case; every run of characters other than `A` to `Z` and `0` to `9` becomes one space;
  leading and trailing spaces removed.
- **Contains:** a phrasing matches when it equals the label or appears in it as a run of whole words (`DRIVER
  DETENTION` matches `DRIVER DETENTION CHG`; `LUMPER` does not match `LUMPERS`).
- **No label:** a line item with an amount and a code but no cited charge name (`raw_charge_label` null or empty)
  raises R-b: the text names no charge, yet a code was given.

**How R-b relates to the rule of `taxonomy.yaml`.** That file says: "phrasings are examples for the model to read,
never keyword rules in code." The rule exists so that code never decides a category from a keyword. R-b keeps it:
- R-b never decides, chooses or changes a category. The category stays the model's.
- R-b reads the phrasings only in one direction: when the model's category is **not** backed by an example wording,
  a person looks. A match proves nothing either way and sets nothing; it only means no flag.
- A phrasing therefore never moves an amount into or out of a code, and adding a phrasing can only remove a flag
  (send fewer claims to a person), never change a reading or a total.

This is a narrow, written exception to the letter of that sentence (the phrasings are now read by code), not to its
purpose. If R-b is adopted, the header of `taxonomy.yaml` gets a line pointing here.

## 3. "Meaning pending confirmation" (PENDING) is not sent one by one

An amount whose code is of category `PENDING` raises neither rule. Its meaning waits for one definition from the
client for the whole class, not for a reviewer's judgment claim by claim; sending each one would add review load and
settle nothing. It keeps its existing info flag `ITEM.CODE.PENDING_MEANING`. The report and the review-page notes say
this in one sentence: amounts filed under a charge whose meaning is pending confirmation are shown as such and are
not sent to a person one by one; the class waits for the client's definition.

## 4. The flags

| | R-a | R-b |
|---|---|---|
| Code | `ITEM.CODE.MAPPING_UNCONFIRMED` | `ITEM.CODE.OUTSIDE_EXAMPLES` |
| Review type | Two possible readings (`TWO_READINGS`) | Two possible readings (`TWO_READINGS`) |
| Decision point | `charge` | `charge` |
| Severity (`config/rules.yaml`) | `attention` (sent to a person) | `attention` (sent to a person) |
| Points at | the line item (`line_items/<k>`, with its `amount_ref`) | the same |
| Switch (`config/rules.yaml`, `category_review`) | `unconfirmed_mapping` | `outside_examples` |

Reasons (one sentence each, in `config/flag_types.yaml`; `{note}` is filled from the flag's evidence, the only
placeholder the review page allows besides the duplicate window):
- R-a: "The charge code given to this amount has no confirmed match in the client's charge list ({note}). It may be
  another named charge; check the category." `{note}`: each code and its relation, e.g. `DRAYAGE.PORT_FEE: ONE_TO_MANY`.
- R-b: "The charge name of this amount is not one of the example wordings of the code it was filed under ({note}). It
  may be another named charge; check the category." `{note}`: the code(s) and the cited charge name, or "no charge
  name cited".

**Why `TWO_READINGS`.** No new type is added, so the review page keeps its structure. Of the six existing types:
- **Two possible readings** fits. The system took one reading (a specific code). Another reading, that the amount is
  another named charge or another client entry, is open, and nothing in the system settles which. The type's
  definition says "a rule took one reading and the other is shown"; the reason sentence names both.
- **Model unsure** is for doubts the model itself reported; these flags are raised by code.
- **Missing** is for something absent; here the category is present.
- **Inconsistent** is for two places that disagree; here nothing disagrees.
- **No reading** and **Suspected malicious** do not apply.

Each switch is `false` (off) until the choice of section 6 is made; the system then behaves exactly as frozen.
After the choice, the chosen rule(s) are switched on in `config/rules.yaml` on this branch, and the rules version is
raised.

## 5. The number stage does not change

Neither rule touches the number stage. Checked by code on every replay, before and after:
- every claim's reading (numbers, counted or not, categories) is identical;
- every flag other than the two new codes is identical, with the same severity, type and targets;
- the positives of matrix 1 and of 3-number are identical, claim by claim;
- the claims sent at the number stage (a shown flag with point `value`, `what`, `counted`, `claim` or `order`) are
  identical.

Matrices 1 and 3-number count a claim as sent whatever stage sent it (the routing definition of task 52 is not
changed). A claim newly sent at the category stage therefore moves in them from TN to FP, or from FN to TP. Both
matrices are reported before and after with these moves counted.

## 6. How the rule is chosen (fixed now)

Candidates: R-a alone, R-b alone, R-a and R-b together.

- **Recall:** 3-category recall on the development split's D3 (task 51's run `20261201-145459-t51devGoldSonnet-f587`,
  the 101 annotated claims, reference = the annotation as written), replayed from the stored readings with no model
  call; task 52's definitions and code (`scratch/eval/t52_split_matrices.py`).
- **Review share:** the share of claims sent for review (routing definition) on the full development split, 908
  claims, replayed from the stored run `20261115-170854-devFullT19routed-055d` (the only stored run of the whole
  development split; its readings are replayed by the frozen code, as task 51's D1 and D2 did).
- **Choice:** among the candidates whose full-split review share rises by **at most 15 percentage points** (after
  minus before), the one with the **highest 3-category recall on D3**. On a tie in recall, the smaller rise in review
  share; on a tie in both, R-a alone (it does not read the phrasings), then R-b alone.
- **If all three rise by more than 15 points:** none is chosen. All three are reported, both switches stay off, and
  the owner decides.

Also reported, for information only and not used in the choice: the five matrices of task 52 (1, 2, 3a, 3-number,
3-category) on D3 before and after each candidate, with review share by stage; the review share by stage on the 908.

## 7. Replay on the stored test-split readings (run by the owner)

A command the owner runs in the main checkout. It reads the six stored test runs and the step 9 reference (variants A
and B), adds the chosen rule's flags to copies of the stored records, and prints, with task 52's definitions, the five
matrices for the three groups x A / B and the review shares, before and after. Counts only. Outputs go to
`data/interim/final/test/t53/`; no manifest, `final_tables.json` or run folder is changed. Its first printed line is:
`post-test replay: the fix was designed after the test result was seen; not an independent test`.

## 8. What this fix does not do

- It does not decide whether a charge should be paid.
- It has no carrier-specific rule.
- It calls no model and changes no reading.
- It does not change the primary test result, which stays the final table of 2026-12-01.

## 9. Added after the evaluation (2026-12-01)

Nothing above was changed by the results. Two notes:

- **Reason sentences (section 4).** These were reworded before the first evaluation ran, because the review page
  allows only the `{note}` placeholder (tests/test_flag_types.py). The first commit of this file (`22855d8`) used
  `{code}` and `{label}`. The rules and the choice are unchanged.
- **The choice of section 6.** Development split, stored readings replayed with no model call
  (`scratch/eval/t53_post_val_fix.py dev`; counts in `data/interim/t53/dev.json`):

  | Candidate | 3-category recall on D3 (22 positives) | 908 review share | Rise | Within 15 points |
  |---|---|---|---|---|
  | Before | 54.5% | 24.8% | | |
  | R-a | 77.3% | 37.4% | +12.6 | yes |
  | R-b | 81.8% | 31.3% | +6.5 | yes |
  | R-a + R-b | 90.9% | 42.7% | +17.9 | no |

  **Chosen: R-b alone.** `config/rules.yaml` now has `category_review.outside_examples: true` and
  `unconfirmed_mapping: false`, rules version `rules-v1.12-2026-12-01`. The number stage was identical claim by claim
  in every replay.
