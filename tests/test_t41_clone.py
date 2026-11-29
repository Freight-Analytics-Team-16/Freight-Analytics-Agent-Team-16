"""Task 41 (audits R05 / N-09): the rehearsal and test clones carry only the tracked files and the synthetic files the
helper names, and a failed rehearsal removes its clone. A tiny synthetic git repository stands in for this one."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import rehearse_test_day as RH  # noqa: E402
import t38_chain as C  # noqa: E402


def _git(d, *a):
    subprocess.run(["git", *a], cwd=d, check=True, capture_output=True,
                   env={"GIT_CEILING_DIRECTORIES": str(d.parent), "PATH": "/usr/bin:/bin:/usr/local/bin",
                        "HOME": str(d), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})


def test_r05_an_untracked_file_never_enters_the_clone(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "code.py").write_text("x = 1\n")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "one tracked file")
    (repo / "src" / "code.py").write_text("x = 2\n")                     # a change not committed yet: rehearsed
    (repo / "audit-out").mkdir()
    (repo / "audit-out" / "private-notes.md").write_text("an audit export\n")   # untracked, not ignored
    (repo / "notes.txt").write_text("private\n")
    monkeypatch.setattr(C, "REPO", repo)
    split, ex = tmp_path / "split.csv", tmp_path / "examples.json"
    split.write_text("a,b\n")
    ex.write_text("[]")
    clone = C.make_clone(tmp_path / "clone", split, ex)
    files = sorted(str(p.relative_to(clone)) for p in clone.rglob("*") if p.is_file() and ".git" not in p.parts)
    assert files == ["data/interim/skill/examples.json", "data/processed/" + "test" + ".csv", "src/code.py"]
    assert (clone / "src" / "code.py").read_text() == "x = 2\n"


def test_n09_a_failed_rehearsal_removes_its_clone_even_with_keep(tmp_path, monkeypatch):
    base = tmp_path / "t38-rehearsal-x"

    def mkdtemp(prefix=""):
        base.mkdir()
        return str(base)

    def broken_clone(dest, csv_path, examples=None):
        dest.mkdir(parents=True)
        (dest / "half-made").write_text("")
        raise RuntimeError("synthetic failure in a step")
    monkeypatch.setattr(RH.tempfile, "mkdtemp", mkdtemp)
    monkeypatch.setattr(RH.C, "make_clone", broken_clone)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        RH.rehearse(tmp_path / "log", keep=True)
    assert not base.exists()
