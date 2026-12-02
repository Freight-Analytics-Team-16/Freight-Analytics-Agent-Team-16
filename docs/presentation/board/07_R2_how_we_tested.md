# Sheet 07 · R2 · How we tested

- **Position:** right wing, row 2
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** the test design, the honest story behind the numbers, and the limits
- **Covers:** course requirement 5 (evaluation)
- **Status:** draft ready; dense, trim in polishing (see the C4 alternative)

## Headline

One frozen run on unseen claims

## Body (about 130 words; cut to 120)

**Design.** Split by shipment: 908 development claims, 380 held-out test claims, no shipment in both. The system was
frozen, then run once on the test set.

**Reference answers.** An external LLM annotator labelled every number; a teammate checked 117 claims.

**What we learned.** The pre-registered mixed metric gave 47.7% recall. A second pass by the same annotator changed 43
of 170 category labels, so that figure mostly reflects unstable labels. The development and test labels had been made
under different processes. After aligning the annotator's word list with our frozen code table (rule fixed before
relabelling), numbers were unchanged and no category error passed silently.

**Limits.** Category definitions are not yet confirmed by the client; the alignment came after the test.

**Next.** Client confirms definitions; client double-labels a sample; reviewer decisions update the code table,
evaluated on decisions kept apart.

## Sources (for checking; do not print)

- Split sizes: `docs/deliverables/A1-dev-test-split/test_report.en.md` (dev 953 rows, 908 claims, 813 shipments;
  test 394 rows, 380 claims, 343 shipments; 0 shared shipments).
- Freeze and the one run: `docs/eval/final_check_method.md` section 14; tag `final-frozen` (commit `88bef28`).
- 117 checked claims: 77 the annotator was unsure of, plus 40 at random (`scratch/final/import_reference.py`).
- 47.7% [37.6, 58.0], 43 of 170, the alignment rule (commit `ef04b64`, committed before any relabel pack):
  `docs/eval/label_alignment.en.md`; `docs/eval/final_check_method.md` 14.7; `docs/eval/t54_test_counts.md`.
- Why the processes differed: development labels were corrected one by one against the code table during
  development, and the development annotators had a 25-word glossary; the test annotator had no category word list.

## Notes for polishing

- Required by the reporting stance: the 47.7% must appear, once, with its reason; it is not the headline.
- Write the cause as "the two splits were labelled under different processes". Do not write "the development set
  was wrong".
- "Reviewer decisions update the code table" is not model training; keep the words "code table".
- Cost of the aligned result, if space allows: of the 82 claims the cloud setup sent to a person, 34 needed one
  (precision 41.5%).
- Open limit, if space allows: on the development set the aligned standard still leaves 4 number misses, against 0 on
  the test set; the likely reason (the development sample over-represents hard cases) has not been checked.
- If the board gets a live demo laptop, sheet C4 becomes "Limits and next steps" (text in `10_C4_review_ui_claim.md`)
  and this sheet drops its last two paragraphs.
