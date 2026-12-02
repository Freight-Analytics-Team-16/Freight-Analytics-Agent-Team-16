# Sheet 01 · L1 · The problem

- **Position:** left wing, row 1 (eye level)
- **Orientation:** A4 landscape (29.7 x 21 cm)
- **Purpose:** in five seconds, show what goes in and what comes out.
- **Covers:** the client requirement
- **Status:** draft ready; the example is synthetic

## Headline

Carrier notes explain invoice changes in free text

## Body (about 60 words)

When a carrier bills more than planned, it explains why in a short free-text note. A review team of about 70 people
reads these notes with no shared standard. One note can hold several charges, taxes, totals and amounts already
paid. We turn each note into clean line items that a reviewer can check.

## Figure: before and after (the main element of this sheet)

Left half, "What arrives" (a synthetic note, shown in a monospace font):

`PURCHASE TRANSPORTATION FEE $25.25 + HST $1.26 NIGHT BAY B`

Arrow to the right half, "What comes out":

| Amount | What it is | Counted in total | Charge |
|---|---|---|---|
| 25.25 | Charge | Yes | Purchased transportation |
| 1.26 | Tax (HST) | Yes | Tax |
| **26.51** | **Claimed now** | | |

## Sources (for checking; do not print)

- Example: `docs/reports/case_study_memo.md`, steps 4 and 7 (synthetic shipment `SHP-R4-PT-00`, fourth synthetic
  round, carrier name "Copper Finch Carriage" is synthetic).
- "About 70 people, no shared standard": kickoff meeting notes with the client (late September 2026).

## Notes for polishing

- A richer synthetic note (three or four charges, one amount already paid, one total) would show the problem better.
  The synthetic rounds in the repository have many; pick one and check its reading in the stored run before using it.
- Do not use a real note unless Jake approves real redacted examples.
