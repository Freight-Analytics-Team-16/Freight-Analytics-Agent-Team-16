# Questions for Jake

## Asked at the meeting of 29 November 2026 (answers not yet recorded)

Status on 2026-11-29: asked at the progress meeting with PPG on 29 November. The answers are not recorded in this
repository yet; they will be added here once written up. Until then every rule keeps the default below. The slides
are [`docs/presentations/2026-11-29_ppg_checkin.pptx`](docs/presentations/2026-11-29_ppg_checkin.pptx).
[`docs/client/meeting_2026-11-29/agenda_and_rule_questions.md`](docs/client/meeting_2026-11-29/agenda_and_rule_questions.md)
is the draft agenda of 28 November, with the earlier questions A and B; the meeting used a revised agenda with the
rule below instead of them.

| # | Asked | What we do until answered |
|---|---|---|
| Related amounts | The system never takes an amount out of a shipment total. A later claim for the same charge, a later amount 3% to 7% above an earlier one, an equal amount under another charge and a suspected duplicate (same wording and amounts within 10 minutes) are only flagged (Two possible readings), with a suggestion a reviewer can confirm or dismiss. Is this how PPG wants it? (Correct, Needs change or Not sure.) | As described: flagged, suggestion only, every amount stays in the New total until a reviewer confirms a suggestion. |
| Exports | Can the claims for one shipment be spread over several exports, and can a later export repeat a claim already handled? | One export holds everything; the output says the history was not provided (never "no earlier claim"). |
| Next steps | The date of the final presentation, and whether PPG wants the review page (or a demo on synthetic data) afterwards. | Not decided. |

The questions asked on 28 November in an earlier draft (a later claim as a correction that replaces the earlier
amount; a BALANCE DUE 3-7% higher as an update) were withdrawn before the meeting and replaced by the rule above.

We also send a confirmation page (one HTML file and one Excel file): items to mark as right or wrong, covering the
rule questions, the definitions of our 37 charge categories and the words the review page uses (kinds of number,
handling, reasons, actions, review states, flag types). The definitions come from `config/review_terms.yaml`,
`config/flag_types.yaml` and the charge files. `scratch/client/build_confirmation.py` in this repository still builds
the 28 November version (67 items, with questions A and B); the version prepared for the meeting has 72 items, with
the rule for related amounts in place of A and B, and was built outside the repository.

## Answered on 13 November 2026

Status on 2026-11-15: answered. The client received a shorter set of nine questions (reworded from the ten below) and answered all nine on 2026-11-13. His answers are paraphrased in the next section; the original email is not in the repository. The ten questions below are kept as the record of what we planned to ask. The tracking table (in Chinese) is `docs/client/jake_questions.md` (not in the public copy), section 5.

## The client's answers (2026-11-13, paraphrased) and what we changed

| # | Asked | Answer (paraphrased) | What changed |
|---|---|---|---|
| 1 | Which findings matter to reviewers | Internal inconsistencies and unclear wording, and how the claim compares with the original shipment amount. The Invoice Amount, Invoice Dups Removed and Delta columns are spreadsheet estimates, not reliable figures; the system should replace them. He gave a worked example in a table: original amount, each charge with tax on its own line, new total, change from the original | The runtime comparison with Delta and the "inconsistent" feedback are removed; the three columns are kept only as a baseline for evaluation. Those two flag groups are listed first and counted on their own. Output is the client's table per shipment; his examples are regression tests |
| 2 | How the amount columns are produced | A first pass: shipment amount plus the amounts found next to "$" by spreadsheet formulas. Do not rely on them | As above. Our earlier finding that a stated total is counted twice is explained by that formula |
| 3 | What creates a new PK / Bill ID | Several orders are planned onto one truck (one SAP BOL); costs arise at the shipment level but invoices go against each order. Line items should roll up to the SAP BOL / shipment. Second worked example, with the total spread over 8 orders | Copies of one explanation on several orders are merged and read once, with an order count; only copies with the same or no PK are flagged. A new shipment roll-up layer gives the total. Spreading the total over orders is not done |
| 4 | An existing charge-code list | No dedicated list; EDI X12 codes are loose and only used in EDI. Sent a carrier's Addenda B accessorial list as an example | Our 37 codes are mapped onto that list; the output shows the client's name, all candidate EDI codes and our internal code |
| 5 | Insights wanted | Covered by the answers above | No separate change |
| 6 | Country column vs addresses | Go by the actual address | No change: country already comes from the origin and destination address |
| 7 | Currency | Safe to assume all amounts are USD | Currency fixed to USD; the "currency unknown" flag is removed |
| 8 | Tax | Break tax out as a separate line | Already a separate line. Mentioning a tax is now only a hint; naming a tax without its amount goes to a reviewer |
| 9 | Purchased transportation | Sounds like line haul keyed in by a beginner (a guess) | Treated as a sub-item of Freight (line haul) with its own internal code |

He also said he cannot provide reviewer annotations or internal guidelines.

---

We are building on the assumptions below and will keep going unless you correct them, so "yes, as assumed" is a complete answer to any of these. They are ordered by how much your answer changes what we build. All examples are invented for illustration; none is a real record.

### Q1. How Delta is produced, and whether a stated total can be counted in it twice

**Question.** Is Delta calculated by the system from the amounts the carrier keys in, line by line? If the carrier keys in each charge and also keys in their total, can Delta end up containing both?

**Our current assumption.** Delta is system-calculated as Invoice Amount minus Shipment Amount for that row, and the Invoice Amount on a row is Shipment Amount plus that row's Delta, not the total of the carrier's invoice. In a small share of records Delta equals the listed charges plus their stated total. Illustrative: the text says "sorting fee 40.00 + tax 2.00 = 42.00" and Delta is 84.00. We treat this as an unexplained mismatch: the record goes to a reviewer with a note saying "Delta equals the items plus their total".

**What your answer changes.** If this is a known side effect of how amounts are entered, we turn the note into a named, explained pattern and stop presenting these records as mismatches; our test data will include it as a normal case. If it is not expected, these stay as mismatches for the reviewer, and we treat Delta as less reliable as the reference amount for the whole reconciliation step.

### Q2. The same dispute on several rows that differ only in the record ID

**Question.** When one dispute (same shipment, same carrier invoice, same text, same Delta, same timestamp) appears on several rows whose only difference is the record ID (PK), is that produced by the export, or did the carrier really submit it several times? Is there any column, or an export option, that identifies one dispute exactly once?

**Our current assumption.** These are copies created by the export (one dispute joined to several billing records, some of which appear to be created weeks after the dispute), not repeated submissions. No column is a reliable unique ID for a dispute; the record ID is often blank. We keep every copy as its own record: the first is shown normally with a note "N identical copies follow", each later copy is flagged for the reviewer and points to the first, and the reviewer can clear them in one batch.

**What your answer changes.** If they are export copies, later copies become a low-priority note instead of an alert, and our counts and totals collapse them. If they are real repeated submissions, each stays an alert and the wording changes from "copy" to "submitted again". Either way it decides which duplicate scenarios go into our test data, and whether we can key records on an ID you point us to instead of a fingerprint we compute.

### Q3. The same charge showing up again on the same shipment

**Question.** When a shipment that already has a dispute gets another one for the same kind of charge, which is it normally: (a) a correction that replaces the earlier dispute, (b) an additional amount on top of it, or (c) the next instalment of a recurring charge, such as detention or storage billed per day or per visit?

**Our current assumption.** (b): every dispute row stands alone and its Delta is only the extra amount for that row, not a running total. Recurring charges are assumed to be claimed once as a total, so the same charge with the same amount appearing twice in one invoice is flagged as a possible duplicate for the reviewer. Illustrative: "detention 2 days at 75.00" on one row and the same text on a later row raises the flag.

**What your answer changes.** Whether the second occurrence is flagged as a possible duplicate, labelled "replaces the earlier one", or left alone as an expected instalment; whether amounts across disputes on one shipment may be added together in any after-review totals (adding replacements would double count); and which repeat scenarios our test data must contain.

### Q4. What "purchased transportation surcharge" is

**Question.** What service or cost does a "purchased transportation surcharge" (also written "purchase fee") stand for, and how is it calculated?

**Our current assumption.** Meaning not confirmed: we have no reading of this charge and do not guess one. It is the most frequent charge in our sample, so for now we file it under a "meaning not confirmed" code, show a note on every such record, and never explain it to the reviewer.

**What your answer changes.** The charge gets a real code and definition in our charge-code table and the note disappears from the majority of records. If it follows a stated formula, we can show the reviewer the figure that formula implies as a fact next to the amount.

### Q5. Sales tax on Canadian freight

**Question.** When a carrier adds tax to an adjustment, which province's rate do your reviewers expect: destination, origin, or something else? And do provincial sales taxes (PST, QST) apply to freight charges in your practice, or only GST/HST?

**Our current assumption.** Destination province, GST or HST only; provincial sales taxes are checked only when the text names them; no rule for cross-border moves. Because this is unconfirmed, every record that mentions tax currently goes to a reviewer, and a tax amount that differs from the expected rate is shown as a fact, never as a carrier error.

**What your answer changes.** The province setting and the "provincial tax applies to freight" entries in our tax table. Once confirmed, a tax line that matches the expected rate no longer needs to raise an alert by itself, which removes one of the most common reasons a record is sent for attention.

### Q6. Currency

**Question.** Does the system hold a currency for each invoice or adjustment that could be included in the export? And are the amounts in the carrier's text always in the same currency as Delta?

**Our current assumption.** There is no currency column, so we derive it: Canada-to-Canada is CAD, US-to-US is USD, cross-border is "unknown" with a note. We derive the country from the origin and destination province or state and ignore the US/CAN column, because it disagrees with them on some rows. We assume the text and Delta share one currency.

**What your answer changes.** Currency switches from "derived" to "from source" in our data model and the "unknown" case goes away; if cross-border text can be in a different currency from Delta, we stop comparing the two directly for those records and send them to the reviewer instead.

### Q7. What a reviewer can do with a dispute today

**Question.** In the transportation system, what actions can a reviewer take on a single adjustment dispute (for example approve, reject, send back to the carrier, hold)? Would reviewers accept making the decision in our review screen first and then carrying it out in the system themselves?

**Our current assumption.** Four buttons per dispute: approve, return to carrier (with an editable draft message), clear a flag (a reason is required), and hold. The buttons only record the reviewer's decision; our tool writes nothing to your system and sends nothing to carriers. Our tool never suggests whether a charge should be paid.

**What your answer changes.** The set of buttons and the list of recorded decision types; whether the return-to-carrier draft is worth building; and whether recorded decisions can later serve as reference answers.

### Q8. What reviewers must not miss, and what would be noise

**Question.** Of the alerts below, which two or three matter most to your reviewers, and which would they ignore? Is anything they routinely check missing from the list?

- the amounts read from the text do not add up to Delta
- the same charge appears more than once (same invoice or same shipment)
- a charge we cannot match to a known charge type
- an amount with no charge named, or a charge named with no amount
- arithmetic in the text that does not hold (for example quantity times rate)
- tax present
- the text says PPG approved or requested the service, or cites the contract

**Our current assumption.** Every dispute is looked at by a person today, and too many alerts is worse than too few. The first six send a record for attention; the last is shown as a note only.

**What your answer changes.** Which conditions raise an alert and which are demoted to a note (one line each in our rules file), what is expanded by default on the review screen, and what we measure when we report how often records are flagged.

### Q9. Who uses the structured output after review

**Question.** Once a dispute has been turned into line items and reviewed, who or what uses that data next, and for what: reporting by charge type or carrier, carrier scorecards, loading back into a system, something else? Does any export carry the amount finally approved?

**Our current assumption.** The output is a table with one row per line item (charge type, amount, source phrase, status), used for reporting on what carriers ask for. The export has no final approved amount, so any totals are amounts claimed, not amounts paid. Only records that passed our checks and reconcile with Delta go into the downstream table; everything else is visible to the reviewer only.

**What your answer changes.** The columns and format of the export, whether unreconciled records should also be exported with a status column, and whether we report "claimed" figures only or can also report "approved" figures.

### Q10. An existing list of accessorial charge codes

**Question.** Does PPG, or the transportation system, already have a list of accessorial charge codes that carriers or reviewers use?

**Our current assumption.** There is none we can use, so we built our own table of about 37 charge types from public industry lists (EDI 210 charge codes and carriers' published tariffs), with anything unmatched kept as "other" together with the carrier's original wording.

**What your answer changes.** If a list exists, we add your code as a column in our table and align our categories to it so the output joins to your data; if not, ours stays as is and we fill in the public EDI codes instead.
