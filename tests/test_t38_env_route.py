"""Task 38 (audits A04 / F-07): variables that change where the Anthropic client sends requests or how it
authenticates are refused for the test-split run, in the environment and in .env; .env loads only the API key; the
read gates in .env are an error; the client's base URL is checked before anything is read. No request is sent.
Also A07: the resolved reference's own codes follow the resolution."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import run_test_once as R  # noqa: E402

from freight_lineitems import llm_client  # noqa: E402
from freight_lineitems.pipeline import BEHAVIOUR_ENV  # noqa: E402

SECRET = "syn-secret-never-printed"
ROUTE = ["ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS", "ANTHROPIC_PROFILE",
         "ANTHROPIC_CONFIG_DIR", "ANTHROPIC_IDENTITY_TOKEN", "ANTHROPIC_SOME_FUTURE_SETTING", "HTTPS_PROXY", "all_proxy",
         "SSL_CERT_FILE"]


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in list(os.environ):
        if k in BEHAVIOUR_ENV or R.route_variable(k) or k in llm_client.DOTENV_FORBIDDEN:
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(llm_client, "DOTENV", tmp_path / "no.env")
    return monkeypatch, tmp_path


def _route_hits():
    return [p for p in R.refusals() if "sends requests" in p or "read gates" in p]


@pytest.mark.parametrize("var", ROUTE)
def test_a_route_variable_in_the_environment_is_refused_by_name(env, var):
    mp, _ = env
    assert _route_hits() == []
    mp.setenv(var, SECRET)
    hits = _route_hits()
    assert len(hits) == 1 and hits[0].startswith(f"{var} is in the environment") and SECRET not in " ".join(R.refusals())


def test_the_api_key_itself_is_not_refused(env):
    mp, _ = env
    mp.setenv("ANTHROPIC_API_KEY", SECRET)
    assert _route_hits() == []


@pytest.mark.parametrize("var", ["ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "HTTP_PROXY"])
def test_a_route_variable_in_dotenv_is_refused_by_name(env, var):
    mp, tmp = env
    (tmp / ".env").write_text(f"ANTHROPIC_API_KEY={SECRET}\n{var}={SECRET}\n")
    mp.setattr(llm_client, "DOTENV", tmp / ".env")
    hits = _route_hits()
    assert hits == [f"{var} is named in .env: it changes where the model client sends requests or how it "
                    "authenticates; remove it from .env"]


@pytest.mark.parametrize("gate", ["FL_ALLOW_TEST_SPLIT", "FL_ALLOW_RAW"])
def test_a_read_gate_in_dotenv_is_refused_and_an_error_when_the_client_is_built(env, gate):
    mp, tmp = env
    (tmp / ".env").write_text(f"ANTHROPIC_API_KEY={SECRET}\n{gate}=1\n")
    mp.setattr(llm_client, "DOTENV", tmp / ".env")
    assert f"{gate} is named in .env: the read gates are never set in a file; remove it from .env" in R.refusals()
    with pytest.raises(llm_client.DotenvError, match=gate):
        llm_client._load_dotenv()
    assert gate not in os.environ


def test_dotenv_loads_only_the_api_key(env):
    mp, tmp = env
    mp.delenv("ANTHROPIC_API_KEY", raising=False)
    mp.delenv("FL_BUDGET_CAP_USD", raising=False)     # task 49 (E-02): the runbook exports it in step 0
    (tmp / ".env").write_text(f"ANTHROPIC_API_KEY={SECRET}\nANTHROPIC_BASE_URL=https://other.invalid\n"
                              "FL_SCREENING=off\nFL_BUDGET_CAP_USD=999\n")
    mp.setattr(llm_client, "DOTENV", tmp / ".env")
    llm_client._load_dotenv()
    assert os.environ["ANTHROPIC_API_KEY"] == SECRET
    for k in ("ANTHROPIC_BASE_URL", "FL_SCREENING", "FL_BUDGET_CAP_USD"):
        assert k not in os.environ
    mp.delenv("ANTHROPIC_API_KEY")


def test_a_client_that_would_send_elsewhere_refuses_before_the_test_split_is_read(env, monkeypatch):
    """A04: the base URL the client would use is checked in main() after the refusals and before load_split."""
    monkeypatch.setattr(R, "refusals", lambda *a: [])
    monkeypatch.setattr(R, "sonnet_base_url", lambda: "https://audit.invalid/")
    monkeypatch.setenv("FL_BUDGET_CAP_USD", "180")     # task 49: the runbook sets it (step 0)
    import final_check as F
    monkeypatch.setattr(F, "load_split", lambda *a: pytest.fail("the test split was read"))
    with pytest.raises(SystemExit, match="would send requests to https://audit.invalid/"):
        R.main(["--owner-allows-held-out-split", "--group", "sonnet", "--half", "1"])


def test_the_official_base_url_is_what_the_client_builds_with_a_clean_environment(env):
    mp, _ = env
    mp.setenv("ANTHROPIC_API_KEY", "sk-ant-synthetic-not-a-key")
    assert R.sonnet_base_url().rstrip("/") == R.OFFICIAL_BASE_URL


# ---------------------------------------------------------------------------------------------- A07
def test_a07_the_resolved_codes_follow_the_resolution():
    import disagreements as D
    view = {"I1": {"#1": {"is_money": True, "claim": "NOT_COUNTED", "category": ""},
                   "#2": {"is_money": True, "claim": "COUNTED", "category": "FUEL"}}}
    fine = {"I1": {"#1": "NOT_HISTORY", "#2": "COUNTED"}}
    side = {"c1": {"view": {"#1": {"is_money": True, "claim": "COUNTED", "categories": {"ACCESSORIAL"}},
                            "#2": {"is_money": True, "claim": "COUNTED", "categories": {"FUEL"}}}}}
    key = {"I1": {"explanation": "c1"}}
    groups = [{"group_id": "G01", "condition": "claim", "members": [["I1", "#1"]]}]
    use = {"G01": {"resolution": "USE_SYSTEM", "fixed_value": ""}}
    ref, codes = D.resolve_with_codes(view, side, key, groups, use, False, fine)
    assert ref["I1"]["#1"]["claim"] == "COUNTED" and codes["I1"] == {"#1": "COUNTED", "#2": "COUNTED"}
    fixed = {"G01": {"resolution": "FIXED", "fixed_value": "NOT_TOTAL"}}
    ref, codes = D.resolve_with_codes(view, side, key, groups, fixed, False, fine)
    assert ref["I1"]["#1"]["claim"] == "NOT_COUNTED" and codes["I1"]["#1"] == "NOT_TOTAL"
    both = {"G01": {"resolution": "REPORT_BOTH", "fixed_value": ""}}
    assert D.resolve_with_codes(view, side, key, groups, both, False, fine)[1] == fine          # variant A keeps
    assert D.resolve_with_codes(view, side, key, groups, both, True, fine)[1]["I1"]["#1"] == "COUNTED"   # B takes
    assert fine == {"I1": {"#1": "NOT_HISTORY", "#2": "COUNTED"}}                                # input unchanged
