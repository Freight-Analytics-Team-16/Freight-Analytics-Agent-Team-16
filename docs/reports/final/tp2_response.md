# Response to the TP2 feedback

Updated 2 December 2026. Source: the team's actual [Canvas TP2 feedback](https://canvas.cmu.edu/courses/55751/assignments/1028789), checked in the prior readiness audit, and the newly supplied 29 November meeting transcript. The requests below are paraphrased; this is a current response, not the earlier placeholder draft.

## 1. Separate development evidence from independent evaluation

The [held-out validation report](validation_report.en.md) now records the frozen system, 380 claims, three configurations/six runs, original results, post-test analyses and limitations. Development evidence and the held-out test are distinguished; the small earlier synthetic positive sample is not presented as strong final recall evidence. The original cloud targets were not met and the later category alignment is conditional. The v1.12 change is not covered by the original v1.11 independent test.

The client reviewed the direction and a multi-claim shipment/parse-table example on 29 November and raised a tax-display concern. This is not a reference annotation of every judgment case, formal approval of all rule definitions, or client confirmation of later validation results.

## 2. Show source, extracted charges, evidence and reasons together

The current review implementation is [review_app.py](../../../src/freight_lineitems/review_app.py) with [review_app.html](../../../src/freight_lineitems/review_app.html). The demonstrated layout combines reference information, a shipment ledger, parse detail, issue explanations and an audit trail. The client positively commented on the discrete parse-table breakdown and ledger export (meeting 17:27–20:08).

[Integration](integration_dec02_checks.md) and [post-merge synthetic public review/export checks](post_merge_handoff_check.md) document actual software evidence. Ron's earlier Streamlit prototype remains historical. The client-raised tax association/display issue remains a specific follow-up; a later merged UI alone is not proof it was fixed.

## 3. Confirm cross-batch and replacement meanings before calling them settled

The [meeting minutes, question reconciliation](../../client/meeting_2026-11-29/minutes.md#topic-3-client-feedback-and-outstanding-rule-questions) distinguish the original agenda from what was actually discussed. The team explained a prototype without cross-export reconciliation and a design retaining related/repeated lines for human review. The transcript does not contain explicit A1/A2/B/C1/C2 answers or establish that real exports are always complete.

Current config values are same_charge_later=add, notify_on_supersede=true, balance_due_ratio=review and suspected_duplicate=flag. They are documented as implementation settings, not newly invented client confirmations. Detailed operational meanings and the 63-word code table remain for client confirmation; see [client handoff](client_handoff.md).

## 4. Hold and record the client progress meeting

A progress check-in was held on 29 November and is now documented in [completed minutes](../../client/meeting_2026-11-29/minutes.md) and the [contact log](client_contact_log.md). The client had received the midterm report by then, saw the reviewer workflow/export and gave feedback. Zizhang prepared the meeting; transcription support is credited to Zhaohan in team records. The supplied transcript does not identify every participant or the note taker.

The later meeting closes the absence of a recorded follow-up, but does not retroactively meet the original TP2 meeting deadline. Exact historical contact metadata and future delivery/acceptance are not fabricated. Status files checked, no change.
