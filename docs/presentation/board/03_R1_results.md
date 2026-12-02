# Sheet 03 · R1 · Results

- **Position:** right wing, row 1 (eye level)
- **Orientation:** A4 landscape (29.7 x 21 cm)
- **Purpose:** the main result, in two sentences and one small table
- **Covers:** course requirement 5 (evaluation)
- **Status:** draft ready

## Headline

No wrong number passed silently on the held-out test set

## Body: the main message, exactly two sentences (keep both)

1. **Numbers:** on 380 held-out claims, no wrongly read number passed without a flag, in all three model setups and
   under every reference answer we used.
2. **Charge categories:** under the category definitions frozen in our code table, no wrong category passed without
   a flag either; whether those definitions are the ones the client wants still needs the client to confirm.

## Table

| Setup | Model | Claims sent to a person | Wrong numbers passed silently |
|---|---|---|---|
| Cloud | Claude Sonnet 5.5 | 21.6% | 0 of 298 passed (95% upper bound 1.3%) |
| Local | Gemma 4 E2B, 4-bit, one desktop GPU | 65.3% | 0 of 132 passed |
| Hybrid | Local first; unsure claims re-read by Sonnet | 50.5% | 0 of 188 passed |

Footnote line (18 pt): "Pre-registered mixed metric: 47.7% recall; see How we tested."

## Sources (for checking; do not print)

- `docs/eval/t54_test_counts.md` (test-split counts, three groups, three reference answers): matrix 1 and 3-number
  rows have FN 0 for every group and every reference; sent shares 82/380, 248/380, 192/380; FOR 0% with n 298, 132,
  188 and Wilson upper bounds 1.3%, 2.8%, 2.0%.
- `docs/eval/label_alignment.en.md`, "Summary" and "How to read the test result".
- Models: run manifests `docs/eval/final_run_manifest_h1_*.json` (`claude-sonnet-5-5`, `local:gemma4:e2b-it-q4_K_M`).

## Notes for polishing

- "Wrong numbers passed silently" = the claim needed a person because of a number, and the system passed it without a
  flag. If you rename the column, keep that meaning.
- The second sentence must keep its condition ("under the category definitions frozen in our code table ... needs the
  client to confirm"). Without it, the sentence overclaims.
- Do not add a "100% recall" headline. Do not move the 47.7% here beyond the footnote.
- The local setup sends two thirds of claims to a person; that is the honest cost of the local model, and the
  hybrid row shows the middle ground. Keep all three rows.
