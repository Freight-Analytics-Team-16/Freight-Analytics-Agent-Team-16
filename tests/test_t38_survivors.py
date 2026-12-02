"""Task 38: tests for the mutations that survived the after-fix mutation run (each names its id).

- M15: import_reference.manifest_committed reports the manifest check's problems (the import test stubs it).
- M30: the readiness trial counts a failed screening call as a failure (RUN.SCREEN.FAILED in FAULT_CODES), with every
  claim-level No reading code.
- M34: a local or hybrid run checks the local server and digest before it reads the test split.
- N11: run_test_once.git raises on a failing command (F-13), not only git_code.
No model call, nothing of the test split is read."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import import_reference as I  # noqa: E402
import readiness_check as RC  # noqa: E402
import run_test_once as R  # noqa: E402


def test_m15_manifest_committed_reports_the_manifest_check(monkeypatch, tmp_path):
    import manifests as MF
    monkeypatch.setattr(MF, "manifest_path", lambda h, g: tmp_path / f"final_run_manifest_h{h}_{g}.json")
    why = I.manifest_committed()
    assert why is not None and why.count("does not exist: all six runs come before") == 6   # task 41: and the tag

    def boom(*a):
        raise MF.ManifestError("manifests rejected:\n  synthetic problem")
    monkeypatch.setattr(MF, "verify", boom)
    assert "synthetic problem" in I.manifest_committed()


def test_m30_the_readiness_trial_counts_a_failed_screening_and_every_no_reading_code():
    assert "RUN.SCREEN.FAILED" in RC.FAULT_CODES
    for code in ("RUN.MODEL.ERROR", "RUN.MODEL.REFUSAL", "RUN.MODEL.TRUNCATED", "RUN.SUBMIT.NONE"):
        assert code in RC.FAULT_CODES


def test_m34_the_local_server_is_checked_before_the_test_split_is_read(monkeypatch):
    from freight_lineitems.local_backend import LocalPreflightError
    import final_check as F
    monkeypatch.setattr(R, "refusals", lambda *a: [])
    monkeypatch.setattr(F, "load_split", lambda *a: pytest.fail("the test split was read before the local check"))
    monkeypatch.setenv("FL_BUDGET_CAP_USD", "180")     # task 49: the runbook sets it (step 0)

    def down():
        raise LocalPreflightError("synthetic: server unreachable")
    for g in ("local", "hybrid"):
        with pytest.raises(SystemExit, match="local model check failed: synthetic: server unreachable"):
            R.main(["--owner-allows-held-out-split", "--group", g, "--half", "1"], make_local=down,
                   make_sonnet=lambda w: None)


def test_n11_git_raises_on_a_failing_command():
    with pytest.raises(R.GitError, match="failed"):
        R.git("no-such-git-subcommand-t38")
    assert R.git("rev-parse", "--verify", "--quiet", "refs/tags/no-such-tag-t38", ok=(0, 1)) == ""
