# Runbook for the day of the test run

**What is frozen (task 48, task 49):** the last commit of branch `final-2026-11-30` that the re-audit approves. The
branch starts at `integration-2026-11-29` (c4da587, task 47's merged state) and adds the team's three commits from the
team repository's `main` (b66d831 and 09773f1: CSV exports, offline demo, rule sheet; a5edfac: validation record),
cherry-picked, task 48's preparation and task 49's fixes of the final audit. The team repository's `main` is the public
copy of the same content and is never merged here. Step -1 moves `heads/mvp-v1` to that commit after checking it is
the approved one (its full id is set as `EXPECTED` there; it cannot be written in this file, which is part of the
commit); every later step runs in `~/Projects/freight-lineitems` on it.
Budget cap for every formal run: `FL_BUDGET_CAP_USD=180` (owner, 2026-11-30: the test-split validation may spend at
most $50 in all; task 49: $131.18 in the tracked ledger + $50, less the readiness trials booked apart, gives $180; see
"Before the day"). `run_test_once.py` refuses to run without it.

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
and 11 (and step 3a) are typed by the owner in a terminal, as written below. Step 6 sets the variables `WORK`,
`CODEX` and `S1`, `S2`, `L1`, `L2`, `H1`, `H2` (the `run_id` in the manifests of step 5, S = sonnet, L = local,
H = hybrid, 1 and 2 = the half: `docs/eval/final_run_manifest_h<half>_<group>.json`); steps 7 and 9 use them; in a new
terminal run step 6's first block again. `<CODEX>` = the external annotator's folder. Output goes under
`data/interim/final/test/` (git-ignored). Every command is in a code block outside the tables, so it can be copied as
it is (task 49, audits E-06, E-09).

## Groups and halves (method 7.1)

- **sonnet**: the frozen system (Sonnet). **local**: gemma4:e2b only, on the GPU machine. **hybrid**: gemma4:e2b
  first; claims with "Model unsure" or "No reading", and (task 49) claims whose digits separated by spaces the local
  model left undecided or could not classify (`NUM.SPACE.UNDECIDED`, `NUM.SPACE.NOT_CLASSIFIED`), read again by Sonnet.
- The group is named by `--group`; no environment variable selects or configures it. Every `FL_` variable except
  `FL_ALLOW_TEST_SPLIT` and `FL_BUDGET_CAP_USD` must be unset, for every group. `FL_BUDGET_CAP_USD=180` is set for
  every formal run and for steps 4 and 4b (owner, 2026-11-30: at most $50 for the test-split validation; it replaces
  the cap of $145 agreed on 2026-11-15, task 19). Step 3 runs the tests without it.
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

- The re-audit's report names the approved commit by its full 40-digit id; keep it at hand for step -1.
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
- Budget (task 41, audit N-01; recomputed in task 49 for the cap of 2026-11-30): `--est 0.03` for every run (the
  sonnet and hybrid groups refuse an estimate below 0.01) and `FL_BUDGET_CAP_USD=180` for every run (owner,
  2026-11-30: the test-split validation may spend at most $50 in all; task 49: the formal runs may book at most
  $180 - $131.18 = $48.82, which leaves about $1.2 of the $50 for the readiness trials, booked apart: $0.38 so far
  (task 48: $0.19; task 48 supplement: $0.19) and about $0.2 in step 4b; `budget.py` reads the variable as it is, with
  no upper limit; `run_test_once.py` refuses to run without it, and the six manifests must name the same cap). Each
  run reserves `--est` x its claims when it starts (released when it ends) and is refused if spent + reservation
  would pass the cap; this check comes after the run has read its half of the test split and before any model call
  (task 49, Codex's record: the runbook and method 10.1 said "before reading anything"; the checks of `--est` and of
  the cap variable do come before the read). The local group reserves nothing. During the run a new model call
  (screening, the spaced-number step or reading) is stopped only when the cumulative spending (both ledgers, the
  run's measured cost, and the largest call so far x the workers) would pass the cap (method 10.1, 11).
  At the tracked ledger of 2026-11-29 (**$131.18** spent, 180 entries; the last entry is task 43's of 2026-11-29),
  cap $180 (room $48.82) and about 190 claims per half (reservation 190 x $0.03 = $5.70). Expected cost per sonnet
  half: 190 x $0.012 to $0.014 = **$2.3 to $2.7** (dev, task 42's two imports on 2026-11-29: 908 claims, $10.38, $0.0114
  per claim, before task 43; task 43's spaced-number call adds $0.003 to $0.006 on the 11% of claims with digits
  separated by spaces, about $0.0005 per claim on average; the round-4 mock's $0.014 per claim as the upper end). The
  "after" column takes the upper end of each run:

  | Run | Reservation check at start (spent + reserved, must be <= $180) | Expected cost | Spent after (expected) | Room after |
  |---|---|---|---|---|
  | sonnet half 1 | $131.18 + $5.70 = $136.88 | $2.3 to $2.7 | about $133.9 | about $46.1 |
  | sonnet half 2 | $133.9 + $5.70 = $139.6 | $2.3 to $2.7 | about $136.6 | about $43.4 |
  | local half 1, half 2 | $136.6 + $0 (no reservation) | $0 | about $136.6 | about $43.4 |
  | hybrid half 1 | $136.6 + $5.70 = $142.3 | under $0.7 | about $137.3 | about $42.7 |
  | hybrid half 2 | $137.3 + $5.70 = $143.0 | under $0.7 | about $138.0 | about $42.0 |

  The tightest check is the last hybrid run: about $143.0 against $180. It is refused only if the five runs before
  it cost more than $180 - $5.70 - $131.18 = **$43.12** together (expected at most about $6.1; task 50: the hybrid estimate of step 5, audit R-05). The stop during a run
  would need about $42 more than expected; it is not expected to trigger. If a reservation is refused anyway: stop and
  report; never lower `--est` and never raise the cap above $180.
  Step 4b's budget layer checks `--est` (default 0.02; kept, owner 2026-11-30: the check that counts is each run's
  own reservation at 0.03, and both pass under the new cap) x (380 test claims + 12 trial claims) = $7.84 on top of
  the tracked ledger and the trial ledger: $131.18 + $7.84 = $139.02 (plus the trials booked in that checkout's trial
  ledger), under $180. The trials of step 4b are booked in the trial ledger, which the formal runs do not count; the
  cap of $180 leaves room for them inside the $50.
- `--est 0.03` checked against dev spending (task 48): the dev mean is about $0.012 per claim with task 43's call; the
  dearest claims, those with digits separated by spaces, cost $0.017 to $0.018 with the spaced-number call and the
  reading (task 43's dev runs: 18 claims $0.318, 99 claims $1.643 estimated). $0.03 is 2.5 times the mean and 1.7
  times the dearest kind, so it still covers the claims; it is not changed.

## Steps

Each step: who runs it, the command (copy the code block as it is), what to expect, and what the rehearsal showed.

### Step -1: move `heads/mvp-v1` to the approved commit (OWNER)

`mvp-v1` is both a tag and a branch, so every command names `heads/mvp-v1`; the tag is not touched. Set `EXPECTED` to
the full commit id the re-audit approved (task 49, audits F04, E-11), then run the second block. It stops, with nothing
moved, unless the tracked files have no change (staged or not), the checkout is on `heads/mvp-v1`, the branch
`final-2026-11-30` points at `EXPECTED`, and the move is a fast-forward.

```sh
EXPECTED=<the 40-digit commit id the re-audit approved>
```

```sh
cd ~/Projects/freight-lineitems && git diff --quiet && git diff --cached --quiet && test "$(git symbolic-ref HEAD)" = refs/heads/mvp-v1 && FINAL=$(git rev-parse --verify heads/final-2026-11-30) && test "$FINAL" = "$EXPECTED" && echo "final commit: $FINAL (the approved one)" && git merge-base --is-ancestor heads/mvp-v1 "$FINAL" && git merge --ff-only "$FINAL" && test "$(git rev-parse heads/mvp-v1)" = "$FINAL" && git log -1 --oneline heads/mvp-v1
```

Expect: `final commit: ... (the approved one)`; `git merge` says `Fast-forward`; the last line is that commit. When
the branch is already on the approved commit (step -1 run a second time), `git merge` says `Already up to date.`
instead; that is also correct (task 50, audit R-04). No output at all, or anything else: stop and report (a tracked file is changed, the checkout is not on `heads/mvp-v1`,
the branch moved after the audit, or it is not a fast-forward); nothing has moved.

### Step 0: terminal, cap, no reservation left (anyone)

```sh
hostname && cd ~/Projects/freight-lineitems && git status --short --untracked-files=no && export FL_BUDGET_CAP_USD=180
```

```sh
test ! -e data/interim/autorun/budget_reservations.json || python3 -c 'import json, sys; r = json.load(open("data/interim/autorun/budget_reservations.json")); print("reservations in flight:", r); sys.exit(1 if r else 0)'
```

Expect: no output from `git status`. The second command prints `reservations in flight: {}` or nothing (task 49,
audit E-09: a run interrupted between its reservation and its end leaves its reservation here; anything other than
`{}` means a run is still going or died: stop and report). Export the cap again in any new terminal before steps 4,
4b and 5.

### Step 1: the API key (OWNER)

```sh
uv run python scratch/final/check_key.py
```

Expect: `key check OK: model claude-sonnet-5-5 ...` (one tiny call, well under one cent). On `FAILED`, stop and fix
the key. Rehearsal: 2026-11-28, OK.

### Step 2: the roll-up switches and the rule sheet (anyone)

Nothing to change: the switches keep this version's values (owner, 2026-11-30).

```sh
grep -nE '^  (same_charge_later|notify_on_supersede|balance_due_ratio|suspected_duplicate):' config/rules.yaml && uv run python scratch/rules/build_rule_sheet.py --check
```

Expect: `same_charge_later: add`, `notify_on_supersede: true`, `balance_due_ratio: review`, `suspected_duplicate:
flag`; `rule sheet: wording complete and file up to date` (the rule sheet `docs/rule_sheet.en.md` agrees with
`rules.yaml`). Nothing to commit. Rehearsal: task 48 and task 49, as expected.

### Step 3: all tests (anyone)

```sh
env -u FL_ALLOW_TEST_SPLIT -u FL_BUDGET_CAP_USD uv run pytest -q
```

Expect: all pass. The two tests that read the test split's ID column run only with `FL_ALLOW_TEST_SPLIT=1`, and no
test depends on the cap of step 0 (task 49, audit E-02), so both are unset for this command only. Task 50: 1257 passed, 2 skipped
in the final worktree (`test_jake_examples.py` and `test_t40b_full_data_browser.py` ran with their git-ignored dev
data in place, audit E-08), and the same with `FL_BUDGET_CAP_USD=180` set.

Run no second pytest in the same checkout while this one runs, a Claude Code session's included: the temporary
folder of `pyproject.toml` (`--basetemp=data/interim/pytest_tmp`) is shared, and a pytest that starts empties it
(task 50, audit R-02). A `FileNotFoundError` under `data/interim/pytest_tmp/` is that, not a failure of the system:
make sure no other pytest runs, then run the command again on its own. Any other failure is a real one.

### Step 3a: the pack's number ids against today's parser (OWNER, in a terminal)

Task 49 (audit E-01, recommendation 4): before the freeze and before any money is spent, check that the annotation
pack's number ids are the number table the frozen parser builds today. It reads the held-out split and the pack's
work folder, so the owner types it; it prints counts and item ids only.

```sh
FL_ALLOW_TEST_SPLIT=1 uv run python scratch/final/check_pack_numbers.py --owner-allows-held-out-split --work data/interim/final/test
```

Expect: `pack check OK: <items> items, <numbers> numbers, every number id equal to the parser's table`. On `pack
check FAILED`: do not freeze; report the counts and item ids it printed. It cannot see a table that the spaced-number
step rebuilds during a run; the import of step 6 allows exactly those differences (method section 12). Rehearsal:
task 49, on the synthetic split (`tests/test_t38_rehearsal.py`).

### Step 4: freeze (OWNER)

```sh
uv run python scratch/final/freeze_assets.py --write && git add docs/eval/frozen_assets.json && git commit -m "freeze: frozen-asset fingerprints" && git tag final-frozen && for g in sonnet local hybrid; do for h in 1 2; do uv run python scratch/final/run_test_once.py --check --group $g --half $h; done; done
```

Expect: `freeze_assets.py` prints the SHA-256 of the worked examples (must say `dev_redacted`), the skill folder and
the system prompt (task 38; it refuses with the synthetic examples). `would run` six times. It refuses while any
behaviour-changing environment variable is set, in the environment or in `.env` (the 13 of `pipeline.BEHAVIOUR_ENV`:
`FL_SKILL_LAYOUT`, `FL_REDACTION_ENGINE`, `FL_SCREENING`, `FL_TAXONOMY_LAYOUT`, `FL_LLM_BACKEND`, `FL_LOCAL_*`), and
names it, and (task 49) while `FL_BUDGET_CAP_USD` is not set. List the `FL_` variables with the command below and
unset every one except `FL_ALLOW_TEST_SPLIT` and `FL_BUDGET_CAP_USD` before step 5. Rehearsal: 0 s.

```sh
env | grep '^FL_'
```

### Step 4b: readiness of the three groups (OWNER)

The GPU machine online first (section above). Do not continue until each group prints `READY`.

```sh
for g in sonnet local hybrid; do FL_BUDGET_CAP_USD=180 uv run python scratch/final/readiness_check.py --group $g; done
```

Expect: four layers per group, each item PASS; last line `READY`. On `NOT READY: <reason>` stop: nothing of the test
split has been read; fix the reason (key, server, digest, budget, environment) and run that group again. Layer 3:
sonnet one tiny call; local the server's version, probe and model digest; hybrid both. Layer 4: a trial run of 12
public-mock claims through the group's path (booked in the git-ignored
`data/interim/readiness/budget_ledger_trials.jsonl`, so the frozen tree stays clean; the record of each check is in
`data/interim/readiness/records.jsonl`). On the run path since task 48 (so the trial of layer 4 goes through them):
task 43's spaced-number model call (a claim with digits separated by spaces is classified by the group's reading
model before the reading) and the CSV export (`export_facts.csv`, `export_review.csv`, written after the JSON
exports; task 49: a failure of it is recorded in `run_info.json` and the manifest and does not fail the run; the
trial line says `CSV export written`). Rehearsal: 2026-11-28 (task 37, `--rehearsal`, before the freeze): all three
READY; trial of 12 claims: sonnet 21.7 s, $0.13; local 14.8 s, $0; hybrid 27.8 s, $0.06 (1 claim sent on to Sonnet,
its local reading had No reading). Task 48 (2026-11-30): all three READY again.

### Step 5: the six runs (OWNER)

In this order, each followed by committing its manifest; the next run refuses while a written manifest is not
committed (task 38). Set `g` and `h` (first block), then run the second block; six times, in the order of the table.

| Order | `g` | `h` |
|---|---|---|
| 1, 2 | `sonnet` | `1`, then `2` |
| 3, 4 | `local` | `1`, then `2` |
| 5, 6 | `hybrid` | `1`, then `2` |

```sh
g=sonnet; h=1
```

```sh
FL_BUDGET_CAP_USD=180 FL_ALLOW_TEST_SPLIT=1 uv run python scratch/final/run_test_once.py --owner-allows-held-out-split --group $g --half $h --est 0.03 && git add docs/eval/final_run_manifest_h${h}_${g}.json && git commit -m "final test run manifest: half $h, $g"
```

Expect: the manifest printed each time (`budget.cap_usd` 180; `csv_export` with `ok: true`, or the failure and the
command that rebuilds the CSV files from the JSON exports without a model call:
`uv run python -m freight_lineitems.export_csv <run folder>`). Estimates per half (about 190 claims): **sonnet**
about 4 to 5 min and $2.3 to $2.7 at API prices (task 48: $0.012 to $0.014 per claim, with task 43's call; the
round-4 mock: 122 claims, 2 min 42 s, $1.71); **local** about 3 to 5 min, $0 (L5: 360 claims in 6 min; trial 1.2 s
per claim); **hybrid** the local time plus about 1 to 2 min, under $0.7 (Sonnet reads only the claims sent on: 1 of 12 in
the trial, at about $0.01 to $0.06 each; since task 49 also the claims whose spaced digits the local model left
unclassified or undecided, about 11 to 12 more per half from the development split's rate (55 of 99 places), about
$0.2 more per half; task 50, audit R-05). Six runs: about 25 to 35 min and $5.5 to $7 in all. The reservation of
each run stays as it is. Rehearsal: 2 to 3 s
(stored readings, no model).

### Step 6: import the reference (OWNER, in a terminal)

First block: the folders and the six run ids from the committed manifests (run it again in any new terminal before
steps 7 and 9).

```sh
cd ~/Projects/freight-lineitems && WORK=data/interim/final/test && CODEX="<external annotation folder>" && rid() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["run_id"])' "docs/eval/final_run_manifest_h$1_$2.json"; } && S1=$(rid 1 sonnet) && S2=$(rid 2 sonnet) && L1=$(rid 1 local) && L2=$(rid 2 local) && H1=$(rid 1 hybrid) && H2=$(rid 2 hybrid) && echo "$S1 $S2 $L1 $L2 $H1 $H2"
```

```sh
uv run python scratch/final/import_reference.py --work "$WORK" --answers "$CODEX/answers.csv" --corrections "$CODEX/corrections.csv" --review "$CODEX/review.csv" --unconverted "$CODEX/unconverted.csv" --out "$WORK/import"
```

Expect: six run ids printed. SHA-256 matches the record (the default record file, committed); it refuses until the
tree is the frozen commit plus the six manifests (task 41, N-02) and all six manifests are committed and consistent
(`scratch/final/manifests.py`, method 8.7 and 10.2: one frozen commit (the tag's), test split, rules version (the
frozen one) and budget cap (task 49), well-formed identity fields, the same shipments per half, the run outputs'
checksums, the manifests' counts equal to the runs', no shipment in both halves, the claims of the two halves of
each group equal to the pack's claims exactly, the pack and the key agreeing) and the pack's number ids equal every
run's number table, except where that claim's spaced-number step joined or split a place (task 49, method section
12: those claims are compared at claim level; `import_report.json` counts them per run under
`table_changed_by_spaced_step`); counts printed; error rate of Codex when confident with its interval. Rehearsal: 1 to
2 s.

### Step 7: group the disagreements (OWNER, in a terminal)

```sh
uv run python scratch/final/disagreements.py group --work "$WORK" --run "$S1,$S2" --reference "$WORK/import/reference_answers.csv" --out "$WORK/groups"
```

Expect: `groups.md`, `classification_template.csv` (the sonnet group's disagreements, both halves; method 7.2); the
same checks as step 6 first. A claim whose table the spaced-number step rebuilt appears only in the group with
condition `sum` and system value `sum differs (table rebuilt by the spaced-number step)` (claim level; method
section 12). Rehearsal: 1 s.

### Step 8: classify the groups (owner and team)

Read `groups.md`; fill `class`, `guideline_settles`, `resolution` (and `fixed_value`) in a copy of
`classification_template.csv` saved as `classification_filled.csv` (rules: `disagreements.py` docstring; method 5.3).
A `sum` group can only be `KEEP_REFERENCE`. Expect: every group classified. Rehearsal: simulated.

### Step 9: the final tables (OWNER, in a terminal)

```sh
uv run python scratch/final/disagreements.py final --work "$WORK" --run "$S1,$S2" --reference "$WORK/import/reference_answers.csv" --out "$WORK/groups" --classification "$WORK/groups/classification_filled.csv" --import-report "$WORK/import/import_report.json" --group-run "sonnet=$S1,$S2" --group-run "local=$L1,$L2" --group-run "hybrid=$H1,$H2"
```

Expect: the same checks as step 6 first; `final_tables.json` records the commit it ran on (`scored_with`: head and
frozen commit; task 41). `final_summary.md` (counts only) and `final_tables.json` (`scratch/final/report_final.py`;
method sections 4, 7, 8, 12): silent misreads first for every group and variant; the claims whose number table the
spaced-number step rebuilt, per group and variant, at claim level (task 49); per group and variant the four cells by
page state, the claims Parsed on the page in a flagged shipment, by flag type, by model, balance amounts by
arithmetic, recall with positives and interval, FOR, precision, met / not met or no conclusion below 20 positives;
the limits. `--run` must be the sonnet runs and `--group-run` the three groups' runs of the manifests. Rehearsal: 1
to 2 s (dev trial, 2026-11-28).

### Step 10: the report (OWNER)

Copy the counts of `final_summary.md` (in `$WORK/groups`) into the final report; no text from `data/` goes into a
tracked file.

### Step 11: merge the formal ledger (OWNER, in a terminal, after step 9)

```sh
uv run python scratch/final/merge_final_ledger.py --dry-run && uv run python scratch/final/merge_final_ledger.py && git add docs/autorun/budget_ledger.jsonl && git commit -m "budget: the six test-split runs"
```

Expect (task 41, N-08): the dry run prints the formal entries and their cost: 6, or more when a run had a failed
attempt before its manifest (task 49, Codex's record: the cost of a failed attempt was spent and stays in the
ledger; never delete an entry to make it six). The merge appends each run not yet in the tracked ledger and renames
the formal ledger to `budget_ledger_final.merged-<time>.jsonl`, so nothing is counted twice; later development runs
count the six runs against the cap. Not before step 9: the tracked tree must stay the frozen commit until the scoring
is done. Rehearsal: tested, `tests/test_t41_checks.py`.

## If something goes wrong

- Step 4b says `NOT READY`: the line names the layer and the item; the later layers were not run. Fix it and run step 4b again for that group; a trial run is never counted as an attempt of step 5 (its run name is `readinessTrial`).
- The GPU machine stops answering during a local or hybrid run: the claims it could not read get "No reading" (local) or are sent on to Sonnet (hybrid); the run still writes its manifest. If the run itself dies without a manifest, bring the server back (section above) and run the same command once more.
- Step 1 fails: nothing else has happened; fix the key and start again.
- Step 3 fails: do not tag. The switches were not changed in step 2, so a failure is a real problem; report it and
  fix it before the freeze.
- Step 3a fails: do not freeze. The parser no longer builds the pack's tables (or the pack and the split hold
  different claims), and the import of step 6 would refuse after the six runs were paid for. Report the counts and
  item ids; it is fixed before anything is run.
- If the switches are ever changed (a later decision; not for this freeze, task 48): first regenerate the rule sheet
  with `uv run python scratch/rules/build_rule_sheet.py` (it writes `docs/rule_sheet.en.md` from `rules.yaml`; commit
  it with the switch change), then run the tests. `tests/test_rule_sheet.py` fails while the sheet is out of date, and
  an invalid value fails `test_the_switches_in_rules_yaml_are_valid`.
- Step 5 dies part-way without a manifest: run the same command once more (the script allows one more attempt of
  that half and group and names the earlier one in the manifest; a third is refused). Do not change anything in between.
  Before the second attempt, run step 0's reservations check: the dead run's reservation may still be there (task 49,
  audit E-09; at $180 it takes $5.70 of the room and does not stop the next run; report it with the results).
- A manifest shows `csv_export` with `ok: false`: the run is complete (task 49, audits F02, E-04); rebuild the two CSV
  files from its JSON exports with `uv run python -m freight_lineitems.export_csv data/interim/runs/<run_id>` (no model
  call) and go on.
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
- The task-38 rehearsal used a fake model and a synthetic test split, 14 claims in 13 shipments since task 49 (five
  with digits separated by spaces: one number read as one, a decimal point typed as a space, the same amount written
  twice, a quantity and an amount, and one claim the two models read differently); it shows that the steps run in
  order and bind to each other, not how the models read. Task 49 also ran the two auditors' probes on it (Fable's
  `pack_vs_spaced.py` decimal, mixed and one; Codex's `chain_probe.py`).
