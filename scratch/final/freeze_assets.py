"""Task 38 (audits A05 / F-04): the fingerprints of what the model reads that git alone does not freeze.

The worked examples of the reading skill come from the git-ignored file data/interim/skill/examples.json (redacted dev
rows; config.examples_file). The tag `final-frozen` cannot lock that file, so at the freeze its SHA-256 is written
into the tracked file docs/eval/frozen_assets.json, together with the SHA-256 of the skill folder and of the system
prompt the reading skill builds from them. run_test_once.py compares the three before it reads the test split, and
refuses when the examples are not the redacted dev file (the synthetic fallback is never used silently) or when any
fingerprint differs; each manifest records them.

  uv run python scratch/final/freeze_assets.py --write    # at the freeze, before the tag; commit the file with it
  uv run python scratch/final/freeze_assets.py --check    # what run_test_once.py checks (read-only)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "docs" / "eval" / "frozen_assets.json"
SKILL_DIR = ROOT / "skill"
PREFIX = "frozen assets: "             # every problem starts with this (the readiness check groups them)


def folder_sha256(folder: Path) -> str:
    """SHA-256 over every file of the folder (relative path, NUL, bytes; in path order), caches left out."""
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store":
            h.update(str(p.relative_to(folder)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def fingerprints() -> dict:
    """examples_source (dev_redacted | synthetic | missing) and the SHA-256 of the examples file, the skill folder and
    the reading skill's system prompt as a run builds it now."""
    from freight_lineitems import skilltext
    from freight_lineitems.config import examples_file
    from freight_lineitems.pipeline import system_prompt
    path, source = examples_file()
    try:
        prompt = hashlib.sha256(system_prompt(None, skilltext.layout()).encode()).hexdigest()
    except Exception as e:  # noqa: BLE001 - a prompt that cannot be built is reported (as no fingerprint), not raised
        prompt = f"(not built: {type(e).__name__})"
    return {"examples_source": source,
            "examples_sha256": hashlib.sha256(path.read_bytes()).hexdigest() if path is not None else None,
            "skill_folder_sha256": folder_sha256(SKILL_DIR), "system_prompt_sha256": prompt}


def problems(frozen_file: Path | None = None) -> list[str]:
    """Why the assets are not the frozen ones (empty: they are)."""
    f = frozen_file or FROZEN
    now = fingerprints()
    out = []
    if now["examples_source"] != "dev_redacted":
        out.append(f"{PREFIX}the worked examples come from {now['examples_source']!r}, not the redacted dev file "
                   "data/interim/skill/examples.json (the synthetic fallback is never used for the test run)")
    if not f.exists():
        out.append(f"{PREFIX}{f.relative_to(ROOT)} is missing: write it at the freeze (scratch/final/freeze_assets.py "
                   "--write) and commit it before the tag")
        return out
    want = json.loads(f.read_text())
    for k in ("examples_sha256", "skill_folder_sha256", "system_prompt_sha256"):
        if not want.get(k) or want.get(k) != now[k]:
            out.append(f"{PREFIX}{k} is {str(now[k])[:12]}, frozen {str(want.get(k))[:12]} in {f.relative_to(ROOT)}")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.write:
        fp = fingerprints()
        if fp["examples_source"] != "dev_redacted" or str(fp["system_prompt_sha256"]).startswith("(not built"):
            raise SystemExit(f"refused: the examples come from {fp['examples_source']!r}; the freeze needs the "
                             "redacted dev examples (data/interim/skill/examples.json)")
        FROZEN.write_text(json.dumps(fp, indent=1) + "\n")
        print(json.dumps(fp, indent=1))
        print(f"\nCommit {FROZEN.relative_to(ROOT)} with the freeze, before the tag.")
        return
    p = problems()
    print("frozen assets match" if not p else "\n".join(p))
    if p:
        raise SystemExit(1)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    main()
