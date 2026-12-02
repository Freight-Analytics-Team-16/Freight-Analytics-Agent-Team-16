"""Task 49 (audits F04, E-06, E-09, E-11, E-02): the runbook's commands can be copied as they are, and step -1 stops
before moving anything unless the tree is clean and the final branch is the approved commit. Step -1's command is
taken from docs/eval/test_day_runbook.md and run with bash in a throw-away repository (a branch and a tag both named
mvp-v1, as in the real one); nothing of this repository is touched."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "docs" / "eval" / "test_day_runbook.md"


def _text():
    return RUNBOOK.read_text()


def _blocks(section: str) -> list[str]:
    """The ```sh blocks of one '### Step ...' section."""
    t = _text()
    a = t.index(section)
    b = t.find("\n### ", a + 1)
    part = t[a:b if b > 0 else len(t)]
    return re.findall(r"```sh\n(.*?)\n```", part, re.S)


def test_t49_no_command_sits_in_a_table_or_carries_an_escaped_bar():
    """E-06: every command is in a code block; no table row runs anything, and no escaped bar is left to copy."""
    t = _text()
    assert "\\|" not in t
    rows = [x for x in t.splitlines() if x.startswith("|")]
    assert not [x for x in rows if re.search(r"uv run|git (add|commit|merge|tag)|export ", x)]


def test_t49_the_cap_is_180_everywhere_and_step_3_runs_without_it():
    """Decision 0.1 and E-02: one cap, 180, in every command; step 3 unsets it (and the split switch)."""
    t = _text()
    assert set(re.findall(r"FL_BUDGET_CAP_USD=(\d+)", t)) == {"180"}
    assert _blocks("### Step 3:") == ["env -u FL_ALLOW_TEST_SPLIT -u FL_BUDGET_CAP_USD uv run pytest -q"]


def test_t49_step_0_checks_the_reservations_and_step_6_sets_the_run_ids():
    """E-09: step 0 checks budget_reservations.json is {}; step 6 sets S1 .. H2 from the six manifests, and steps 7
    and 9 use the variables, not placeholders."""
    assert any("budget_reservations.json" in b and "sys.exit(1 if r else 0)" in b for b in _blocks("### Step 0:"))
    six = _blocks("### Step 6:")[0]
    for v, h, g in (("S1", 1, "sonnet"), ("S2", 2, "sonnet"), ("L1", 1, "local"), ("L2", 2, "local"),
                    ("H1", 1, "hybrid"), ("H2", 2, "hybrid")):
        assert f"{v}=$(rid {h} {g})" in six
    for s in ("### Step 7:", "### Step 9:"):
        assert "<S1>" not in _blocks(s)[0] and '"$S1,$S2"' in _blocks(s)[0]


def _repo(tmp: Path) -> tuple[Path, str, str]:
    """A repository with a commit tagged mvp-v1, the branch mvp-v1 (checked out) one commit later, and the branch
    final-2026-11-30 one commit after that. Returns the path, the branch's commit and the final commit."""
    r = tmp / "repo"
    r.mkdir()

    def git(*a):
        return subprocess.run(["git", *a], cwd=r, capture_output=True, text=True, check=True).stdout.strip()

    def commit(k):
        (r / "f.txt").write_text(f"{k}\n")
        git("add", "f.txt")
        git("commit", "-q", "-m", f"c{k}")
    git("init", "-q", "-b", "mvp-v1")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    commit(0)
    git("tag", "mvp-v1")
    commit(1)
    start = git("rev-parse", "HEAD")
    git("checkout", "-q", "-b", "final-2026-11-30")
    commit(2)
    final = git("rev-parse", "HEAD")
    git("switch", "-q", "mvp-v1")             # the branch, not the tag of the same name
    return r, start, final


def _step_minus_1(repo: Path, expected: str) -> subprocess.CompletedProcess:
    cmd = _blocks("### Step -1:")[1].replace("cd ~/Projects/freight-lineitems", f"cd {repo}")
    return subprocess.run(["bash", "-c", f"EXPECTED={expected} && {cmd}"], capture_output=True, text=True)


@pytest.mark.parametrize("case", ["clean", "unstaged", "staged", "not_expected"])
def test_t49_step_minus_1_moves_the_branch_only_when_clean_and_approved(tmp_path, case):
    """F04 / E-11: a changed tracked file (staged or not) or a final branch that is not EXPECTED stops the command
    before git merge; the clean, approved case fast-forwards the branch and leaves the tag where it was."""
    repo, start, final = _repo(tmp_path)
    tag = subprocess.run(["git", "rev-parse", "refs/tags/mvp-v1"], cwd=repo, capture_output=True, text=True).stdout
    assert start != final
    if case in ("unstaged", "staged"):
        (repo / "f.txt").write_text("changed\n")
        if case == "staged":
            subprocess.run(["git", "add", "f.txt"], cwd=repo, check=True)
    r = _step_minus_1(repo, "0" * 40 if case == "not_expected" else final)
    head = subprocess.run(["git", "rev-parse", "refs/heads/mvp-v1"], cwd=repo, capture_output=True, text=True).stdout.strip()
    assert subprocess.run(["git", "rev-parse", "refs/tags/mvp-v1"], cwd=repo, capture_output=True, text=True).stdout == tag
    if case == "clean":
        assert r.returncode == 0 and "Fast-forward" in r.stdout and head == final, r.stdout + r.stderr
        assert f"final commit: {final} (the approved one)" in r.stdout
    else:
        assert r.returncode != 0 and head == start and "Fast-forward" not in r.stdout
