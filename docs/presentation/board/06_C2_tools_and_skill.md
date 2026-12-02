# Sheet 06 · C2 · Tools and skill

- **Position:** center, column 2, row 2
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** the custom tools and skill folders the model works with
- **Covers:** course requirement 3 (at least five custom tools with LLM-facing docstrings) and 4 (skill folder)
- **Status:** draft ready

## Headline

Six closed tools, three skills

## Body (about 110 words): a two-column table

| Tool | What it lets the model do |
|---|---|
| `submit_line_items` | Answer; the only way out. Rejects any amount not in the text |
| `lookup_charge_code` | Match a charge phrase to the code table |
| `calculate` | Do arithmetic in code, not in its head |
| `report_uncertainty` | Say what it cannot read reliably; that goes to a person |
| `submit_screen_result` | Report hidden instructions found in a note |
| `submit_spaced_numbers` | Settle amounts written with spaces, such as "$ 8 400.00" |

No tool can run a shell, open a file or reach the network.

**Skill folders:** `freight-dispute-line-items` (core instructions, topic notes chosen per note, worked synthetic
examples), `screening-for-instructions`, `reading-spaced-numbers`.

## Sources (for checking; do not print)

- `docs/reports/final/technical_requirements.md`, rows 3 and 4.
- Tool definitions: `src/freight_lineitems/tools.py` (first four), `src/freight_lineitems/screen.py`,
  `src/freight_lineitems/spaced.py`.
- Skill folders: `skill/freight-dispute-line-items/SKILL.md`, `skill/screening-for-instructions/SKILL.md`,
  `skill/reading-spaced-numbers/SKILL.md`; routing in `src/freight_lineitems/skilltext.py`.

## Notes for polishing

- Optionally show one tool docstring excerpt (three lines, 18 pt) to make "written for an LLM reader" visible.
  Copy it from the source file; do not paraphrase.
- `technical_requirements.md` lists five tools; `submit_spaced_numbers` was added later (task 43). Six is correct now.
