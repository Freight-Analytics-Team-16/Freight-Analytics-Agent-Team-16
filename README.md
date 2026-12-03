# Freight Analytics Agent — Team 16

## Which version to review

**The final version is the tag `final-2026-12-03` (3 December 2026).** Review that tag, or `main` at that commit.

- **What the held-out results were measured on.** The frozen system: local commit `88bef28` (tag `final-frozen`),
  rules v1.11. See the [validation report](docs/reports/final/validation_report.en.md#1-summary) and the
  [method file, section 14](docs/eval/final_check_method.md#14-record-after-the-test-2026-12-01).
- **What the final version adds after the test.** None of these was independently tested on the held-out split.
  - Rules v1.12, a post-validation fix: an uncertain charge category is sent to a person (flags only; the number
    stage is unchanged). It was chosen on the development split; its replay on the test split is not an independent
    test (validation report, section 7.4; method file, section 14.6).
  - The shipment ledger workbook export: **Export shipment ledger (.xlsx)** on a claim page, with tax amounts labelled
    as tax. See [What the shipment ledger export contains](#what-the-shipment-ledger-export-contains).
  - An optional Gemini backend for demonstrations (`FL_LLM_BACKEND=gemini`). It has not been evaluated; the held-out
    results do not cover it. See step 2 of [Use the app](#use-the-app-from-an-otm-export-to-review).
- **How to see the demo.**
  - The [Railway demo](https://freight-integrated-demo-production.up.railway.app): a hosted synthetic batch; the test
    login is shared privately. See [Presentation access](#presentation-access).
  - Offline on your own computer: after the [first setup](#first-setup-on-your-own-computer), use the two commands in
    [B. Start the offline review demo](#b-start-the-offline-review-demo): build the synthetic run, then start the
    review page. It uses synthetic data only, needs no API key and makes no model call.
- **Other branches are not the final version:**
  - `feature/gemini-demo-backend`: the optional Gemini backend; merged into `main`.
  - `docs/railway-submission`: the report opening and the Railway demo link; the same change is on `main`.
  - `feature/batch-archive`: work on archiving uploaded batches; not merged and not part of the final version.
  - `team-update-2026-11-29`: the 29 November update, published before the system was frozen and tested.
  - `team-update-2026-12-02`: the 2 December publish of the tested system and its validation record; merged into
    `main` through PR #21.
  - `final-integration-2026-11-30`: the 30 November integration of the CSV exports, offline demo and rule sheet;
    merged into `main` through PR #19.
  - `deploy/temporary`: development of the temporary presentation-sharing scripts in `deploy/`; the scripts are on
    `main`.
  - `docs/final-readme`: the 30 November README draft; merged into `main` through PR #20.
  - `docs/research-paper-jsonschemabench`: a draft of the research-paper discussion; the English discussion is on
    `main`.
  - `tp3-on-nov29`: a project guide, poster and diagrams (documentation only); not merged.
  - `streamlit-demo`: an early Streamlit demo built on the 16 November code; it does not run with the current code.
  - `team-update-base-v1`: the 16 November Base v1.2 update; superseded.

An agent-assisted review workflow for freight invoice adjustments: turn a carrier's explanation into structured charge lines, check the evidence and arithmetic, and help a person review the proposed shipment ledger.

**Final project report (3 December 2026).** Held-out validation is complete and recorded in the [full validation report](docs/reports/final/validation_report.en.md).

**Code demo:** `uv run python demo/key_concept_demo.py` ([demo/key_concept_demo.py](demo/key_concept_demo.py)). With synthetic text, no API key and no model call, it shows the key concept: the model can only point at numbers that code found in the text, so it cannot write an amount. See [Code demo: the model cannot write an amount](#code-demo-the-model-cannot-write-an-amount).

[Project Kanban](https://github.com/users/Lavender123-gif/projects/2) · [Railway demo (synthetic data)](https://freight-integrated-demo-production.up.railway.app) · [Code demo](#code-demo-the-model-cannot-write-an-amount) · [Startup modes](#choose-a-startup-mode) · [No-key demo](#try-the-review-screen-without-a-key-or-data) · [Final validation](#final-held-out-validation)

## Problem, client value and scope

Freight invoice adjustments arrive as free text. Reviewers need to identify charges, credits and taxes, reconcile multiple explanations for a shipment, and trace each proposed amount back to the carrier's wording. Re-reading these explanations and rebuilding totals manually creates repeated work and makes inconsistencies difficult to spot.

The prototype presents the explanation, extracted charge lines, supporting evidence, flags and proposed shipment totals in one review workflow. Reviewers can correct the reading, save their decisions and export structured results. Its intended value is more consistent review and less manual reconstruction; **time savings and business impact have not yet been measured**.

In scope: explanation parsing, charge-code normalization, internal-consistency checks, shipment-level roll-up, human review and export. The system does not decide whether a charge should be paid or change a payment system. No carrier-specific rules are hard-coded.

Each uploaded export is treated as a complete batch. Claims are compared within that export; the current import workflow does not reconcile earlier exports automatically. A later claim, possible duplicate or possible replacement creates a review flag/suggestion rather than silently removing amounts from the proposed ledger.

![Business relevance: today the reviewer reads free text and rebuilds totals by hand; with the system the reviewer receives line items with their source, flags and a shipment ledger, and a person still decides whether to pay](docs/assets/business_relevance.svg)

![Before and after: one synthetic carrier explanation as free text, and the same claim as structured line items with flags and a proposed shipment total](docs/assets/free_text_to_line_items.svg)

### Business value and challenges

Value, as far as the evidence goes:

- **No wrongly read number passed silently on held-out data.** On 380 held-out claims, in all three model setups and under all three reference answers, no wrongly read number passed without a flag ([validation report, section 1](docs/reports/final/validation_report.en.md#1-summary)).
- **Every reading can be traced to the text.** The model can only cite numbers that code found in the text, and every evidence phrase is checked against the text; the submit tool refuses anything else ([code demo](#code-demo-the-model-cannot-write-an-amount), [submission checks](src/freight_lineitems/checks.py)).
- **Every reviewer action is recorded and can be exported.** Decisions, corrections and notes are kept in an audit trail, and the shipment ledger workbook exports it ([what the export contains](#what-the-shipment-ledger-export-contains), [post-merge review/export check](docs/reports/final/post_merge_handoff_check.md)).
- **The output is structured data.** Line items with charge codes, signed amounts and flags per claim and shipment ([where the outputs are](#where-the-outputs-are)) can be used for carrier management, for example charges by carrier; that use has not been built or tested.

Challenges:

- **Three pairs of category definitions need the client's confirmation:** Other or Accessorial, Rate correction or Fuel, and No charge named or Rate correction. These are where the category labels moved ([validation report, section 7.3](docs/reports/final/validation_report.en.md)).
- **There is no ready-made reference answer.** When the same external annotator labelled the category a second time with the same word table, 43 of 170 counted amounts outside `PENDING` changed category ([validation report, section 1](docs/reports/final/validation_report.en.md#1-summary)). This fits the literature on model annotation: the open-weight models tested by Halterman and Keith did not follow codebook definitions well without further tuning [4], and Fang et al. ask that annotation error be accounted for and the annotation workflow be made reproducible, since errors can bias later analyses even when accuracy looks high [5].
- **A person still decides on every claim,** so the time saved has not been measured (as stated above, time savings and business impact have not yet been measured).
- **Each export is treated as a complete batch;** claims in earlier exports are not compared (see above, and [What's next?](#whats-next)).

## Team and contributions

The descriptions below summarize demonstrated project roles, not a ranking of contributions.

| Member | GitHub | Project role / short bio |
|---|---|---|
| Yingxia Wu | [Lavender123-gif](https://github.com/Lavender123-gif) | Project coordination and repository/Kanban setup; P1 annotation; software/UI verification, integration, temporary deployment and final documentation, with AI assistance where documented. |
| Zizhang Wang | [regnartsw](https://github.com/regnartsw) | Core agent, parsing/checking pipeline and review workflow; annotation guidance; midterm report; preparation of the second client meeting; final held-out validation. |
| Ron Luo | [ronlu-o](https://github.com/ronlu-o) | Team contract and meeting-prep/scope documents; P2 annotation; initial Railway website prototype and presentation logistics. The earlier website is separate from the current system. |
| Zhaohan | [littlejoye](https://github.com/littlejoye) | CSV exports, reproducible offline demo and generated reviewer rule sheet; client-meeting transcription and poster draft. |
| Kylie Kramer | [k-l-kramer](https://github.com/k-l-kramer) | Team contract and scope contributions; P3 annotation; poster/board preparation and an external access check of the temporary app link. |

The [Kanban](https://github.com/users/Lavender123-gif/projects/2) groups the main deliverables by TP1, TP2 and TP3. Its **All tasks (history)** view retains the original issues and backlog. The stage summary was reconciled on 30 November 2026; it is not a backdated record of newly created tasks.

## System design and agentic workflow

```mermaid
flowchart TD
    A["Upload Excel export"] --> B["Check file and merge order copies"]
    B --> C["Redact text and identify numbers"]
    C --> D["Model screening and interpretation"]
    D --> E["Validate tool submission and evidence"]
    E -->|"Repairable error, within retry limit"| D
    E -->|"Reading or recorded failure"| F["Flags and proposed shipment ledger"]
    F --> G["Human review, corrections and audit log"]
    G --> H["Excel, CSV and JSON exports"]
```

The model interprets language and chooses tools. Deterministic code validates its submissions, computes totals, records failures and prepares the reviewer queue. The interpretation loop is bounded by configured turn and repair limits. Separate model steps screen instruction-like text and interpret spaced numbers where applicable. Model settings are in [config/model.yaml](config/model.yaml); the current configured default is `claude-sonnet-5-5` [6] through the Anthropic API [11]. The tested local model is Gemma 4 E2B [7], served by Ollama [8], [12]. Models, libraries, data and tools used are listed in [References](#references).

### Custom agent tools and skills

| Tool | Purpose | Implementation |
|---|---|---|
| `submit_line_items` | Submit the structured reading through schema, source-number and evidence checks; the main reader's only output path. | [tools.py](src/freight_lineitems/tools.py), [agent.py](src/freight_lineitems/agent.py), [checks.py](src/freight_lineitems/checks.py) |
| `lookup_charge_code` | Find candidate taxonomy codes for wording in the explanation. | [tools.py](src/freight_lineitems/tools.py) |
| `calculate` | Evaluate supported arithmetic using deterministic code. | [tools.py](src/freight_lineitems/tools.py) |
| `report_uncertainty` | Record an unresolved interpretation for review. | [tools.py](src/freight_lineitems/tools.py) |
| `submit_screen_result` | Record whether text addresses the AI/review system, with a checked evidence quote. | [screen.py](src/freight_lineitems/screen.py) |
| `submit_spaced_numbers` | Classify ambiguous groups of digits with text evidence and validation. | [spaced.py](src/freight_lineitems/spaced.py) |

Tool descriptions document intended use, arguments, results and failure modes. The agent receives no shell, general file-access or browsing tools. [The main skill folder](skill/freight-dispute-line-items/README.md) includes [SKILL.md](skill/freight-dispute-line-items/SKILL.md), topic references and synthetic examples. Separate skills cover [instruction screening](skill/screening-for-instructions/SKILL.md) and [spaced numbers](skill/reading-spaced-numbers/SKILL.md).

### Reviewer workflow

Import and confirm an export, monitor processing, then open its shipments for review. The queue includes flagged claims, claims with no usable reading and a configurable spot-check sample. Reviewers see the source/evidence alongside the proposed ledger, can edit and save, and retain an audit trail. Recommendations such as `PASSED_CHECKS`, `HUMAN_REVIEW` and `RETURN_SUGGESTED` describe parsing/review handling, not payment decisions.

![The claim page of the review app, opened on the synthetic offline demo: the carrier text, the shipment ledger with the proposed new total, the claim parse detail with two flags, the parse table, the decision buttons and the audit trail](docs/assets/review_claim_page.png)

*The claim page, opened on the repository's synthetic offline demo (no model call; see [B. Start the offline review demo](#b-start-the-offline-review-demo)). The same claim as in the before-and-after figure above.*

The six reviewer flag types are **No reading, Suspected malicious, Model unsure, Two possible readings, Missing and Inconsistent**. Their meanings and targets are defined in [config/flag_types.yaml](config/flag_types.yaml); the generated [plain-language rule sheet](docs/rule_sheet.en.md) explains individual flags.

## Responsible AI, data protection and limitations

- **Evidence and arithmetic:** amounts reference numbers in the source; evidence phrases are checked against redacted text; code checks signs and computes totals. A structurally valid reading can still be semantically wrong.
- **Human oversight:** unresolved and failed readings remain visible. Reviewers confirm or correct proposals; the system performs no payment approval/denial.
- **Instruction-like input:** screening and closed tools limit what text can cause the agent to do. Screening flags a case for review and does not establish immunity to prompt injection.
- **Private data:** personal-data redaction runs before model calls. Client files, row-level outputs, annotation answers and `.env` stay outside version control. Redaction is a safeguard, not a guarantee that all sensitive content has been removed.
- **Public demonstrations:** use the repository's synthetic examples. Share access credentials and API tokens privately and keep them out of Git.
- **Known limits:** output quality depends on interpretation, the charge taxonomy, input quality and the complete-export assumption.
- **Local model: held-out evidence of feasibility, and its cost.** The cloud, local and hybrid setups were each run once on the same 380 held-out claims. At the number stage, no wrongly read number passed without a flag in any of the three: missed among passed claims 0% for the cloud setup (n 298, 95% upper bound 1.3%), the local setup (n 132, upper bound 2.8%) and the hybrid (n 188, upper bound 2.0%) ([validation report, section 1](docs/reports/final/validation_report.en.md#1-summary)). The cost is review work: the local setup sent 65.3% of claims to a person and the hybrid 50.5%, against 21.6% for the cloud setup ([section 5.2](docs/reports/final/validation_report.en.md#52-comparison-setups-no-consequence)). What a local model offers: the claim text does not leave the company's machines, and there is no per-claim API charge. The local model tested (Gemma 4 E2B, 4-bit) was chosen to fit the team's hardware, one consumer graphics card ([local-model deployment](docs/deployment/local_model.md#hardware)); it is not the limit of what a local model can do, and a stronger local model on the client's own hardware is the next step. This shows feasibility on held-out data at a stated cost; it does not show that a local model can replace the cloud model. At the category stage none of the three setups has a settled result yet, because the category definitions have not been confirmed by the client; this does not depend on which model reads the text.

## Research basis

Geng et al.'s **JSONSchemaBench (2025)** evaluates structured generation across efficiency, schema coverage and downstream task quality [1]. Our [27 November model-comparison notes](docs/deliverables/L1-local-model/02-benchmark-notes.md) explicitly adopt the separation between format failures and incorrect content. This informs how we assess extraction: passing a schema check is insufficient evidence that a charge, credit or total was interpreted correctly.

Source-number checks, evidence validation, deterministic totals and human review are our project-specific safeguards. The paper does not establish their effectiveness, and tool-argument validation/repair is distinct from token-level constrained decoding. [Paper discussion, poster paragraph and speaking notes](docs/reports/final/research_paper_jsonschemabench.md).

## Final held-out validation

The held-out evaluation is complete. Start with [validation report, section 1](docs/reports/final/validation_report.en.md#1-summary), then the [post-test label-alignment analysis](docs/eval/label_alignment.en.md) and [pre-registered method and dated amendments](docs/eval/final_check_method.md).

The tested system was local commit `88bef28`, rules v1.11, on 380 held-out claims. The pre-registered cloud-setup targets were not met. Subsequent analyses separate number-stage results from category-label instability; category results aligned to the frozen code table are conditional and are not independent evidence that the table is correct. Rules v1.12 is a post-validation fix and is not covered by the original independent test.

Software behavior was checked separately in the [30 November software and synthetic UI report](docs/reports/final/validation_2026-11-30.md), [PR #21 integration checks](docs/reports/final/integration_dec02_checks.md) and [post-merge review/export check](docs/reports/final/post_merge_handoff_check.md). These are not model-accuracy evaluations. See the [eight course technical requirements and evidence](docs/reports/final/technical_requirements.md) for completed work and remaining evidence gaps. The [presentation drafts and layout](docs/presentation/board/00_README.md) and [handoff checklist](docs/presentation/board/HANDOFF_OPEN_ITEMS.md) hold the presentation material and the handoff checklist.

## Course technical requirements

The course lists eight technical requirements; the guardrails and their comparison are separate items. The full evidence map with limits is [technical_requirements.md](docs/reports/final/technical_requirements.md).

| # | Requirement | How it is met | Evidence |
|---|---|---|---|
| 1 | Agentic workflow | The model reads each redacted explanation and chooses tools; a submission that fails a check is returned with the errors and can be repaired within set turn and repair limits. Code finds the numbers, checks, totals and routes claims to review. | [agent.py](src/freight_lineitems/agent.py), [pipeline.py](src/freight_lineitems/pipeline.py), [architecture](docs/architecture.md) |
| 2 | Pretrained model | Claude Sonnet 5.5 through the Anthropic SDK by default; a local model (Gemma 4 E2B, 4-bit, served by Ollama) through the same tools and checks. All three setups (cloud, local, hybrid) were run once on the held-out claims. | [config/model.yaml](config/model.yaml), [llm_client.py](src/freight_lineitems/llm_client.py), [local_backend.py](src/freight_lineitems/local_backend.py), [validation report, section 2](docs/reports/final/validation_report.en.md#2-what-was-tested) |
| 3 | At least five custom tools, documented for an LLM reader | Six closed tools (table above), each with a description of use, arguments, result and failure modes; `submit_line_items` is the main reader's only output path. | [tools.py](src/freight_lineitems/tools.py), [screen.py](src/freight_lineitems/screen.py), [spaced.py](src/freight_lineitems/spaced.py), [tool table](#custom-agent-tools-and-skills) |
| 4 | Skill folder | Main skill with topic references and synthetic examples, plus two smaller skills; loaded by code into the model's instructions. | [SKILL.md](skill/freight-dispute-line-items/SKILL.md), [skilltext.py](src/freight_lineitems/skilltext.py) |
| 5 | Evaluation methods | Metrics, targets and scoring fixed before a one-time run on 380 held-out claims (three setups, six runs); external annotation reviewed in part by a team member. The pre-registered targets were not met. | [validation report](docs/reports/final/validation_report.en.md), [method](docs/eval/final_check_method.md), [label alignment](docs/eval/label_alignment.en.md) |
| 6 | Protect client data | Names, emails and phone numbers are redacted before any model call; client files and row-level results stay out of the repository; the test split was not opened during development; public demos use synthetic data. | [textprep.py](src/freight_lineitems/textprep.py), [split report](docs/deliverables/A1-dev-test-split/test_report.en.md), [.gitignore](.gitignore) |
| 7 | Safety guardrails | Amounts must be numbers code found in the text; evidence phrases are checked; instruction-like text is screened; tools are closed; totals are computed by code; unresolved readings go to a person; no payment decision is made. | [checks.py](src/freight_lineitems/checks.py), [screen.py](src/freight_lineitems/screen.py), [rule sheet](docs/rule_sheet.en.md), [code demo](#code-demo-the-model-cannot-write-an-amount) |
| 8 | Compare with and without guardrails | 10 November, same model, guardrails on against a direct one-call extraction with no checks or flags. Records submitting an amount not in the text: 0 on, against 3 (public mock) and 4 (development sample) off. Public-mock claim totals read correctly: 333 of 360 on, 323 of 360 off. Misread public-mock events carrying a review flag: 26 of 27 on; the off arm has no flags, so none of its 37 misread events would be seen. Injection: **not met**, on neither condition: 22 of 30 events flagged on, against a threshold of 27, and 4 of 5 amount-changing injections read correctly on, against 5 of 5 off. **Limits:** in-sample (both data sets were used in tuning); the injection threshold was not met; the totals result is met only thanks to a disputed control class; a comparison switching off one guardrail at a time was planned and not run. | [10 November report](docs/deliverables/V3a-guardrails/test_report.en.md), [ablation plan](docs/eval/guard_ablation_plan.md) |

## Code demo: the model cannot write an amount

```sh
uv run python demo/key_concept_demo.py
```

Runs in a few seconds with synthetic text, no API key, no model call and no data files. It calls the product's own functions: the preparation step that redacts the text and numbers every number in it, the handler behind the `submit_line_items` tool with its checks, and the step that assembles the reviewer's record. It prints three parts:

1. the carrier text and the numbered list of numbers code found (`#1 $150.00`, `#2 $50.00`); the submit tool has no field for an amount, only these ids;
2. two readings the tool refuses, with the message sent back to the model: one citing `#3`, an amount not in the text, and one marking `$50.00` as a credit when the text has no credit wording;
3. a correct reading, accepted, with its line items (amounts from the number table) and the claim total computed by code.

`tests/test_key_concept_demo.py` runs the demo and fails if any of the three parts changes.

## Requirements and installation

Python 3.12 and [uv](https://docs.astral.sh/uv/) on macOS or Linux. Name redaction uses `/usr/share/dict/words`; install the appropriate dictionary if the system does not provide it. A model API key is needed for real processing. Offline examples and ordinary tests need no key.

## Choose a startup mode

Both modes use the same current code. The difference is how the server is started, not an old versus new website. **Only import mode shows Import an export.** A fixed-run demo intentionally has no upload button.

| Mode | What you can do | Model API key | What you should see |
|---|---|---|---|
| Import workspace | Upload a new Excel export, check/confirm it, process it, review and export; reopen earlier uploaded batches | Required for new cloud-model processing; not required just to open the upload page | Shipments → **Import an export**; a fresh workspace says **No batch open** |
| Offline review demo | Review saved synthetic readings, save notes/decisions, inspect the audit trail and export | Not required; no model calls | A synthetic run with shipments/claims; no import button |

### First setup on your own computer

Install Git, Python 3.12 and [uv](https://docs.astral.sh/uv/), then run:

```sh
git clone https://github.com/Freight-Analytics-Team-16/Freight-Analytics-Agent-Team-16.git
cd Freight-Analytics-Agent-Team-16
uv sync
```

For an existing checkout, open Terminal in that checkout's root instead; do not clone over it. The commands below all run from the repository root. The prepared presentation Mac already has `.venv`; its checkout folder is named `freight-system`. The generated data and private settings are not included in a fresh clone.

### A. Start the import workspace

```sh
.venv/bin/python -m freight_lineitems.review_app --port 8766
```

Keep that terminal running and open [http://127.0.0.1:8766/](http://127.0.0.1:8766/). On Shipments click **Import an export**. For the file requirements, private API-key configuration, cost confirmation, processing and review steps, follow [the full import instructions below](#use-the-app-from-an-otm-export-to-review). Starting the server or opening the page does not start model processing. Without a key, the interface can open but new cloud-model processing is not ready.

### B. Start the offline review demo

First build the synthetic run **only if it does not already exist**:

```sh
if [ ! -f data/interim/runs/demo-offline/run.sqlite ]; then
  .venv/bin/python scratch/demo/build_offline_demo.py
fi
.venv/bin/python -m freight_lineitems.review_app --db data/interim/runs/demo-offline/run.sqlite --port 8766
```

Keep the terminal running and open [http://127.0.0.1:8766/](http://127.0.0.1:8766/). See [the demo examples and evidence limits](#try-the-review-screen-without-a-key-or-data). The builder recreates its output directory when explicitly rerun; the existence check above avoids resetting an existing demo and its saved reviews during ordinary startup.

The presentation Mac also retains the separately checked synthetic run `data/interim/runs/demo-after-merge-20261202/run.sqlite`. To reopen that exact demonstration and its existing notes, use that path after `--db` instead of `demo-offline/run.sqlite`. It is local data, not a file delivered by GitHub; other computers should build `demo-offline` as above.

### Switch between local modes

Stop the local app with **Ctrl-C**, start the chosen mode above, then refresh your browser. Switching preserves uploaded batches and review files. The offline demo runs separately from the import workspace.

## Use the app: from an OTM export to review

This section is all you need to go from a fresh copy of the repository to reviewing a batch.

**1. Install.** You need Python 3.12 and [uv](https://docs.astral.sh/uv/), on macOS or Linux (name redaction reads
the system word list `/usr/share/dict/words`). In the repository folder:

```
uv sync
```

The first run downloads the spaCy model used for name redaction (about 400 MB).

**2. Configure the model.** By default the text is read by Claude through the Anthropic API. The model and its
settings are in `config/model.yaml` (`model: claude-sonnet-5-5`). Put your API key in a file named `.env` in the
repository root, with one line:

For an optional Gemini Developer API demo, set `FL_LLM_BACKEND=gemini` and
`GEMINI_API_KEY` in the process environment or Railway service variables. This
backend uses Gemini 3.5 Flash-Lite and the same application tools and checks.
Set an agreed `FL_BUDGET_CAP_USD` for hosted imports. The app accounts for
usage at standard list prices even if your API project uses the free tier.
Use synthetic inputs for a free-tier demo. The project's held-out Claude,
local and hybrid results do not evaluate this Gemini backend.

```
ANTHROPIC_API_KEY=<your key>
```

`.env` is git-ignored and is never committed. The key is never shown, logged or written to any output or export:
the app only reports whether a key is set. A key set in the environment takes precedence over `.env`.

Each run reserves its estimated cost against a cumulative cap. The cap counts every run in
`docs/autorun/budget_ledger.jsonl` (usage and API list-price proxy, no text), including the project team's
development runs. Set your own cap for one start with `FL_BUDGET_CAP_USD=<dollars> uv run freight-app`.

A local model is optional. It runs only on a separate GPU machine, never on the computer that runs the app:
`FL_LLM_BACKEND=ollama FL_LOCAL_MODEL=<tag> FL_LOCAL_URL=http://<gpu machine>:11434 uv run freight-app`. A server
address on this computer (localhost, 127.0.0.1) is refused.

**3. Start the app.**

```
uv run freight-app
```

Then open http://127.0.0.1:8766/ in a browser. The terminal shows the model that will be used and whether a key was
found. The app listens on this computer only (127.0.0.1). Use `--port <n>` for another port. Stop it with Ctrl-C.

**4. Import an export.** On the Shipments page, press **Import an export** and choose the AutoPay dispute export
from OTM (an Excel workbook, `.xlsx`; data on the first sheet, column names in row 1).

- *Check.* The file is checked before anything is processed. A file that is not an `.xlsx` workbook, lacks a
  required column, or has an amount or date that cannot be read is refused as a whole. The page lists the column
  and the Excel row of each problem; correct the export and import it again.
- *Required columns* (the columns a run reads): `SHIPMENT_GID`, `PK`, `Carrier Invoice`, `Descritipion` (sic),
  `Shipment Amount`, `Carrier`, `Source State`, `Destination State`, `Event Date`, `Reason Code`. `SAP BOL`,
  `Invoice/Bill ID`, `Source City` and `Destination City` are shown on the review page when present. `Delta`,
  `Invoice Amount` and `Invoice Dups Removed` are never required; when present they are kept for evaluation only and
  never used by a run. Every other column is kept as read. If the client's export renames a column, change its `header` in
  `config/import.yaml`; no code changes.
- *Confirm.* The confirmation screen shows the rows, the claims after merging order copies (the same explanation
  exported once per order), the shipments, the model that will read the text, the estimated time and cost. Nothing
  is processed until you press **Start processing**.
- *The same file twice.* A file is recognised by its content (SHA-256). Importing it again does not create a second
  batch: the page names the batch it is in and when it was imported.
- *Processing* runs in the background with a progress bar; you can leave the page. If the app is stopped or the
  computer sleeps, start the app again, open the batch from the Shipments page and press **Resume processing**:
  only the claims not processed yet are processed, and no claim ever has two results.
- *Summary.* When processing is done the page shows how many claims were processed, passed (parsed, no flag),
  flagged, and had no reading (processing failed). Claims with no reading are always in the review queue.

Every export is processed as one complete batch on its own: only claims in this export are compared; claims in
earlier exports are not compared. The uploaded file is never changed. It is kept, with its hash, in
`data/interim/imports/<batch>/`, and the results are in `data/interim/runs/<run id>/`. Both folders are git-ignored.

**5. Review.** Press **Open in Shipments**. The Shipments page now shows this batch. Choose the spot-check rate and
press **Start review**. The review queue holds every flagged claim and every claim with no reading, plus the spot
check of the parsed ones, and opens the first claim. The **Review** tab shows the queue, the progress and the log.
Every amount the system shows is a proposal by the parser, not a payment decision; the reviewer's decisions are kept
in a separate review file (`data/interim/imports/<batch>/review.sqlite`). To review another batch, choose it under
**Open another batch** on the Shipments page.

## Presentation access

The [Railway demo](https://freight-integrated-demo-production.up.railway.app) opens on a synthetic batch of 12 claims across 11 shipments, with scripted readings for reviewing evidence and exporting results. Share the test login privately. Processing a fresh upload with the live model requires an API key and an agreed budget.

If the Railway demo is unavailable during the live presentation, the presenter provides a fallback entry point on the spot; it is not part of the submission.

### Handling private data

- Everything under `data/` is git-ignored. The client's data is confidential: never commit it, and never copy
  real rows into a tracked file (code, tests, docs).
- The test split in `data/processed/` is not read, sampled or inspected during development.
- Text is redacted (names, emails, phone numbers) before it is sent to the model; the pipeline does this itself.

## Run the tests

```
uv run pytest -q
```

Tests make no model call and need no data files; tests that use local data are skipped when it is absent.

A second check that needs no key and no data: run the five synthetic examples of the skill through the real
preparation step and the real submission checks.

```
uv run python scratch/skill/build_synthetic_examples.py --check
```

Expected output: `5 examples valid; committed file matches`.

## Run the whole pipeline without a key (smoke test)

The repository carries a small synthetic batch (`tests/fixtures/smoke/`: 7 rows in the client's column layout, 5
shipments, one with two explanations, one with two order copies) and a stored reading for each explanation. The
offline runner uses every production step except the model call: it reads the CSV, merges order copies, redacts and
parses the text, submits each stored reading through the same checks the model's submission goes through, and then
runs the shipment roll-up and writes every output. No key, no data files, no cost.

```
uv run python -m freight_lineitems.offline --input tests/fixtures/smoke/batch.csv \
    --readings tests/fixtures/smoke/readings.json --name smoke
```

Expected: a JSON summary with `"rows": 7`, `"explanations": 6`, `"shipments": 5`, explanation recommendations
`PASSED_CHECKS` 5 and `HUMAN_REVIEW` 1, and the files listed in [Where the outputs are](#where-the-outputs-are) in
`data/interim/runs/<run_id>/`. The shipment table is `shipment_table.csv` there. Add `--out <folder>` to write
somewhere else. To check that the fixture still matches the skill's synthetic examples:
`uv run python scratch/smoke/build_smoke_fixture.py --check`.

## Run a sample through the pipeline

These commands call the model and cost money. They need the `.env` file and input data under `data/`:

| source | file needed | how to get it |
|---|---|---|
| `dev` (default) | `data/processed/dev.csv` | made once by the project owner from the client's Excel file in `data/raw/` with `FL_ALLOW_RAW=1 uv run python -m freight_lineitems.data_split`. Code refuses to read the raw file or the test split without the owner's switch |
| `mock` | `data/external/mock_public/mock_records.jsonl` | the public mock set (synthetic; ask the team) |

A stratified sample of 10 dev records:

```
uv run python scratch/autorun/run_sample.py demo --n 10 --seed 1
```

The public mock set (all records in the file; `--n` does not apply):

```
uv run python scratch/autorun/run_sample.py demo-mock --source mock
```

The first argument is a name that becomes part of the run id. All options:
`uv run python scratch/autorun/run_sample.py --help`.

What to expect:

- The run prints aggregates only (counts by recommendation and parse status) and the `run_id`.
- Before calling the model, the run reserves its estimated cost (`--est`, USD per record, default 0.04) against
  a cumulative cap (`CAP_USD` in `src/freight_lineitems/budget.py`). If the cap would be exceeded the run stops
  with `budget: …` and makes no call. After the run, one line with the measured token usage is appended to
  `docs/autorun/budget_ledger.jsonl`. Dollar figures there are an API list-price proxy, not a bill.
- Worked examples: if `data/interim/skill/examples.json` (real redacted examples, git-ignored) is absent, the
  run uses the synthetic examples in the skill folder, prints a warning, and records
  `examples_source: synthetic` in its output. Results from the two example sets are not comparable.

## Where the outputs are

Each run writes to `data/interim/runs/<run_id>/` (git-ignored):

| file | content |
|---|---|
| `records.jsonl` | the reading output: one JSON object per explanation with three layers: `facts`, `judgment`, `process` ([contract](docs/reading_output_contract.md)) |
| `records_before_duplicates.jsonl` | the same, saved before duplicate flags are added (model runs only) |
| `shipments.jsonl` | the shipment output: one roll-up per shipment ([contract](docs/shipment_output_contract.md)) |
| `shipment_table.csv`, `shipment_table.json` | the client's table: per shipment the original amount, every line (client name, internal code, amount, status, replaced by; tax on its own line), new total, change, other-reading totals, stated amount due, gap, reminders, recommendation |
| `run.sqlite` | the run in SQLite (schema: `config/schema_v1.yaml`), including `shipment_result` and `shipment_line` |
| `export_facts.json` | for downstream use: only readings that passed the checks and have the recommendation `PASSED_CHECKS` |
| `export_review.json` | for reviewers: every dispute with its recommendation and flags |
| `export_facts.csv`, `export_review.csv` | the same two exports as flat tables for Excel (UTF-8 with BOM): one row per line item, with `signed_amount` (credits negative), and one row per dispute with flag counts and codes. Text cells that would run as a spreadsheet formula get a leading apostrophe |
| `run_info.json` | run id, counts, `run_record` (git commit, redaction method, skill layout, skill / rules / taxonomy versions, model), ledger entry |

The review page (`uv run python -m freight_lineitems.review_app --db data/interim/runs/<run_id>/run.sqlite
[--review-db <file>] [--port 8766]`, English, local only, then open http://127.0.0.1:8766/) lists shipments, claims,
carriers and orders, shows each claim's reading, its processing block and the shipment ledger, and keeps the review
queue, decisions and log in a separate review file (the run database is opened read-only). The first review page
(`review_ui.py`, by invoice) is archived in `archive/review_ui_2026-11/`.

### What the shipment ledger export contains

On a claim page, **Export shipment ledger (.xlsx)** exports **that shipment and all its claims in the current
batch**, using saved decisions/corrections. Save changes first: unsaved edits/previews are excluded. It does not
export every shipment, the original input workbook or the model conversation. List-page **Export to Excel**
remains a separate export of that list, with its current filters/sort (all matching rows, not just the visible page).

| Workbook sheet | Content / how to use it |
|---|---|
| `ledger` | Original amount, signed adjustment lines, reversals, suggestions, proposed new total. `Amount type` identifies tax separately; `Charge code` retains the recorded code. Credits are negative. Only rows with `In the total = Yes` contribute; do not sum the Balance column or all Amount rows. Suggestions do not contribute separately. |
| `Parse details` | Every parsed number, including tax and context that does not enter the total; original parser value, current value, charge, handling/reason and signed contribution. These numeric values are not all summable amounts. |
| `Audit trail` | Saved reviewer/ledger events for this shipment, with reviewer, time and before/after details. |
| `Notes` | Shipment/run identity, export time, scope, saved-state warning and column explanations. |

A reading marked `TAX_AMOUNT` is explicitly shown as **Tax** in the parse table, ledger and shipment workbook.
Without a specific tax code, its charge label is **Tax (type not specified)**; the display does not invent a tax
subtype, infer a missing amount, or change whether the number counts. This behavior was checked with synthetic
examples; it is not confirmation of the client's original meeting example. See the [tax/export check](docs/reports/final/tax_ledger_export_check.md).

Aggregates of a run:

```
uv run python scratch/autorun/analyze_run.py <run_id>
```

## Open the read-only results page

The results page is one static HTML file: no scripts, no buttons, no external resources. It shows row-level
redacted text, so it is written to a git-ignored folder.

1. In `scratch/autorun/build_results_page.py`, set `RUNS` to the run ids you want to show (label → `run_id`).
   The ids in the file are those of the acceptance runs and exist only on the machine that produced them.
2. Build the page:

   ```
   uv run python scratch/autorun/build_results_page.py
   ```

3. Open it in a browser:

   ```
   open data/interim/autorun/acceptance/results.html
   ```

   (`open` is the macOS command; on Linux use `xdg-open`.)

The page labels are in Chinese; the three recommendations are shown as the Chinese for "passed the checks"
(`PASSED_CHECKS`), "suggest human review" (`HUMAN_REVIEW`) and "suggest returning to the carrier" (`RETURN_SUGGESTED`).

## Extend the system

| to add | edit | then run | notes |
|---|---|---|---|
| a charge code | `config/taxonomy.yaml` (code, category, definition, example phrasings) and `config/charge_map.yaml` (the client's Addenda B name, relation, EDI candidates; normally regenerated with `scratch/rollup/build_charge_map.py` from `docs/deliverables/T13-taxonomy-mapping/scripts/t13_mapping.py`) | `uv run pytest -q tests/test_charge_map.py tests/test_tools_and_rules.py` | the taxonomy is part of the model's prompt: a new code changes the model-facing text, so readings must be rerun before results are comparable |
| a rule (a flag) | the check in code (`checks.py` for one reading, `reading_checks.py` for reading fields, `rollup.py` for a shipment) raises a `Diagnostic` with a new code; its severity (`info`, `attention`, `return`) goes in `config/rules.yaml` `flags`; settings it reads go in `rules.yaml` too; a business term it uses goes in `rules.yaml` `concepts` | `uv run pytest -q` (add a test with a synthetic text for when the rule fires and when it does not) | a code missing from `rules.yaml` still shows up, as an `attention` flag marked unconfigured (`tests/test_tools_and_rules.py`); no carrier names in rules |
| a topic reference file | a new file in `skill/freight-dispute-line-items/reference/`; a regex for the wording that needs it in `config/rules.yaml` `features.groups` and the file name in `features.references` | `uv run pytest -q tests/test_skilltext.py tests/test_concepts.py` | concept text in the file is a placeholder `{{CONCEPT:<id>}}` filled from `rules.yaml` `concepts`; in the `routed` layout code adds the file to an explanation's input when its regex matches |
| a cross-batch history source | a subclass of `rollup.PriorHistory` passed to `pipeline.finish_batch(prior_history=...)` | `uv run pytest -q tests/test_rollup_t20.py` | three states: `FOUND`, `CHECKED_NONE`, `NOT_PROVIDED` ([contract](docs/shipment_output_contract.md) section 5) |

## Try the review screen without a key or data

`scratch/demo/build_offline_demo.py` builds a run from the 7 synthetic rows of `tests/fixtures/smoke` plus 6 more invented
rows (none is a real row), with hand-written readings in place of the model, so it needs no API key, no `data/` folder
and costs nothing. It uses `freight_lineitems.offline`: every stored reading goes through the real submission checks, and
everything after the model is the real pipeline (redaction, number table, flags, recommendation, shipment roll-up,
SQLite store, JSON and CSV exports).

```
if [ ! -f data/interim/runs/demo-offline/run.sqlite ]; then
  .venv/bin/python scratch/demo/build_offline_demo.py
fi
.venv/bin/python -m freight_lineitems.review_app --db data/interim/runs/demo-offline/run.sqlite
```

Then open `http://127.0.0.1:8766/`. The review page is in English. The records cover each colour (passed checks, human
review, return suggested), a sum with a stated total, order copies, a credit with tax, an empty text, digits only, a text
with no number, an instruction-like text, a redacted name and a reading whose quoted evidence is not in the text. The
numbers are not evidence about model accuracy: the readings are written by hand. `tests/test_offline_demo.py` fails if a
rule change moves a demo record to another colour.

If `import freight_lineitems` fails on macOS with the project under `~/Desktop`, the `.pth` file in `.venv` was marked
hidden; run `chflags -R nohidden .venv`.

## Plain-language rule sheet

`docs/rule_sheet.en.md` lists every flag, its severity and when it is raised, in plain English, for reviewers and the client. It is generated from `config/rules.yaml` (severities and numbers) and `config/rule_sheet_text.en.yaml` (wording). After changing either, run `uv run python scratch/rules/build_rule_sheet.py`; `--check` (also run by the tests) fails if wording is missing or the sheet is out of date.

## Repository layout

| path | content |
|---|---|
| `src/freight_lineitems/` | the pipeline: `pipeline.py` (steps, batch runner, `finish_batch`), `agent.py` (loop), `rollup.py` (shipment roll-up, gap, extension points), `charge_map.py` (client names), `shipment_table.py` (client-format table), `offline.py` (run with stored readings), `tools.py`, `checks.py`, `numbers.py`, `textprep.py`, `disposition.py`, `duplicates.py`, `db.py`, `budget.py`, `ledger.py` (processing ledger), `review_app.py` (review page) |
| `config/` | `rules.yaml` (flag severities, thresholds), `taxonomy.yaml`, `tax_rules.yaml`, `schema_v1.yaml`, `model.yaml` |
| `skill/freight-dispute-line-items/` | `SKILL.md`, its README, synthetic examples |
| `tests/` | pytest suite; `tests/fixtures/smoke/` the synthetic smoke batch |
| `scratch/` | runners and analysis scripts (`autorun/`), status-board generator (`status/`), example generator (`skill/`) |
| `docs/` | architecture note, status board, plans, decisions, run logs and reports (aggregates only) |
| `data/` | git-ignored: raw file, splits, run outputs |

Add a dependency with `uv add <package>`.

## What's next?

For the client, in order of what unblocks the most. Each item names who would do it.

1. **Confirm three category definitions** (the client's freight-audit owner, with the team's [rule sheet](docs/rule_sheet.en.md) and [dictionary](config/review_terms.yaml)): Other or Accessorial, Rate correction or Fuel, and No charge named or Rate correction. Until then the category result stays unsettled in every model setup ([validation report, section 7.3](docs/reports/final/validation_report.en.md)).
2. **Label a sample of the client's own claims** (the client's reviewers): part of the sample labelled independently by two people, so that the reference answer itself can be checked before any accuracy figure is relied on.
3. **Try a stronger local model on the client's hardware** (the client's IT, with whoever maintains the code): the tested local model was limited by the team's one consumer graphics card. Measure it on the labelled sample before relying on it ([local-model deployment](docs/deployment/local_model.md)).
4. **Decide what happens when an export is not complete** (the client's export owner): either lengthen the export's look-back window so that one export holds every claim of its shipments, or keep the run archives and add cross-export comparison; the second needs three additions before use ([scope and next steps, sections 2.4 and 2.5](docs/reports/final/scope_and_next_steps.md)).
5. **Decide hosting, access and the API budget** (the client's IT and budget owner): who hosts the app, who may open it, how review data is kept and backed up, and who owns the model API key and its spending cap.
6. **Follow up the tax display** raised in the [29 November client meeting](docs/client/meeting_2026-11-29/minutes.md) (the client, with the code maintainer); broad positive feedback there is not approval of the business rules.

## Client feedback and handoff

[Client meeting index](docs/client/README.md): [24 September kickoff](docs/client/meeting_2026-09-24/minutes.md) and [29 November progress meeting](docs/client/meeting_2026-11-29/minutes.md), filed in parallel with the same summary format.

The [29 November meeting minutes](docs/client/meeting_2026-11-29/minutes.md) record client-supported scope and the specific tax-display follow-up, with timestamped evidence from a privately retained transcript. The [client handoff](docs/reports/final/client_handoff.md) lists the source/demo/evaluation package, operating prerequisites and outstanding acceptance decisions. The [contact log](docs/reports/final/client_contact_log.md) records the meeting and the planned final session. The transcript does not contain individual A/B/C rule sign-off, approval of all 63 category wordings, or permission to publish client identity/examples.

## Project reports and history

- [Final readiness audit and remaining work](docs/reports/final/final_readiness_audit_2026-12-02.md): course submission requirements, completed evidence, open items and limits of the software checks.

- [Progress update](PROGRESS_UPDATE.md) and [midterm report](docs/reports/midterm_report.md): development history and earlier results, not final held-out accuracy.
- [Case-study memo](docs/reports/case_study_memo.md): one mock explanation through the workflow.
- [Generated status board](STATUS.md) and [workflow](WORKFLOW.md): existing technical documentation. The [GitHub Kanban](https://github.com/users/Lavender123-gif/projects/2) is the team-facing TP1–TP3 task overview.
- [Client questions](QUESTIONS_FOR_JAKE.md), [contact log](docs/reports/final/client_contact_log.md), [scope/next-steps analysis](docs/reports/final/scope_and_next_steps.md) and [hybrid-model note](docs/reports/final/hybrid_next_step.md): supporting work, with their own stated limitations and pending items.
- Base v1 (16 November) was the midterm checkpoint; the 29 November base plus CSV/demo/rule-sheet additions were integrated through [PR #19](https://github.com/Freight-Analytics-Team-16/Freight-Analytics-Agent-Team-16/pull/19). Ron's earlier Railway/Streamlit prototype remains a separate historical implementation.

## References

One format throughout: author or organisation (year, or n.d. when the page shows none). *Title*. Type or venue. Identifier and link. Every entry except [2] was checked against its source page on 2 and 3 December 2026; author, title and year are as the page shows them. [2] is a course document behind a login, kept from the earlier version of this README. Papers [1], [4] and [5] are cited in the text; [6] to [26] are the models, libraries, data and tools the product and its documentation use. No code in the repository is copied or adapted from elsewhere; the two word lists [21], [22] carry their own notices in `config/`.

### Papers and course material

[1] Geng, S., Cooper, H., Moskal, M., Jenkins, S., Berman, J., Ranchin, N., West, R., Horvitz, E., & Nori, H. (2025). *JSONSchemaBench: A Rigorous Benchmark of Structured Outputs for Language Models*. arXiv preprint arXiv:2501.10868v3. https://doi.org/10.48550/arXiv.2501.10868 . The discussion uses this version.

[2] CMU Intro to AI. (2026). *Team Project Instructions*, overview and TP1–TP3 tabs. Course document. [Course requirements](https://docs.google.com/document/d/1NLE4GuqujXkItbpAHb54wDboxmj2MFASQwt5MrQBEIc/edit).

[3] ngrok. (n.d.). *Free Plan Limits*; *Download ngrok for macOS*. Documentation. [Plan documentation](https://ngrok.com/docs/pricing-limits/free-plan-limits), [official installation](https://ngrok.com/download/mac-os). These document the sharing service; project-specific deployment checks are reported separately.

[4] Halterman, A., & Keith, K. A. (2025). *Codebook LLMs: Evaluating LLMs as Measurement Tools for Political Science Concepts*. arXiv preprint arXiv:2407.10747v2. https://arxiv.org/abs/2407.10747

[5] Fang, Q., Garcia Bernardo, J., & van Kesteren, E.-J. (2026). *A Methodological Guide on Using Large Language Models for Reproducible Text Annotation in the Social Sciences and Humanities with Python and R*. arXiv preprint arXiv:2604.09638v2. https://arxiv.org/abs/2604.09638

### Models

[6] Anthropic. (n.d.). *Models overview* (Claude Sonnet 5.5, `claude-sonnet-5-5`, the configured model). Documentation. https://platform.claude.com/docs/en/about-claude/models/overview

[7] Google DeepMind. (n.d.). *Gemma* (Gemma 4, E2B). Model page. https://deepmind.google/models/gemma

[8] Ollama. (n.d.). *gemma4* tags (`gemma4:e2b-it-q4_K_M`, the local model tested). Model library. https://ollama.com/library/gemma4/tags

[9] Zaratiana, U., Tomeh, N., Holat, P., & Charnois, T. (2023). *GLiNER: Generalist Model for Named Entity Recognition using Bidirectional Transformer*. arXiv preprint arXiv:2311.08526. https://arxiv.org/abs/2311.08526 . Model `urchade/gliner_small-v2.1` (Apache-2.0), https://huggingface.co/urchade/gliner_small-v2.1 , used through its ONNX export `onnx-community/gliner_small-v2.1`, https://huggingface.co/onnx-community/gliner_small-v2.1 , by the optional `local_ner` redaction engine.

[10] Explosion. (n.d.). *English · spaCy Models Documentation* (`en_core_web_lg`). https://spacy.io/models/en

### Software

[11] Anthropic. (n.d.). *anthropic-sdk-python* (Anthropic SDK for Python). Software. https://github.com/anthropics/anthropic-sdk-python

[12] Ollama. (n.d.). *Ollama* (server for the local model). Software. https://github.com/ollama/ollama

[13] Data Privacy Stack. (n.d.). *Presidio* (optional redaction engine). Software. https://presidio.dataprivacystack.org/ , https://github.com/data-privacy-stack/presidio

[14] Explosion. (n.d.). *spaCy: Industrial-strength Natural Language Processing in Python*. Software. https://spacy.io/

[15] Microsoft. (n.d.). *ONNX Runtime*. Software. https://onnxruntime.ai/

[16] Hugging Face. (n.d.). *huggingface_hub* and *tokenizers*. Software. https://github.com/huggingface/huggingface_hub , https://github.com/huggingface/tokenizers

[17] OpenAI. (n.d.). *harmony: Renderer for the harmony response format to be used with gpt-oss* (local-model message format). Software. https://github.com/openai/harmony

[18] Gazoni, E., & Clark, C. (n.d.). *openpyxl: A Python library to read/write Excel 2010 xlsx/xlsm files*. Software. https://openpyxl.readthedocs.io/

[19] pandas via NumFOCUS, Inc. (2026). *pandas: Python Data Analysis Library*. Software. https://pandas.pydata.org/

[20] Pydantic. (n.d.). *Pydantic Docs*. Software documentation. https://pydantic.dev/docs/ ; yaml. (n.d.). *PyYAML*. Software. https://github.com/yaml/pyyaml

### Data used by the redaction engine

[21] Atkinson, K. (2024). *SCOWL: Spell Checking Oriented Word Lists*. Word lists, copyright notice in `config/common_words.txt`. https://wordlist.aspell.net/scowl_v1-readme/

[22] U.S. Census Bureau. (n.d.). *Frequently Occurring Names from the 1990 Census*; *Frequently Occurring Surnames from the 2010 Census*. Public data, source note in `config/person_names.txt`. https://www.census.gov/topics/population/genealogy/data/1990_census.html , https://www.census.gov/topics/population/genealogy/data/2010_surnames.html

### Tools

[23] Astral. (n.d.). *uv: An extremely fast Python package and project manager*. Software. https://docs.astral.sh/uv/

[24] Krekel, H., & pytest-dev team. (n.d.). *pytest: helps you write better programs*. Software. https://docs.pytest.org/

[25] Microsoft. (n.d.). *Fast and reliable end-to-end testing for modern web apps | Playwright Python* (browser tests and the review-page screenshot). Software. https://playwright.dev/python/

[26] Mermaid. (n.d.). *Mermaid: Diagramming and charting tool* (the flow diagrams in this README and `WORKFLOW.md`). Software. https://mermaid.js.org/
