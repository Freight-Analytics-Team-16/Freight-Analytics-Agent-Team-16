# Poster board package: drafts for final polishing

Prepared 2026-12-01 for Team 16 (CMU Heinz, Intro to AI, Fall 2026). The board presents the freight claim parser
built for the client. These files are drafts: the structure, the numbers and the wording stance are settled; the
team polishes the words, draws the figures, takes the screenshots and lays out each sheet.

## What is in this package

| File | What it is |
|---|---|
| `00_README.md` | This file: layout, print rules, polishing rules |
| `01_L1_problem.md` to `11_R3_guardrails.md` | One file per printed A4 sheet, in reading order |
| `HANDOFF_OPEN_ITEMS.md` | Everything still open: decisions, missing material, who does what |
| `GITHUB_PUSH.md` | What has to be pushed to the team repository, and what must happen first |

## The board

Tri-fold board, 48 x 36 in (122 x 91.4 cm): left wing 30.5 cm wide, center 61 cm, right wing 30.5 cm.
Only whole A4 sheets are used (no strips, no cut sheets). Eleven sheets in three aligned rows:

| Row | Left wing (30.5 cm) | Center, column 1 | Center, column 2 | Right wing (30.5 cm) |
|---|---|---|---|---|
| 1 (eye level), all landscape | 01 L1 The problem | 02 TITLE (one sheet, centered across both columns) | | 03 R1 Results |
| 2, all portrait | 04 L2 What it does | 05 C1 Workflow | 06 C2 Tools and skill | 07 R2 How we tested |
| 3, all portrait | 08 L3 Data safety | 09 C3 Review UI: shipments | 10 C4 Review UI: claim page | 11 R3 Guardrails |

Reading order: left to right. Left wing = why and what; center = how; right wing = does it work.
The top row alone tells the story: problem, product, result.

**Measurements.**
- Row heights: 21 cm (landscape) + 29.7 cm + 29.7 cm = 80.4 cm. The board is 91.4 cm tall, so about 2.75 cm is left
  for the top margin, the two gaps and the bottom margin.
- Wings: the landscape sheet (29.7 cm) leaves only about 0.4 cm on each side of a 30.5 cm wing. It fits; place it
  carefully and keep it off the fold. Portrait sheets leave about 4.75 cm on each side.
- Center: two portrait columns (42 cm) leave about 19 cm, so about 6.3 cm for each of the three gaps. The title sheet
  is centered, with about 15.6 cm empty on each side.
- If only US Letter paper is available (21.6 x 27.9 cm), the same grid still fits.

## Print and type rules

People read the board standing 1 to 1.5 m away.

| Element | Minimum size |
|---|---|
| Title on the title sheet | 80 to 100 pt |
| Sheet headline | 40 to 48 pt |
| Body text | 24 pt |
| Figure labels, table text | 18 pt |
| Anything at all | 16 pt |

- Word budget: landscape sheet about 90 words plus one figure or table; portrait sheet about 120 words in all,
  figure labels included. Each sheet says one thing. If a draft is longer, cut words; never shrink the type.
- Print at 100% scale (no "fit to page"), on plain matte paper.
- Screenshots: never a full screen. A full screen shrunk to 19 cm has text about 1 to 2 mm high. Crop a region of
  about 600 to 800 screen pixels wide and add callouts.
- One consistent look across all sheets: same fonts, same headline position, same colours.

## Polishing rules

1. **English only.**
2. **No client data.** No real carrier text, no real shipment or order numbers, no real amounts, no screenshots of the
   development or test data. Use the synthetic examples named in the sheet files. Real (redacted) examples, the
   client's name and its logo only if Jake approves (see `HANDOFF_OPEN_ITEMS.md`). The course rules say client
   identity is confidential by default.
3. **Numbers.** Every number in the drafts comes from the file named under "Sources" in that sheet. Do not change a
   number without checking it there. Do not add numbers from memory.
4. **No spending figures.** Development and API spending does not go on the board (team decision).
5. **Keep the reporting stance** (decided by the project owner on 2026-12-01; details in `HANDOFF_OPEN_ITEMS.md`):
   - the headline is two sentences: numbers stage, then category stage with its condition;
   - the pre-registered 47.7% appears once, with its reason, and is not the headline;
   - never write "100% recall" on its own.
6. Each sheet file ends with "Notes for polishing": open questions and choices for that sheet.

Full validation report (not the presentation version): `docs/reports/final/validation_report.en.md`.
