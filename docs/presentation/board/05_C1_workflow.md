# Sheet 05 · C1 · Workflow

- **Position:** center, column 1, row 2
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** how a note becomes a checked reading; who does what (code, model, person)
- **Covers:** course requirement 1 (agentic workflow) and 2 (pretrained model)
- **Status:** draft ready; the figure has to be drawn

## Headline

Code decides what code can decide

## Figure: a top-down flow, seven boxes, three colours (code, model, person)

1. **Import** the client's Excel export (code)
2. **Prepare:** merge copies of the same note, mask names and emails, give every number an id (code)
3. **Screen** for hidden instructions in the note (model)
4. **Read:** label each numbered figure: what it is, counted or not, which charge; tools only (model)
5. **Check** the reading; if a mandatory check fails, send it back to the model, at most 2 times (code)
6. **Roll up** each shipment and raise flags (code)
7. **Review:** confirm or change; the decision is recorded (person)

Legend: grey = code, blue = model, orange = person.

## Body under the figure (about 40 words)

The model can only point to numbers that exist in the text. Everything that can be computed is computed by code.
Model choice: Claude Sonnet 5.5, a local Gemma model, or a hybrid of both.

## Sources (for checking; do not print)

- `docs/reports/case_study_memo.md` (the 12 steps on one synthetic note; this sheet merges them into 7).
- `docs/reports/final/technical_requirements.md`, rows 1 and 2: repair rounds `max_repair_rounds` 2, `max_turns` 14
  (`config/rules.yaml`, `agent`).
- `docs/flow.md`, `docs/architecture.md`.

## Notes for polishing

- The case study memo has a ready flowchart (mermaid) with the same colour logic; it can be the starting point.
- Keep the box texts to five words or fewer at 18 pt.
