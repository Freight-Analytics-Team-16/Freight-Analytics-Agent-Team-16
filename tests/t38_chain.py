"""Task 38: a temporary clone of the repository in which the test-day steps run for real (git, tag, manifests,
budget ledgers, run_test_once.main) with a fake model. Used by tests/test_t38_run_chain.py and by the rehearsal of
task 38 section 9 (scratch/final/rehearse_test_day.py). No real model, no real data: the clone's test split is a
synthetic CSV and its worked examples are the synthetic ones copied to the dev-examples path.

The fake model answers by claim: every request is routed by a marker (a substring of the claim's text, e.g. an amount)
to a script entry: {"reading": <submit_line_items input>} (submitted on the first reading call), {"mode": "error"} (the
call raises), {"mode": "unsure"} (report_uncertainty first, then the reading), {"mode": "bad"} (every submission's
evidence phrase is not in the text, so the checks fail). Screening calls answer "not addressed to a system".
Task 49: the spaced-number call of task 43 (tool submit_spaced_numbers) is answered with the entry's "spaced" list
(the `readings` of submit_spaced_numbers); a claim whose entry has none, or whose mode is "error", gets no answer (the
call raises, so its places are not classified, as the pipeline does on any crash of that call). The places marked
[S1 ...] in that request are unmarked before the claim's marker is looked up.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------------------------- fake model
def _msg(content, stop, model):
    import anthropic
    return anthropic.types.Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": model, "content": content, "stop_reason": stop,
        "stop_sequence": None, "usage": {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 0,
                                         "cache_creation_input_tokens": 0}})


class ScriptedModel:
    """A fake Anthropic-style client (`.messages.create`) answering each claim from `script` (marker -> entry)."""

    def __init__(self, model: str, script: dict[str, dict]):
        self.model, self.script, self.messages = model, script, self
        self.lock, self.calls = threading.Lock(), {}
        self.markers = sorted(script, key=len, reverse=True)

    def _claim(self, kw) -> str:
        blob = re.sub(r"\[S\d+ ([^\]]*)\]", r"\1", json.dumps(kw.get("messages"), default=str))
        for m in self.markers:
            if m in blob:
                return m
        raise AssertionError(f"no script entry for a request of model {self.model}")

    def create(self, **kw):
        m = self._claim(kw)
        if any(t.get("name") == "submit_screen_result" for t in kw.get("tools") or []):
            return _msg([{"type": "tool_use", "id": "s1", "name": "submit_screen_result",
                          "input": {"addressed_to_system": False, "quote": None, "kind": "none"}}], "tool_use", self.model)
        e = self.script[m]
        mode = e.get("mode")
        if any(t.get("name") == "submit_spaced_numbers" for t in kw.get("tools") or []):
            if mode == "error" or "spaced" not in e:
                raise AssertionError(f"no spaced-number answer scripted for this claim (model {self.model})")
            if '"tool_result"' in json.dumps(kw.get("messages"), default=str):
                return _msg([{"type": "text", "text": "Done."}], "end_turn", self.model)
            return _msg([{"type": "tool_use", "id": "sp1", "name": "submit_spaced_numbers",
                          "input": {"readings": e["spaced"]}}], "tool_use", self.model)
        with self.lock:
            self.calls[m] = n = self.calls.get(m, 0) + 1
        if mode == "error":
            import anthropic
            import httpx
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "http://fake.invalid/v1/messages"))
        blob = json.dumps(kw.get("messages"), default=str)
        if mode == "unsure" and n == 1:
            return _msg([{"type": "tool_use", "id": f"u{n}", "name": "report_uncertainty",
                          "input": {"target_path": "numbers/#1", "reason_type": "other", "note": "not sure"}}],
                        "tool_use", self.model)
        if '"tool_result"' in blob and mode != "bad" and not (mode == "unsure" and n == 2):
            return _msg([{"type": "text", "text": "Done."}], "end_turn", self.model)
        reading = json.loads(json.dumps(e["reading"]))
        if mode == "bad":
            for x in reading["numbers"]:
                x["evidence_phrase"] = "WORDS THAT ARE NOT IN THE TEXT"
        return _msg([{"type": "tool_use", "id": f"r{n}", "name": "submit_line_items", "input": reading}], "tool_use",
                    self.model)

    # what local_reader records about a local client
    def settings(self):
        return {"model": self.model, "fake": True}


def readers(spec: dict):
    """(make_local, make_sonnet) for run_test_once.main / pipeline.run_batch from a spec {"sonnet": script,
    "local": script}."""
    from freight_lineitems import llm_client, run_groups
    sonnet = ScriptedModel(llm_client.model_settings()["model"], spec.get("sonnet") or {})
    local = ScriptedModel("local:" + run_groups.LOCAL_MODEL, spec.get("local") or {})
    local.preflight_result, local.digest = {"ollama_version": "0.0.0-fake", "probe": "fake"}, "fakefakefake"

    def make_local():
        return local

    def make_sonnet(workers):
        return run_groups.Reader("sonnet", sonnet, llm_client.request_kwargs_for("anthropic"), workers,
                                 {"model": sonnet.model, "base_url": "fake://scripted"})
    return make_local, make_sonnet


# ---------------------------------------------------------------------------------------------- the clone
def git(clone: Path, *a: str) -> str:
    r = subprocess.run(["git", *a], cwd=clone, capture_output=True, text=True,
                       env=os.environ | {"GIT_CEILING_DIRECTORIES": str(clone.parent)})
    if r.returncode:
        raise RuntimeError(f"git {' '.join(a)}: {r.stderr}")
    return r.stdout.strip()


def make_clone(dest: Path, test_csv: Path, examples: Path | None = None) -> Path:
    """Copy the files git tracks in this working tree (as they are on disk, so a change not yet committed to a tracked
    file is rehearsed) into `dest`, add the synthetic test split and the worked examples (git-ignored, as in the real
    repository), commit. Returns `dest`. Task 41 (audits R05 / N-09): untracked files are never copied (an audit
    folder, notes, a virtual environment), only the tracked ones and the synthetic files named here."""
    files = subprocess.run(["git", "ls-files", "-z", "--cached"], cwd=REPO, capture_output=True, text=True,
                           check=True).stdout
    dest.mkdir(parents=True, exist_ok=True)
    for f in filter(None, files.split("\0")):
        src = REPO / f
        if src.is_file():
            (dest / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / f)
    # never carry a run manifest into the clone (task 53: since the real test day, 2026-12-01, all six are committed;
    # the rehearsal writes its own)
    for k in (dest / "docs" / "eval").glob("final_run_manifest_h*.json"):
        k.unlink()
    # task 53: the rehearsal rehearses the test day of the frozen system, which has no category_review switch: in the
    # clone both switches of the post-test fix are off (the fix's own replay is rehearsed by scratch/eval/t53_post_val_fix.py)
    rules = dest / "config" / "rules.yaml"
    if rules.exists():
        txt = rules.read_text()
        for k in ("unconfirmed_mapping", "outside_examples"):
            txt = re.sub(rf"^(  {k}:\s*)true\b", r"\1false", txt, flags=re.M)
        rules.write_text(txt)
    (dest / "data" / "processed").mkdir(parents=True, exist_ok=True)
    shutil.copy2(test_csv, dest / "data" / "processed" / ("test" + ".csv"))
    ex = examples or REPO / "skill" / "freight-dispute-line-items" / "examples" / "synthetic_examples.json"
    (dest / "data" / "interim" / "skill").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ex, dest / "data" / "interim" / "skill" / "examples.json")
    git(dest, "init", "-q", "-b", "main")
    git(dest, "config", "user.email", "rehearsal@example.invalid")
    git(dest, "config", "user.name", "rehearsal")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", "clone of the tracked files of the working tree (task 38 rehearsal)")
    return dest


CAP_USD = "180"          # task 49 (E-14): the cap of the runbook, set explicitly as on the test day


def clone_env(clone: Path, allow_test: bool = False, cap: str | None = CAP_USD) -> dict:
    """The environment of a process in the clone: its own source first, no behaviour or route variable, the
    clone's .env (none). Task 49 (E-05 / E-14): FL_BUDGET_CAP_USD is set to `cap` (the runbook's 180) as the runbook
    sets it; `cap=None` leaves it unset (run_test_once.py then refuses)."""
    env = {k: v for k, v in os.environ.items() if not (k.startswith("FL_") or k.startswith("ANTHROPIC_"))}
    if cap is not None:
        env["FL_BUDGET_CAP_USD"] = cap
    env["PYTHONPATH"] = str(clone / "src")
    env["GIT_CEILING_DIRECTORIES"] = str(clone.parent)     # git never climbs out of the clone into another repo
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if allow_test:
        env["FL_ALLOW_TEST_SPLIT"] = "1"
    return env


def py(clone: Path, *args: str, allow_test: bool = False, check: bool = True,
       cap: str | None = CAP_USD) -> subprocess.CompletedProcess:
    """Run python with `args` in the clone (cwd = clone)."""
    r = subprocess.run([sys.executable, *args], cwd=clone, env=clone_env(clone, allow_test, cap), capture_output=True,
                       text=True, timeout=900)
    if check and r.returncode:
        raise RuntimeError(f"python {' '.join(args)} failed ({r.returncode}):\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return r


def freeze(clone: Path) -> str:
    """Write the frozen-asset fingerprints, commit them, tag final-frozen. Returns the frozen commit."""
    py(clone, "scratch/final/freeze_assets.py", "--write")
    git(clone, "add", "docs/eval/frozen_assets.json")
    git(clone, "commit", "-q", "-m", "freeze: frozen-asset fingerprints")
    git(clone, "tag", "final-frozen")
    return git(clone, "rev-parse", "HEAD")


def run_half(clone: Path, spec_file: Path, group: str, half: int, est: str = "0.03", commit: bool = True,
             check: bool = True, cap: str | None = CAP_USD, fail_csv: bool = False) -> subprocess.CompletedProcess:
    """One test-split run in the clone with the fake model (tests/t38_chain.py as driver); with `commit`, the manifest
    is committed afterwards, as the runbook says. `fail_csv` (task 49, F02): the CSV writer raises in that run."""
    r = py(clone, "tests/t38_chain.py", "--spec", str(spec_file), *(["--fail-csv"] if fail_csv else []), "--",
           "--owner-allows-held-out-split", "--group", group, "--half", str(half), "--est", est, "--workers", "2",
           allow_test=True, check=check, cap=cap)
    if commit and r.returncode == 0:
        m = f"docs/eval/final_run_manifest_h{half}_{group}.json"
        git(clone, "add", m)
        git(clone, "commit", "-q", "-m", f"final test run manifest: half {half}, {group}")
    return r


def driver(argv: list[str]) -> None:
    """In the clone: run_test_once.main(<args after -->) with the fake readers of --spec."""
    i = argv.index("--")
    spec = json.loads(Path(argv[argv.index("--spec") + 1]).read_text())
    root = Path.cwd()
    sys.path.insert(0, str(root / "scratch" / "final"))
    import freight_lineitems
    assert Path(freight_lineitems.__file__).resolve().is_relative_to(root.resolve()), freight_lineitems.__file__
    import run_test_once
    if "--fail-csv" in argv[:i]:                  # task 49 (F02): the CSV writer fails after the readings are stored
        from freight_lineitems import export_csv

        def fail(*_a, **_kw):
            raise OSError("synthetic CSV writer failure")
        export_csv.write_run_csvs = fail
    make_local, make_sonnet = readers(spec)
    run_test_once.main(argv[i + 1:], make_local=make_local, make_sonnet=make_sonnet)


if __name__ == "__main__":
    driver(sys.argv[1:])
