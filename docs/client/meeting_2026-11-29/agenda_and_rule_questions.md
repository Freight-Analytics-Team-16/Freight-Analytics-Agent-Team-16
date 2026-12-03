# Team 16 / client check-in, Sunday 29 November 2026 (afternoon)

> Historical preparation agenda. The completed [meeting minutes](minutes.md) record what was actually discussed; the older behaviours and answer tables below are not current settings or recorded client answers.

**Every question below is optional. Anything you cannot answer, we handle with the default written next to it.**

## Agenda (30 minutes)

| Time | Item |
|---|---|
| 5 min | Progress since the midterm: what the system does today and what changed |
| 5 min | Demo: one stored run on the development data, two or three shipments end to end |
| 15 min | Three rule questions (below), with real cases from the development data |
| 5 min | Final arrangements: the one-time run on the held-out test data, who checks it, what we hand over |

All counts below come from our development data (908 carrier claims on 813 shipments, from the August 2022 export). The held-out test data has not been opened.

---

## Question A. A later claim for the same charge on the same shipment

**The question.** When a carrier sends a second claim for the same charge on a shipment that already has one, does the client treat it as a correction of the earlier one, or as an additional charge? If it is a correction, does a reviewer need to see it?

**What we do today.** We treat it as a correction: the later amount replaces the earlier one, and the shipment goes to a reviewer, who also sees the total with both amounts counted.

**Affected in the development data.** 57 shipments (115 claims). In 37 of them the later amount is 3-7% higher (see Question B); in 16 it is the same amount; in 4 it differs in some other way.

| Your answer | New totals | Sent to a reviewer |
|---|---|---|
| Correction, a reviewer should see it (today) | no change | no change: 225 of 908 claims, 148 of 813 shipments |
| Correction, no reviewer needed | no change | fewer: 153 claims, 122 shipments (this also covers the replacement in Question B) |
| Additional charge | 57 shipments change (both amounts count) | fewer: 185 claims, 128 shipments; an equal amount sent twice still goes to a reviewer as a possible duplicate |

## Question B. A BALANCE DUE 3-7% above an earlier amount

**The question.** When BALANCE DUE is 3-7% above an earlier amount (in the same claim, or in the claim just before), is it an updated version of that amount?

**What we do today.** Yes: the BALANCE DUE amount replaces the earlier one, and the shipment goes to a reviewer, who also sees the total with both counted.

**Affected in the development data.** 32 shipments (55 claims) where this rule replaces an amount; 20 of them are also in Question A. The 37 Question-A shipments with a 3-7% higher later amount follow the same reading.

| Your answer | New totals | Sent to a reviewer |
|---|---|---|
| Yes, an update (today) | no change | no change |
| It depends; a reviewer decides | 2 shipments change (we keep our parser's reading; in most cases it already counts only BALANCE DUE) | no change (these already go to a reviewer); the reviewer sees both totals |
| No, an additional amount | 31 shipments change (both amounts count) | no change in the development data (the other reasons they go to a reviewer remain) |

## Question C. Claims spread over several exports

**The question.** Can the claims for one shipment be spread over different exports? Can a later export carry a claim that was already handled in an earlier one?

**What we do today.** We assume one export holds everything we need. Each shipment is computed only from the claims in the file we are given; if an earlier export held more, we do not see it, and the output says the history was not provided (never "no earlier claim").

**Affected in the development data.** 91 shipments have more than one claim (186 claims); in 68 of them the claims are on different days, in 11 in different months. The export covers May 2021 to August 2022. 27 claims appear in more than one row (45 extra rows).

| Your answer | New totals | Sent to a reviewer |
|---|---|---|
| No, one export holds everything (today) | no change | no change |
| Yes, spread over exports | change only when earlier exports are supplied: we would read the earlier exports for the same shipment and apply Questions A and B across them | possibly more, where an earlier export holds the same charge |
| Yes, later exports repeat handled claims | a claim already handled in an earlier export would be shown as a repeat and not counted again | repeats go to a reviewer until the rule is confirmed |

---

## Cases

We will bring about ten cases from the development data (shown after removing personal names): two each for Questions A, B and C, two where BALANCE DUE does not match the listed charges, and two where an amount is given without a charge name. For each one: the text, the charges we read and the total, why it was sent to a reviewer, what we would do, and one question.

## Final arrangements (for discussion)

- **Freeze, then one run.** We freeze the system, run it once on the held-out test data, and change no rule after seeing the result.
- **Independent check.** A separate annotator, which never sees our output, labels the same test claims; team members then settle the disagreements in one pass.
- **What you get.** Development results and the independent check in separate tables, each recall with its number of positive cases and a confidence range.
- **Open for you:** the date of the final presentation and whether you want the review page or the synthetic demo link afterwards.
