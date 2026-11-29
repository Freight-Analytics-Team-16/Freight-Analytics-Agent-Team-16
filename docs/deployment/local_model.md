# Local model deployment (task L5)

How the optional local backend (`FL_LLM_BACKEND=ollama`) is deployed and what was verified. The pipeline, prompt,
checks and outputs are the same as with the cloud model; only the model call goes to a local GPU server.

## Hardware

- One NVIDIA GPU with 16 GB of memory (verified: RTX 4080, about 15 GB usable with a desktop session running).
- The whole model and its context must be in GPU memory (`/api/ps`: `size_vram == size`). The pipeline needs
  `num_ctx` 32768: the longest prompt on the development data is about 18.3k tokens, plus up to 8,000 output tokens.
- The machine that runs the pipeline does no inference; it reaches the GPU server over a private link.

## Server software (locked)

| Item | Value |
|---|---|
| Ollama | **0.40.19** (latest stable on 2026-11-27). The backend refuses older servers and pre-releases (`config/local_models.yaml`: `min_ollama_version`). |
| Package | Official standalone `ollama-windows-amd64.zip` from the GitHub release, SHA-256 `0114b9f103d783b96f14390cf7f11d0fa360040b3ee9941f370fdee503cca308` (checked against the release's `sha256sum.txt` and the asset digest). Server only: no tray app, no auto-update. |
| How it runs | A scheduled task started at boot runs `ollama serve` through a small supervisor script that restarts it if it exits. Not the tray app (it would also bind the port). |
| Listen address | The private-link address only (`OLLAMA_HOST=<gpu-private-ip>:11434`); never `0.0.0.0`. |
| Firewall | Port 11434 inbound allowed only from the pipeline machine; everything else blocked. |
| Server settings | `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=f16`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_CONTEXT_LENGTH=32768`, `OLLAMA_KEEP_ALIVE=30m`, `OLLAMA_NUM_PARALLEL` per model (see below). |
| Models folder | Ollama's default (the service user's `.ollama\models`). |

Why the zip and not `OllamaSetup.exe`: the installer also installs and auto-starts the tray app and its updater, which
would run a second server on the same port and change versions on its own. A server needs only `ollama.exe` and its
`lib` folder.

Rollback: keep the previous version's folder (or its release asset, checked the same way) and point the supervisor
script's executable path back to it, then restart the scheduled task.

## Constrained output is the product setting

- `FL_LOCAL_OUTPUT=schema` is the default: each reply is constrained by Ollama `format` to one JSON object
  `{"name": <tool>, "arguments": <that tool's schema>}`. It does not depend on the server's per-model tool-call
  parsers, which dropped or rejected valid-looking calls in task L1b.
- `FL_LOCAL_OUTPUT=tools` (native tool calls) is kept for diagnosis only.
- Start-up check, before any record is read: the server version must be at least the locked minimum and not a
  pre-release, and a probe whose prompt asks for plain text must come back valid against a small schema. Any failure
  stops the run with the reason. There is no fallback to unconstrained output.

## Model settings

`config/local_models.yaml` holds, per model, thinking, temperature, `num_ctx` and the number of parallel slots, chosen
by the rule written in the L5 pre-registration (`docs/deliverables/L1-local-model/01-preregistration.md`).

Result of task L5 (2026-11-28; development data and public mock only, in-sample):

| Model (Ollama tag) | Digest | Licence | Setting | Slots | Formal median s per explanation | Silent misreads (annotations + mock) |
|---|---|---|---|---|---|---|
| **gemma4:e2b-it-q4_K_M** (best by the rule) | b37049369adf | Apache 2.0 | think off, temperature 0 | 4 | 2.2 | 1 |
| nemotron-3.5-bolt:e4b | 69f2be39b309 | OpenMDW-1.1 | think off, temperature 0 | 4 | 3.9 | 2 |
| gemma4:e4b-it-qat | ee6656371218 | Apache 2.0 | think off, temperature 0 | 4 | 4.3 | 2 |
| gemma4:12b-it-qat | 38044be4f923 | Apache 2.0 | think off, model temperature | 4 | 9.5 | 2 |
| granite4.1:8b | 444af1c4b2fe | Apache 2.0 | think off, temperature 0 | 1 | 6.0 | 5 |

- None of them can replace Sonnet as is: each has 1-5 silent misreads on the mock set where Sonnet has 0.
- gemma4:e2b sends noticeably more explanations to a person than Sonnet (72 of 101 annotated records against 46;
  171 of 198 mock events against 140): its own misreads are caught by the checks rather than avoided. The selection
  rule does not weigh review load; a deployment decision should.
- `/api/ps` on 0.40.19 (llama.cpp runner) reports a size below the file size for the Gemma E models; the server load
  lines confirm every layer on the GPU at the slots above (`offloaded N/N layers to GPU`, no CPU weight buffer).
- gpt-oss:20b is not usable on this server as is: Ollama's gpt-oss output parser returns HTTP 500 on valid replies
  even without tools. A gpt-oss-only path (`FL_LOCAL_OUTPUT=harmony`: openai-harmony rendering and parsing, raw
  generate) exists and had 0 server errors, but it did not pass its entry check (two requests stalled in the server
  for 900 s); it is not configured.

## Verification after any change

1. `GET /api/version` returns the locked version.
2. Only the private-link address listens on 11434; the tray app is not set to start; firewall rules unchanged.
3. Restarting the scheduled task brings the server back.
4. `uv run python scratch/eval/l1b_selftest.py` passes 100% (translation and validation, no model).
5. The start-up probe passes for the chosen model (`LocalClient.from_env()`).
