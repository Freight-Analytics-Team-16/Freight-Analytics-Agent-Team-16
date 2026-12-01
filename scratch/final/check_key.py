"""Task 26 section 6: the first step on the day of the test run. One very small call to the model in
config/model.yaml, to confirm that the API key works before anything else is done. Costs well under one cent.
Prints the model, the stop reason and the token counts; never prints the key. Exit code 0 when the call worked.

THE PROJECT OWNER RUNS THIS.
  uv run python scratch/final/check_key.py
"""

from __future__ import annotations

import sys

import anthropic

from freight_lineitems.llm_client import _load_dotenv, model_settings


def main() -> int:
    _load_dotenv()
    model = model_settings()["model"]
    try:
        r = anthropic.Anthropic(max_retries=0, timeout=30).messages.create(
            model=model, max_tokens=8, messages=[{"role": "user", "content": "Reply with the word OK."}])
    except anthropic.APIStatusError as e:
        print(f"key check FAILED: HTTP {e.status_code} ({type(e).__name__}) for model {model}")
        return 1
    except anthropic.APIError as e:
        print(f"key check FAILED: {type(e).__name__} ({e.__class__.__module__}) for model {model}")
        return 1
    print(f"key check OK: model {r.model}, stop {r.stop_reason}, input {r.usage.input_tokens} / output "
          f"{r.usage.output_tokens} tokens")
    return 0


if __name__ == "__main__":
    sys.exit(main())
