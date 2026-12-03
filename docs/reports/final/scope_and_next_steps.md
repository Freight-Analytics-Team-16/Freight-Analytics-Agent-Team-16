# Scope, cross-batch history and next steps (draft for the final report)

> Historical scope draft. For subsequent client feedback, implementation status and outstanding decisions, use the [client handoff](client_handoff.md) and [29 November meeting minutes](../../client/meeting_2026-11-29/minutes.md).

Status: draft, task 36 (2026-11-28). Counts only: no shipment number, order number, carrier code or carrier text
appears here. Sources are named for every point; "status page" is the project's status page (kept locally), cited
by item.

## 1. Scope

**What the system does** (status page, project scope; `CLAUDE.md`, Scope):

- reads the free text a carrier writes to explain a freight invoice adjustment, and turns it into line items;
- maps each charge to the project's charge code table, and shows the client's name for it;
- checks the reading against the text itself (internal consistency) and rolls the line items of one shipment
  (SAP BOL) up into the client's table: original amount, each charge, new total, change;
- raises flags that tell a reviewer where to look;
- gives reviewers a local review page that records their decisions and nothing else.

**What it does not do** (same sources):

- decide whether a charge should be paid: there is no approve, deny or payment recommendation anywhere;
- use rules for particular carriers: domain knowledge applies to every carrier;
- keep real data or real rows in the repository.

**Assumption: every export is complete in itself** (owner's decision, task 36). The system compares only the claims
of one export with each other. Claims in earlier exports are not compared. The review page says so on the Shipments
page and on every shipment page, and every Excel export repeats it on a Notes sheet. "New total" is defined as the
original amount plus the changes proposed by the claims in this export.

## 2. Cross-batch history

### 2.1 The assumption

One export from the transportation system holds every claim that matters for its shipments. A later claim on the same
shipment is compared with the earlier claims of the same export (replacement, same charge, same amount, and so on).
Nothing is compared across exports, so a claim whose earlier claim sits in an older export is read as if it were the
first one.

### 2.2 The experiment (task 35)

The code for cross-batch history exists (task 25): an export can be given earlier exports' stored results as its
history, and every shipment result stores the history it was computed with. Task 35 used it once, without any code
change and without a model call (stored readings only):

- the development split was cut by claim date into two exports: 448 claims on 420 shipments, then 460 claims on 449
  shipments; 56 shipments have claims in both (of the 91 shipments with more than one claim, the most any single cut
  date gives);
- the first export was written as a normal run; the second was computed with the first one's stored results as its
  history.

What the history mechanism was shown to do:

- the history flag "same charge as an earlier export" fired 52 times; the 56 shipments with claims in both exports
  were marked "history found", the other 393 shipments of the second export "checked, none", every shipment of the
  first export "not provided";
- the first export's outputs were byte-identical before and after the second was imported, and identical to a fresh
  standalone import; the second export never voided anything in the first;
- rebuilding the second export from its stored results gave the stored result for all 449 shipments; a reviewer's
  correction recomputed the shipment with the same stored history and the same history flag;
- with the first export's files moved away, the rebuild was unchanged (the history is read from the stored result);
  recomputing the second export with no history marked all 449 shipments "not provided", never "checked, none".

Three of the four history flags did not fire, because the data does not contain the case: none of the development
claims uses a replacement word (such as REVISED), and the same wording on the same date cannot fall into two exports
cut by date.

### 2.3 The two limits found

1. **Across exports only "same charge" and "same wording" are compared.** The other relation rules of one export
   (same amount under another charge, a relation the rules cannot decide) do not look at earlier exports. With two
   exports, 7 relation flags on 6 shipments were lost, and 3 claims went from flagged to not flagged.
2. **New total does not include what earlier exports already processed.** In the second export the new total is the
   original amount plus that export's own changes. On 11 of the 56 shipments with claims in both exports it differs
   from importing everything at once; these 11 shipments carry 22 claims, 11 in each export, and the second export's
   New total leaves out what the 11 claims of the first export processed. On 4 of them the charges of both exports
   should count; on 7 the later claim replaced only part of the earlier one and the earlier claim's other charges are
   missing.

### 2.4 Recommendation if the client's exports are not complete

Lengthen the look-back window of the export, so that one export holds every claim of its shipments. The source stays
the same (the client's Oracle transportation system); no history store is needed and the comparison rules stay the
ones of one export.

### 2.5 The other way: keep the run archives

The mechanism is built and tested (section 2.2). Before it could be used, three things would have to be added:

1. **One set of comparison rules.** Compare a claim with an earlier export's claims under the same rules as within one
   export (same amount, undecided relation, ratio, an amount read earlier as already paid), not only same charge and
   same wording.
2. **Voids line by line across exports.** A later claim that replaces an earlier export's amount voids that amount in
   the processing ledger, so the new total carries what earlier exports processed.
3. **History from reviewed readings.** History today is the parser's reading of the earlier export; it should use the
   reading as corrected by a reviewer.

## 3. Next steps and things to watch

Only what earlier reports and the status page already record; no new analysis.

| # | Point | Source |
|---|---|---|
| 1 | The one-time run on the held-out test split, with external annotation and one round of adjudication, is still to be done; the method was fixed before the run | `docs/eval/final_check_method.md`; `docs/eval/test_day_runbook.md`; status page V4 |
| 2 | Current switches retain related claims and route ambiguity for review. The 29 November transcript supports the prototype direction but does not record individual A/B/C answers or prove real exports are complete | [Meeting question reconciliation](../../client/meeting_2026-11-29/minutes.md#topic-3-client-feedback-and-outstanding-rule-questions); `config/rules.yaml` |
| 3 | The numbers so far are in-sample: the development data was seen while building, and the mock is synthetic | `PROGRESS_UPDATE.md`, Limitations; `docs/reports/midterm_report.md`, Limits |
| 4 | About 59 percent of development rows come from one carrier and one charge type, so overall numbers mostly describe that carrier | same |
| 5 | A single misread amount is caught only when the model reports a doubt or a code check catches it | `docs/reports/midterm_report.md`, Limits |
| 6 | Without the client's Delta column there is no independent numeric reference for whether a reading is right; the human annotation is that reference | status page, risk R6 |
| 7 | Few fully annotated shipments with several claims (8), too few to evaluate the replacement logic on its own | status page, risk R7 |
| 8 | Name redaction misses about 10.9 percent of synthetic names; a masked record goes to a person | `docs/status/2026-11-16_PROGRESS_UPDATE.md`; status page, risk R3 |
| 9 | The review page has been checked on synthetic data and on the development run, not yet with a reviewer at the client | `PROGRESS_UPDATE.md`, Limitations |
| 10 | "Status at the client" on the claim page is a placeholder: the client's own status is not in the data | `config/review_terms.yaml` (`status_at_ppg_placeholder`) |
| 11 | No local model tried replaces Sonnet as it is (each has 1 to 5 silent misreads on the mock set where Sonnet has 0), and the best one sends more claims to a person | `docs/deployment/local_model.md` |
| 12 | A hybrid (a local model reads first, Sonnet reads the claims it is unsure of or has no reading for) is built as one of three groups of the test run (task 37), beside Sonnet alone and the local model alone; it is a comparison, not the product, and its result on the test split is reported beside the frozen system's | `docs/reports/final/hybrid_next_step.md`; `docs/eval/final_check_method.md` section 7 |
| 13 | Cross-batch history stays out of the product (section 2); if it is ever needed, the three additions of section 2.5 come first | this document; task 35 report |
| 14 | The review page's branch is not yet merged into the branch that will be frozen for the test run | status page, U44 |
| 15 | Several parts of the final report are still placeholders to fill after the test run | `docs/reports/final/technical_requirements.md`, `docs/reports/final/client_contact_log.md` |
| 16 | The concepts across claims (supersede, same amount, ratio, copies) are defined in the rules file, but their wording is not given to the model; giving it would change the text the model reads, so it is left until after the test run | `config/rules.yaml` (`concepts`, scope `cross_explanation`); status page, T21c |
