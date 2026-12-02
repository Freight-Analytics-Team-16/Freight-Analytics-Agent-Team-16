# Sheet 08 · L3 · Data safety

- **Position:** left wing, row 3
- **Orientation:** A4 portrait (21 x 29.7 cm)
- **Purpose:** how client data was protected and how test data was kept clean
- **Covers:** course requirement 6 (client data protection or simulated data)
- **Status:** draft ready; one claim blocked until the archive branch is removed (see notes)

## Headline

Client text stays protected

## Body (about 110 words)

- **Masked before any model call.** Names and emails are replaced by placeholders; digits are never changed.
- **Local option.** A local model on one desktop GPU reads the notes; no text leaves the company.
- **Out of the code repository.** Client data is never committed; tracked files are scanned before every push.
- **A clean test.** The test claims were split off by shipment and not opened until the system was frozen.
- **Synthetic data for development tests.** Generated to follow the wording found in real notes, plus planted hidden
  instructions to test the screening.

## Sources (for checking; do not print)

- `docs/reports/final/technical_requirements.md`, row 6.
- Redaction: `src/freight_lineitems/textprep.py` (`redact`), `config/rules.yaml` (`redaction`); measured on
  synthetic names: miss rate 10.9%, 0 records with altered digits (`docs/deliverables/V3a-guardrails/test_report.en.md`,
  T5).
- Split: `docs/deliverables/A1-dev-test-split/test_report.en.md`.

## Notes for polishing

- **Blocker for the third bullet:** an old branch of the public team repository
  (`archive/main-before-consolidation-2026-11-12`) still holds the client's raw Excel. Until it is removed, the
  sentence "Client data is never committed" is not true for the team repository. See `GITHUB_PUSH.md`.
- Honesty about masking: the masking misses about 1 name in 9 on synthetic names. If space allows, say "masked
  (misses about 1 name in 9 in our test)" rather than implying it is perfect.
