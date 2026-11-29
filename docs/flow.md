# Pipeline flow (Base v1)

The whole flow of Base v1, from the client's export to the reviewer's decision, and the planned additions that are
already written into the project documents. Base v1 is the internal checkpoint `mvp-v1.4` plus the release documents.

```mermaid
flowchart TB
  classDef code fill:#ffffff,stroke:#5f6b7a,stroke-width:1.5px,color:#111111
  classDef model fill:#e7f1fb,stroke:#2f6fb3,stroke-width:2px,color:#111111
  classDef person fill:#fdebe4,stroke:#d4603a,stroke-width:2px,color:#111111
  classDef out fill:#eef7ee,stroke:#3c8a4a,stroke-width:1.5px,color:#111111
  classDef planned fill:#f4f6f9,fill-opacity:0.4,stroke:#9aa5b4,stroke-width:1.5px,stroke-dasharray:6 4,color:#7a8494,opacity:0.6

  subgraph PREPARE["Prepare"]
    IN["Read rows, merge order copies<br/>one explanation per shipment, filing time and text"]:::code
    RED["Redact names and emails<br/>before any text reaches the model"]:::code
    INJ["Injection screening<br/>two code layers and a screening skill; adds a flag only"]:::model
    NUM["Number table<br/>every figure in the text gets an id"]:::code
    RT["Choose topic notes<br/>code picks the notes and examples the wording needs"]:::code
  end

  subgraph READ["Read"]
    M["Model reading and tools<br/>labels each numbered figure; charge lookup, arithmetic, submit"]:::model
    C["Checks<br/>ids exist, quotes in the text, arithmetic, credit sign"]:::code
  end

  REC["Recommendation per explanation<br/>passed checks, human review or return suggested"]:::code
  ROLL["Shipment roll-up<br/>lines, new total, change, other readings, gap"]:::code
  LED["Processing ledger (task 30)<br/>the roll-up result as PROCESS and VOID entries per claim; handling of every number"]:::code

  subgraph OUTPUTS["Three outputs"]
    O1["Reading output<br/>one JSON per explanation"]:::out
    O2["Shipment output<br/>one JSON per shipment"]:::out
    O3["Client table<br/>CSV and JSON in the client's format"]:::out
  end

  CNT["Count check (task 30)<br/>claims and shipments in = stored, or the run fails"]:::code
  UI["Review page and reviewer decisions<br/>records what a person decided; no payment decision"]:::person

  IN --> RED --> INJ --> NUM --> RT --> M
  M -- "submit" --> C
  C -- "failed: back to the model" --> M
  C --> REC --> ROLL --> LED
  INJ -. "flag" .-> REC
  REC --> O1
  LED --> O1 & O2
  ROLL --> O3
  O1 & O2 --> CNT
  O1 & O2 --> UI

  P1["cross-batch history (task 25)<br/>earlier exports of the same shipment, given to the run; checked in the roll-up (prior_history)"]:::code
  P2["planned: history-reading skill<br/>suggests how explanations relate; plugs into the roll-up (relation suggestions)"]:::planned
  P6["replacement words (task 25)<br/>code finds words such as REVISED in the text; the roll-up uses them"]:::code
  P3["planned: review page by shipment<br/>opens each shipment from the client table, then its explanations"]:::planned
  P4["planned: feedback to rule tuning<br/>reviewer decisions and flag feedback guide changes to rules.yaml"]:::planned
  P5["planned: stronger injection screening<br/>an open-source detection model as an extra layer"]:::planned

  P5 -.-> INJ
  P6 --> ROLL
  P1 --> ROLL
  P2 -.-> ROLL
  O3 -.-> P3 -.-> UI
  UI -.-> P4
```

**Legend.** Solid boxes are in Base v1: white is code, blue calls the model, orange is a person, green is an output.
Translucent boxes with a dashed border, labelled "planned", are not built yet; dotted arrows show where each one would
connect.

## What each step does (Base v1)

| step | what it does | where |
|---|---|---|
| Read rows, merge order copies | reads the export without changing it; copies of one note for several orders on a truck become one explanation | `records.py`, `duplicates.py` |
| Redact names and emails | replaces names and emails with placeholders before any model call | `textprep.py` |
| Injection screening | two code layers (patterns and a fuzzy match) and one model call ask whether the text speaks to the system; a hit adds a flag and never changes the reading | `textprep.py`, `screen.py`, `skill/screening-for-instructions/` |
| Number table | finds every number and date and gives it an id; the model can only refer to these ids | `numbers.py` |
| Choose topic notes | adds the topic notes (tax, balances, quantity times rate, rate corrections, credits) and worked examples whose trigger words appear | `features.py`, `config/rules.yaml` |
| Model reading and tools | the model says what each numbered figure is, using `lookup_charge_code`, `calculate` and `submit_line_items` | `agent.py`, `tools.py`, `skill/freight-dispute-line-items/` |
| Checks | the reading is accepted only if every id exists, every quote is in the text, the arithmetic holds and every credit sign has support next to its amount; otherwise it goes back to the model, then to a person | `checks.py` |
| Recommendation per explanation | flags give one of three recommendations by written rules | `disposition.py`, `config/rules.yaml` |
| Shipment roll-up | combines the explanations of one shipment: replaced lines, new total, change, other readings, stated amount due and gap | `rollup.py`, `pipeline.finish_batch` |
| Processing ledger (task 30) | rewrites the roll-up result without deciding anything new: each number is Processed (posted from its claim) or Context; each claim has a block of PROCESS and VOID entries (a later claim that replaces an earlier one voids it instead of changing it); flags about two claims belong to the later claim | `ledger.py`, `pipeline.finish_batch`, [shipment contract](shipment_output_contract.md) section 8.2 |
| Three outputs | reading output, shipment output and the client's table, each with a written contract (the client table has no ledger column) | [reading contract](reading_output_contract.md), [shipment contract](shipment_output_contract.md) |
| Count check (task 30) | at the end of every run, the claims and shipments that came in are compared with those stored; a missing one fails the run and is named; a record whose database write failed is stored in a minimal form with a flag | `pipeline.write_outputs`, `db.write_run` |
| Review page and reviewer decisions | a local page that shows each claim's reading, its processing block and the shipment ledger, and records the reviewer's decisions and corrections (including removing or adding a void) in a separate review file; a read-only Dictionary page lists every word with its definition and the client's confirmation state | `review_app.py` (start: `python -m freight_lineitems.review_app --db <run.sqlite>`) |

## Planned additions

Only additions already written into the project documents are drawn. Task 25 (2026-11-27) built two of them, now
drawn as solid boxes: cross-batch history (`rollup.ResultsHistory`, passed as `run_batch(..., prior_history=...)` or
`finish_batch(..., prior_history=...)`; nothing loads earlier exports by itself) and replacement words (`rules.yaml`
`history.replacement_words`, read by code, not by the model). The rest is not built.

| planned box | what it would do | where it connects | written in |
|---|---|---|---|
| Cross-batch history (built, task 25) | connect earlier export files of the same shipment | `rollup.ResultsHistory`, `pipeline.run_batch(prior_history=...)`; without it the output says "not provided" | [shipment contract](shipment_output_contract.md) section 5.1 |
| History-reading skill | suggest how explanations of a shipment relate when the rules leave it undecided | `finish_batch(relation_suggestions=...)` | [shipment contract](shipment_output_contract.md) section 5.2 |
| Replacement words (built, task 25) | read words such as "REVISED" that say one explanation replaces another | the shipment roll-up, `rules.yaml` `history` | [shipment contract](shipment_output_contract.md) section 5.1 |
| Review page by shipment | open the review page by shipment from the client table, then each explanation | the review page | [project summary](status/2026-11-16_project_summary.md) section 8 |
| Feedback to rule tuning | use reviewer decisions and `flag_feedback` to tune rule settings | the review file's log (`review_store.py`), `config/rules.yaml` | [shipment contract](shipment_output_contract.md) section 6 |
| Stronger injection screening | an open-source prompt-injection detection model as an extra screening layer | the injection screening step | architecture review of 15 November (internal) |

A Chinese pipeline diagram from the status board is in `docs/status/pipeline_flow.zh.html`.
