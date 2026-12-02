# Sheet 09 · C3 · Review UI: shipments

- **Position:** center, column 1, row 3
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** show where a reviewer starts: what was processed, what needs a look
- **Covers:** the client deliverable (review interface)
- **Status:** waiting on the demo database choice

## Headline

Start from the shipments

## Figure: one cropped screenshot with three callouts

Take it from the Shipments page after an import. Crop about 600 to 800 screen pixels wide. Callouts:

1. counts of shipments and claims processed in this import;
2. the spot-check rate and the "Start review" button;
3. a flagged shipment next to an unflagged one.

## Body (about 40 words)

Import the client's export, and every claim is parsed in the background. Flagged claims go to review with their
reason; a set share of unflagged ones is drawn for spot checks.

## Sources (for checking; do not print)

- UI: `uv run freight-app`; import entry described in task 42 (Shipments, Import an export).
- Layout decisions: client meeting materials of 2026-11-29.

## Notes for polishing

- **Data:** the screenshot must not show real client text, carrier names or amounts. Use a database built from a
  synthetic round (for example the fourth synthetic round), unless Jake approves real redacted examples.
- Which database the demo uses is still open (status page item U56). Decide that first, then take both UI
  screenshots (this sheet and C4) from the same database.
- Check the button labels on the screenshot against the current build before printing.
