# Reading output contract

Task 19 addendum. What the reading module (the skill `freight-dispute-line-items`, its tools and the checks that run on
one explanation) hands to the steps after it. Cross-explanation and cross-batch features (shipment roll-up,
cross-batch history, a possible history-reading skill) take this output as their input, so these fields are fixed
before the next full rerun. Definitions of the business terms live in `config/rules.yaml` `concepts`; this page
cites them by id. All examples are synthetic.

Wording (task 31): the review page, the dictionary page and every client document call one carrier explanation a
**claim**. The field names here keep the older word: `explanation`, `explanations`, `expl_id` and codes such as
`SHIP.HISTORY.REPEATED_EXPLANATION` mean the same thing as "claim" on the page. No field was renamed.

## 1. Where the output is

One output record per explanation (`pipeline.assemble`; stored in `data/interim/runs/<run>/records.jsonl` and in
`run.sqlite`). Every record carries `schema_version` (`reading-output-1.3`; 1.0 in task 20, 1.1 in task 28: review fields on each flag, section 7; 1.2 in task 30: number handling and parse state, section 8; 1.3 in task 43: digits separated by spaces, section 9); the shipment step that reads it
is described in `docs/shipment_output_contract.md`. The reading is `facts.reading`, exactly as the model submitted it and as `submit_line_items`
accepted it. Code adds facts derived from it (`facts.claim`, `facts.stated_amount_due`) and flags (`judgment`).

Example text used below: `DETENTION BILLED $200.00 PAID $150.00 BALANCE DUE $50.00 + HST`
(number table: `#1` = $200.00, `#2` = $150.00, `#3` = $50.00).

## 2. Fields written by the model (`facts.reading`)

| field | meaning | values | example |
|---|---|---|---|
| `response_type`, `reason` | protocol: first submission or a revision after failed checks | `FIRST`, `REVISED`, `INSISTED`; reason text or null | `FIRST`, null |
| `numbers[].id` | the number's id in the number table | `#n` | `#3` |
| `numbers[].kind` | what the number is | `CHARGE_AMOUNT`, `UNSPECIFIED_AMOUNT`, `TAX_AMOUNT`, `TOTAL`, `RATE`, `QUANTITY`, `REFERENCE` | `CHARGE_AMOUNT` |
| `numbers[].status` | asked for now, history, or not money (`concepts.counted`, `concepts.history`) | `CLAIMED`, `UNPAID`, `BILLED`, `PAID`, `DEDUCTED`, `NONE` | `#1` BILLED, `#2` PAID, `#3` UNPAID |
| `numbers[].is_credit` | the text presents it as a credit (`concepts.credit`). Checked by code (tasks 23, 23b, 23c) against the amount's local scope, the text from the end of the previous money-like number-table entry to the start of the next one (money-like: a `$` or exactly two decimals, judged from the number table, not from the reading; references, quantities, weights and dates do not bound it; not `evidence_phrase`): true needs a credit word (`rules.yaml` `exclusion_basis.categories.credit`) in the local scope, parentheses around the amount, or a minus sign directly before it, else the submission is refused. For counted item amounts: read as false with a credit word in the local scope or in parentheses gets `NUM.JUDGMENT.CREDIT_MARK_NOT_CREDIT` (attention); a minus sign directly before it ('-$20', '$-20', 'PLACEMENT-$69.00') with no credit word and no parentheses gets `NUM.JUDGMENT.CREDIT_MINUS_UNCLEAR` (attention) whether read true or false, because such a dash may be a separator. A spaced dash ('- $18.00') is no support and raises nothing | true / false | false |
| `numbers[].charge_codes` | internal taxonomy codes; several = one amount for several charges | list of codes from `config/taxonomy.yaml` | `["DETENTION_STORAGE.DRIVER_DETENTION"]` |
| `numbers[].other_phrase` | the charge name when the code is `OTHER` (`concepts.other`) | verbatim text or null | null |
| `numbers[].evidence_phrase` | words supporting the judgment | verbatim text | `BALANCE DUE $50.00` |
| `numbers[].exclusion_phrase` | why a `$` amount is not counted (`concepts.exclusion_basis`) | verbatim text or null | `#1`: `BILLED` |
| `line_items[]` | one per counted amount (`amount_ref`), plus one per charge named without an amount (`amount_ref` null, codes on the item) | see the fields below | `{amount_ref: "#3"}`, `{amount_ref: null, charge_codes: ["TAX.HST"]}` |
| `line_items[].raw_charge_label` | the charge name as written | verbatim text or null | `DETENTION` |
| `line_items[].carrier_stated_reason`, `carrier_stated_basis`, `carrier_stated_basis_type` | the carrier's stated reason and basis, not verified | verbatim text or null; `PPG_NOTIFIED`, `PPG_APPROVED`, `PPG_LIST`, `CONTRACT_OR_TARIFF`, `SHIPPING_DOCUMENT`, `OTHER`, `NONE` | null, null, `NONE` |
| `relations[]` | arithmetic the text states; code recomputes it | `PRODUCT`, `SUM`, `TAX` with operand ids and a result id or null | none here |
| `unrecognized_reads[]` | the model's reading of chunks the parser could not read | digits read + a number judgment | none here |
| `earlier_claim_quote` | the words that mention an earlier claim, dispute or request for this shipment (`concepts.earlier_claim_mention`); payment history alone is not one | verbatim text or null | null (for `EARLIER CLAIM $100.00 FOR PRIOR ACCESSORIAL`: `EARLIER CLAIM`) |
| `stated_amount_due_id`, `stated_amount_due_evidence` | the number the text presents as what is owed now in total, and the words that say so (`concepts.stated_amount_due`); read by no rule | number id and verbatim text, or both null | `#3`, `BALANCE DUE $50.00` |

Every phrase is checked against the redacted text and every id against the number table before the reading is
accepted (`checks.check_submission`). "Verbatim" in this table means found in the redacted text **ignoring case and
whitespace**, not character for character (section 6, last paragraph).

## 3. Facts code derives from the reading

| field | meaning | example |
|---|---|---|
| `facts.parse_status` | `PASSED_CHECKS` when the reading was accepted; otherwise why not (task 30: `WRITE_FAILED` when the explanation's rows could not be written to SQLite; it is stored in a minimal form with RUN.MODEL.ERROR, stage `database write`) | `PASSED_CHECKS` |
| `facts.claim.counted_ids`, `signed_sum`, `expected_tax` | counted numbers (`claim.is_counted`), their signed sum, the implied tax for a tax named without an amount | `["#3"]`, `50.00`, `6.50` (ON) |
| `facts.stated_amount_due` | `{number_id, value, evidence_phrase}` from the two fields above, with the value from the number table | `{#3, 50.00, BALANCE DUE $50.00}` |
| `facts.number_table`, `facts.text_redacted` | what the model read (ids, values, spans, `has_dollar`) | — |
| `judgment.flags`, `judgment.recommendation` | flags from all checks, and the recommendation they give | `CLAIM.EARLIER_CLAIM_MENTIONED` when a quote is given |
| `process.routing`, `process.screening` | which topic notes and examples were added; the screening answer | `{references: [balance_and_history.md, tax.md]}` |

## 4. Which downstream step uses which field

| field | shipment roll-up (today, `pipeline.finish_batch` -> `rollup.py`) | cross-batch history (next week) | history-reading skill (possible later) |
|---|---|---|---|
| `parse_status` | yes: an unusable reading leaves the explanation out (rule 8) | yes | yes |
| `numbers[].kind`, `status`, `is_credit` | yes: counted lines, history amounts (rule 9) | yes: earlier batches' history and counted amounts | yes |
| `numbers[].charge_codes`, `other_phrase` | yes: same charge (rule 2), undecidable (rule 7) | yes: same charge across batches | yes |
| `line_items[].raw_charge_label` | yes: label of a line, OTHER comparison | yes | yes |
| `number_table` values, spans, `has_dollar`; `text_redacted` | yes: BALANCE DUE position and ratio (rule 6) | yes | yes |
| `earlier_claim_quote` | not yet | yes: an explanation that mentions an earlier claim but has no earlier explanation in this or an earlier batch gets a reminder | yes: the quote says which claim to look for |
| `stated_amount_due` | yes since task 20: the gap columns (`concepts.gap`, shipment contract section 3); no rule reads it, the gap only raises info flags | candidate: compare with the shipment's running total | yes |
| `relations[]` | no | no | yes |
| `carrier_stated_*` | no | no | yes |
| `judgment.recommendation` | yes: the shipment takes the worst of its explanations | yes | — |

## 5. Fields the cross-explanation work will still need (not implemented)

Listed so the next rerun can add them together; none exists today.

| field (proposed) | why it is needed |
|---|---|
| `numbers[].replaces_quote` - words saying this amount replaces or corrects an earlier one ("REVISED", "CORRECTED AMOUNT", "INSTEAD OF") | rules 2, 5 and 7 now infer replacement from codes and ratios only; when the codes differ or no charge is named, the text's own word is the best evidence and today it is not captured |
| `numbers[].reference_type` for `REFERENCE` numbers (invoice, PRO, BOL, PO, other) | cross-batch history must link explanations that cite the same invoice or PRO number; today a reference is not sub-typed |
| `numbers[].date_ref` - the date token an amount is tied to ("BILLED ON 6/22") | ordering history amounts within and across batches; dates are in the number table but not linked to amounts |
| `stated_amount_due_scope` - whether the stated amount covers only this text or the whole shipment so far | needed before `stated_amount_due` can be compared with a running total (the 'gap' column) |
| `history_refers_to` - whether a history amount belongs to this shipment's earlier invoice or to another document | rule 9 (history echo) assumes the same shipment; the text sometimes cites another invoice |

## 6. Every field, and which ones are stable (task 23)

The table below lists every field of an output record to the second level, exactly. `tests/test_output_contracts.py`
builds records on synthetic input (model run, model not run, screening run, order copies) and fails when the set of
fields it sees differs from this list, so a field added or removed without updating this page breaks the build.

Classes:

- **stable**: a downstream step may rely on it. Changing its meaning or removing it needs a new major version of
  `schema_version`; adding a stable field needs a new minor version.
- **diagnostic**: kept so a person can see how the reading was made (attempts, the model transcript, raw
  diagnostics). It may change at any time without a version change; downstream steps must not depend on it.

Deeper levels: `facts.reading` is described field by field in section 2, `facts.claim` and `facts.stated_amount_due`
in section 3. `judgment.flags[]` objects have `code`, `severity`, `evidence`, and since task 28 (version 1.1)
`review_type`, `reason`, `targets` (stable; section 7), and `unconfigured`, `origin`, `paths`, `points_to`,
`review_group`, and, when a flag was lowered by `rules.yaml` `subsumption`, `severity_before_subsumption`,
`subsumed_by` (diagnostic). `facts.number_table` is the parser's output
(`schemas.ParseResult`): `numbers[]` with `id`, `raw`, `span`, `value`, `digits`, `has_dollar` and the parse
features, `dates[]`, `unrecognized[]`, `marked_text`, `coverage_ok`; of these, ids, `raw`, `span`, `value` and
`has_dollar` are stable, the parse features are diagnostic.

<!-- fields:start -->
| field | class | present | meaning |
|---|---|---|---|
| `schema_version` | stable | always | `reading-output-1.3` (task 43; 1.2 from task 30; 1.1 from task 28; runs before it carry `reading-output-1.0`) |
| `record_id` | stable | always | record id of the explanation's representative row (its first row) |
| `facts` | stable | always | what the text says and what code derived from it |
| `facts.source` | stable | always | the representative row's input fields as read (`records.InputRecord`, without the original text). It includes `delta`, `invoice_amount` and `invoice_dups_removed`, the client's own spreadsheet estimates: stored for evaluation only, read by no rule |
| `facts.invoice_key` | stable | always | carrier and carrier invoice, the review page's invoice |
| `facts.origin_country` | stable | always | country of the origin province or state |
| `facts.destination_country` | stable | always | country of the destination province or state |
| `facts.currency` | stable | always | `USD` (client answer: all amounts are USD) |
| `facts.currency_basis` | stable | always | `FIXED_USD` |
| `facts.text_sha256` | stable | always | hash of the normalised original text (identifies the text without holding it) |
| `facts.text_redacted` | stable | always | the text the model read, names and emails replaced by placeholders |
| `facts.number_table` | stable | always | the parser's number table (see above) |
| `facts.parse_status` | stable | always | section 3 |
| `facts.reading` | stable | always | the model's reading, section 2; null when there is none |
| `facts.claim` | stable | always | section 3; null when no reading passed the checks |
| `facts.stated_amount_due` | stable | always | section 3; null when the reading names none |
| `facts.spaced_numbers` | stable | always (since 1.3) | section 9: one entry per place of digits separated by spaces (empty list when there is none): category, parts and roles, evidence, reason, who decided |
| `facts.number_handling` | stable | always (since 1.2) | section 8: handling, reason and What it is of every number of the final reading |
| `facts.source_rows` | stable | always | every row of this explanation (`record_id`, `row_number`, `pk`); added by `pipeline.finish_batch` |
| `facts.n_rows` | stable | always | number of rows (order copies) of this explanation |
| `facts.n_orders` | stable | always | distinct order numbers (PKs) among them |
| `judgment` | stable | always | flags and the recommendation (rules only) |
| `judgment.flags` | stable | always | the flags, grouped by code, most pressing first |
| `judgment.recommendation` | stable | always | `PASSED_CHECKS`, `HUMAN_REVIEW` or `RETURN_SUGGESTED` |
| `judgment.parse_state` | stable | always (since 1.2) | section 8: `PARSED`, `PARSED_FLAGGED` or `NO_READING` |
| `judgment.decisive_flags` | stable | always | the flag codes that decided the recommendation |
| `judgment.return_draft` | stable | always | the draft request to the carrier when a `return` flag exists, else null; never sent by the system |
| `judgment.rules_version` | stable | always | `rules.yaml` version that produced the flags |
| `judgment.recommendation_zh` | diagnostic | always | Chinese label of `recommendation`; use `recommendation` |
| `judgment.diagnostics` | diagnostic | always | the raw findings behind the flags; use `judgment.flags` |
| `judgment.duplicate_clear_rules_applied` | diagnostic | if the explanation has order copies that raised `SHIP.COPY.SAME_OR_NO_PK` | the `rules.yaml` `duplicates.clear_rules` in force |
| `process` | diagnostic | always | how the reading was made |
| `process.model_ran` | diagnostic | always | whether the model was called; use `facts.parse_status` |
| `process.routing` | diagnostic | if the model ran | which topic references and examples code added to the input (`offline` for stored readings) |
| `process.screening` | diagnostic | if the screening call ran | the screening answer, call count and usage |
| `process.spaced_step` | diagnostic | if the text has digits separated by spaces | the spaced-number step's last answer, the errors of entries that never fitted, call count, usage and model; null when no call was made |
| `process.attempts` | diagnostic | if the model ran | every submission (the first included), its repair errors and diagnostics |
| `process.final` | diagnostic | if the model ran | status and number of the attempt kept |
| `process.n_model_calls` | diagnostic | if the model ran | model calls for the reading |
| `process.transcript` | diagnostic | if the model ran | the full model transcript: requests, responses, tool calls, usage (redacted text only) |
| `versions` | stable | always | versions of everything that shaped the reading |
| `versions.rules` | stable | always | `rules.yaml` version |
| `versions.taxonomy` | stable | always | `taxonomy.yaml` version |
| `versions.tax` | stable | always | tax table version |
| `versions.taxonomy_layout` | stable | always | how the code list was given to the model |
| `versions.skill_sha` | stable | always | hash of the reading skill's text |
| `versions.skill_folder_sha` | stable | always | hash of the reading skill's folder |
| `versions.skill_layout` | stable | always | `routed` or `single` |
| `versions.screen_skill_sha` | stable | always | hash of the screening skill |
| `versions.spaced_skill_sha` | stable | always (since 1.3) | hash of the spaced-number skill |
| `versions.examples_sha` | stable | always | hash of the worked examples |
| `versions.examples_source` | stable | always | where the worked examples came from |
| `versions.system_prompt_sha` | stable | always | hash of the system prompt sent; null when no prompt was built (offline) |
<!-- fields:end -->

Phrase matching (audit F-05): every phrase field above described as "verbatim" (`evidence_phrase`, `other_phrase`,
`exclusion_phrase`, `raw_charge_label`, `carrier_stated_reason`, `carrier_stated_basis`, `earlier_claim_quote`,
`stated_amount_due_evidence`) is accepted when it appears in the redacted text **ignoring case and whitespace**
(`checks.phrase_found`: an exact match first, then both sides upper-cased with all whitespace removed). It is not a
character-for-character match, and the output holds no span for it: `LIFT GATE $50.00` is accepted for the text
`Liftgate $ 50.00`. Amounts are never taken from a phrase; they come from the number table by id.

## 7. Review fields on each flag (task 28, version 1.1)

What the review page shows for a flag: its type, one reason, and where it points. Which step and which code raised it
stay in `code`, `evidence` and `judgment.diagnostics` for the log and audit. The fields are display only: they change
no severity, recommendation, reading or total, and `rules.yaml` is not read for them beyond the severity. The
configuration is `config/flag_types.yaml`; the code is `flag_types.py`, called from `disposition.flags_from`, so
explanation flags (`judgment.flags[]`) and shipment flags (`flags[]` of the shipment output) carry the same three
fields. The `run.sqlite` table `flag` has them as columns `review_type`, `reason` and `targets` (JSON). Shipment
flags are stored inside `shipment_result.result`, as before; they get no `flag` row.

| field | meaning | values |
|---|---|---|
| `review_type` | the review type of the code (`flag_types.yaml` `types`) | `NO_READING`, `SUSPECTED_MALICIOUS`, `MODEL_UNSURE`, `TWO_READINGS`, `MISSING`, `INCONSISTENT`; `UNCONFIGURED` when a code with severity attention or return has no entry (visible, never dropped); null when the severity is `info`, including a flag lowered to info by `subsumption` or a `rules.yaml` switch |
| `reason` | the code's sentence with its placeholders filled from the evidence (`{note}`: the model's note; several notes joined by ` / `) | text; for `UNCONFIGURED` a fixed sentence naming the code; null for info |
| `targets[]` | one object per place the flag points at, every object with the same keys | list (also filled on info flags; `point` is null when the code has no entry) |
| `targets[].scope` | what the place is | `number`, `line_item`, `order` (an order row), `claim` (the whole explanation) |
| `targets[].explanation` | record id of the explanation the place belongs to (the review database's `dispute_id`, as in `points_to_dispute_id`) | set on shipment flags; null on an explanation's own flags, whose places belong to that explanation |
| `targets[].number_id` | number-table id | `#n` or null |
| `targets[].line_item` | index into the reading's `line_items` (explanation flags) | integer or null |
| `targets[].line_id` | shipment line (`<explanation>:<number id>`, `lines[].line_id`; the role of `points_to_line_item_id`) | text or null |
| `targets[].record_id` | the order row (`SHIP.COPY.SAME_OR_NO_PK`) | text or null |
| `targets[].point` | the decision point at that place (`flag_types.yaml` `points`) | `value`, `what`, `charge`, `counted`, `claim`, `order` |
| `targets[].reason` | the sentence for this place alone (differs from `reason` only when several findings share one code) | text |

How the places are found (`flag_types.targets_of`), in this order: the places the code's evidence names (for
example `ids`, `changes[].id`, `operand_ids` and `result_id`, `rows_without_pk` and `rows_repeating_a_pk`,
`balance_due_number`, `replaced_number`, `replaced[]`, `line`, `taxes_kept[]`, `explanations[]`); else the finding's
`path` (`numbers/#n`, `unrecognized/<id>`, `line_items/<k>` with `amount_ref`, `explanations/<id>`); else the whole
claim. The decision point is the code's `point`, except `RUN.AGENT.UNCERTAINTY_REPORTED` (from the model's
`reason_type`, `point_by_reason_type`; the place is the model's `target_path`) and `CLAIM.ATTEMPT.STATUS_CHANGED`
(from the field that changed, `point_by_field`).

Example (synthetic): `LIFTGATE 75.00 FUEL $12.00` read with no charge name on `#1`:
`{"code": "ITEM.AMOUNT.UNNAMED", "severity": "attention", "review_type": "MISSING", "reason": "This amount has no
charge name.", "targets": [{"scope": "line_item", "explanation": null, "number_id": "#1", "line_item": 0,
"line_id": null, "record_id": null, "point": "charge", "reason": "This amount has no charge name."}], ...}`.

Older outputs (version 1.0) have no review fields; readers must treat them as absent. `db.connect` adds the three
columns to an older database (empty for its rows); nothing else in it changes. The client table (CSV) has no new
column.


## 8. Number handling and parse state (task 30, version 1.2)

Added by the shipment step (`pipeline.finish_batch`, `ledger.annotate_results`) after the roll-up; the reading itself
(`facts.reading`) is not touched. `facts.number_handling` has one object per number the final reading judged (then any
roll-up line of the claim the reading did not judge): `number_id`; `handling` (`PROCESSED`: posted to the shipment
ledger from this claim, also when a later claim voids it; `CONTEXT`: in the text, not posted); `reason` (`added`,
`credit`, `history`, `covered`, `not_asked`; `restated` exists only as a reviewer's choice on the review page);
`what` (the reading's kind, or `STATED_AMOUNT_DUE` when the number is the reading's stated amount due and is not
processed; display only, the reading contract is unchanged); `stated_amount_due` (true when the stated amount due is
itself processed; the page adds a small mark). Empty when the claim has no usable reading.
`judgment.parse_state` is the review page's parse status: `NO_READING` (no usable reading, or a No-reading flag),
`PARSED_FLAGGED` (a typed flag of its own, or a shipment flag shown on it: a flag about two claims is shown on the
later claim, `review_claim`; any other shipment flag on the claims its targets name) or `PARSED`. Labels and
definitions: `config/review_terms.yaml` (`parse_state`, `handling`, `reasons`, `kinds`). SQLite: `number_reading`
gets `handling`, `reason`, `what` (final attempt only) and `dispute_assessment` gets `parse_state`.


## 9. Digits separated by spaces (task 43, version 1.3)

Before task 43 the parser joined digit groups across spaces (`8 400.00` became 8400.00) and every counted amount
written that way got `NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM` (Two possible readings), however clear the text was. That
code is no longer raised (it stays configured so stored runs still show it). Now (`spaced.py`):

1. Code finds every place where digit groups are separated only by spaces: a number token joined across spaces, or
   neighbouring number tokens with only spaces between them (`400 00`, `$8 $400.00`). Dates, times and codes mixing
   letters and digits are not places.
2. For a claim with at least one place, one model call (skill `reading-spaced-numbers`, tool
   `submit_spaced_numbers`, after screening and before the reading; the same tool and schema for the local model)
   gives each place a category, an evidence phrase (checked against the text) and a reason. Code checks that the
   category fits the writing and that a split cuts the written digits at their spaces; wrong entries go back once.
3. Code rebuilds the number table from the categories and the reading model gets them in `spaced_numbers` (only for
   claims with a place; every other claim's input is unchanged).

`facts.spaced_numbers[]`:

| field | meaning |
|---|---|
| `id`, `raw`, `span` | the place (`S1`), as written, offsets in the redacted text |
| `parser_number_ids` | the ids the parser gave its digits before the step (in the table before the rebuild) |
| `category` | `ONE_NUMBER` (thousands separator or stray space), `DECIMAL_POINT_AS_SPACE`, `TWO_AMOUNTS`, `SAME_AMOUNT_TWICE` (one amount written twice side by side, one number with that value; added in task 43 from the public mock), `QUANTITY_AND_AMOUNT`, `NUMBER_AND_AMOUNT` (a reference, date or measure next to an amount; added in task 43), `NOT_MONEY`, `UNDECIDED`; null when not classified |
| `not_money_kind` | `REFERENCE`, `DATE_OR_TIME` or `MEASURE` for `NOT_MONEY`, else null |
| `parts[]` | for a join or a split: `text`, `role` (`AMOUNT`, `QUANTITY`, `REFERENCE`, `DATE_OR_TIME`, `MEASURE`), `span`, `number_id` in the final table, and `value` for a join (`repeated_parts` for `SAME_AMOUNT_TWICE`) |
| `number_ids` | the ids of the place's numbers in the final number table |
| `evidence_phrase`, `reason` | the model's words that decide it and its one-sentence reason |
| `decided_by` | `model`, or null when not classified (`not_classified_because` then says why) |

Flags (Two possible readings, attention): `NUM.SPACE.UNDECIDED` (the model could not tell; its reason is shown),
`NUM.SPACE.NOT_CLASSIFIED` (no usable answer: no call, an error, or an entry that never fitted), and
`NUM.SPACE.READING_DISAGREES` (the reading counts a part the step called context, or reads an amount part as a
quantity or a reference). In all three the parser's table is kept, or the reading is shown as given, for a person.
