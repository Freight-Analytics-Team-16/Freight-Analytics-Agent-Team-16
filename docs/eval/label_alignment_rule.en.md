# Task 54: the annotation word table aligned to the frozen code table (rule)

**Post-test analysis.** This rule was written on 2026-12-01, after the test result was seen. The pre-registered result
stands as reported, unchanged. Results under this rule are a second standard set beside it; whether they are reported
as a disclosure or as the main result is the owner's decision after seeing them. This file is committed before any
annotation pack of task 54 is generated.

## Why

Task 52 found that almost all of the primary matrix's misses on the test split are claims the reference labels
`OTHER` while the system, without a flag, gave a specific category (Boundary rows: Sonnet A 44, local 29, hybrid 42).
The two sides follow two of our own documents that define the same charge words differently:

- the system classifies with the frozen code table: the phrasings of `config/taxonomy.yaml`, with `config/charge_map.yaml`;
- the external annotator (Codex) labelled with the word table of `docs/eval/external_annotator_instructions.md`, and
  judged a charge word that table does not name from the meanings in `codes.md`, `OTHER` when none fitted.

Owner's decision of 2026-12-01: align the annotation word table to the code table as of `final-frozen`, have Codex
label the category column again with the aligned table, and recompute the dev and test splits under the new standard.
The rule is about two documents only; no word of the test split is looked at, and it applies to every claim alike.

## The rule

**The category words of the external annotator's word table are those of the code table as of `final-frozen`: every
phrasing of every code enters the table with the category the system outputs for that code.**

- **The category the system outputs for a code** is the code's taxonomy category, `config.category(code)`. It is the
  value the scoring compares with the reference (`scratch/eval/metrics.py` `model_view` → `final_check.system_side`),
  and it is a code of `codes.md`, the only values the annotator may write. `charge_map.yaml` maps each code to a client
  name (Addenda B); every code must have a charge_map entry (the generator stops otherwise) and the client name and
  relation are listed beside each phrasing. They do not change the category: a client name such as `Freight` or
  `FUEL SURCHARGE` is not a `codes.md` value, and the scoring never compares on it.
- **Everything, nothing chosen.** Every phrasing of every code, including the four of `PENDING.PURCHASED_TRANSPORTATION`
  (category `PENDING`). `OTHER` has no phrasings.
- **Conflicts.** Where the old word table and the code table give the same phrase different categories, the code table
  wins. The generator lists every conflict, comparing two documents and no data: the category statements of the
  instructions Codex had (item 3, purchased transportation) and the Glossary of the annotation guide the instructions
  name. Result: **0 conflicts**; 45 code-table phrasings the old table does not name (list:
  `docs/eval/aligned_word_table.en.md` section 3).
- **Two phrasings in one.** Two phrasings of different categories sit inside each other (`TL FSC SHOULD APPLY` /
  `FSC`, `INCORRECT BASE COST` / `BASE COST`); the table says the longer entry applies.
- **Every other rule of the instructions is kept as it is**: purchased transportation in any spelling is `PENDING`;
  one amount covering charges of two categories takes the first named (said in `note`); `NO_CHARGE_NAMED` when no
  charge is named; `OTHER` when a named charge fits no category; the use of `UNCLEAR`; the claim word table.
- **Generated, not written by hand.** `scratch/eval/t54_word_table.py` reads `git show final-frozen:config/taxonomy.yaml`
  and `git show final-frozen:config/charge_map.yaml` and writes `docs/eval/aligned_word_table.en.md` (with the SHA-256 of
  both sources); `--check` stops unless the committed file is what it writes. Both are committed with this file.

## Only the category column

- `what` and `claim` are not labelled again: they are prefilled from the existing reference and may not be changed (an
  answers file in which one differs stops the recomputation). Codex writes a doubt about them in `note`.
- Category is filled on every row whose claim is `COUNTED`, empty elsewhere. `confident` is not asked in this pass.
- **Test split:** the reference is the imported `reference_answers.csv` (Codex's answers with the team's review
  corrections). In the recomputation only the category of `COUNTED` cells is replaced by the new label; a category the
  team's review corrected (`corrections.csv`, field `category`, applied in the order of the original import) keeps the
  team's value: people first. The count of such cells, and how many of them differ from the new label, is printed.
- **Dev split:** the reference is the annotation as written (`final_gold.csv`, no correction layer), the one task 51
  used for D3, on the same 101 claims.

## Two packs per split

- **Aligned:** `INSTRUCTIONS.md` = the instructions with two changes: (1) a paragraph saying this pass fills the
  category only (what and claim prefilled, not to be changed; doubts in `note`); (2) the aligned table added to the word
  table part.
- **Old word table:** the same instructions with change (1) only. Codex labels again with the old table: the noise
  baseline (how much Codex's own second pass differs from its first).
- The two `INSTRUCTIONS.md` differ only inside the word table part; checked with `diff` after generation.
- Each pack holds exactly `INSTRUCTIONS.md`, `items.jsonl` (byte for byte the original pack's: same items, same number
  ids), `codes.md` (the original's) and `answers_template.csv` (what and claim prefilled, category empty). No old
  category, no system output, no result of task 52 goes into a pack. Each pack goes to its own new, empty folder.

## The recomputation

`scratch/eval/t54_aligned_rescore.py`, with the measures and code of `scratch/eval/t52_split_matrices.py`; three
references side by side: the original, the old-table relabel, the aligned relabel.

- Three groups x variant A; per group the five matrices (1, 2, 3a, 3-number, 3-category), the review share by stage,
  the Boundary and Identity rows.
- The step-8 classification is used as it is, never redone. A group of step 8 carries over when its members under the
  new reference are exactly its members under the original one (same condition, system value and reference value).
  Variant A of a relabelled reference is computed when every group whose variant-A resolution changes the reference
  (`USE_SYSTEM`, `FIXED`) carries over; variant B when, in addition, every `REPORT_BOTH` group carries over. A variant
  that cannot be computed this way is not computed: only the counts of the groups that do not carry over are listed. A disagreement that the new reference creates and step 8 never saw
  keeps the reference's value (no new classification).
- Two comparisons, counted per amount and per claim, by "old category → new category": original → old-table relabel
  (Codex's own variation; on dev also human → Codex) and old-table relabel → aligned relabel (the rule's own effect).
- The SHA-256 of both returned answers files; counts only; the first line says this is post-test analysis.
- Self-check (dev): the original categories passed in as both relabels give three identical columns, and the original
  column equals task 52's D3.

## Not changed

`src/`, `config/`, the prompts, `final-frozen`, the run manifests, `final_tables.json`, the run folders and the import
folder. No model is called by any script of this task (Codex is run by the owner, outside the repository).
