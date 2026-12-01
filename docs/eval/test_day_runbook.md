# Runbook for the day of the test run

Task 26 section 6; task 37: three groups and two halves (`docs/eval/final_check_method.md` section 7). Follows the
method's section 5.4 with section 7.1. Rehearsed on 2026-11-27 on a temporary branch with the dev split and the
round-4 mock in place of the test split (stored readings in place of the model); the branch and its tag were deleted
afterwards. The three groups were rehearsed on 2026-11-28 (task 37) with the readiness check on 12 public-mock claims
each (Sonnet, the local model on the GPU machine, and the hybrid path with one claim sent on to Sonnet). Task 38
rehearsed the whole day in a temporary clone with a fake model (`scratch/final/rehearse_test_day.py`; also run by
`tests/test_t38_rehearsal.py`): pack, reference recorded before the freeze, frozen-asset fingerprints, tag, the six
runs with each manifest committed before the next, import, groups, classing and the final table. Before task 38 two
runs in a row had never been rehearsed, and the second was refused (audits A01 / F-01). Task 41 (after the two
re-checks) ran the rehearsal again with the cumulative budget stop, the exact coverage check and the frozen-tree check
before the scoring.

**OWNER** = the project owner runs it in person (it calls the paid API, reads the test split, or reads the external
annotator's folder). Everything else can be done by anyone, including Claude Code.

Placeholders: `<WORK>` = the `--work` directory given to `final_check.py pack --split test` when the pack for Codex
was made (it holds `key.json` and `pack/`): **`data/interim/final/test`**, relative to the repository root (task 41;
there since 2026-11-27). Claude Code's deny rules (task 38, `.claude/settings.json`; on this machine also
`.claude/settings.local.json`) refuse any read of that folder and any shell command that names it, so steps 6, 7, 9
and 11 are typed by the owner in a terminal, as written below (the variables `WORK` and `CODEX` are set in step 6
and used again in steps 7 and 9; set them again in a new terminal). `<CODEX>` = the external annotator's folder. `<S1>`, `<S2>`, `<L1>`,
`<L2>`, `<H1>`, `<H2>` = the `run_id` in the manifests of step 5 (S = sonnet, L = local, H = hybrid; 1, 2 = the half):
`docs/eval/final_run_manifest_h<half>_<group>.json`. Output goes under `data/interim/final/test/` (git-ignored).

## Groups and halves (method 7.1)

- **sonnet**: the frozen system (Sonnet). **local**: gemma4:e2b only, on the GPU machine. **hybrid**: gemma4:e2b
  first; claims with "Model unsure" or "No reading" read again by Sonnet.
- The group is named by `--group`; no environment variable selects or configures it. Every `FL_` variable except
  `FL_ALLOW_TEST_SPLIT` (and `FL_BUDGET_CAP_USD` if the owner raises the cap) must be unset, for every group.
- `run_test_once.py` cuts the test split into two halves itself (`--half 1` or `--half 2`; whole shipments, a fixed
  hash rule). Each half is run once by each group: six runs, six manifests, each committed before the next run.

## Is the GPU machine online? (needed by the local and hybrid groups)

1. `curl -s -m 5 http://192.0.2.2:11434/api/version` prints `{"version":"0.40.19"}`. No answer: the machine is off,
   asleep or off the 2.5G link; wake it, then restart the server with
   `ssh gpu-host 'powershell -File C:\ProgramData\Remote-Admin\restart-ollama.ps1'` (about 7 s; it waits until
   `/api/version` answers).
2. The model and its digest: `curl -s -m 5 http://192.0.2.2:11434/api/tags | python3 -c "import json,sys;
   print([m['digest'][:12] for m in json.load(sys.stdin)['models'] if m['name']=='gemma4:e2b-it-q4_K_M'])"` prints
   `['b37049369adf']` (the digest locked in `config/local_models.yaml`). Anything else: stop; do not pull or change
   the model.
3. The formal check is step 4b (`readiness_check.py --group local`): version, constrained-output probe and digest,
   through the same code the run uses. `run_test_once.py` repeats it before it reads the test split and refuses on
   any failure.

## Before the day

- Codex has turned the reviewer's workbook into `corrections.csv`, `review.csv` and `unconverted.csv` in `<CODEX>`
  (formats: `scratch/final/import_reference.py` docstring; the instruction to paste is in the task-26 report).
  Anything in `unconverted.csv` is resolved with the reviewer, or the import is run with `--allow-unconverted` and
  the items are reported apart.
- The tracked tree must be clean: `run_test_once.py` refuses any uncommitted change to a tracked file (found in the
  rehearsal: an uncommitted edit to a task file blocked it). Commit or drop such edits first.
- `.env` holds only `ANTHROPIC_API_KEY` (task 38: no other line of it is loaded; `FL_ALLOW_TEST_SPLIT` or
  `FL_ALLOW_RAW` in it is an error). No `ANTHROPIC_*` variable other than the key, and no proxy or `SSL_CERT_*`
  variable, may be set: `run_test_once.py` refuses them and records the client's base URL.
- The six runs book their cost in the git-ignored `data/interim/autorun/budget_ledger_final.jsonl`, never in the
  tracked `docs/autorun/budget_ledger.jsonl`; the budget check adds both. Do not change `--est` or `--workers` between
  runs (each manifest records them). **Do not move, edit or delete the formal ledger between two runs** (task 41,
  N-08): the next run would count less than was spent. It is merged into the tracked ledger once, in step 11.
- Budget (task 41, audit N-01): `--est 0.03` for every run (the sonnet and hybrid groups refuse an estimate below
  0.01). Each run reserves `--est` x its claims when it starts (released when it ends) and is refused before reading
  anything if spent + reservation would pass the cap; during the run a new model call is stopped only when the
  cumulative spending (both ledgers, the run's measured cost, and the largest call so far x the workers) would pass
  the cap (method 10.1). At the ledger of 2026-11-29 ($117.65 spent, cap $140, room $22.35) and about 190 claims per
  half:

  | Run | Reserved at start | Expected cost | Spent after (expected) |
  |---|---|---|---|
  | sonnet half 1 | $5.70 | $2.5 to $3 | about $120.6 |
  | sonnet half 2 | $5.70 | $2.5 to $3 | about $123.6 |
  | local half 1, half 2 | $0 | $0 | about $123.6 |
  | hybrid half 1 | $5.70 | under $0.5 | about $124.1 |
  | hybrid half 2 | $5.70 | under $0.5 | about $124.6 |

  The largest reservation check is the last hybrid run: about $124.1 + $5.70 = $129.8, under $140. The stop during a
  run would need about $16 more than expected; it is not expected to trigger. If the two sonnet halves together cost
  more than about $11.5 (four times the estimate), a later reservation can be refused before anything is read: stop
  and report; the owner may raise the cap to $145 with `FL_BUDGET_CAP_USD=145` for every remaining run (task 19), and
  never lowers `--est`.

## Steps

| # | Who | Command | Expect | Rehearsal |
|---|---|---|---|---|
| 0 | anyone | `hostname && cd ~/Projects/freight-lineitems && git status --short --untracked-files=no` | no output from `git status` | |
| 1 | **OWNER** | `uv run python scratch/final/check_key.py` | `key check OK: model claude-sonnet-5-5 ...` (one tiny call, well under one cent). On `FAILED`, stop and fix the key. | 2026-11-28: OK |
| 2 | anyone | edit `config/rules.yaml` `rollup`: `same_charge_later`, `notify_on_supersede`, `balance_due_ratio` to the client's answers (defaults where none); `git commit -am "switches set to the client's answers (meeting 2026-11-29)"` | | 0 s |
| 3 | anyone | `uv run pytest -q` | all pass (on 2026-11-28, task 37: 680 passed, 3 skipped, browser tests included) | 12 s (with a switch changed; 7 failed before the task-26 fix) |
| 4 | **OWNER** | `uv run python scratch/final/freeze_assets.py --write && git add docs/eval/frozen_assets.json && git commit -m "freeze: frozen-asset fingerprints" && git tag final-frozen && for g in sonnet local hybrid; do for h in 1 2; do uv run python scratch/final/run_test_once.py --check --group $g --half $h; done; done` | `freeze_assets.py` prints the SHA-256 of the worked examples (must say `dev_redacted`), the skill folder and the system prompt (task 38; it refuses with the synthetic examples). `would run` six times. It refuses while any behaviour-changing environment variable is set, in the environment or in `.env` (the 13 of `pipeline.BEHAVIOUR_ENV`: `FL_SKILL_LAYOUT`, `FL_REDACTION_ENGINE`, `FL_SCREENING`, `FL_TAXONOMY_LAYOUT`, `FL_LLM_BACKEND`, `FL_LOCAL_*`), and names it; run `env \| grep ^FL_` and unset every one except `FL_ALLOW_TEST_SPLIT` before step 5. | 0 s |
| 4b | **OWNER** | GPU machine online (section above), then `for g in sonnet local hybrid; do uv run python scratch/final/readiness_check.py --group $g; done` (task 32, task 37). Do not continue until each prints `READY`. | four layers per group, each item PASS; last line `READY`. On `NOT READY: <reason>` stop: nothing of the test split has been read; fix the reason (key, server, digest, budget, environment) and run that group again. Layer 3: sonnet one tiny call; local the server's version, probe and model digest; hybrid both. Layer 4: a trial run of 12 public-mock claims through the group's path (booked in the git-ignored `data/interim/readiness/budget_ledger_trials.jsonl`, so the frozen tree stays clean; the record of each check is in `data/interim/readiness/records.jsonl`). | 2026-11-28 (task 37, `--rehearsal`, before the freeze): all three READY. Trial of 12 claims: sonnet 21.7 s, $0.13; local 14.8 s, $0; hybrid 27.8 s, $0.06 (1 claim sent on to Sonnet, its local reading had No reading) |
| 5 | **OWNER** | Six runs, in this order, each followed by committing its manifest: for `g` in `sonnet`, `local`, `hybrid` and `h` in `1`, `2`: `FL_ALLOW_TEST_SPLIT=1 uv run python scratch/final/run_test_once.py --owner-allows-held-out-split --group $g --half $h --est 0.03` then `git add docs/eval/final_run_manifest_h${h}_${g}.json && git commit -m "final test run manifest: half $h, $g"`. The next run refuses while a written manifest is not committed (task 38). | manifest printed each time. Estimates per half (about 190 claims): **sonnet** about 4 to 5 min and $2.5 to $3 at API prices (from the round-4 mock: 122 claims, 2 min 42 s, $1.71); **local** about 3 to 5 min, $0 (L5: 360 claims in 6 min; trial 1.2 s per claim); **hybrid** the local time plus about 1 min, under $0.5 (Sonnet reads only the claims sent on: 1 of 12 in the trial, at about $0.01 to $0.06 each). Six runs: about 25 to 35 min and $6 to $7 in all. | 2 to 3 s (stored readings, no model) |
| 6 | **OWNER**, in a terminal | `cd ~/Projects/freight-lineitems && WORK=data/interim/final/test && CODEX="<external annotation folder>" && uv run python scratch/final/import_reference.py --work "$WORK" --answers "$CODEX/answers.csv" --corrections "$CODEX/corrections.csv" --review "$CODEX/review.csv" --unconverted "$CODEX/unconverted.csv" --out "$WORK/import"` | SHA-256 matches the record (the default record file, committed); it refuses until the tree is the frozen commit plus the six manifests (task 41, N-02) and all six manifests are committed and consistent (`scratch/final/manifests.py`, method 8.7 and 10.2: one frozen commit (the tag's), test split and rules version (the frozen one), well-formed identity fields, the same shipments per half, the run outputs' checksums, the manifests' counts equal to the runs', no shipment in both halves, the claims of the two halves of each group equal to the pack's claims exactly, the pack and the key agreeing) and the pack's number ids equal every run's number table; counts printed; error rate of Codex when confident with its interval | 1 to 2 s |
| 7 | **OWNER**, in a terminal | `uv run python scratch/final/disagreements.py group --work "$WORK" --run <S1>,<S2> --reference "$WORK/import/reference_answers.csv" --out "$WORK/groups"` | `groups.md`, `classification_template.csv` (the sonnet group's disagreements, both halves; method 7.2); the same checks as step 6 first | 1 s |
| 8 | owner and team | read `groups.md`; fill `class`, `guideline_settles`, `resolution` (and `fixed_value`) in a copy of `classification_template.csv` saved as `classification_filled.csv` (rules: `disagreements.py` docstring; method 5.3) | every group classified | (simulated) |
| 9 | **OWNER**, in a terminal | `uv run python scratch/final/disagreements.py final --work "$WORK" --run <S1>,<S2> --reference "$WORK/import/reference_answers.csv" --out "$WORK/groups" --classification "$WORK/groups/classification_filled.csv" --import-report "$WORK/import/import_report.json" --group-run sonnet=<S1>,<S2> --group-run local=<L1>,<L2> --group-run hybrid=<H1>,<H2>` | the same checks as step 6 first; `final_tables.json` records the commit it ran on (`scored_with`: head and frozen commit; task 41). `final_summary.md` (counts only) and `final_tables.json` (`scratch/final/report_final.py`; method sections 4, 7, 8): silent misreads first for every group and variant; per group and variant the four cells by page state, the claims Parsed on the page in a flagged shipment, by flag type, by model, balance amounts by arithmetic, recall with positives and interval, FOR, precision, met / not met or no conclusion below 20 positives; the limits. `--run` must be the sonnet runs and `--group-run` the three groups' runs of the manifests | 1 to 2 s (dev trial, 2026-11-28) |
| 10 | **OWNER** | copy the counts of `final_summary.md` (in `$WORK/groups`) into the final report; no text from `data/` goes into a tracked file | | |
| 11 | **OWNER**, in a terminal, after step 9 | `uv run python scratch/final/merge_final_ledger.py --dry-run && uv run python scratch/final/merge_final_ledger.py && git add docs/autorun/budget_ledger.jsonl && git commit -m "budget: the six test-split runs"` (task 41, N-08) | the dry run prints 6 formal entries and their cost; the merge appends each run not yet in the tracked ledger and renames the formal ledger to `budget_ledger_final.merged-<time>.jsonl`, so nothing is counted twice; later development runs count the six runs against the cap. Not before step 9: the tracked tree must stay the frozen commit until the scoring is done | (tested, `tests/test_t41_checks.py`) |

## If something goes wrong

- Step 4b says `NOT READY`: the line names the layer and the item; the later layers were not run. Fix it and run step 4b again for that group; a trial run is never counted as an attempt of step 5 (its run name is `readinessTrial`).
- The GPU machine stops answering during a local or hybrid run: the claims it could not read get "No reading" (local) or are sent on to Sonnet (hybrid); the run still writes its manifest. If the run itself dies without a manifest, bring the server back (section above) and run the same command once more.
- Step 1 fails: nothing else has happened; fix the key and start again.
- Step 3 fails: do not tag. A failure after the switch change means the switch value is invalid
  (`test_the_switches_in_rules_yaml_are_valid`) or a real problem; fix before the freeze.
- Step 5 dies part-way without a manifest: run the same command once more (the script allows one more attempt of
  that half and group and names the earlier one in the manifest; a third is refused). Do not change anything in between.
- Step 5 refuses with "HEAD is not tagged": something other than a run manifest was committed after the tag. Do not
  re-tag; report it.
- Step 6 refuses: read the list it prints. A SHA-256 mismatch means `answers.csv` changed after it was recorded:
  stop and report it; do not re-record.
- Steps 6, 7 or 9 refuse with "the tracked tree has changes" or "files changed since the freeze": the scoring code
  is not the frozen code. Undo the change (`git status`, `git diff final-frozen HEAD --stat`); do not commit around
  it. A refusal naming claims "not in the annotation pack" or "in neither half" means the pack and the six runs do
  not hold the same claims: stop and report; never score a part of the runs.
- A manifest shows `claims_stopped_by_budget` above 0: those claims were sent for review without a full reading
  (method 10.1); report the number with the results. Do not run that half again.
- No rule, prompt, skill text, threshold or switch is changed after step 5 (method section 1).

## What the rehearsal does not cover

- The model calls of step 5 on the test split: the 2026-11-27 rehearsal replayed stored readings, so the injection
  screening and the model's own uncertainty reports were not re-made (3 of 101 dev items were routed differently for
  that reason alone). The 2026-11-28 readiness trials did call the models, on 12 public-mock claims per group.
- The real files of `<CODEX>`: their formats are fixed by the instruction to Codex; the rehearsal used generated
  stand-ins.
- The task-38 rehearsal used a fake model and a synthetic test split of 9 claims in 8 shipments; it shows that the
  steps run in order and bind to each other, not how the models read.
