# Sheet 04 · L2 · What it does

- **Position:** left wing, row 2
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** the product in three "does" and two "does not"
- **Covers:** the client requirement and the scope agreed with the client
- **Status:** draft ready

## Headline

A parser, not a judge

## Body (about 100 words)

**It does**

1. **Extract.** Every amount in a note becomes a line item: what it is, whether it counts in the claim, and its
   charge category.
2. **Flag.** Anything unsure or unusual is sent to a person with the reason: a number read two ways, a total that
   does not add up, a possible duplicate.
3. **Show.** Results by carrier, shipment and claim. The reviewer confirms or changes the reading, and each change is
   recorded.

**It does not**

- decide whether a charge should be paid;
- compare across separate export files (each export is treated as complete).

## Figure (optional, small)

Three icons in a row (extract, flag, show), or none: the list is the content.

## Sources (for checking; do not print)

- Product framing and the two boundaries: client meeting of 2026-11-29 (presentation logic) and the scope document
  approved by the client in October 2026.
- "Each export is treated as complete": stated in the UI and in the Excel export (cross-batch history was not built).

## Notes for polishing

- Check the wording of the flag examples against the flag types the UI actually shows (`config/flag_types.yaml`).
- "Each change is recorded": the claim page has an on-page audit trail. Before writing "every action is logged and
  exportable", confirm the backend interaction log (task 40c part 2) is in the demo build.
