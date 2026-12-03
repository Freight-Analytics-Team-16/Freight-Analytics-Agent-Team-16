"""Model client construction and model-call settings.

The API key is read from the environment or from the git-ignored `.env` at the repo root (only that line of `.env`
is loaded, task 38). It is never logged,
printed or written anywhere. Model name, thinking mode, effort and caching come from `config/model.yaml`.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import anthropic
import yaml

ROOT = Path(__file__).resolve().parents[2]
MODEL_CONFIG = ROOT / "config" / "model.yaml"


DOTENV = ROOT / ".env"


def _dotenv_items(path: Path | None = None) -> list[tuple[str, str]]:
    """(name, value) of every `NAME=value` line of the `.env` file ([] when there is none); comments skipped. A line
    written `export NAME=value` (shell style) names NAME (task 41, audit N-07)."""
    env = path or DOTENV
    if not env.exists():
        return []
    out = []
    for line in env.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            k = k.strip()
            if k.startswith("export") and k[6:7].isspace():
                k = k[6:].strip()
            out.append((k, v.strip().strip('"').strip("'")))
    return out


def dotenv_names(path: Path | None = None) -> list[str]:
    """The variable names `.env` would set (task 31 section 5: the test-split run refuses a listed one). Names only;
    the values are never returned, so no caller can print one."""
    return [k for k, _ in _dotenv_items(path)]


DOTENV_LOADED = ("ANTHROPIC_API_KEY",)            # task 38 (audit A04 / F-07): the only line of .env that is loaded
DOTENV_FORBIDDEN = ("FL_ALLOW_TEST_SPLIT", "FL_ALLOW_RAW")    # the two read gates: never from a file


class DotenvError(RuntimeError):
    """.env names a variable it must never set (one of DOTENV_FORBIDDEN)."""


def dotenv_forbidden(path: Path | None = None) -> list[str]:
    """The names of DOTENV_FORBIDDEN that `.env` would set (names only)."""
    names = set(dotenv_names(path))
    return [k for k in DOTENV_FORBIDDEN if k in names]


def _load_dotenv() -> None:
    """Put ANTHROPIC_API_KEY from `.env` into the environment when it is not set there. Task 38 (audit A04 / F-07):
    no other line of `.env` enters the environment (a model address, a token, a behaviour variable or a read gate
    written there has no effect), and `.env` naming FL_ALLOW_TEST_SPLIT or FL_ALLOW_RAW is an error: the read gates
    are opened by the owner for one process, never by a file."""
    bad = dotenv_forbidden()
    if bad:
        raise DotenvError(f".env sets {', '.join(bad)}: the read gates are never set in a file; remove the line(s)")
    if all(k in os.environ for k in DOTENV_LOADED) or not DOTENV.exists():
        return
    for k, v in _dotenv_items():
        if k in DOTENV_LOADED:
            os.environ.setdefault(k, v)


@lru_cache(maxsize=1)
def model_settings() -> dict:
    return yaml.safe_load(MODEL_CONFIG.read_text())


def backend() -> str:
    """The configured provider, defaulting to Anthropic."""
    return os.environ.get("FL_LLM_BACKEND", "anthropic").strip().lower()


def client() -> anthropic.Anthropic:
    """Return a client that provides the Messages interface used by the tool loop."""
    if backend() == "gemini":
        from freight_lineitems.gemini_backend import GeminiClient
        return GeminiClient(os.environ["GEMINI_API_KEY"], model_settings().get("timeout_s", 120))
    if backend() == "ollama":
        from freight_lineitems.local_backend import LocalClient
        return LocalClient.from_env()
    if backend() != "anthropic":
        raise ValueError(f"unknown FL_LLM_BACKEND {backend()!r}; use anthropic, gemini, or ollama")
    return anthropic_client()


def anthropic_client() -> anthropic.Anthropic:
    """The Anthropic API client (key from the environment or .env; retries and timeout from config/model.yaml).
    Task 37: the `sonnet` reader of every group run is built here, whatever FL_LLM_BACKEND says."""
    _load_dotenv()
    s = model_settings()
    return anthropic.Anthropic(max_retries=s.get("sdk_max_retries", 4), timeout=s.get("timeout_s", 120))


def request_kwargs() -> dict:
    """Model-level request fields shared by every call: model, max_tokens, thinking, effort (backend and local model
    from the environment)."""
    return request_kwargs_for(backend(), os.environ.get("FL_LOCAL_MODEL", ""))


def request_kwargs_for(backend_name: str, local_model: str = "") -> dict:
    """request_kwargs for a given backend (task 37: a group run names it in code, not by environment variable)."""
    s = model_settings()
    if backend_name == "gemini":
        from freight_lineitems.gemini_backend import MODEL
        return {"model": MODEL, "max_tokens": s["max_tokens"]}
    kw: dict = {"model": s["model"], "max_tokens": s["max_tokens"]}
    if s.get("thinking") == "off":
        # Sonnet 5.5: {"type": "disabled"} is a 400; "between_tools" is the thinking-off setting (effort <= high).
        kw["thinking"] = {"type": "between_tools"}
    elif s.get("thinking") == "adaptive":
        kw["thinking"] = {"type": "adaptive"}
    if s.get("effort"):
        kw["output_config"] = {"effort": s["effort"]}
    if backend_name == "ollama":   # recorded in run_info as the model that ran; the local client ignores the rest
        from freight_lineitems.local_backend import MODEL_PREFIX
        kw["model"] = MODEL_PREFIX + local_model
    return kw
