# Meeting summary — client progress meeting, 29 November 2026

Prepared 2 December from the transcript supplied by Yingxia. The section order follows the shared 24 September meeting summary: overview, concepts, questions, takeaways, topic discussion with Q&A, actions, resources and attendees. This is a team-prepared paraphrase, not a new Zoom-generated record or client sign-off. The source remains private; no carrier explanation, real shipment identifier or case amount is reproduced. Timestamps are elapsed positions in the supplied November transcript.

## Overview

Team 16 presented progress since the midterm, compared local/cloud-model approaches and demonstrated the shipment-based reviewer workflow. The client supported the parse-table breakdown, auditability and export direction, and raised a tax association/display concern. The prototype supports human review, not payment approval. Detailed A/B/C business-rule answers, the full code-table meanings and production acceptance were not established by this exchange.

## Key Concepts or Theories

- **Structured extraction:** turn carrier explanations into discrete proposed lines and number roles.
- **Shipment-level review:** show related claims together, with the source, ledger, flags and audit trail.
- **Human oversight:** preserve ambiguity and possible duplicates for a reviewer rather than silently removing amounts.
- **Local/cloud/hybrid comparison:** an experimental deployment/evaluation choice, with privacy and cost benefits still to be measured for operation.
- **Definitions versus confirmed business rules:** a configured code table or switch value is not automatically a client-approved definition.

## Important Questions Raised

- Does the current prototype address the client's intended analysis and review workflow?
- Can the reviewer see the discrete parse-table information and obtain usable output?
- Is a tax-related amount clearly classified and displayed as tax?
- Which proposed rule/operational assumptions remain unconfirmed?
- What work and deliverables remain before the final presentation?

## Key Takeaways and Summary of Learning Objectives

- The client valued shipment-by-shipment, line-by-line extraction with an auditable review/export workflow.
- The explicit final improvement raised was tax association/display; its resolution is not recorded in the transcript.
- The single-batch scope and the related-claim design were explained by the team; real export completeness and individual rule answers were not proven.
- Review-interface work and final validation were still planned at this meeting. Later integration and held-out results must be identified as subsequent evidence.
- Positive directional feedback is distinct from detailed rule approval, final evaluation acceptance and operational handover.

## Topic 1: Project Scope and Review Boundaries

At 02:11–03:29 the team restated the objective: extract key information from carrier explanations, flag matters needing attention, aggregate claims by shipment and support a person's review. The discussion supported this analysis/review scope. The prototype does not approve or deny payment or give payment advice.

The team explicitly excluded cross-export history for the current prototype, which had been developed around a supplied batch. That is the team's implementation boundary. The transcript does not establish that real operational exports are always complete or that a shipment can never recur in another export.

### Relevant Q&A

| Question | Recorded answer / limit |
|---|---|
| Is the system supposed to approve or deny payment? | The discussion supported extraction, flagging and human review; payment decisions remain outside the prototype |
| Does this prototype reconcile claims across exports? | The team described that as outside current scope. No operational guarantee that exports are always complete was recorded |

## Topic 2: Prototype Progress, Review Interface and Export

| Topic | What the team presented | Evidence / interpretation |
|---|---|---|
| Repeated or related claims | List the lines and flag possible duplicates/relationships rather than silently discard or replace amounts | 03:29–04:15 and 15:57–17:27. This describes the demonstrated design, not a signed business rule |
| Reviewer flags | Fewer, plainer flag groups to make the queue easier to understand | 04:15–04:49 |
| Local and hybrid models | Local-model comparisons and possible escalation to the cloud model; potential privacy/cost advantages | 04:49–12:42. These were development-stage findings and proposed benefits, not final held-out results or measured production savings |
| Review interface | Shipment/claim/carrier views, sampling of passed claims, reference text, shipment ledger, parse detail, edits and an audit trail | 12:44–18:13. The team described the UI as still in progress at that date |
| Definitions | Hover definitions and a dictionary; editable definitions were a team idea | 17:52–18:13. Do not present dictionary editing as an implemented or client-required feature |
| Remaining work at that time | Continue the review interface and complete the final validation | 20:08–22:09. Subsequent UI/integration and validation completion are recorded separately |

No development metrics mentioned in this meeting are substituted for the later [held-out validation report](../../reports/final/validation_report.en.md).

The transcript discusses one shipment with multiple claims, possible repeated amounts, a parse table distinguishing number roles/counting, and the tax-label concern. It does not establish that the agenda's ten case cards were all reviewed or provide ten signed case judgments. No individual case answers are invented here.

An Excel download was tried and identified as a ledger during the meeting (18:13–19:42), followed by positive client feedback. Full parse-table coverage, bulk editing and a returned correction round trip were not verified by that exchange. Later synthetic save/export checks are described in the [software handoff record](../../reports/final/post_merge_handoff_check.md).

### Relevant Q&A

| Question | Recorded answer / limit |
|---|---|
| Can related claims on one shipment be inspected together? | The shipment ledger and individual claims were demonstrated, including possible repeated claims for a reviewer to decide |
| Can results be downloaded? | A download was tried and identified as a ledger. It does not establish export of every parse-table field or a complete bulk-edit round trip |
| Can definitions be edited through the interface? | Editable definitions were a team idea, not a verified delivered feature or a new client requirement |

## Topic 3: Client Feedback and Outstanding Rule Questions

| Feedback | Evidence | Consequence for the handoff |
|---|---|---|
| The parse table and shipment-level breakdown address the intended value | 17:27–17:52; 19:15–20:08 | Demonstrate how one explanation becomes discrete lines and a reviewable shipment ledger; do not substitute a payment recommendation |
| Ability to audit, see discrete data and obtain an editable export is central | 18:13–20:08; 22:21–22:37 | Show review history and a readable download. The meeting download was identified as the ledger; this is not proof that every parse-detail field is exported |
| Check a tax-related amount that did not appear clearly associated with tax in the displayed parse table | 22:37–23:37 | Open follow-up: verify the tax classification, visible label and relevant export fields together. The team said it would investigate; the transcript contains no subsequent resolution |
| No additional feature request was raised beyond this tax-display concern in the final feedback exchange | 22:09–23:37 | Keep the final prototype focused; this is positive directional feedback, not unconditional product acceptance |

The client did not supply corrected labels for every demo line, approve the full taxonomy or confirm the final validation results during this meeting.

### Relevant Q&A

The table above records the client's directional feedback and tax concern. The table below reconciles the planned rule questions with what the supplied transcript actually establishes; it is not a completed client approval form.

The [agenda](agenda_and_rule_questions.md) contains planned questions and older example behaviours. It is not evidence that those questions were asked or answered as written. Current settings below were read from `config/rules.yaml` when preparing this record; no settings were changed.

| Planned question | What the transcript establishes | Current implementation / status |
|---|---|---|
| A1: later claim for the same charge — correction or additional amount? | The team demonstrated retaining lines and flagging relationships; the client followed the duplicate example. No explicit universal correction-versus-additional answer is recorded | `same_charge_later: add`; do not attribute the switch value to a recorded rule-by-rule client answer |
| A2: if correction, must a reviewer see it? | No separate yes/no answer is recorded | `notify_on_supersede: true`; a configuration value, not documented client sign-off |
| B: BALANCE DUE 3–7% higher — an update? | No explicit answer to this numerical-ratio rule is recorded | `balance_due_ratio: review`; keep the ambiguity visible |
| C1: can one shipment span exports? | The team declared cross-batch processing outside the prototype | The real-data completeness assumption was not confirmed |
| C2: can an export repeat a previously handled claim? | No explicit answer is recorded | No operational cross-batch reconciliation in the current import workflow |
| Duplicate handling shown in the demo | Repeated claims were discussed as possible duplicates for a reviewer to decide | `suspected_duplicate: flag`; no silent automatic removal across claims |

The current code table contains 63 wordings. This transcript does not confirm that table word by word. Client confirmation remains open; code-table-aligned evaluation is not a substitute for that confirmation.

## Topic 4: Final Arrangements and Delivery

The team planned to finish the review interface, complete the local/cloud/hybrid validation and make code/results available for client review (20:08–24:17). The client expressed an intention to attend Thursday's final session. Later completion is recorded in the project reports, not retroactively treated as completed at this meeting.

### Relevant Q&A

| Question | Recorded answer / limit |
|---|---|
| What additional functionality did the client request in the closing exchange? | No request beyond the tax association/display concern was raised |
| Was client access or acceptance of the final package verified? | Code availability was offered; actual access, receipt and acceptance were not verified in the transcript |
| Were long-term hosting, support or operating costs agreed? | No such commitment was recorded |

## Actionable Next Steps / Assignments

| Action | Responsibility | State / evidence |
|---|---|---|
| Complete UI and final cloud/local/hybrid comparison | Team / core-system maintainer | Planned at 20:08–22:09; subsequently integrated and reported in main. This does not mean the client has accepted the later release |
| Investigate tax label/classification and its export representation | Core-system maintainer | Subsequently checked with synthetic examples: explicit Tax display and expanded shipment-workbook export, recorded in [tax/export check](../../reports/final/tax_ledger_export_check.md). The transcript itself contains no resolution; original-case verification and client acceptance remain open |
| Make code and results available for client review | Team / repo owner | Offered at 24:01–24:17, including possible review after the semester. Successful access and receipt were not verified in the transcript |
| Confirm individual rule answers, operational export completeness and category definitions if required for use | Client liaison and client | Not established by this meeting; remains a separate follow-up |
| Agree hosting/API-budget ownership, real-data use, maintenance and final acceptance | Team and client | No hosting commitment, service-level agreement, production acceptance or public-identity permission was recorded |

## Supplemental Resources

- The privately retained 29 November transcript supplies the timestamped meeting evidence; neither it nor the earlier private summary email is published here.
- [Original meeting agenda](agenda_and_rule_questions.md): a preparation plan, with older example behaviours, not actual client answers.
- [Full held-out validation report](../../reports/final/validation_report.en.md): subsequent evaluation evidence, separate from the development-stage presentation.
- [Software handoff checks](../../reports/final/post_merge_handoff_check.md): subsequent synthetic review/export evidence.
- [Client handoff](../../reports/final/client_handoff.md) and [contact log](../../reports/final/client_contact_log.md): deliverables, remaining decisions and contact history.

## Attendees

The client contact and Team 16 participated. Speaker labels in the supplied transcript are Unknown, so a full attendee roll and note taker cannot be reconstructed. Preparation/transcription credits are contribution records, not a speaker-by-speaker attendance assertion.

### Meeting Details and Source Limits

| Field | Recorded information |
|---|---|
| Date | 29 November 2026, as identified by the team supplying the record |
| Format | Screen-share presentation and discussion; the platform and physical location are not identified |
| Time / duration | The supplied excerpt spans approximately 01:06–24:41. The actual start time, timezone and total meeting length are not established; the agenda's 30 minutes was a plan |
| Participants | The client contact and Team 16. The transcript labels speakers Unknown and does not establish the full attendance list or note taker |
| Team contribution | Preparation of the second client meeting is credited to Zizhang Wang in the team's contribution record; Zhaohan provided transcription support. This does not establish who spoke every transcript turn |
| Earlier report | The discussion refers to the midterm report already received/viewed and to worked examples previously supplied by the client (01:45–02:08). The original report-send date is not established |
| Final session | Thursday was discussed and the client said they intended to attend (01:28–01:45; 24:41). The course's final assignment separately confirms 3 December 2026; this is planned attendance, not proof of attendance |

Status files checked, no change.
