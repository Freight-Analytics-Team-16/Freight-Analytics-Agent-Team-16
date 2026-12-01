# Client contact log (draft, F4)

Contacts between Team 16 and the PPG client contact, at topic level. No client text is quoted; the original email
of 13 November is kept only in a git-ignored folder. Cells marked `[TO FILL: ...]` were not found in the repository
and must be completed by the team.

| # | Date | Form | Who (roles) | Topics | Outcome and follow-up | Evidence |
|---|---|---|---|---|---|---|
| 1 | `[TO FILL: date in September]` | Kickoff meeting `[TO FILL: in person / video]` | `[TO FILL: client contact, team members, course staff?]` | `[TO FILL: problem statement, data handed over, scope]` | Scope as recorded in the project rules: parse text, map charges to a code list, internal-consistency checks, shipment roll-up, flags; never a pay decision. The data file is dated 2022-08-15. `[TO FILL: anything else agreed]` | `CLAUDE.md` (scope); first repository commit 2026-09-30. No meeting note in the repository |
| 2 | `[TO FILL: send date, 2026-11-12?]` to 2026-11-13 | Email question and answer | Project lead (sent); client contact (answered) | Nine questions, reworded from the ten in the tracker: which findings matter to reviewers; how the amount columns are produced; what creates a new record ID and how costs belong to a shipment; an existing charge-code list; insights wanted; country; currency; tax; one unclear charge name | All nine answered on 2026-11-13. The client also sent a carrier's accessorial list and two worked examples, and said reviewer annotations and internal guidelines cannot be provided. Changes: Delta columns used only as an evaluation baseline; roll-up to the shipment; copies merged; charge codes mapped to the client's list; USD fixed; tax as its own line | `QUESTIONS_FOR_JAKE.md` (answers paraphrased, with what changed); `docs/client/jake_questions.md` section 5; `docs/deliverables/T12-replan-after-jake/`; `docs/tasks/cc_task_13_taxonomy_mapping.md`; commits `6d72c27`, `2be41fd`, `98a6c8a` |
| 3 | `[TO FILL: 2026-11-24]` | Meeting invitation `[TO FILL: email / message; who wrote first]` | `[TO FILL]` | Request for a progress check-in before the final presentation `[TO FILL: confirm]` | Meeting set for Sunday 2026-11-29, afternoon | Only the resulting date is in the repository: `docs/tasks/cc_task_25_meeting_switches_final_prep.md` section 0 (written 2026-11-27) |
| 4 | 2026-11-29 (afternoon) | Check-in meeting before the final, 30 minutes `[TO FILL: in person / video]` | `[TO FILL: attendees from the minutes]` | Agenda: progress since the midterm (5 min); demo on a stored development run (5 min); three rule questions asked by definition, with development cases (15 min): a later explanation of the same charge, BALANCE DUE 3-7% above an earlier amount, explanations spread over several exports; final arrangements for the one-time test run (5 min) | `[TO FILL: answers to questions A1, A2, B, C1, C2 and the switch values they map to; follow-up actions]`. The answers set the `rollup` switches in `config/rules.yaml` before the freeze tag (`docs/eval/final_check_method.md` section 1, step 1) | `docs/client/meeting_2026-11-29/agenda_and_rule_questions.md`; `docs/client/meeting_2026-11-29/minutes_template.md` (to be filled); case cards in a git-ignored folder; commit `867ced7` |
| 5 | `[TO FILL: date; the plans used 2026-12-03 as a placeholder]` | Final presentation | `[TO FILL: course staff, client contact?]` | Final results: development results and the independent test-split check in separate tables | `[TO FILL]` | `docs/plan/2026-11-05_status_and_plan.en.md` (tentative date); `PROGRESS_UPDATE.md` section 6 |

## Notes

- No contact between the kickoff and 12 November is recorded in the repository. In the tracker's 10 November
  summary, none of the questions had been sent yet (`docs/client/jake_questions.md` section 0).
- `[TO FILL: was the midterm report (docs/reports/midterm_report.md, 16 November) sent to the client? If so, add a row.]`
- `[TO FILL: any other calls, messages or meetings not in the repository.]`

## What the team must fill

1. Kickoff: date, form, attendees, topics, what was agreed.
2. The date the nine questions were sent (the repository has only the answer date, 13 November).
3. The 24 November invitation: who sent it, how, and what it said, at topic level.
4. The 29 November meeting: attendees and the answers from the minutes, plus the switch values chosen.
5. The final presentation date and audience.
6. Any contact not listed here, and whether the midterm report went to the client.
