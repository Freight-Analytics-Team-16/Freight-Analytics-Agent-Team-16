# Sheet 10 · C4 · Review UI: claim page

- **Position:** center, column 2, row 3
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** show the reviewer's decision screen
- **Covers:** the client deliverable (review interface)
- **Status:** waiting on the demo database choice and on whether there is a live demo laptop

## Headline

One claim, one decision

## Figure: one cropped screenshot with four callouts

From the claim page of a flagged synthetic claim. Callouts:

1. the original note at the top;
2. the parsed table ("Counted in total", "Unsure" with the model's best guess);
3. the flag explanation on the right: where, what, suggestion;
4. the two decision buttons, "No changes needed" and "Make changes", and the audit trail.

## Body (about 35 words)

The reviewer judges whether the reading needs changes, not whether to pay. Making changes unlocks the fields; every
change shows in the audit trail.

## Alternative content if a live demo laptop sits next to the board

Then one UI sheet (C3) is enough, and this sheet becomes **"Limits and next steps"**:

- **Limits.** Category definitions are ours, not yet confirmed by the client. The aligned test result was decided
  after the test. Reference answers were relabelled once.
- **Next.** (1) The client confirms the charge words in our code table. (2) The client labels a sample, part of it by
  two people, to measure agreement. (3) Reviewer decisions update the code table and examples; decisions used to
  update and decisions used to evaluate are kept apart. Until then, unconfirmed wordings are sent to a person.

## Sources (for checking; do not print)

- Claim page design: tasks 40e to 40g (see the project's checklist entries U17, U19, U21).
- Limits and next steps: `docs/eval/label_alignment.en.md`, "How to read the test result", items 5 and 7.

## Notes for polishing

- Same data rule as C3: synthetic only, unless Jake approves.
- "Unconfirmed wordings are sent to a person" describes rules version 1.12 (merged after the test). The tested system
  was version 1.11; do not imply the test numbers include it.
