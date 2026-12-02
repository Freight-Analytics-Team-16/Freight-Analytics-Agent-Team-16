# PR #21: conflict resolution and integration checks

Yingxia authorized applying the newer release implementations after checking the
modification times and differences. This is not a direct approval from Zizhang.
PR #21 integrates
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

## Decision and timestamp check

The release publish commit `f423c4c` is dated 2026-12-01 21:31:25 US Eastern.
The previous main implementation of the CSV/rule-sheet additions is `09773f1`,
dated 2026-11-30 00:22:13 US Eastern. The README on main was updated at
2026-11-30 22:30:47 US Eastern (`8e11d82`). Publication timestamps alone do not
prove correctness: the implementation differences were also inspected. The
release preserves the earlier functionality and adds the protections below.

The `write_outputs` function is in `src/freight_lineitems/pipeline.py`; search
for `def write_outputs`. Its complete file is retained from the release.

The proposed behavior is to retain completed database/JSON outputs when a derived
CSV export fails, record that failure, and allow CSV rebuilding. This proposal
introduces no new interpretation, payment or category-selection logic.

All seven conflicts are resolved in the isolated integration worktree. Code
conflict files match the release versions exactly; README retains the integrated
project report. Temporary deployment files match main exactly. Final merge into
main was a separate action from this resolution. See the subsequent delivery record below.

## Checks before completing the integration

1. Apply the authorized resolutions and verify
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

## Recorded integration result

All seven conflicts were resolved and PR #21 was merged into main as `5e7f91e`.
The presentation installation was updated. See [integration checks and the unresolved browser limitation](integration_dec02_checks.md)
for actual test counts and the supplemental manual persistence/export/import check,
and [the post-merge handoff record](post_merge_handoff_check.md) for the updated app check.
The preceding proposal/checklist is retained as the resolution history.
