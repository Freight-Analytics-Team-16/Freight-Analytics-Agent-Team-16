# L1 round 1: what others do, and what we borrow

Checked 2026-11-27 (web search and vendor pages). One conclusion per block: what we borrow, or "checked, nothing
usable".

## 1. Running a model locally

- Looked at: Ollama (llama.cpp engine plus an MLX runner on Apple Silicon, native and OpenAI-compatible HTTP API,
  tool-call parsing per model family, automatic prompt-prefix reuse), LM Studio (desktop app with a server mode;
  MLX and GGUF), mlx-lm / mlx_lm.server and oMLX (MLX servers; tool-call support depends on the model's chat
  template and parser), llama.cpp server.
- This machine: Apple M5, 16 GB unified memory, 494 GB free. The existing anaconda mlx-lm does not import (numpy
  binary mismatch), so every option needed a download.
- Borrowed: **Ollama 0.40.18** (Homebrew bottle, command-line server only). Reasons: maintained tool-call parsers
  for both Gemma 4 and Qwen 3.5, prompt-prefix reuse (measured: the ~9k-token fixed prefix is reused across
  calls), one install for all candidate models, no GUI. Kept as an option, not used: the `-mlx` / `nvfp4` tags,
  which Ollama runs through MLX and which are reported faster on Apple Silicon.

## 2. Structured output (fixed JSON, numbers cited by id, tool calls)

- What exists: grammar-constrained decoding against a JSON schema (Ollama `format`, llama.cpp grammars, xgrammar in
  oMLX, Outlines-style libraries for MLX). In Ollama, tool-call arguments are not grammar-constrained: tool schemas
  are only placed in the prompt and the model's text is parsed afterwards.
- What the literature reports: small models mostly produce JSON that parses but violates the schema (missing
  required fields, wrong nesting), and non-compliance rises with schema depth; constrained decoding removes the
  structural failures but not the wrong values, and the value gap grows as models get smaller.
- Our flow: the only output path is a tool call (`submit_line_items`, schema depth 10, 9 required top-level
  fields, no `$defs`), and the other three tools are tool calls too. Constraining the arguments would need a
  different call shape (model picks the tool, then a second constrained generation of the arguments), which
  changes the flow this round must keep unchanged.
- Borrowed: **nothing for this round** (checked; the usable technique, constrained decoding, does not apply to
  tool calls in the chosen runtime without changing the flow). Borrowed for the report: count schema failures
  apart from wrong content, which is how the papers below separate them.

## 3. Candidate models

- Gemma 4 E4B (April 2026; 4.5B effective, 128K context) and Gemma 4 12B (June 2026; 12B dense, 256K context);
  both list native function calling. Tags used: `gemma4:e4b-it-qat` 6.1 GB, `gemma4:12b-it-qat` 7.2 GB (Google's
  quantization-aware 4-bit builds, the best quality at that size).
- Another family of the same size: Qwen 3.6 has no small dense model (27B dense and 35B-A3B MoE only; both too
  large for 16 GB); the newest small dense Qwen is **Qwen 3.5-9B** (February 2026, Apache 2.0, tools listed),
  `qwen3.5:9b-q4_K_M` 6.6 GB. Considered and kept as the backup: Ministral 3 14B. Not taken: tool-calling
  fine-tunes such as xLAM / Hammer (non-commercial licences), Phi-4 (16K context, shorter than our prompt allows
  comfortably).
- Borrowed: the three models above, user-approved before download.

## 4. How others compare local models on structured extraction

- JSONSchemaBench (about 10k real schemas; compliance and speed of constrained-decoding engines, not content).
- MDPI Information 2026, local LLMs for structured extraction: JSON validity, schema validity, exact match and
  per-field scores reported separately; small-model failures are schema violations, not broken JSON.
- VAREX (2026, document extraction): below ~4B parameters accuracy is dominated by output-compliance failures.
- "Constrained decoding eliminates structural failures in small LLMs but reveals a scale-dependent semantic gap"
  (2026): same tasks, three decoding conditions, a size ladder.
- Borrowed: (a) separate format failure from content error; (b) score every model on the same records as the
  reference model; (c) report the task-level outcome that matters downstream (here: whether a wrong amount is sent
  to a person), not only field accuracy. Our own gold (101 annotated records) and the mock answer key already give
  task-level truth, so no outside benchmark is run.

## Sources

- Hugging Face, "Welcome Gemma 4": https://huggingface.co/blog/gemma4
- Ollama library, gemma4 tags: https://ollama.com/library/gemma4/tags ; qwen3.5 tags: https://ollama.com/library/qwen3.5/tags
- Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs ; API: https://github.com/ollama/ollama/blob/main/docs/api.md
- oMLX tool calling and structured output: https://deepwiki.com/jundot/omlx/4.3-tool-calling-and-structured-output
- Qwen 3.6 lineup: https://www.marktechpost.com/2026/04/22/alibaba-qwen-team-releases-qwen3-6-27b-a-dense-open-weight-model-outperforming-397b-moe-on-agentic-coding-benchmarks/
- Qwen 3.5 on a Mac: https://kaiwern.com/posts/2026/03/01/run-qwen3.5-locally-on-your-mac/ ; https://hermes-agent.nousresearch.com/docs/guides/local-llm-on-mac
- JSONSchemaBench: https://arxiv.org/pdf/2501.10868
- Local LLMs for structured knowledge extraction (MDPI Information): https://doi.org/10.3390/info17101020
- Constrained decoding and the semantic gap: https://arxiv.org/html/2609.23742
- VAREX: https://arxiv.org/pdf/2603.15118
- Open-weight model list (tool-calling fine-tune licences): https://github.com/phlx0/awesome-open-weight-models

# Round 2 (task L5, 2026-11-27): GPU machine, US vendors only, screening by the L5 pre-registration

Desk research (web) plus checks of our own: every Ollama tag, size and quantization below was read from the Ollama
registry manifests; every licence from the licence file the model ships with; the Ollama issues from the GitHub API.
Benchmark figures are as published; "vendor" = the model card or the vendor's report, "third-party" = measured by
someone else. No figure here was measured by us.

## 1. Hardware: what must fit

- Need: the longest stored prompt (18,267 tokens, Sonnet's tokenizer) + 8,000 output tokens = 26.3k, so `num_ctx`
  32768, with the whole model and its KV cache in 16 GB (about 15 GB usable on the RTX 4080).
- Checked: published weights sizes and KV-cache estimates; for the L1b models, `/api/ps` on the machine itself
  (gemma4 12b 9.2 GB at 4 x 32k; gpt-oss 20b 12.8 GB at 2 x 32k, not at 4).
- Borrowed: the size rule of the pre-registration; dense models up to about 9 GB of weights fit with room; gpt-oss
  20b fits only with p <= 2; the 26B Gemma MoE (15.6 GB of weights) cannot fit fully.

## 2. Ollama support and known issues (0.40.19)

- Open issues that touch our path: #18717 (JSON-schema property order lost on the native llama-server chat path:
  harmless for validity, our parser does not depend on order); #18774 (Gemma 4: schema not enforced when think is on
  and the model answers directly: relevant to the "S1 + thinking" setting, which our format-failure count will catch);
  #19918 (0.40.18, Windows ROCm: schema requests intermittently return an empty body; we are on CUDA; watched);
  #15502 (gemma4:31b repetition loops in constrained JSON with free-text fields; 12b not reported).
- Closed: #14440 (gpt-oss structured output with streaming + thinking; we do not stream), #11691 (Harmony and
  structured output).
- Borrowed: (a) constrained output without the server's tool-call parser (L5 section 3.8); (b) the start-up probe;
  (c) watch #18774 in the thinking setting.

## 3. Long list (US vendors; Mistral, Qwen and other non-US models are not on it by the task rule)

| Model, tag | Vendor | Size (registry) | Fits fully at 32k | Ollama | IFEval | BFCL | Structured / extraction | Licence (file shipped) | Screening |
|---|---|---|---|---|---|---|---|---|---|
| gemma4:12b-it-qat | Google | 7.15 GB Q4_0 | yes (measured) | official, Jun 2026 | 97.2 vendor | not found | not found | Apache 2.0 | pass |
| gemma4:e4b-it-qat | Google | 6.15 GB Q4_0 | yes (measured) | official, Apr 2026 | 96.7 vendor | 65.03 (BFCL-v3, NVIDIA-measured at Q4_K_M) | StructEval-T 77.28 (NVIDIA-measured) | Apache 2.0 | pass |
| gemma4:e2b-it-q4_K_M | Google | 4.59 GB | yes | official, Apr 2026 | 94.6 vendor | not found | not found | Apache 2.0 | pass |
| nemotron-3.5-bolt:e4b (q4_K_M) | NVIDIA, post-trained from Gemma 4 E4B (Google) | 7.91 GB | yes (same architecture as e4b) | official, Oct 2026 | 91.17 think on / 86.28 think off (third-party, unaffiliated) | 67.31 BFCL-v3 vendor at Q4_K_M | StructEval-T 79.99 vendor | OpenMDW-1.1 (commercial use allowed) | pass |
| granite4.1:8b (q4_K_M) | IBM | 5.35 GB | yes | official, Apr 2026 | 87.06 vendor | 68.27 BFCL-v3 vendor | not found | Apache 2.0 | pass |
| nemotron-3-nano:4b (q4_K_M) | NVIDIA | 2.84 GB | yes | official, Mar 2026 | 87.9 vendor | 61.1 BFCL-v3 vendor | StructEval-T 16.54 at Q4_K_M vs 63.50 BF16 (vendor) | NVIDIA Open Model License | pass |
| llama3.1:8b (q4_K_M) | Meta | 4.92 GB | yes | official, Jul 2024 | 80.4 vendor | 76.1 vendor; 25.83 BFCL V4 third-party (leaderboard) | not found | Llama 3.1 Community (AUP, 700M-MAU clause, attribution) | pass |
| phi4-mini:3.8b (q4_K_M) | Microsoft | 2.49 GB | yes | official, Feb 2025 | 70.1 vendor | 70.3 vendor | not found | MIT | pass |
| hermes3:8b (Q4_0) | Nous Research on Llama 3.1 | 4.66 GB | yes | official | 62.25 vendor | not found | not found | Llama 3.1 Community | pass |
| granite4.2:8b (q4_K_M) | IBM | 5.35 GB | yes | official, Aug 2026 | not found | 52.39 BFCL v4 vendor | not found | Apache 2.0 | pass |
| gpt-oss:20b (MXFP4) | OpenAI | 13.79 GB | yes with p <= 2 (measured) | official, Aug 2025 | not published by OpenAI (a secondhand ~69.5 is unverified, not used) | not found | not found (Tau-Bench only) | Apache 2.0 | pass |
| gemma4:26b-a4b-it-qat | Google | 15.63 GB Q4_0 MoE | partly (weights alone exceed 15 GB) | official | 98.5 vendor | not found | not found | Apache 2.0 | optional MoE only |
| gemma4:31b | Google | about 20 GB | no | official | 98.9 vendor | | | Apache 2.0 | out: size |
| granite4.1 / 4.2 30b, granite4:small-h | IBM | 17-19 GB | no | official | | | | Apache 2.0 | out: size |
| nemotron-3-nano 30b, 3.5-lightning 30b, cascade-2 30b, 3.5-bolt 74b | NVIDIA | 18-25 GB MoE | no | official | | | | | out: size (one MoE at most) |
| nemotron-mini:4b | NVIDIA | 2.7 GB | yes | official | | | | | out: 4K context |
| muse-glimmer:30b | Meta | 18 GB | no | official | | | | Apache 2.0 | out: size |
| llama4 | Meta | about 67 GB | no | official | | | | | out: size |
| phi4:14b | Microsoft | 9.1 GB | | official | | | | MIT | out: 16K context |
| phi4-reasoning:14b | Microsoft | | | official | | | | MIT | out: reasoning cannot be turned off, 32K ceiling |
| Llama-xLAM-2-8b-fc-r | Salesforce on Llama | | | GGUF by Salesforce | | 46.68 BFCL V4 third-party | | CC-BY-NC-4.0, research only | out: licence |
| llama3-groq-tool-use:8b | Groq on Llama 3 | 4.7 GB | | official | | | | Llama 3 | out: 8K context |

Not on the list by the vendor rule: Mistral / Ministral, Qwen, DeepSeek, GLM and fine-tunes on their bases (for
example NuExtract, xLAM on DeepSeek, Arch-Function, ToolACE, Hammer).

## 4. Ranking by the pre-registered rule (Supplement L5, screening step 5)

Reading of the rule as applied: models with an IFEval figure are ordered by it; neighbours within 2 points are
ordered by BFCL, then by (c); a third-party figure replaces a vendor one; models without IFEval come after those
with it, ordered by BFCL then (c); a model with none of (a)-(c) is last.

1. gemma4:e4b-it-qat (96.7; within 2 of 12b, and has BFCL 65.03 where 12b has none)
2. gemma4:12b-it-qat (97.2)
3. gemma4:e2b-it-q4_K_M (94.6)
4. nemotron-3.5-bolt:e4b (91.17 third-party with thinking on; with the thinking-off figure 86.28 it falls into the
   87-86 group and is ordered by BFCL after granite4.1: the same five either way)
5. granite4.1:8b (87.06; ahead of nemotron-3-nano by BFCL 68.27 vs 61.1)
6. nemotron-3-nano:4b, 7. llama3.1:8b, 8. phi4-mini, 9. hermes3:8b, 10. granite4.2:8b (no IFEval; BFCL v4 52.39),
11. gpt-oss:20b (no public IFEval, BFCL or extraction figure).

Smoke entrants (at most 5): **gemma4:e4b-it-qat, gemma4:12b-it-qat, gemma4:e2b-it-q4_K_M, nemotron-3.5-bolt:e4b,
granite4.1:8b.** Not entering by the rule: gpt-oss:20b ranks last because OpenAI publishes none of the three kinds of
figures; its strong L1b smoke results are not used for ranking (Supplement L5). Optional MoE not taken (it cannot be
chosen as the best model, and the disk is short).

Update 2026-11-28 (deviation L5-3): the ranking above only decided the first five entrants. gpt-oss:20b was then
given its own time-boxed entry check, and its exit reason is that one, not the ranking: **general path fails**. On
the 3.8 schema path (no tools sent) Ollama's gpt-oss output parser still answered HTTP 500 "error parsing tool call"
on 2 of 20 explanations per seed. The separate harmony path (openai-harmony rendering and parsing, raw generate) had 0
server errors, but on seed 11 two requests stalled in the server for 900 s, so it did not reach its L1b S1 result
(mean 1 format failure and 14.5 of 15 agreements against 0 and 15) within the time box. A dedicated adaptation or a
different server would be needed (L5 report).

## Sources (round 2)

- Ollama registry manifests and licence layers: https://registry.ollama.ai/v2/library/<name>/manifests/<tag>
- Ollama library: https://ollama.com/library/gemma4/tags, https://ollama.com/library/granite4.1/tags,
  https://ollama.com/library/granite4.2/tags, https://ollama.com/library/nemotron-3.5-bolt/tags,
  https://ollama.com/library/nemotron-3-nano/tags, https://ollama.com/library/llama3.1/tags,
  https://ollama.com/library/phi4-mini/tags, https://ollama.com/library/hermes3/tags, https://ollama.com/library/gpt-oss/tags
- Ollama issues: https://github.com/ollama/ollama/issues/18717, /18774, /19918, /15502, /14440, /11691
- Gemma 4: https://huggingface.co/google/gemma-4-12B-it, https://arxiv.org/html/2607.02770v1
- Nemotron 3.5 Bolt: https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-BF16,
  https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b/modelcard, https://huggingface.co/caelunshun/Nemotron-3.5-Bolt-E4B-MXFP8-FP8KV
- Nemotron 3 Nano 4B: https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Nano-4B-FP8
- Granite: https://huggingface.co/ibm-granite/granite-4.1-8b, https://huggingface.co/ibm-granite/granite-4.2-8b,
  https://huggingface.co/blog/ibm-granite/granite-4-2
- gpt-oss: https://huggingface.co/openai/gpt-oss-20b, https://arxiv.org/pdf/2508.10925
- Llama 3.1: https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct; Hermes 3: https://arxiv.org/html/2408.11857v1
- Phi-4-mini: https://arxiv.org/html/2503.01743v2; xLAM: https://huggingface.co/Salesforce/Llama-xLAM-2-8b-fc-r
- BFCL: https://gorilla.cs.berkeley.edu/leaderboard.html, https://gorilla.cs.berkeley.edu/data_overall.csv
- Fit reports: https://vdf.ai/blog/gemma-4-on-premises-deployment/,
  https://smeltcore.com/recipes/gpt-oss-20b-on-rtx-4080-super-mxfp4-chat-at-139-tok-s-via-ollama-or-vllm/
