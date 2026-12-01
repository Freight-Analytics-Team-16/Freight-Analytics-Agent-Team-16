# Next step: a local model reads first, Sonnet or a person reads the rest (draft, not implemented)

Status: proposal for the final report (F3). Nothing below is built in the reported system (`mvp-v1`). The numbers
that would decide it come from the local-model comparison (task L1b), which was still running when this was written.

Update, task 37 (2026-11-28): a narrower form is built as one of three groups of the test run, for comparison only
(`src/freight_lineitems/run_groups.py`; method `docs/eval/final_check_method.md` section 7). gemma4:e2b reads every
claim; a claim whose result has a "Model unsure" or "No reading" flag is read again by Sonnet with the same input;
the other routing conditions below are not used. The frozen system stays Sonnet alone.

## Idea

Today every redacted explanation is read by Sonnet (`config/model.yaml`), and code checks the reading
(`src/freight_lineitems/checks.py`, `reading_checks.py`, `rollup.py`). In the hybrid, a local model reads **every**
record first, through the same skill, tools, checks and roll-up. Only records that meet one of these conditions go
on to Sonnet or to a reviewer:

1. no schema-valid submission (format failure, as defined in the L1 pre-registration);
2. the model reported its own doubt (`report_uncertainty`, flag `RUN.AGENT.UNCERTAINTY_REPORTED`;
   `src/freight_lineitems/tools.py`);
3. any code check or shipment flag that today sends a record to a person (recommendation other than "passed checks",
   `config/rules.yaml`, `src/freight_lineitems/disposition.py`);
4. a hit of the injection screening (`src/freight_lineitems/screen.py`).

Everything else keeps the local reading. The local backend already exists on the experiment branch
`local-model-eval` (`src/freight_lineitems/local_backend.py`, switched by `FL_LLM_BACKEND=ollama`, inference on a
separate GPU workstation on the team's network); it is not merged into `mvp-v1`.

## Why

- **Most text stays inside the company.** Only the escalated share leaves the network, still redacted.
- **Lower cost.** A local call has no per-call API charge (L1 prices local models at zero, commit `75e81aa`); the
  cost moves to hardware, power and time. For scale: all model calls up to the midterm cost $117.65 as an API
  list-price proxy, not a bill (`docs/reports/midterm_report.md`).

## What must be validated before anyone relies on it

Thresholds written down before the run, on data not used to tune either model:

1. **Routing recall:** of the local model's wrong readings (amount or total differs from the human answer or the
   mock answer key), the share that conditions 1-4 send on. This is the "silent misread" count of the L1
   pre-registration (`git show local-model-eval:docs/deliverables/L1-local-model/01-preregistration.md`), and it must
   be no worse than Sonnet's.
2. **Agreement on the part that is not escalated:** local versus Sonnet totals, and both against the annotators.
3. **Escalation rate:** the share sent on decides how much data stays local and how much is saved.
4. **Format failure rate and speed** on the target hardware. Laptop smoke result already committed: `gemma4:e4b`
   failed the format gate, 15 of 20 explanations (same pre-registration, addendum L1b). Results on the GPU
   workstation: see the L1b report, `[TO FILL: L1b format failure, recall, silent misreads, injection caught,
   seconds per explanation]`.
5. **Injection:** injection events caught by the local path, no fewer than Sonnet's.

## Risks

- **Self-report may not track errors.** A small model can be wrong and confident; then condition 2 adds little and
  everything rests on the code checks.
- **The checks were tuned on Sonnet's mistakes.** A different model makes different mistakes, which the checks may not
  catch.
- **Too many escalations** remove the saving and the privacy gain.
- **Operations:** a second model to keep, version and record per run; the GPU workstation must be up.
- **Evidence so far is in-sample** (development data and the public mock), so it can motivate this step but not prove it.
