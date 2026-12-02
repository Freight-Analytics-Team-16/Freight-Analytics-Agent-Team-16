# PR #21: proposed conflict resolution — awaiting Zizhang's confirmation

This is a proposal, not an approved or completed merge. PR #21 integrates
`team-update-2026-12-02` into `main`. Preserve the existing ngrok temporary
deployment; do not replace it with the earlier prototype.

## File-by-file proposal

| File | Proposed resolution |
|---|---|
| `README.md` | Combine main's project report, team, research reference and temporary-deployment instructions with the release's validation links. The integrated README is already committed to the PR branch. |
| `config/rule_sheet_text.en.yaml` | Keep the December 2 release version, including wording for the v1.12 category-review flags. |
| `scratch/rules/build_rule_sheet.py` | Keep the release generator, including the category-review settings section. |
| `docs/rule_sheet.en.md` | Regenerate with the matching generator and configuration; verify the generated sheet is up to date. Do not manually edit generated wording. |
| `src/freight_lineitems/export_csv.py` | Keep the release version: combined-charge amounts contribute to the summable column once; writes are atomic; CSVs can be rebuilt from JSON without a model call. |
| `tests/test_export_csv.py` | Keep the release's corresponding regression tests, including combined-charge totals, export-failure recovery and partial-write protection. |
| `src/freight_lineitems/pipeline.py` | In the conflicting `write_outputs` block, keep the release implementation exactly. Preserve `try/finally` connection closure and `counts["csv_export"] = write_csvs(out_dir, facts, review)`. Do not restore main's older direct CSV-writer call. |

## Decision requested from Zizhang

Please confirm or correct the proposal above, especially that the release's
`write_outputs` block is the intended implementation to preserve. The function is
in `src/freight_lineitems/pipeline.py`; search for `def write_outputs`.

The proposed behavior is to retain completed database/JSON outputs when a derived
CSV export fails, record that failure, and allow CSV rebuilding. This proposal
introduces no new interpretation, payment or category-selection logic.

Confirmation has **not** yet been received. The integration worktree has six
resolutions staged locally; `pipeline.py` remains unresolved. These local stages
are not a merge commit, so GitHub still lists the conflicts.

## Checks before completing the integration

1. Obtain the core-code confirmation, apply the agreed resolutions, and verify
   there are no remaining conflict markers or unresolved index entries.
2. Regenerate/check the rule sheet and run the full test suite, including the CSV
   and existing temporary-deployment tests. Record actual results and limitations.
3. Check the synthetic offline review workflow and temporary sharing startup.
   No held-out data or paid model reruns are required for this integration check.
4. Verify deployment files remain consistent with main and preserve the host's
   private configuration; do not restart its running app/tunnel during review.
5. Update the PR with the resolution and verification record before merging.

The original held-out evaluation covers rules v1.11. The release includes the
post-validation v1.12 fix; integration tests do not independently validate its
model accuracy.

Status files checked, no change.
