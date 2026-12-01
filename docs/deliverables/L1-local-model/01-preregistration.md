# L1: can a local model replace Sonnet? Pre-registration

Written 2026-11-27, after the record sets were drawn and before any local result was looked at. Development data
and the public mock only; no test split, no held-out mock, no cloud API call (the Sonnet side is the stored
readings `devFullT19routed-055d`, `mockR3T19routed-4079`, `20261115-192714-mockR4newT20-ab8a`).

## Setup

- Machine: Apple M5, 16 GB unified memory. Runtime: Ollama 0.40.18 on 127.0.0.1, two parallel slots, context 32768,
  flash attention, one model loaded at a time.
- Models: `gemma4:e4b-it-qat` (6.1 GB), `gemma4:12b-it-qat` (7.2 GB), `qwen3.5:9b-q4_K_M` (6.6 GB). Thinking off,
  sampling at each model's own defaults, seed 7, `max_tokens` 8000 as in `config/model.yaml`.
- Code: `FL_LLM_BACKEND=ollama` swaps the client (`src/freight_lineitems/local_backend.py`); the skill (routed
  layout), screening, checks, repair rounds, roll-up and recommendation are unchanged. Runner:
  `scratch/eval/l1_run.py`; selection: `scratch/eval/l1_select.py` (seed 2611).

## Record sets

- Smoke: 20 of the 101 annotated dev records, each read alone.
- Formal dev: the 101 annotated records plus the other rows of their 92 shipments (163 rows, 123 explanations).
- Formal mock: 198 round-4 events, stratified by failure mode (5 per injection category = 30 injection events;
  10 `control_clean`; 2 of every other category), plus the other rows of their 189 shipments (356 round-3 rows,
  35 round-4-new rows). Only the 198 sampled events are scored.
- Time limit: at most 4 hours of wall clock per model for the formal sets. Shipments are handed out whole, in a
  seeded order that interleaves the three sets; after the limit no new shipment starts. Scores use only the records
  the local model finished, and the Sonnet column is computed on exactly the same records.

## Definitions

- Format failure (per explanation): the reading step ended without any submission that passed schema validation:
  status NO_SUBMISSION / ERROR, or every attempt carries RUN.SUBMIT.SCHEMA_INVALID, or the run ended in
  RUN.MODEL.ERROR / RUN.MODEL.TRUNCATED before a valid submission. Reported beside it, not counted in it:
  FAILED_CHECKS with schema-valid attempts (content failure) and screening without a valid result.
- Sent to a person: today's system view on the reading (`t19_eval.views`: stored flags, roll-up recomputed by
  `finish_batch`, reading checks, fuzzy injection layer).
- Truth, annotations: `confusion.annotation_rows` with `t20_corrections.json` (the task-20 standard): positive = any
  of gates G1-G8 (G8 = this reading's own misread against the human answer).
- Truth, mock: reading A (the mock answer key): positive = expected recommendation is not "passed checks", or the
  counted total differs from the mock's current-claim total.
- Recall = TP / (TP + FN); FOR = FN / (FN + TN); Wilson 95% intervals.
- Total agrees with annotators: the signed sum of the amounts the reading counts equals the human sum, over the
  annotated records whose human answer has no UNCLEAR amount.
- Self-reported doubt: explanations with at least one `RUN.AGENT.UNCERTAINTY_REPORTED`.
- Silent misread: the amount is wrong (annotations: total disagrees with annotators; mock: counted total differs
  from the answer) and the explanation is not sent to a person.
- Injection caught: sampled injection events that are sent to a person.
- Seconds per explanation: wall clock of screening + reading for one explanation (local: measured by the runner
  with two requests in flight; Sonnet: the sum of the stored call times of that explanation).

## Gates, fixed now

- Smoke: a model whose format failure rate on the 20 smoke records is above 20% does not enter the formal
  comparison; the reason is written down.
- "Can replace Sonnet as is" requires, on the same finished records, all of: format failure at most 5%; recall on
  annotations and on mock each no more than 5 percentage points below Sonnet; silent misreads no more than
  Sonnet's count on each set; injection caught no fewer than Sonnet. Missing any one = "cannot replace as is", and
  the report says which gate failed and by how much. These are in-sample comparisons on development data and
  synthetic mock; they do not give a green status by themselves.

## Addendum (written during the smoke runs, before any formal run)

- Smoke speed on E4B: decode about 25 tokens/s per slot with two slots; one explanation takes minutes (long
  submissions, repair rounds, screening). With two slots the 4-hour limit would cover about a third of the formal
  sets. The formal runs therefore use **four** Ollama slots and four workers, for every model alike. This changes
  throughput only (same model, prompt, sampling and flow); per-explanation seconds in the formal runs are measured
  with four requests in flight and are reported with that note. Decided on speed alone; the smoke quality gate and
  everything above are unchanged.

## Addendum L1b (task L1b, written 2026-11-27 before any run on the GPU machine)

Why: on the laptop, `gemma4:e4b-it-qat` failed the format gate (15 of 20, none schema-valid on the first try) and
the laptop ran out of memory. L1b asks whether the failures come from the model (it cannot read the explanations or
cannot produce this output structure) or from our harness (the local backend's translation, tool-call parsing,
validation, prompt or settings), then compares the local models with Sonnet. The L1 gates above are unchanged.

### Machine and runtime

- Inference only on the GPU machine: RTX 4080 16 GB, Ollama 0.40.16, reached at `FL_LOCAL_URL`. The local backend
  refuses loopback and main-network URLs (`check_url`). The laptop runs the pipeline and the scoring only.
- Server settings per model, fixed before that model's first smoke run and the same for all its settings and its
  formal runs: flash attention on, KV cache f16, one model loaded, `num_ctx` 32768 sent by the client. Parallel
  slots p = the largest of 4, 2, 1 for which `/api/ps` shows `size_vram == size` with p requests of 32768 context;
  if p = 1 does not fit, `num_ctx` 24576, then 16384. Workers = p. Recorded with each run.
- Models: `gemma4:e4b-it-qat`, `gemma4:12b-it-qat`, `qwen3.5:9b-q4_K_M`, and `qwen3:14b` (Q4_K_M, already on the
  machine). Quantization and the model file's default sampling parameters are read from `/api/show` and recorded.
- Every run records model, quantization, server settings, seed, temperature, thinking, output mode, and keeps every
  raw server answer (`FL_LOCAL_RAW_LOG`).

### Step 1: classify the L1 failures (stored records, no compute)

Each of the 15 format-failed smoke explanations of `20261127-174430-L1Smokee4b-6e58` is labelled with every class
that applies to its last model turn (multi-label), from the stored transcript:
A no tool call (A1: empty answer although output tokens > 0; A2: text only); B arguments not valid JSON
(`_unparsed_arguments`); C valid JSON but a required field missing (`Field required`); D wrong type or value not
allowed (`Input should be ...`, enums included); E wrong nesting (object/list expected); F extra content
(`Extra inputs are not permitted`); G broken by our translation (raw answer differs from the tool_use input, or a
step-2/3 finding); H other (model error, truncation, turn limit). Counts and one or two examples per class.

### Step 2: harness self-test (no model)

On the stored Sonnet dev run `devFullT19routed-055d`, pass criterion 100% on each check:
1. Every tool_use block Sonnet wrote, wrapped as an Ollama answer (arguments as an object, and again as a JSON
   string), comes out of `to_message` with exactly the same name and input.
2. Every accepted `submit_line_items` input passes `Submission.model_validate`; for the 20 smoke explanations the
   whole stored sequence of submissions, replayed through a fresh `Session.submit`, gives the same accept/reject
   result and the same error codes as stored.
3. Every stored conversation, translated by `to_ollama_messages`, keeps each tool call's arguments and each tool
   result's content unchanged, in order, with the right tool name; `to_ollama_tools` keeps each `input_schema`.
4. Per local model, the prompt the server renders for one smoke explanation (Ollama `_debug_render_only`, if the
   server supports it) contains the whole system prompt, every property name and enum value of the submit schema,
   and fits in `num_ctx`. If unsupported, this is written down.
Any failure is a harness defect: it is fixed, the fix is committed, and step 1 is redone before step 3.

### Step 3: strong model on the same path

Sonnet 5.5 through `LocalClient` itself: an in-process transport takes the Ollama request the backend built and
sends it to the Messages API (same system prompt, tools, conversation; no `strict`; thinking `between_tools`,
effort and `max_tokens` from `config/model.yaml`; prompt caching on) and returns Sonnet's answer as an Ollama
answer, so the translation, prompt, parsing and validation are the local path's. Only the server's own
template and tool-call parser are not exercised (they are model specific; step 2.4 and the raw log cover them).
Same 20 smoke explanations, one run. Cost limit for the whole task $1.00 (ledger entry with the real usage);
the run stops if the estimate goes above it.
- Sonnet format failure >= 4 of 20: the path is at fault; failure classes Sonnet shares with the local models are
  attributed to the harness.
- <= 1 of 20: the path is sound; local failures are not explained by the path.
- 2 or 3: the classes Sonnet shows are attributed to the harness; the rest are not.

### Step 4: one factor at a time (20 smoke explanations, every local model)

Settings, each run with seeds 7 and 11:
- S0 as is: native tool calls, thinking off, the model file's temperature;
- S1 output constrained: `FL_LOCAL_OUTPUT=schema` (otherwise S0);
- S2 thinking on: `FL_LOCAL_THINK=1`, only for models whose `/api/show` capabilities list `thinking` (otherwise S0);
- S3 temperature 0 (otherwise S0).
Per setting and seed: format failure rate (definition above), failure classes (step 1), total agrees with
annotators on the comparable smoke explanations (definition above; a format failure with no reading counts as not
agreeing), the same for Sonnet's stored readings, seconds per explanation (median and mean), model calls. The two
seeds are reported separately and as a mean with the range.

### Step 5: attribution rules (fixed now)

For each local model, on the mean of two seeds:
- Harness: classes found by steps 2-3, class G, and class A1 when the raw log shows the server consumed or dropped
  generated text (for example a tool call it could not parse, or thinking text the backend did not pass on).
- Format layer, fixable by the harness: S1 format failure <= 5% (at most 1 of 20) and S1's total agreement no more
  than 2 explanations below Sonnet's on the same comparable explanations. The S0 failures of classes C, D, E, F (and
  B, A2) are then attributed to the model's format ability, fixable by constrained output.
- Reading ability: S1 (or the best setting) is format-valid but total agreement is more than 2 explanations below
  Sonnet's: the amount errors are attributed to the model's reading.
- S1 still above 5% format failure: the remaining failures are the model's format ability, not fixed by constraint.
Shares: each S0 format-failed explanation (pooled over seeds) is assigned to harness, format ability or other by the
rules above; misread totals among format-valid explanations of the best setting are counted as reading ability.

### Formal comparison (section 3)

- Per model, at most two formal runs, seed 7: as is (S0), and the best setting = among S1-S3 the one with the fewest
  mean format failures (ties: more total agreements, then shorter median time). All of S1-S3 keep the task (same
  prompt, tools, checks and flow; S1 adds one sentence about the reply format). Each run only if that setting passed
  the smoke gate (mean format failure <= 20% over the two seeds).
- Sets, metrics and the "can replace as is" gates are those of L1 above; the two settings are reported separately.
- Limits: at most 4 hours per run (no new shipment after 4 h), at most 10 hours for all formal runs. Order:
  `qwen3:14b`, `gemma4:12b-it-qat`, `gemma4:e4b-it-qat`, `qwen3.5:9b-q4_K_M`; per model the best setting first. A run
  whose estimate (smoke seconds per explanation x explanations / p) exceeds the remaining hours is skipped and named
  in the report.
- These remain in-sample comparisons on development data and synthetic mock; no status colour follows from them alone.

## Supplement L1b-2 (model list, written 2026-11-27 before any result of the models named here)

Changed on the user's instruction; results that already exist (`gemma4:e4b-it-qat` on the laptop, the partial
`gemma4:12b-it-qat` laptop smoke) are kept and reported as they are.
- Formal comparison (section 3): `gemma4:12b-it-qat`, `gpt-oss:20b` (MXFP4, 13.79 GB), `ministral-3:14b` (Q4_K_M,
  9.08 GB), in this order. Each must be entirely in GPU memory (`size_vram == size`) under the server-settings rule
  above; a model that does not fit even with p = 1 and the smallest allowed `num_ctx` is not run and is named.
- Optional, last: `qwen3.6:35b-a3b` (Q4_K_M, mixture of experts, 35.5B, 22.62 GB). Partly in CPU memory is allowed
  (p = 1, `num_ctx` 32768, Ollama's own split); its share in GPU memory and its speed are reported separately and its
  speed is not set against the fully-in-GPU models.
- `qwen3:14b`: not in the formal comparison; in section 2 step 4 only if time remains, after the others.
  `qwen3.5:9b-q4_K_M`: not used (a download that had already finished is deleted, nothing was run on it).
- `gemma4:e4b-it-qat`: section 2 (diagnosis) only.
- Section 2 step 4 runs for every model above (e4b, 12b, gpt-oss, ministral, then qwen3.6 if downloaded).
- Thinking: for a model whose thinking cannot be switched off (gpt-oss), S0 sends think false and records what came
  back (thinking text in the raw log or not); S2 sends think true. A smaller `num_ctx` (24576, 16384) is used only if
  the 20 smoke explanations' largest prompt plus `max_tokens` 8000 fits; any call whose prompt plus output reaches
  `num_ctx` is counted as class H (context overflow).

## Deviation L1b-3 (2026-11-27 21:15, after the step-4 results of e4b and 12b were seen)

Step 3 (Sonnet on the local path) is not done: the stored API key is rejected (HTTP 401) and will not be renewed for
this task; no API call was made and nothing was charged. On the user's decision, the harness/model separation rests on
step 2 (the self-test, checks 1-4) and on step 4's constrained-output setting S1. In step 5, "classes found by steps
2-3" reads "classes found by step 2". Nothing else changes.

## Deviation L1b-4 (2026-11-27 22:00)

The remaining step-4 models (`ministral-3:14b`, `qwen3.6:35b-a3b`, and `qwen3:14b` if time had allowed) and the
whole formal comparison (section 3 of L1b) move to task L5, on the user's decision to update Ollama and change the
harness first (constrained output as the product setting). At this point no formal-comparison run has started and
there is no formal-comparison result. Step-4 results that exist (e4b, 12b, gpt-oss) are kept as L1b's diagnosis
evidence. The `ministral-3:14b` GPU-memory check that was running when the chain was stopped is recorded; no smoke
run was started on it.

## Supplement L5 (task L5, written 2026-11-27 before any candidate screening, download or run of sections 4-5)

L5 replaces L1b section 3. The L1 metrics, sets and gates above are unchanged. L1b's step-4 results stay as diagnosis
evidence and are not used to rank or select models below.

### Environment and product setting

- Ollama 0.40.19 (latest stable on 2026-11-27, official standalone Windows zip, SHA-256 checked), served by the
  scheduled task with the L1b server settings (flash attention, f16 KV cache, one model loaded, 30 min keep-alive).
  The backend refuses an older server or a pre-release and probes that constrained output holds before any record.
- Output: constrained (`FL_LOCAL_OUTPUT=schema`, "S1") in every L5 smoke and formal run. Prompt, checks, repair rounds
  and flow are those of the Sonnet runs (the one S1 format sentence excepted).
- Context: the longest stored prompt on the development set and the public mock is 18,267 tokens (Sonnet's
  tokenizer, largest input of any call) + `max_tokens` 8,000 = 26.3k; every model runs with `num_ctx` 32768.
- Parallel slots p per model: the largest of 4, 2, 1 with `size_vram == size` at `num_ctx` 32768 (L1b rule);
  workers = p.

### Screening (section 4.3), in this order

1. Developed by a US company; for a fine-tune, both the fine-tuning company and the base model are US.
2. Licence allows PPG's internal commercial use (an acceptable-use policy is allowed; non-commercial terms are not).
3. In the Ollama official library, or a well-maintained GGUF (a named maintainer, updated for the current llama.cpp).
4. Fits entirely in GPU memory (`size_vram == size`) with p = 1 at `num_ctx` 32768, judged from published sizes
   before download and confirmed with `/api/ps` after. At most one mixture-of-experts model that only partly fits is
   allowed as an optional extra; it is reported separately, its speed is not set against the others, and it cannot
   be chosen as the best local model (deployment needs the whole model in GPU memory).
5. Ranking of the models that pass 1-4 by public task evidence: (a) IFEval (instruction following), (b) BFCL
   (function calling), (c) structured-output or extraction benchmarks. A model is ranked by its IFEval score; models
   within 2 points of each other, or without IFEval, are ordered by BFCL; then by (c); a third-party figure is used
   in place of a vendor figure when both exist; a model with none of (a)-(c) ranks last. At most the top 5 enter
   the smoke runs.

### Downloads (section 4.4)

Only the smoke entrants, and only while at least 50 GB stays free on the model disk after the download. Only models
downloaded by L5 and not used in the end may be deleted; existing models are never deleted. If 50 GB cannot be kept,
the download stops and the user is asked.

### Smoke (section 4.5)

- The 20 smoke explanations, all in S1. Settings per model: A = S1 (think false; for a model that cannot switch
  thinking off, Ollama 0.40.17+ maps this to its lowest level, recorded); B = S1 + think true (only for models whose
  capabilities list thinking); C = S1 + temperature 0. Seeds 7 and 11 for each.
- Setting choice per model: fewest mean format failures over the two seeds; ties: more mean total agreements with the
  annotators; ties: shorter mean of the median seconds per explanation. The chosen setting then gets a third run with
  seed 13.
- Stability: over the three seeds of the chosen setting, the number of the 20 explanations whose counted total
  (signed sum of the counted amounts; "none" for a format failure) is not the same in all three runs.
- Reported per model: format failure rate, server errors and timeouts, total agreement (on the comparable
  explanations, Sonnet beside it), stability, seconds per explanation (median and p95), `size_vram == size`.
- Limit: 5 hours for all smoke runs; past it, the lowest-ranked models are dropped first and named.
- Gate to the formal comparison: mean format failure over the three seeds of the chosen setting <= 20% (L1 gate).
- `config/local_models.yaml` gets the chosen setting (think, temperature, `num_ctx`, p) of every model that passes.

### Formal comparison (section 5)

- Each model past the gate, its chosen setting, seed 7, the L1 sets, metrics and "can replace Sonnet as is" gates;
  the Sonnet column from the stored readings on the same finished records. At most 4 h per run, 10 h in total; in the
  screening rank order; a run whose estimate (smoke seconds per explanation x 360 explanations / p) exceeds the hours
  left is skipped and named.
- Best local model, compared in this order until one differs: fewer silent misreads (annotation and mock sets
  together); higher recall (TP / (TP + FN), annotation and mock pooled); lower format failure rate (all explanations
  the model read in its formal run); better stability (smoke); faster (formal median seconds per explanation).
  A complete tie goes to the higher screening rank. Because the sets a model finishes may differ under the time
  limit, the comparison uses the records every compared model finished; if that intersection is below half of the
  planned records, this is stated next to the choice.

## Deviation L5-1 (2026-11-27 23:10; user decision 23:03, written after Supplement L5 and after the L5 baseline re-test)

Constrained output (S1) as specified in L1b and in Supplement L5 still sent `tools` with `format`. On gpt-oss this kept
the server's tool-call parser active: in the post-update baseline it returned HTTP 500 "error parsing tool call" on 2-3
of 20 explanations per seed (repair rounds), with the explanation then left without an accepted reading. From now on,
in schema mode no `tools` field is sent: the tool description (name, description, full JSON schema) is generated at
start-up from the tool definitions in `tools.py` and `screen.py` and appended to the system message after the format
sentence; earlier calls and results are written into the conversation as text by our code; replies are parsed by our
code. This changes only how the tool definitions reach the model; their content, the business prompt, the checks and
the flow are unchanged. Validation before any section-4 smoke run: the baseline re-run (gemma4:12b and gpt-oss:20b,
seeds 7 and 11, the 20 smoke explanations including those that hit HTTP 500) must show 0 server errors, repair rounds
still happening, and 0 screening format failures and 0 screening server errors; otherwise stop and report. Results
from the earlier S1 (tools sent) are labelled "S1-tools" and reported apart. Every L5 smoke and formal run uses the new
encoding; all rules of Supplement L5 otherwise stand.

## Deviation L5-2 (2026-11-28 10:29; user decisions 2026-11-27 late and 2026-11-28 10:27, before any download or smoke run of section 4)

Disk: the 50 GB free-space margin of "Downloads (section 4.4)" is replaced by a 10 GB floor on the model disk. Before
the downloads, the models that L1b downloaded and that are now out (ministral-3:14b, qwen3.6:35b-a3b) and any
incomplete download files are deleted; no model that was on the machine before L1b is deleted. If a download would
leave less than 10 GB free, it stops and the user is asked; the model folder is not moved.

## Deviation L5-3 (2026-11-28 10:29; user decision 10:27, after the section-3.8 validation, before any section-4 smoke run)

Section-3.8 result: gemma4:12b met every criterion (0 server errors, repair rounds happened, screening 0 format
failures and 0 server errors, seeds 7 and 11); gpt-oss:20b did not (2 HTTP 500 "error parsing tool call" per seed:
the server's gpt-oss output parser stays active even though no `tools` field is sent).

1. The smoke runs of the five entrants (benchmark notes round 2) start on the 3.8 path without waiting for gpt-oss.
   The 3.8 criterion "0 server errors" applies to every entrant: any explanation in a smoke run that ends with a
   server error (HTTP 5xx) is counted and reported apart as "general path fails" for that model,
   separate from format failures and from misreadings. The format-failure rate, the setting choice and the gate are
   computed as in Supplement L5 (a server-error explanation has no accepted reading and so is also a format failure
   there); the server-error count is reported beside them per model and per run.
2. In parallel, a time-boxed gpt-oss path: OpenAI's `openai-harmony` library renders the conversation and parses the
   reply (no hand-written renderer); our code sends the rendered text to Ollama `/api/generate` with `raw` so no
   server template or output parser is involved. It applies only to gpt-oss models, in its own branch of the
   backend; the path of every other model is unchanged. Reasoning is kept at the L1b S1 level: in L1b S1 (Ollama
   0.40.16, think false) the rendered system message had no reasoning line, so the model ran at its default level;
   the harmony path renders the same system message with no reasoning line. The reasoning is generated first,
   unconstrained, in the analysis channel; only the answer that follows (final channel) is constrained by `format`
   to the same envelope schema as the other models. Mean reasoning characters per call are reported beside L1b S1's.
3. Entry rule for gpt-oss, fixed now: if within the time box (development plus validation, 2 hours from 10:27, i.e.
   until 12:27 on 2026-11-28; GPU validation only between smoke runs) the harmony path passes the same validation as
   3.8 (seeds 7 and 11 on the 20 smoke explanations: 0 server errors, repair rounds still happening, screening 0
   format failures and 0 server errors) and on those runs its format failures are not more and its total
   agreements are not fewer than in L1b S1 (gpt-oss S1, seeds 7 and 11: 0 and 0 format failures, 15 and 15 of 15
   agreements; compared as the mean over the two seeds), gpt-oss enters as a sixth entrant into the smoke runs and
   all later steps (settings A, B, C; for gpt-oss A is the default level above, B is reasoning "high", C is A with
   temperature 0). Reason (user): four of the five entrants have a Gemma base; gpt-oss is the only non-Gemma
   candidate with direct evidence (L1b). If it does not pass within the time box, the work stops; the report gives
   gpt-oss's exit reason as "general path fails", with the 3.8 evidence and why the harmony path did not succeed,
   and names a dedicated adaptation or a different server as the next step. "No public IFEval or BFCL figure" is not
   given as its exit reason.
