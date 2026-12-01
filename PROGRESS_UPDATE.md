# Progress update: 29 November 2026

Team 16, CMU Intro to AI, client project for PPG. For the course staff and the team. It covers what changed since the
last update sent to the team repository (16 November, "Base v1"). The 16 November update is archived in
[`docs/status/2026-11-16_PROGRESS_UPDATE.md`](docs/status/2026-11-16_PROGRESS_UPDATE.md); it explains what the system
does from the start. A draft of this update dated 28 November was prepared but never pushed; everything in it is
included here. Every number below comes from the development data or the public synthetic test set (the "mock");
nothing here comes from the held-out test split, which has not been run yet.

## In one paragraph

The system still reads each carrier explanation (a "claim") into line items, checks them against the text, and rolls
the claims of one shipment up into the client's table. What is new is everything around a person's review, and one
rule: the system never takes an amount out of a shipment total by itself. A later claim for the same charge, an
amount 3% to 7% above an earlier one, or a suspected duplicate is flagged and comes with a suggestion; a reviewer
decides. Every flag says what kind of problem it is and where it points; a local review page shows the claims, the
shipment ledger and the reasons, records the reviewer's decision, and can import an export file directly. Failures
always reach a person. Digits separated by spaces ("8 400.00", "9 642 LBS") are now classified by a model step
instead of being flagged by default. On 29 November we presented this to the client.

## The client meeting of 29 November

We presented progress to PPG on 29 November (slides:
[`docs/presentations/2026-11-29_ppg_checkin.pptx`](docs/presentations/2026-11-29_ppg_checkin.pptx)).
We walked through the review page on the development data, the definitions (charge categories, New total, the six
flag types), the rule for related amounts and the question on exports, and the development results. The client's
answers are not recorded in this update; they will be added to
[`QUESTIONS_FOR_JAKE.md`](QUESTIONS_FOR_JAKE.md) once written up. Until then every rule keeps the default described
there.

The demonstration ran on an earlier commit of the same work; the numbers in this update come from the merged code
(see "Where the numbers come from" below), so a few of them differ from the slides.

## What is new since 16 November

| Area | What changed |
|---|---|
| The system never takes an amount out | The default New total of a shipment is the original amount plus every amount the claims of the export ask for (credits subtracted). Code no longer voids or replaces an amount because of another claim. A later claim for the same charge, a later amount 1.03 to 1.07 times an earlier one, an equal amount under another charge, and a suspected duplicate (same wording and amounts within 10 minutes) are flagged (Two possible readings) and each comes with a suggestion such as "take out the earlier 150.00". No total includes a suggestion until a reviewer confirms it. On the development data this raises the New total of 59 of 813 shipments, by exactly the amounts the 16 November rules took out; 81 suggestions on 69 shipments. The rule and the switch values are in `config/rules.yaml` (`rollup`) and in section 9 of [`docs/eval/final_check_method.md`](docs/eval/final_check_method.md). |
| Six flag types | Every flag a reviewer must look at has one of six types: no reading, suspected malicious, model unsure, two possible readings, missing, inconsistent. Each carries a plain reason and the exact places it points at (a number, a line, another claim). On the development data there are 266 such flags: 4 no reading, 0 suspected malicious, 61 model unsure, 145 two possible readings, 41 missing, 15 inconsistent. Types and reasons live in `config/flag_types.yaml`. |
| Processing ledger, all proposed | The shipment roll-up is also written as a ledger: claim by claim, the amounts each claim proposes to post, with the running balance. On the development data: 1,041 entries, all PROCESS and all PROPOSED, no VOID; for all 813 shipments the last balance equals the proposed New total. The system posts nothing by itself; a reviewer decides. |
| Review page | A local web page (it binds to this computer only and loads nothing from the internet), `uv run freight-app`. Lists of shipments, claims, carriers and orders with sorting, filters and Excel export (every export has a Notes sheet with its scope and the New total definition). The claim page has one layout: reference on the left (the carrier text and facts), the shipment ledger in the middle (the only place amounts appear, with numbered notes), and on the right the claim parse detail (the text, every issue by place, the parse table) and the decision. A claim is locked until the reviewer chooses Make changes; the decision is No changes needed or Make changes, and every change is recorded in an audit trail. The run's database is opened read-only; the reviewer's work goes to a separate file. On the full development data every step of a 62-step walk answers within about 0.15 s. |
| Import an export | On the Shipments page, Import an export takes an OTM export (.xlsx). The whole file is checked first and refused with the column and row when something is wrong (file type, required columns, amounts, dates, rows without a shipment); otherwise a confirmation shows rows, claims, shipments, model, key status and the estimated time and cost. The batch then runs in the background with progress; an interrupted batch resumes without reading anything twice; the same file never makes a second batch (it is keyed by its SHA-256). Instructions: the "Use the app" section of [`README.md`](README.md). |
| Digits separated by spaces | Code finds every place where digits are separated only by spaces; one model call per claim classifies each place (one number, decimal point written as a space, two amounts, the same amount written twice, quantity and amount, an id or measure next to an amount, not money, or cannot tell); code checks the answer against the text and rebuilds the number table. Only "cannot tell", or an answer that does not match the text, goes to a person. On the development data Sonnet classified all 99 places (94 weights, 5 thousands separators), all checked by hand; the local model fails the check on 54 of them, which then go to a person. Skill: `skill/reading-spaced-numbers/SKILL.md`. |
| Dictionary page and client confirmation page | Every word the page shows has one definition, kept in `config/review_terms.yaml`, `config/flag_types.yaml` and the charge files. The page has a dictionary built from them, and the same definitions make a confirmation page for the client, as one offline HTML file and one Excel file: the rule questions, 37 charge categories and the page's words (67 items as built by `scratch/client/build_confirmation.py`; the version prepared for the meeting has 72 items and was built outside the repository, see [`QUESTIONS_FOR_JAKE.md`](QUESTIONS_FOR_JAKE.md)). |
| Failures always reach a person | Model error, refusal, cut-off answer, no submission, a crash while preparing a claim, a failed database write, a claim stopped by the budget: each becomes a flag that sends the claim to a person. A run that stores fewer claims or shipments than came in fails. |
| The test-split plan | The held-out test split is cut into two halves by whole shipments, and each half is run once by three groups: Sonnet alone (the frozen system), a local model alone (gemma4:e2b), and a hybrid (the local model first; claims with Model unsure or No reading are read again by Sonnet). The scoring is written in advance in [`docs/eval/final_check_method.md`](docs/eval/final_check_method.md) (sections 7 to 10). The freeze locks the fingerprints of the examples, the skill and the system prompt; a run stops new model calls only when the cumulative spending would pass the budget cap; the import of the external annotation and the scoring refuse to run unless the tree is the frozen commit and every run's manifest matches. The whole test day was rehearsed in a temporary clone with a fake model. |
| Readiness check | Before the one test-split run, `scratch/final/readiness_check.py` checks, in order and stopping at the first failure: the run script's refusal conditions, this machine, the model, and a trial of 12 synthetic claims from the public mock through the whole flow. It ends with `READY` or `NOT READY`. It never reads the test split. |
| Local models compared | Five open models on a local GPU machine were run through the same pipeline with constrained output (in-sample). The best by our pre-registered rule, gemma4:e2b, still had 1 silent misread on the mock where Sonnet had 0 and sends more claims to a person. None of the five replaces Sonnet as is. Details: [`docs/deployment/local_model.md`](docs/deployment/local_model.md). |

## Where the numbers come from

The numbers above are a replay of the development data (908 claims, 813 shipments; no model call) with the merged
code of this update: the readings stored by the full development run of 15 November, with the 99 claims that have
digits separated by spaces replaced by their reruns of 29 November. Compared with the same replay before the
spaced-number change (the numbers shown at the meeting), 21 fewer claims are sent to a person (140 instead of 161)
and 20 fewer shipments (128 instead of 148), mostly because the rerun readings no longer report the merged spaced
number as a doubt; one shipment total changes (75.27 to 150.00), and that claim is sent to a person.

## Unchanged

How the model reads a claim and how a reading is checked are the same as on 16 November, apart from the
spaced-number step above. Charge names and codes are unchanged. The client's earlier answers (13 November) still
apply.

## Progress

On the status board ([`STATUS.md`](STATUS.md)), 11 of the 28 required work items are built, run on the development
data and have a deliverable (39%); 1 has evidence from independent data or human review (4%). 1,180 automated tests
pass (4 skipped).

## Next

| When | What |
|---|---|
| Now | Write up the client's answers from 29 November and set the rules to them (the defaults where there is no answer). |
| Before the freeze | Two reviewers re-check the changes of this update; then freeze the code, run the readiness check, and run the held-out test split once (two halves, three groups) and compare it with the external annotation. |
| Final week | Final report and presentation. |

## Limitations

- All numbers above are in-sample: the development data was seen while building, and the mock is synthetic.
- The review page has been checked on synthetic data and on the development run, not yet with a reviewer at PPG.
- About 59% of development rows come from one carrier and one charge type, so overall numbers mostly describe that
  carrier.
- The spaced-number step depends on a model call; with the local model more than half of these places go to a person.
- This public copy leaves out the documents that exist only in Chinese (task files, internal reports, the Chinese
  status board and the Chinese flow diagram) and the status-board tooling; the English versions are kept.
