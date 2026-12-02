# What has to go to the team repository, and how

> Historical snapshot from 1 December. For subsequent integration, validation and delivery status, see the [2 December readiness audit](../../reports/final/final_readiness_audit_2026-12-02.md). Original entries below are retained as the handoff history.

State on 2026-12-01, evening.

- **Team repository:** `Freight-Analytics-Team-16/Freight-Analytics-Agent-Team-16` (public, as the course requires).
  Its `main` is `7eb7875` (PR #19, merged 30 November), built on the publish commit `7587f3e` of 29 November.
- **Local main branch** (`mvp-v1`, owner's machine): everything since then is local only. That includes the freeze
  (`final-frozen`), the test-day run records, the validation records and analyses (tasks 49 to 55), the fix merged
  after the test (rules version 1.12) and the label alignment record.

## Why the local branch is never pushed as it is

The team repository is not a copy of the local history. Each update is **one publish commit** whose parent is the
previous publish commit, with the merged file tree, cleaned and scanned before the push (this is how `5d577b0` on
16 November and `7587f3e` on 29 November were made). Older local commits still contain files that quote client text;
pushing the local branch, or the tag `final-frozen` (which points into that history), would publish them.

So:
- **Never** push `mvp-v1`, `final-frozen` or any other local branch or tag to the team remote. Never use
  `git push --tags`.
- **Never** merge the team `main` into a local working branch.
- Note: the local repository has an old tag also named `mvp-v1`; if a command must name the branch, write
  `refs/heads/mvp-v1`.

## Before any push (owner)

1. **Remove the archive branch with raw client data** [F13]. `archive/main-before-consolidation-2026-11-12` holds the
   client's raw Excel (all rows, including the test split). Delete the branch on GitHub, ask GitHub Support to purge
   cached views of the commit, and decide whom to inform. Until then, the repository link goes nowhere public (no QR
   code on the board, no link in the report).
2. **Take the budget ledger out of the public copy** [F11, part 1]. Decided on 29 November: development spending is
   not product. The precondition held (no claim was stopped by the budget in any of the six test runs). Not done in
   the 2026-12-02 publish: the ledger stays until the code change of `HANDOFF_OPEN_ITEMS.md`, A6; cost stays in the
   report only as an efficiency measure.

## The publish itself (a CC task, then the owner pushes)

1. CC builds a release branch whose parent is the previous publish commit (this time `7587f3e`, the publish of
   29 November), with one commit that holds the whole cleaned tree of the local main branch. This time the branch is
   `team-update-2026-12-02`.
2. What the teammates added on the team `main` after the previous publish is not merged locally. It comes together
   with the release when the pull request is merged on GitHub. Before that, CC lists the files both sides changed, so
   the teammate who opens the pull request knows where the conflicts are; nothing a teammate added may be lost in that
   merge.
3. CC cleans and scans that tree the same way as on 29 November (task 47's clean-up and scan scripts): no client
   text, no real IDs or amounts, no internal host names or addresses.
4. Things that must never be in it: `data/` (client data, run outputs), `CC-response/`, any handoff or test-material
   zip, `groups.md` and `groups.csv`, `.env`, `.claude/settings.local.json`, and untracked task files under
   `docs/tasks/` that were never scanned (some local-model tasks describe the home network).
5. The budget ledger is still in this publish: taking it out breaks tests that read the file directly (see
   `HANDOFF_OPEN_ITEMS.md`, A6).
6. CC runs the full test suite on the release tree and reports; CC cannot push (the project settings forbid it).
7. The owner pushes this one branch only (`git push team team-update-2026-12-02`; never `mvp-v1`, a tag or
   `--tags`); a teammate opens the pull request to `main` and merges it, as with PR #19.

## Optional

- **A public reference to the tested version.** Since `final-frozen` cannot be pushed, the publish commit message
  and the README can state "tested version: local commit `88bef28`, rules version 1.11", and the frozen file hashes
  are already in `docs/eval/frozen_assets.json` and the run manifests.
- **This board package** can go into the release under `docs/presentation/board/`, so the team polishes it in the
  repository. Only after step 1 of "Before any push".
