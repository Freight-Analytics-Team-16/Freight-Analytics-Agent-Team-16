"""Task 37 section 1: the three groups of the test-split run, chosen by one argument (never by an environment variable).

- `sonnet`: the default path (config/model.yaml, the Anthropic API). Its behaviour is unchanged: the same client, the
  same request fields, the same prompt as a run without a group.
- `local`: only the local model LOCAL_MODEL (gemma4:e2b, chosen in task L5 by the pre-registered rule), served by
  Ollama on the GPU machine. Every setting the local backend needs is fixed here in code (LOCAL_SETTINGS and the
  model's entry in config/local_models.yaml); no FL_LOCAL_* variable is read. Before any record is read the server
  must pass the start-up check of the local backend (version, constrained-output probe) and the model's digest must
  equal the one locked in config/local_models.yaml; otherwise LocalPreflightError ends the program.
- `hybrid`: the local model reads every claim first. A claim whose result carries a flag of review type MODEL_UNSURE
  ("Model unsure") or NO_READING ("No reading": format failure, server error, timeout, no submission) is read again
  by Sonnet, with exactly the input of the `sonnet` group (same prepared record, system prompt, examples, screening
  call); Sonnet's whole result replaces the local one. Task 49 (owner and Claude, 2026-11-30; audit E-07): so is a
  claim whose places of digits separated by spaces the local model left undecided or did not classify
  (NUM.SPACE.UNDECIDED, NUM.SPACE.NOT_CLASSIFIED, review type "Two readings"): the local model was not sure there
  either. The other flags of the spaced-number step do not send a claim on. Every other claim keeps the local reading.

Every claim of a group run records where its final reading came from (`process.model_route`): the group, the model
that produced the final reading, whether it was sent on to Sonnet and why (the review types and codes), and for a
claim sent on, a summary of the local first reading.

Nothing here changes a rule, a flag or a total; the groups differ only in which model reads.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from freight_lineitems.local_backend import DEFAULT_URL

GROUPS = ("sonnet", "local", "hybrid")
LOCAL_MODEL = "gemma4:e2b-it-q4_K_M"            # task L5: best local model by the pre-registered rule
# The local backend's settings for a group run, fixed in code (task 37 section 1.2). The per-model sampling settings
# (think, temperature, num_ctx, parallel) and the digest come from the model's entry in config/local_models.yaml.
LOCAL_SETTINGS = {"url": DEFAULT_URL, "seed": 7, "timeout_s": 900.0, "output": "schema"}
ESCALATE_TYPES = ("MODEL_UNSURE", "NO_READING")  # review types that send a hybrid claim on to Sonnet
# task 49 (E-07): the two codes of the spaced-number step (task 43) that also send it on (review type TWO_READINGS)
ESCALATE_CODES = ("NUM.SPACE.NOT_CLASSIFIED", "NUM.SPACE.UNDECIDED")


class GroupError(ValueError):
    """An unknown group name."""


def check_group(group: str) -> str:
    if group not in GROUPS:
        raise GroupError(f"group must be one of {', '.join(GROUPS)}, not {group!r}")
    return group


@dataclass
class Reader:
    """One model that reads claims: the client, the request fields every call sends, and how many claims run at once."""
    name: str                     # sonnet | local
    client: object
    kw: dict
    workers: int
    facts: dict = field(default_factory=dict)    # what the run records about it (settings, server, digest)


def local_entry() -> dict:
    from freight_lineitems.local_backend import local_config
    entry = (local_config().get("models") or {}).get(LOCAL_MODEL)
    if not entry:
        raise RuntimeError(f"{LOCAL_MODEL} has no entry in config/local_models.yaml")
    return entry


def server_digest(client) -> str:
    """The model's full digest as the server lists it (/api/tags); '' when the server does not list the model."""
    tags = {m["name"]: m for m in client.http.get("/api/tags").json().get("models", [])}
    return str((tags.get(client.model) or {}).get("digest") or "")


def check_digest(client, locked: str) -> str:
    """Refuse a model whose digest on the server is not the one locked in config/local_models.yaml."""
    from freight_lineitems.local_backend import LocalPreflightError
    try:
        digest = server_digest(client)
    except Exception as e:  # noqa: BLE001
        raise LocalPreflightError(f"model digest of {client.model} could not be read from {client.url}: "
                                  f"{type(e).__name__}: {e}")
    if not locked or not digest.startswith(locked):
        raise LocalPreflightError(f"model digest of {client.model} on {client.url} is {digest[:12] or 'none'}, locked "
                                  f"{locked or 'none'} in config/local_models.yaml: the run is refused")
    return digest[:12]


def local_client(preflight: bool = True, transport=None):
    """The local model client of the `local` and `hybrid` groups. Settings from LOCAL_SETTINGS and the model's config
    entry only. With `preflight`, the start-up check and the digest check run first (LocalPreflightError on failure)."""
    from freight_lineitems.local_backend import LocalClient, local_config
    entry = local_entry()
    t = str(entry.get("temperature", "default")).strip().lower()
    c = LocalClient(LOCAL_MODEL, LOCAL_SETTINGS["url"], LOCAL_SETTINGS["seed"], int(entry.get("num_ctx", 32768)),
                    LOCAL_SETTINGS["timeout_s"], output=str(entry.get("output", LOCAL_SETTINGS["output"])),
                    think=bool(entry.get("think", False)), temperature=None if t in ("", "default") else float(t),
                    transport=transport)
    c.config_entry = entry
    c.preflight_result, c.digest = None, None
    if preflight:
        c.preflight_result = c.preflight(str(local_config().get("min_ollama_version", "0")))
        c.digest = check_digest(c, str(entry.get("digest") or ""))
    return c


def sonnet_reader(workers: int) -> Reader:
    from freight_lineitems import llm_client
    c = llm_client.anthropic_client()
    return Reader("sonnet", c, llm_client.request_kwargs_for("anthropic"), workers,
                  {"model": llm_client.model_settings()["model"], "base_url": str(getattr(c, "base_url", ""))})


def local_reader(make_local=None) -> Reader:
    from freight_lineitems import llm_client
    c = (make_local or local_client)()
    return Reader("local", c, llm_client.request_kwargs_for("ollama", LOCAL_MODEL), int(local_entry().get("parallel", 1)),
                  {"model": LOCAL_MODEL, "settings": c.settings(), "preflight": getattr(c, "preflight_result", None),
                   "digest": getattr(c, "digest", None)})


def readers(group: str, workers: int, make_local=None, make_sonnet=None) -> tuple[Reader, Reader | None]:
    """(first reader, reader a claim is sent on to or None). The local client is built (and checked) first, so a
    failing server stops the run before anything is read."""
    check_group(group)
    if group == "sonnet":
        return (make_sonnet or sonnet_reader)(workers), None
    first = local_reader(make_local)
    if group == "local":
        return first, None
    return first, (make_sonnet or sonnet_reader)(workers)


def escalation_reasons(result: dict) -> list[str]:
    """`<review type>:<code>` of every flag of a claim's result that sends a hybrid claim on to Sonnet (sorted): a flag
    of review type MODEL_UNSURE or NO_READING, or one of ESCALATE_CODES (task 49)."""
    return sorted({f"{f['review_type']}:{f['code']}" for f in result["judgment"]["flags"]
                   if f.get("review_type") in ESCALATE_TYPES or f.get("code") in ESCALATE_CODES})


def first_reading_summary(result: dict) -> dict:
    """What the local model gave for a claim that was sent on (the full local result is not kept)."""
    return {"model": (result.get("process") or {}).get("model_route", {}).get("reading_model"),
            "parse_status": result["facts"].get("parse_status"), "recommendation": result["judgment"].get("recommendation"),
            "flags": sorted({f["code"] for f in result["judgment"]["flags"]}), "reading": result["facts"].get("reading")}


NO_CALL_STAGES = ("prepare", "budget")        # RUN.MODEL.ERROR stages at which a claim can be stopped before any call


def no_model_call(result: dict) -> bool:
    """True when no model was called for this claim: its preparation crashed (task 30 section 9), or the budget
    stopped it before its first model call (task 41, audits R03 / N-06: stage `budget` with model_calls 0; a claim
    stopped part-way made calls and records the model it called). Such a claim has no reading from any model."""
    for d in (result.get("judgment") or {}).get("diagnostics") or []:
        ev = d.get("evidence") or {}
        if d.get("code") != "RUN.MODEL.ERROR":
            continue
        if ev.get("stage") == "prepare" or (ev.get("stage") == "budget" and ev.get("model_calls") == 0):
            return True
    return False


def mark(result: dict, group: str, model: str, escalated: bool = False, reasons: list[str] | None = None,
         first: dict | None = None) -> dict:
    """Record where the claim's final reading came from (process.model_route). Task 38 (audit F-11 b): a claim for
    which no model was called records reading_model None, not the model that would have read it."""
    if no_model_call(result):
        model = None
    route = {"group": group, "reading_model": model, "sent_to_sonnet": escalated,
             "sent_to_sonnet_because": list(reasons or [])}
    if first is not None:
        route["local_first_reading"] = first
    result.setdefault("process", {})["model_route"] = route
    return result
