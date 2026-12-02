# Sheet 11 · R3 · Guardrails

- **Position:** right wing, row 3
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** what the guardrails do, shown with and without them
- **Covers:** course requirement 7 (safety guardrails, with vs without)
- **Status:** draft from the 10 November comparison; the final comparison (switching each guardrail off in turn) is
  still pending

## Headline

Guardrails make errors visible

## Body (about 100 words): draft based on the 10 November comparison

Same model, with and without guardrails, on 360 synthetic events and 100 development claims:

| | With guardrails | Without |
|---|---|---|
| Amounts not in the text | 0 records | 7 records |
| Misread events seen by a person | 26 of 27 | 0 of 37 |
| Hidden instructions flagged | 22 of 30 | none |

Without guardrails, every misreading passes unseen. Guardrails do not make reading more accurate; they make errors
visible and keep invented amounts out. Our preset bar for hidden instructions (27 of 30) was not met.

## Sources (for checking; do not print)

- `docs/deliverables/V3a-guardrails/test_report.en.md` (in-sample; plan and thresholds written before the run).
- 7 records = 3 on the synthetic set + 4 on the development sample (T1).
- Final comparison plan: `docs/eval/guard_ablation_plan.md` (commit `6ba9a86`); results pending (checklist G1;
  decision G2 open).

## Notes for polishing

- If the final comparison finishes in time, replace the table with its results and keep the same headline logic.
  If not, print this version and label it "10 November comparison, in-sample".
- Keep the "not met" line. Stating a missed bar is part of the evaluation story.
- This sheet sits on the bottom row. If the team prefers it more visible (graders look for requirement 7), swap it
  with R2.
