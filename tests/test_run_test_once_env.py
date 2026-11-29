"""Tasks 30 section 10 and 31 section 5: the one test-split run refuses while a behaviour-changing environment variable
is set (the one list pipeline.BEHAVIOUR_ENV, which run_record records), in the environment or in the project's .env,
and --check reports it. Nothing of the test split is read; no model is called."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import run_test_once as R  # noqa: E402

from freight_lineitems import config, llm_client  # noqa: E402
from freight_lineitems.pipeline import BEHAVIOUR_ENV, run_record  # noqa: E402

VALUES = {"FL_SKILL_LAYOUT": "single", "FL_REDACTION_ENGINE": "regex", "FL_SCREENING": "off",
          "FL_TAXONOMY_LAYOUT": "internal", "FL_LLM_BACKEND": "ollama", "FL_LOCAL_MODEL": "syn-model:1b",
          "FL_LOCAL_OUTPUT": "schema", "FL_LOCAL_THINK": "0", "FL_LOCAL_TEMPERATURE": "0.2", "FL_LOCAL_SEED": "11",
          "FL_LOCAL_NUM_CTX": "8192", "FL_LOCAL_URL": "http://203.0.113.9:11434", "FL_LOCAL_TIMEOUT_S": "60"}
SECRET = "syn-value-never-printed"


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    for k in BEHAVIOUR_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(llm_client, "DOTENV", tmp_path / "no.env")       # no .env unless a test writes one
    (tmp_path / "runs").mkdir()                       # task 32: no earlier attempt, and no dependence on the local
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")   # git-ignored runs folder (absent in a clean checkout)
    return monkeypatch


def _set_hits():
    return [p for p in R.refusals() if " is set" in p]


def test_the_list_is_complete_and_is_the_one_the_run_record_uses(clean_env):
    assert set(VALUES) == set(BEHAVIOUR_ENV)
    for k, v in VALUES.items():
        clean_env.setenv(k, v)
    assert run_record({})["env_overrides"] == VALUES


def test_variables_that_do_not_change_a_result_are_not_listed():
    for k in ("FL_LOCAL_RAW_LOG", "FL_LOCAL_PREFLIGHT", "FL_BUDGET_CAP_USD", "FL_ALLOW_TEST_SPLIT", "FL_ALLOW_RAW",
              "ANTHROPIC_API_KEY"):
        assert k not in BEHAVIOUR_ENV


@pytest.mark.parametrize("var", sorted(VALUES))
def test_each_variable_is_refused_by_name(clean_env, var):
    assert _set_hits() == []
    clean_env.setenv(var, VALUES[var])
    assert _set_hits() == [f"{var}={VALUES[var]!r} is set: it changes how the run behaves; unset it so the run uses "
                           "the frozen configuration"]


@pytest.mark.parametrize("var", sorted(VALUES))
def test_each_variable_in_dotenv_is_refused_by_name_without_its_value(clean_env, tmp_path, var):
    env = tmp_path / ".env"
    env.write_text(f"# synthetic\nANTHROPIC_API_KEY={SECRET}\n{var}={SECRET}\nFL_LOCAL_RAW_LOG=/tmp/x.jsonl\n")
    clean_env.setattr(llm_client, "DOTENV", env)
    hits = _set_hits()
    assert hits == [f"{var} is set in .env: it changes how the run behaves; remove it from .env so the run uses the "
                    "frozen configuration"]
    assert all(SECRET not in p for p in R.refusals())


def test_dotenv_already_loaded_still_prints_no_value(clean_env, tmp_path):
    env = tmp_path / ".env"
    env.write_text(f"FL_LOCAL_MODEL={SECRET}\n")
    clean_env.setattr(llm_client, "DOTENV", env)
    clean_env.setenv("FL_LOCAL_MODEL", SECRET)               # as if _load_dotenv had run before the check
    hits = _set_hits()
    assert len(hits) == 1 and hits[0].startswith("FL_LOCAL_MODEL is set (also named in .env)")
    assert SECRET not in " ".join(R.refusals())


def test_a_dotenv_without_listed_variables_is_fine(clean_env, tmp_path):
    env = tmp_path / ".env"
    env.write_text(f"ANTHROPIC_API_KEY={SECRET}\nFL_BUDGET_CAP_USD=145\n")
    clean_env.setattr(llm_client, "DOTENV", env)
    assert _set_hits() == []


def test_check_mode_reports_it(clean_env):
    env = {k: v for k, v in __import__("os").environ.items() if k not in BEHAVIOUR_ENV} | {"FL_LLM_BACKEND": "ollama"}
    out = subprocess.run([sys.executable, str(ROOT / "scratch" / "final" / "run_test_once.py"), "--check"], cwd=ROOT,
                         env=env, capture_output=True, text=True, timeout=120)
    assert "would refuse" in out.stdout and "FL_LLM_BACKEND='ollama' is set" in out.stdout


def test_check_mode_reports_a_dotenv_variable_by_name(clean_env, tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text(f"FL_LOCAL_URL={SECRET}\n")
    clean_env.setattr(llm_client, "DOTENV", env)
    clean_env.setattr(sys, "argv", ["run_test_once.py", "--check"])
    R.main()
    out = capsys.readouterr().out
    assert "would refuse" in out and "FL_LOCAL_URL is set in .env" in out and SECRET not in out


def test_an_invalid_value_is_refused_too(clean_env):
    clean_env.setenv("FL_TAXONOMY_LAYOUT", "no-such-layout")
    assert any("invalid value" in p for p in R.refusals())
