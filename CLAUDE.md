# freight-lineitems

## Project
CMU Intro to AI client project (Team 16) for PPG. Convert the free-text explanations carriers give for freight invoice adjustments into structured line items, with internal-consistency checks and red flags for human reviewers.

## Scope (hard boundaries)
- In scope: parsing text, normalizing charge types to a taxonomy, internal-consistency checks, rolling line items up to the shipment (SAP BOL) level, consistency flags.
- Out of scope: deciding whether a charge should be paid. Never add approve, deny, or payment-recommendation logic or output fields.
- No carrier-specific rules in code (no `if carrier == ...`). Domain knowledge must apply across all carriers. Carrier phrasing lives in example data, not in code.

## Data
- Raw data: data/raw/AutoPay_Dispute_Data_20220815.xlsx. Confidential. Everything under data/ is git-ignored; never commit data or write real rows into tracked files.
- Key columns: `Descritipion` (sic, the free text), `Shipment Amount` (the original amount), `Carrier`, `SHIPMENT_GID` (one per SAP BOL).
- `Delta`, `Invoice Amount` and `Invoice Dups Removed` are the client's own spreadsheet estimates. They are read and stored only as a baseline for evaluation; no runtime step compares a reading with them, and they never reach the model.
- Dev/test split lives in data/processed/. Do not read, sample, or inspect the test split during development unless explicitly instructed.
- Redact personal data (names, emails) before any text is sent to an LLM.
- No session may open, list, or read `<external annotation folder>/` or any folder under it. Any script that touches the test split is written, not run; the user runs it.

## Architecture
- Python 3.12 managed with uv. Plain Python plus the official Anthropic SDK. No agent frameworks (no LangChain or similar).
- Deterministic tools handle parsing, validation, and reconciliation. The LLM only interprets text and decides which tools to call.
- The agent's only output path is `submit_line_items`, which rejects any amount that does not appear in the source text.
- Agent tools are closed: the agent gets no shell, file system, or network tools.

## Conventions
- Source code in src/freight_lineitems/, tests in tests/ using pytest.
- Every agent tool has type hints and a docstring written for an LLM reader: what it does, when to use it, arguments, return value, failure modes.
- Every tool has unit tests built from synthetic examples.
- Commands: `uv run pytest`, `uv add <package>`.
- Keep changes small and explain what changed and why.

- At the end of every task, copy its reports into `CC-response/` (local, git-ignored) and update the local index file there.

## Wrap-up checks
Before every task ends:
1. Card content is changed only in `docs/status/cards.yaml`; then the generator script (`sh scratch/status/run.sh`) regenerates both boards (Chinese and English). Generated Markdown is never edited by hand.
2. A card changes colour only with a test report of the matching level: light green needs in-sample evidence and a deliverable; dark green needs evidence from an independent sample or human review that meets a threshold written down in advance.
3. The threshold is written into the card's done criteria before the check is run.
4. A task that changes the structure of the flow updates `docs/status/flow_src/` and regenerates both flow diagrams with Archify.
5. The final report lists which cards changed, from what to what, and on which test report; with no change it says "status files checked, no change".

(In the public copy of the team repository, `docs/status/cards.yaml`, `scratch/status/` and `docs/status/flow_src/` are left out: they hold the Chinese board. `STATUS.md` and `WORKFLOW.md` are the generated English versions.)
