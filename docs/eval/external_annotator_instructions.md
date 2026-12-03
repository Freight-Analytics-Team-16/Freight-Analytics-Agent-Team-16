# Instructions for the external annotator

You are labelling short free-text notes that freight carriers wrote to explain invoice adjustments. Your labels are
the independent reference against which another system is measured, so work only from what is written here and in
the pack. Method: `final_check_method.md` section 2 (you do not need it to do the work).

## What you have, and what you must not use

The pack directory holds four files and nothing else:

| File | What it is |
|---|---|
| `INSTRUCTIONS.md` | this text |
| `items.jsonl` | one item per line: `item_id`, `text` (the note, personal names, emails and phones replaced by `[PERSON_1]`, `[EMAIL_1]`, `[PHONE_1]`), and `numbers`: every number the code found, with its `number_id` and how it is written (`as_written`) |
| `codes.md` | the only values you may write in each column |
| `answers_template.csv` | one row per number; you fill it in and save it as `answers.csv` |

- Use only these files. Do not open any other file, run any search outside this directory, or use the network.
- You never see what any other system answered, and you must not try to find it.
- You are **not** asked whether a charge is justified or should be paid. Never judge that. You only record what the
  text says.

## What you fill in, per number (one row each)

1. **`what`**: `MONEY` for any sum of money (a charge, a tax amount, a total, an amount paid, a credit). Otherwise
   what it is: `WEIGHT`, `DATE`, `ID` (ZIP, BOL, PRO, invoice and reference numbers), `QUANTITY` (days, hours,
   pallets, pieces), `RATE` (a price per unit: `$75 EACH`, `@ $50 A DAY`), `PERCENT`. If you cannot tell whether a
   number is money, write `MONEY` and `UNCLEAR` in `claim`.
2. **`claim`** (only when `what` is `MONEY`; leave empty otherwise):
   - `COUNTED`: an amount the carrier asks for now (also amounts described as still owed or short paid);
   - `NOT_HISTORY`: already invoiced, paid or deducted before;
   - `NOT_TOTAL`: the sum of other amounts listed in the same text (count the parts, not the total);
   - `NOT_REFERENCE`: an amount quoted for context (approved, quoted, per contract) that is not itself asked for;
   - `CREDIT`: money the carrier gives back to the client (credit, refund, overpayment, a minus sign meaning a reduction);
   - `UNCLEAR`: two readings are both defensible from the text.
3. **`category`** (only when `claim` is `COUNTED`; leave empty otherwise): the category of the charge the text names
   for this amount, from `codes.md`. `NO_CHARGE_NAMED` when the text gives the amount but names no charge.
   `PENDING` for purchased transportation in any spelling (PURCHASE FEE, PURCHASED TRANSPORTATION SURCHARGE, ...).
   `OTHER` when a charge is named but fits no category. If one amount covers charges of two categories, take the
   first one named and say so in `note`.

Per item, on its **first row only**:

4. **`confident`**: `YES` if you would give the same answers again; `NO` if any answer of this item was a close
   call. Use `NO` freely: it is information, not a failure.
5. **`note`** (optional): what was ambiguous, or that a number looks wrongly cut.

An item without numbers has one row with an empty `number_id`; fill only `confident` (and `note`).

## Rules

- Judge from the text only. Do not use what the carrier probably meant, and do not guess.
- When two readings are both defensible, use `UNCLEAR` for every number whose role depends on the choice, say why in
  `note`, and mark the item `confident` = `NO`.
- A row whose `number_id` starts with `?` is a chunk the code could not cut (letters and digits mixed): judge the
  number inside it.
- Dates and times the code recognised as dates have no row.
- The words below decide most cases:

| Word in the text | Usually means |
|---|---|
| BALANCE DUE | the amount still owed. If it equals the sum of amounts listed beside it, it is their total (`NOT_TOTAL`; count the parts). If it does not add up, and the text does not say which amount is asked for, `UNCLEAR` |
| SHORT PAID | The client paid less than the invoice; the amount after it is the unpaid part, normally `COUNTED` |
| BILLED, INVOICED, PAID, PD, ADJUSTED OFF | history, `NOT_HISTORY` |
| OVERPAYMENT, CREDIT, REFUND | money back to the client, `CREDIT` |
| APPROVED, QUOTED, PER CONTRACT (an amount given as the agreed rate) | `NOT_REFERENCE`, unless the text also asks for it |
| `@`, EACH, PER, A DAY | the number after it is a `RATE` when the text also gives the result (`3 DAYS @ $75 EACH = $225`); without a written result, whether `$75` is the unit price or the whole charge is not stated: `MONEY`, `UNCLEAR` |
| `$ 8 400.00` | one number (8,400.00) written with a space |
| `.69` | 0.69 |

The full annotation guide this follows (with five worked examples) is `docs/annotation/annotation_guide.en.md` in the
project repository; the person running you may paste it below this line. Where the two differ, the guide wins.

## Output

Save `answers.csv` with exactly the columns of the template, in any row order:

```
item_id,number_id,as_written,what,claim,category,confident,note
X1A2B3C4D,#1,$45.00,MONEY,COUNTED,ACCESSORIAL,YES,
X1A2B3C4D,#2,88213,ID,,,,
```

Every row of the template must be present once. Values must be codes from `codes.md` (upper case), or empty where
these instructions say empty. The file is checked on import: a missing row, an extra row, a repeated row or a value
outside the codes rejects the whole file, with the list of problems.
