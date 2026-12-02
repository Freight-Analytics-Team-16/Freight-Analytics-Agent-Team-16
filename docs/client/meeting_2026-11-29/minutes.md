# Client progress meeting — 29 November 2026

Completed 2 December from the transcript supplied by Yingxia. This is a paraphrased, topic-level record, not a verbatim transcript or a client sign-off. The source remains private: no carrier explanation, real shipment identifier or case amount is reproduced here. Timestamps refer to elapsed time in the supplied transcript.

## Meeting details and source limits

| Field | Recorded information |
|---|---|
| Date | 29 November 2026, as identified by the team supplying the record |
| Format | Screen-share presentation and discussion; the platform and physical location are not identified |
| Time / duration | The supplied excerpt spans approximately 01:06–24:41. The actual start time, timezone and total meeting length are not established; the agenda's 30 minutes was a plan |
| Participants | The client contact and Team 16. The transcript labels speakers Unknown and does not establish the full attendance list or note taker |
| Team contribution | Preparation of the second client meeting is credited to Zizhang Wang in the team's contribution record; Zhaohan provided transcription support. This does not establish who spoke every transcript turn |
| Earlier report | The discussion refers to the midterm report already received/viewed and to worked examples previously supplied by the client (01:45–02:08). The original report-send date is not established |
| Final session | Thursday was discussed and the client said they intended to attend (01:28–01:45; 24:41). The course's final assignment separately confirms 3 December 2026; this is planned attendance, not proof of attendance |

## 1. Scope discussed

At 02:11–03:29 the team restated the objective: extract key information from carrier explanations, flag matters needing attention, aggregate claims by shipment and support a person's review. The discussion supported this analysis/review scope. The prototype does not approve or deny payment or give payment advice.

The team explicitly excluded cross-export history for the current prototype, which had been developed around a supplied batch. That is the team's implementation boundary. The transcript does not establish that real operational exports are always complete or that a shipment can never recur in another export.

## 2. Progress presented at the meeting

| Topic | What the team presented | Evidence / interpretation |
|---|---|---|
| Repeated or related claims | List the lines and flag possible duplicates/relationships rather than silently discard or replace amounts | 03:29–04:15 and 15:57–17:27. This describes the demonstrated design, not a signed business rule |
| Reviewer flags | Fewer, plainer flag groups to make the queue easier to understand | 04:15–04:49 |
| Local and hybrid models | Local-model comparisons and possible escalation to the cloud model; potential privacy/cost advantages | 04:49–12:42. These were development-stage findings and proposed benefits, not final held-out results or measured production savings |
| Review interface | Shipment/claim/carrier views, sampling of passed claims, reference text, shipment ledger, parse detail, edits and an audit trail | 12:44–18:13. The team described the UI as still in progress at that date |
| Definitions | Hover definitions and a dictionary; editable definitions were a team idea | 17:52–18:13. Do not present dictionary editing as an implemented or client-required feature |
| Remaining work at that time | Continue the review interface and complete the final validation | 20:08–22:09. Subsequent UI/integration and validation completion are recorded separately |

No development metrics mentioned in this meeting are substituted for the later [held-out validation report](../../reports/final/validation_report.en.md).

## 3. Client feedback and requests

| Feedback | Evidence | Consequence for the handoff |
|---|---|---|
| The parse table and shipment-level breakdown address the intended value | 17:27–17:52; 19:15–20:08 | Demonstrate how one explanation becomes discrete lines and a reviewable shipment ledger; do not substitute a payment recommendation |
| Ability to audit, see discrete data and obtain an editable export is central | 18:13–20:08; 22:21–22:37 | Show review history and a readable download. The meeting download was identified as the ledger; this is not proof that every parse-detail field is exported |
| Check a tax-related amount that did not appear clearly associated with tax in the displayed parse table | 22:37–23:37 | Open follow-up: verify the tax classification, visible label and relevant export fields together. The team said it would investigate; the transcript contains no subsequent resolution |
| No additional feature request was raised beyond this tax-display concern in the final feedback exchange | 22:09–23:37 | Keep the final prototype focused; this is positive directional feedback, not unconditional product acceptance |

The client did not supply corrected labels for every demo line, approve the full taxonomy or confirm the final validation results during this meeting.

## 4. Reconciliation of the planned A/B/C questions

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

## 5. Cases and export shown

The transcript discusses one shipment with multiple claims, possible repeated amounts, a parse table distinguishing number roles/counting, and the tax-label concern. It does not establish that the agenda's ten case cards were all reviewed or provide ten signed case judgments. No individual case answers are invented here.

An Excel download was tried and identified as a ledger during the meeting (18:13–19:42), followed by positive client feedback. Full parse-table coverage, bulk editing and a returned correction round trip were not verified by that exchange. Later synthetic save/export checks are described in the [software handoff record](../../reports/final/post_merge_handoff_check.md).

## 6. Deliverables and follow-up

| Action | Responsibility | State / evidence |
|---|---|---|
| Complete UI and final cloud/local/hybrid comparison | Team / core-system maintainer | Planned at 20:08–22:09; subsequently integrated and reported in main. This does not mean the client has accepted the later release |
| Investigate tax label/classification and its export representation | Core-system maintainer | Client-raised, still open in this record; close only with a specific check/result |
| Make code and results available for client review | Team / repo owner | Offered at 24:01–24:17, including possible review after the semester. Successful access and receipt were not verified in the transcript |
| Confirm individual rule answers, operational export completeness and category definitions if required for use | Client liaison and client | Not established by this meeting; remains a separate follow-up |
| Agree hosting/API-budget ownership, real-data use, maintenance and final acceptance | Team and client | No hosting commitment, service-level agreement, production acceptance or public-identity permission was recorded |

The consolidated [client handoff](../../reports/final/client_handoff.md) distinguishes confirmed direction, current capabilities and unfinished acceptance items. Status files checked, no change.
