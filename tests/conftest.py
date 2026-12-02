import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

# A fresh clone has no data/ folder (it is git-ignored). pytest creates --basetemp itself but not its
# parent folders, so create them here; otherwise every test that uses tmp_path errors on a new machine.
(Path(__file__).parents[1] / "data" / "interim").mkdir(parents=True, exist_ok=True)

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _rollup_switches_at_their_defaults(monkeypatch):
    """Task 26: the tests are written against the default (first) value of each roll-up switch of task 25. On the day
    of the test run the switches in config/rules.yaml are set to the client's answers before the tests run; that must
    not make the tests fail. Each test starts from the defaults; a test that wants another value sets it itself.
    The values in the file are checked by test_rollup_t25_switches.test_the_switches_in_rules_yaml_are_valid."""
    from freight_lineitems.config import RULES
    from freight_lineitems.rollup import SWITCH_VALUES
    for k, allowed in SWITCH_VALUES.items():
        monkeypatch.setitem(RULES["rollup"], k, allowed[0])


@pytest.fixture(autouse=True)
def _no_local_preflight(monkeypatch):
    """Task L5: LocalClient.from_env probes the GPU server; tests never reach the network. A test that checks the
    preflight removes this variable itself."""
    monkeypatch.setenv("FL_LOCAL_PREFLIGHT", "0")


@pytest.fixture(autouse=True)
def _category_review_off(monkeypatch):
    """Task 53 (post-test fix, branch post-val-fix): the tests of every other feature are written against the system
    as frozen, where no category_review switch exists; each test starts with both switches off, as the roll-up
    switches above start at their defaults. tests/test_t53_category_review.py sets them itself and checks the values
    shipped in config/rules.yaml; the rehearsal clone (tests/t38_chain.make_clone) also starts with them off."""
    from freight_lineitems.config import RULES
    monkeypatch.setitem(RULES, "category_review", {"unconfirmed_mapping": False, "outside_examples": False})
