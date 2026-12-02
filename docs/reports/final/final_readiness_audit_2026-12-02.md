# Final readiness audit — 2 December 2026

## Conclusion

The current main contains the integrated application, completed held-out evaluation, project README, research discussion, six custom tools, three skills and startup instructions. The public review demonstration was checked. **Poster work is not the only remaining work:** new-file model processing has not been exercised on the presentation Mac, final submission is not made, presentation rehearsal remains open, and client/privacy/handoff items need closure.

This audit reviewed main at `7b5aa92`, the course overview/TP3 instructions/rubric, the Canvas final assignment and TP2 feedback, the existing handoff list, the project board and the support-ticket status. It did not open raw client data or private annotation folders, run paid inference, repeat the held-out evaluation or rerun the full software suite. Dates/times below are US Eastern.

## Authoritative submission requirements

Source: [Canvas Final Project Material & Presentations](https://canvas.cmu.edu/courses/55751/assignments/1028790), checked 2 December. **One submission per team, due Thursday 3 December at 5 pm; late submissions accepted until 4 December at 5 pm.** The later availability time is not the on-time deadline.

Submit the following links in the text box or a combined PDF:

1. Repository: README serves as the comprehensive project report.
2. Runnable code demo: a repository `.py`/notebook or Colab link; run one key concept live.
3. Hosted app: include the current test login/passcode in the private course submission, not the public README.
4. Project Kanban.

The instructor, course TA and assigned TA must be able to access the repositories. Check the actual links/access; public read access does not require giving staff administrator privileges. Canvas displayed **Start Assignment** when inspected; no final submission was made during this audit.

The course expects a live code demo, a live app demo illustrating multi-step agent behavior, and active participation from all members in discussion/Q&A. The paper must also be discussed verbally, not only cited. If the intended demonstration cannot be fully hosted publicly, the assignment asks the team to check with its TA before the deadline.

The [overview](https://docs.google.com/document/d/1NLE4GuqujXkItbpAHb54wDboxmj2MFASQwt5MrQBEIc/edit?tab=t.3mexdeyi9yzu) lists eight technical bullets; the rubric/Canvas calls the list seven. The [evidence map](technical_requirements.md) separates guardrails and their comparison to cover both; this discrepancy does not create a new implementation requirement.

## Completed work and evidence

| Area | Verified state | Practical limit |
|---|---|---|
| Integration | [PR #21](https://github.com/Freight-Analytics-Team-16/Freight-Analytics-Agent-Team-16/pull/21) merged; latest documented main matches the remote; working tree clean before this audit | Documentation updates do not create a new model-accuracy result |
| Held-out validation | [Full report](validation_report.en.md): 380 claims, three setups, six runs; results and post-test analysis recorded | Original targets were not met; category alignment is conditional. v1.12 is not independently tested by the v1.11 evaluation |
| Runtime architecture | Agent loop, six tools, three skills, deterministic checks and reviewer workflow mapped in [technical requirements](technical_requirements.md) | Implementation presence is different from a successful new-file live run |
| Software checks | [Integration record](integration_dec02_checks.md): 1,203 passed, 77 skipped, one browser test deselected after its startup failure | Do not say all tests passed. Manual confirmation persistence/export/import covers part of that browser scenario only |
| Public review demo | [Handoff check](post_merge_handoff_check.md): signed-in HTTPS review, refresh persistence/audit and readable Excel export passed on synthetic data | Host-Mac browser test, not a fresh teammate/device acceptance test or live inference test |
| Import entry | Full import mode now runs on 8766; public file-selector page was opened; import API returns 200 | Workspace has zero imported batches; no actual browser upload/processing was exercised in the current check; API key is not set |
| Startup documentation | [README startup modes](../../../README.md#choose-a-startup-mode) explains installation, modes, switching and sharing | No independent clean-machine installation/startup rehearsal is recorded |
| Code-demo candidate | `.venv/bin/python scratch/skill/build_synthetic_examples.py --check` ran in this audit: five examples valid and committed file matches | Deterministic preparation/schema/evidence check on synthetic readings, no model call; rehearse the explanation as well as running it |
| Research and report | Paper reference, relevance and speaking note present; README covers scope, value, team roles, architecture, Responsible AI and next steps | Team should verify bios/contributions and rehearse paper/results explanations; benefits such as time savings are not measured |
| Documentation links | 80 relative file links in README, technical map, paper note and deployment guide resolved | This does not establish external user access or verify every historical draft's referenced file |

## Remaining work, excluding poster production

| Priority / order | Task | Completion condition | Responsibility |
|---|---|---|---|
| 1 — before relying on a live agent demo | Configure the presenter's model key and an agreed budget, then run a small new synthetic Excel batch through browser upload → validation → confirmation → model processing → review → save → export | Record success/failure and the exact demo setup; include a malformed/missing-column input check. Do not use held-out test records or retune against them. If inference will not be available, agree a presentation path with the TA rather than imply stored readings are live agent execution | Presenter and core-system maintainer |
| 2 — in parallel | Select and rehearse one short runnable code demo and the app walkthrough; assign speaking/Q&A responsibilities to all members | Code and app run live, the agent/tool/check distinction is explainable, paper and results limitations can be explained. Confirm poster-session logistics/laptop arrangements; prepare an offline fallback | Whole team |
| 3 — before the deadline | Prepare and submit the four links plus current app login in Canvas | One team submission, receipt verified, teacher/TA access checked. Keep temporary hosting available for the expected review period; a link that stops when the Mac sleeps is not continuous hosting | One agreed submitter |
| 4 — before presenting business rules as confirmed | Meeting record/contact log now completed from the supplied transcript; follow up the tax-display issue and seek outstanding rule, export-completeness and 63-word confirmations | [Minutes](../../client/meeting_2026-11-29/minutes.md) separate actual client feedback from team settings; no detailed rule sign-off is inferred | Meeting participants / client liaison |
| 5 — before public dissemination / client handoff | Close historical-data cleanup and confirm permission for public client identity/logo/examples | Old archive branch is absent, but support has not confirmed cached-history/object cleanup. Ticket remains open with no support reply observed. Do not equate branch absence with full historical removal; permissions are not verified by this audit | Repository admin / client liaison |
| 6 — final documentation cleanup | Client contact log, TP2 response and consolidated handoff now reconciled with the transcript; team bio/citation review remains | Use the linked current records; unestablished attendee/contact details are explicitly labelled | Documentation owner / team |
| 7 — final board maintenance | Update real task status and evidence links in Kanban | Held-out validation can move from In Progress to Done with its report; handoff/presentation/submission stay open until actually complete. Preserve real history/dates; do not backdate work | Board owner |
| 8 — existing cleanup obligation, separate from model results | Resolve the tracked development budget ledger item A6 | The ledger is still tracked and runtime/tests refer to it. Moving it requires a coordinated code/test change while preserving budget protection, not deleting a file blindly | Core-system maintainer / repo admin |

Tasks 1, 2, 4, 5 and 6 can proceed in parallel. Submit (3) after selecting/verifying the actual demo links/login; update Kanban (7) as work really closes. A failed new-file smoke run should be fixed and retested at software level; do not rerun the held-out benchmark just to obtain a better headline.

## Reconciliation with the earlier handoff list

The [old list](../../presentation/board/HANDOFF_OPEN_ITEMS.md) is a 1 December snapshot, not the current status board.

| Earlier item | Current assessment |
|---|---|
| A1 presentation date/format | Canvas confirms 3 December as the poster-session day and the 5 pm submission deadline. Exact event slot/venue/laptop arrangement was not established from the pages checked |
| A2 client name/logo/examples | Not addressed in the supplied November transcript; remains a confirmation item |
| A3 demo/screenshot database | A separate synthetic run was used and preserved; screenshots should use synthetic content |
| A4 final per-guardrail ablation | No final result found. The 10 November with/without comparison already supplies evidence for the course comparison requirement, with in-sample limitations and a missed injection threshold; a new full ablation is an extension, not an automatically mandatory rerun |
| A5 raw-data archive branch | No current remote archive branch listed. Support cleanup remains open; do not mark complete |
| A6 development ledger | Still tracked; remains unresolved |
| B1/B2 final results/process | Covered by the completed validation report and analysis; not awaiting a new validation run |
| B4 local-model section | Local/hybrid tested setups and results are in the final validation report; no need to invent a missing standalone L1b report path |
| B5 technical-requirements placeholders | Replaced by the source-based evidence map, with limitations stated |
| C1 example library; C2 local-address configuration | Still product-handoff improvements. Synthetic fallback exists and is recorded by the code; it does not yet meet every owner-requested delivery condition. These changes are not necessary to demonstrate the existing cloud prototype |
| C3 category-word confirmation | The supplied transcript does not approve the 63-word table. Remains a client-definition task; aligned results are not client approval |

## Client-record update from the supplied transcript

The [24 September kickoff summary](../../client/meeting_2026-09-24/minutes.md) has subsequently been recovered from shared meeting summaries and filed beside the second meeting. The kickoff date and scheduled time are now established; complete attendance and actual duration remain unverified. See the [meeting index](../../client/README.md).

The [completed minutes](../../client/meeting_2026-11-29/minutes.md), [contact log](client_contact_log.md), [TP2 response](tp2_response.md) and [client handoff](client_handoff.md) now supersede the earlier blank client-record placeholders. The client supported the parse-table/shipment-review/export direction and raised a tax association/display concern, whose resolution is not documented. The transcript does not supply all attendee names, individual A/B/C answers, complete-export confirmation, full word-table approval, public-identity permission or final acceptance. Those facts have not been invented.

## Self-check of the work performed in this session

Subsequent tax/export update: [synthetic verification](tax_ledger_export_check.md) records explicit tax-kind labels,
a clearer shipment-export button/scope and a workbook with ledger, parse details, audit trail and notes. The 163
targeted tests and local browser download passed. This addresses the demonstrated display gap; the original client
meeting case and client acceptance remain unverified. Earlier table entries describe the audit-time state.

- I initially started fixed-run review mode for the synthetic check and described temporary deployment as ready before validating the full import entry. That was incomplete coverage. The current server has been switched to import mode, but new-file inference remains unverified.
- The 403/error seen during public login was in an old tab. A separate signed-in tab worked and public review/export passed; no security setting needed weakening.
- The startup guide now makes the modes explicit, avoids rebuilding an existing synthetic demo during normal startup, and separates the local-only URL from temporary public access.
- A presenter/teammate still needs to rehearse starting and switching modes independently; the currently running backend was started by the agent, not by that teammate in their own terminal.
- There is a minor visible `null` label on the populated demo Shipments page. It is a presentation-polish issue; no functional failure was attributed to it, and no source fix was made in this audit.

## Work that is not automatically required before course completion

A second final validation, model retraining, a new UI rewrite, new local-model deployment, paid permanent hosting and a new full guardrail-ablation study are not required merely because these older plans mention them. The existing evidence must be reported honestly, the selected prototype must work and be accessible for assessment, and the required live demonstrations/submission must be completed. Client-ready operation is a separate handoff scope: example-library packaging, category confirmation, budget ownership, access/retention/backups and optional local-backend configuration still need agreement before real operational use.

Status files checked, no change. No Kanban statuses, generated status boards, model rules or runtime source were changed by this audit.
