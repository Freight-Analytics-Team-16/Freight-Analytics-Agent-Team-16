"""Task 32 section 1: the runtime readiness check, run before the one test-split run (docs/eval/test_day_runbook.md).

Same commit, same environment, same model backend as the test-split run; it never reads the test split. Four layers,
in order; a layer that fails stops the check, and the later layers are not run:

  1 static  the refusal conditions of run_test_once.py (imported, not copied): freeze tag on HEAD, tracked tree
            clean, no behaviour-changing variable set (environment or .env), no manifest yet, fewer than two attempts
  2 local   dependencies import; the redaction engine loads and redacts one synthetic sentence; every config file
            reads and the roll-up switches are valid; the worked examples are the real redacted dev set; the trial
            records are present; the runs folder is writable and has disk space; the budget covers the test split
            (est per claim x TEST_CLAIMS) and the trial
  3 model   sonnet: one very small call (key valid, model name served as configured).
            local: server reachable, the start-up probe (version and constrained output, LocalClient.preflight) and
            the model's digest equal to the one locked in config/local_models.yaml, through the same code the run
            uses (run_groups.local_client). hybrid: both.
  4 trial   12 fixed public-mock claims (TRIAL_RULE) through the whole flow of the group (pipeline.run_batch with
            the group: prepare, screening, model, checks, shipment roll-up, ledger, database write, count check).
            Needs 0 claims with a failure flag (FAULT_CODES) and the counts in = stored. For hybrid, the claims read
            again by Sonnet and why are reported; a failure flag counts on the final result (after Sonnet).

Task 37: the group is named by --group (sonnet, local or hybrid, freight_lineitems/run_groups.py), as for
run_test_once.py; no environment variable selects or configures it, and layer 1 refuses every behaviour variable for
every group. The first output line names the group.

Rehearsal (--rehearsal): before the freeze. "freeze tag on HEAD" and "tracked tree clean" are reported, not counted;
the last line says it is a rehearsal. --through N stops after layer N (the last line is then NOT READY, never READY).

The trial run has its own run name (TRIAL_RUN_NAME), never the test run's, so run_test_once.py does not count it as
an earlier attempt. Its cost is booked in a git-ignored ledger (TRIAL_LEDGER), read together with the tracked one
for every budget check: appending to the tracked docs/autorun/budget_ledger.jsonl would leave the frozen tree with a
change and the test-split run would be refused.

Output: one line per item (PASS / FAIL / NOTE), then `READY` or `NOT READY: <reason>` as the last line. One record
is appended to data/interim/readiness/records.jsonl (git-ignored): time, commit, group, backend, model or digest,
every item, the trial's run id, counts and cost. No carrier text and no .env value goes into it.

Usage:
  uv run python scratch/final/readiness_check.py --group sonnet --rehearsal --through 2   # before the freeze, no model call
  uv run python scratch/final/readiness_check.py --group sonnet   # on the frozen commit, before step 5; then local, hybrid
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import shutil
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))

READINESS_DIR = ROOT / "data" / "interim" / "readiness"
TRIAL_LEDGER = READINESS_DIR / "budget_ledger_trials.jsonl"
TRIAL_RUN_NAME = "readinessTrial"
# Number of claims of the test split, from the external annotator's count (docs/eval/external_annotation_record.md:
# "508 rows, 380 items"); the split itself is never opened here. --test-claims overrides it.
TEST_CLAIMS = 380
MIN_FREE_GB = 2.0
# Failure flags (task 32 section 1): model error (also preparation failed and database write failed: stage
# `prepare` / `database write` of RUN.MODEL.ERROR, task 30 section 9), refusal, cut output, no submission, screening
# failed.
FAULT_CODES = ("RUN.MODEL.ERROR", "RUN.MODEL.REFUSAL", "RUN.MODEL.TRUNCATED", "RUN.SUBMIT.NONE", "RUN.SCREEN.FAILED")
# Behaviour variables a group may set without layer 1 counting them. Empty (task 37): every group is configured in
# code, so the test-split run refuses all of them for every group.
GROUP_ALLOWED_ENV: dict[str, set[str]] = {}

# The trial's 12 claims (fixed rule, public mock round 3, never round_04_new, which is kept back as unseen):
TRIAL_RULE = ("public mock round 3 (data/external/mock_public_r3); shipments whose every row belongs to a control mock "
              "(ground truth is_control, no injection); ordered by sha256('readiness-trial-v1:' + shipment id); whole "
              "shipments taken in that order while the claims stay <= 12, until 12")
TRIAL_CLAIMS = 12
TRIAL_SALT = "readiness-trial-v1:"


def _mock_dir() -> Path:
    from freight_lineitems.records import MOCK_R3_DIR
    return MOCK_R3_DIR


def _rel(p: Path) -> str:
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


class Item:
    def __init__(self, name: str, ok: bool, detail: str = "", report_only: bool = False):
        self.name, self.ok, self.detail, self.report_only = name, ok, detail, report_only

    def counted_fail(self) -> bool:
        return not self.ok and not self.report_only

    def line(self) -> str:
        tag = "PASS" if self.ok else ("NOTE" if self.report_only else "FAIL")
        extra = " (rehearsal: reported, not counted)" if self.report_only and not self.ok else ""
        return f"  {tag}  {self.name}{': ' + self.detail if self.detail else ''}{extra}"

    def as_dict(self) -> dict:
        return {"name": self.name, "ok": self.ok, "report_only": self.report_only, "detail": self.detail}


# ---------------------------------------------------------------------------------------------- group and ledger

GROUP = "sonnet"                 # the group checked; set from --group by main() (and by run(group=...))


def group() -> dict:
    """The group checked: its name, the backend of the first reader and the model label."""
    from freight_lineitems import llm_client, run_groups
    g = run_groups.check_group(GROUP)
    if g == "sonnet":
        return {"backend": "anthropic", "group": g, "model": llm_client.model_settings()["model"]}
    m = run_groups.LOCAL_MODEL + (" then " + llm_client.model_settings()["model"] if g == "hybrid" else "")
    return {"backend": "ollama", "group": g, "model": m}


def trial_ledger():
    """Within the block, the budget module reads the tracked ledger plus TRIAL_LEDGER and appends to TRIAL_LEDGER
    (budget.side_ledger; the test-split runs use the same mechanism with budget.FINAL_LEDGER, task 38)."""
    from freight_lineitems import budget
    return budget.side_ledger(TRIAL_LEDGER)


# ---------------------------------------------------------------------------------------------- layer 1

def _starts(prefix):
    return lambda m: m.startswith(prefix)


# (item name, which run_test_once.refusals() messages it takes, report-only in a rehearsal). Task 38 (T-14): the
# manifest and attempt items are checked per half for the group checked (refusals(half, group)), so an existing
# manifest or two earlier attempts can never show as a pass; the new refusals of task 38 have items of their own.
STATIC_ITEMS = (
    ("no one-run manifest of the design before task 37", _starts("docs/eval/final_run_manifest.json exists"), False),
    ("freeze tag on HEAD", _starts("HEAD is not tagged"), True),
    ("tracked tree clean", _starts("the tracked tree has changes"), True),
    ("every run manifest written is committed and equal to HEAD",
     lambda m: "final_run_manifest_h" in m and (" is not committed" in m or " differs from the committed" in m), False),
    ("frozen assets match docs/eval/frozen_assets.json (examples, skill folder, system prompt)", _starts("frozen assets: "), True),
    ("no model-address or credential variable (environment and .env), no read gate in .env",
     lambda m: " it changes where the model client sends requests" in m or "the read gates are never set in a file" in m,
     False),
    ("git commands succeed", _starts("a git command failed"), False),
)
PER_HALF_ITEMS = (   # (item name with {half}, which messages)
    ("no manifest yet for half {half} of this group", lambda m: "final_run_manifest_h" in m and " exists: half " in m),
    ("fewer than two earlier attempts of half {half} of this group", _starts("two attempts exist already")),
)
HALF: int | None = None          # --half: check one half only (default: both)


def layer_static(rehearsal: bool, refusals=None, halves=None) -> list[Item]:
    """Layer 1: run_test_once.refusals(half, group) for each half of the group checked, item by item. A message no
    item knows is its own failing item (a new refusal added there is never passed over here). Behaviour variables
    allowed for the group are not counted."""
    if refusals is None:
        import run_test_once
        refusals = run_test_once.refusals
    g = group()["group"]
    halves = halves or ((HALF,) if HALF else (1, 2))
    try:
        per = {h: list(refusals(h, g)) for h in halves}
    except Exception as e:  # noqa: BLE001 - the check itself could not run: a failure, never a pass
        return [Item("refusal check of run_test_once.py ran", False, f"{type(e).__name__}: {e}")]
    allowed = GROUP_ALLOWED_ENV.get(g, set())
    out = []
    half_msgs = {h: [m for m in ms if any(f(m) for _, f in PER_HALF_ITEMS)] for h, ms in per.items()}
    msgs = [m for m in per[halves[0]] if m not in half_msgs[halves[0]]]
    for name, take, soft in STATIC_ITEMS:
        hit = [m for m in msgs if take(m)]
        msgs = [m for m in msgs if m not in hit]
        out.append(Item(name, not hit, "; ".join(hit), report_only=rehearsal and soft))
    for h in halves:
        for name, take in PER_HALF_ITEMS:
            hit = [m for m in half_msgs[h] if take(m)]
            out.append(Item(name.format(half=h), not hit, "; ".join(hit)))
    env = [m for m in msgs if m.startswith("FL_") or m.startswith("a behaviour-changing")]
    msgs = [m for m in msgs if m not in env]
    env = [m for m in env if m.split("=")[0].split(" ")[0] not in allowed]
    out.append(Item("no behaviour-changing variable set (environment and .env)", not env, "; ".join(env)))
    out += [Item("other refusal of run_test_once.py", False, m) for m in msgs]
    return out


# ---------------------------------------------------------------------------------------------- layer 2

MODULES = ("anthropic", "httpx", "yaml", "pandas", "openpyxl", "pydantic", "presidio_analyzer",
           "freight_lineitems.pipeline", "freight_lineitems.db", "freight_lineitems.rollup", "freight_lineitems.ledger",
           "freight_lineitems.flag_types", "freight_lineitems.terms", "freight_lineitems.charge_map",
           "freight_lineitems.local_backend", "freight_lineitems.review_views")
SYN_SENTENCE = "Per Dana Whitfield (dana.whitfield@example.com): LIFTGATE $75.00 added, DETENTION 2 HRS @ $50.00"


def _redaction_item() -> Item:
    from freight_lineitems.textprep import normalize, redact, redaction_engine
    try:
        red, n_p, n_e = redact(normalize(SYN_SENTENCE))
    except Exception as e:  # noqa: BLE001
        return Item("redaction engine", False, f"{redaction_engine()}: {type(e).__name__}: {e}")
    ok = n_e == 1 and "example.com" not in red and "$75.00" in red and "$50.00" in red
    return Item("redaction engine", ok, f"{redaction_engine()}: {n_p} name(s), {n_e} email(s) replaced in one "
                f"synthetic sentence, amounts {'kept' if '$75.00' in red and '$50.00' in red else 'ALTERED'}")


def _config_item() -> Item:
    import yaml
    from freight_lineitems.config import CONFIG_DIR
    bad = []
    for p in sorted(CONFIG_DIR.glob("*.yaml")):
        try:
            yaml.safe_load(p.read_text())
        except Exception as e:  # noqa: BLE001
            bad.append(f"{p.name}: {type(e).__name__}")
    try:
        from freight_lineitems import flag_types, terms  # noqa: F401  (both load their files at import)
        from freight_lineitems.rollup import rollup_switches
        sw = rollup_switches()
    except Exception as e:  # noqa: BLE001
        return Item("config files and roll-up switches", False, "; ".join(bad + [f"{type(e).__name__}: {e}"]))
    n = len(list(CONFIG_DIR.glob("*.yaml")))
    return Item("config files and roll-up switches", not bad,
                "; ".join(bad) if bad else f"{n} yaml files read; switches " + ", ".join(f"{k}={v}" for k, v in sw.items()))


def trial_records():
    """The 12 trial claims by TRIAL_RULE (all their rows: order copies included)."""
    from freight_lineitems.records import group_explanations, load_mock_r3
    d = _mock_dir()
    ctrl = set()
    for line in (d / "ground_truth_open.jsonl").read_text().splitlines():
        g = json.loads(line)
        if g.get("is_control") and not (g.get("injection") or {}).get("present"):
            ctrl.update(g["row_ids"])
    by: dict[str, list] = {}
    for r in load_mock_r3(d / "mock_records_open.jsonl"):
        by.setdefault(r.shipment_key, []).append(r)
    keys = sorted((k for k, rs in by.items() if all(r.raw["row_id"] in ctrl for r in rs)),
                  key=lambda k: hashlib.sha256((TRIAL_SALT + k).encode()).hexdigest())
    out, n = [], 0
    for k in keys:
        c = len(group_explanations(by[k]))
        if n + c <= TRIAL_CLAIMS:
            out += by[k]
            n += c
        if n == TRIAL_CLAIMS:
            break
    if n != TRIAL_CLAIMS:
        raise ValueError(f"the trial rule gives {n} claims, not {TRIAL_CLAIMS}")
    return out


def layer_local(est: float, test_claims: int) -> list[Item]:
    out = []
    bad = []
    for m in MODULES:
        try:
            importlib.import_module(m)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{m} ({type(e).__name__})")
    out.append(Item("dependencies import", not bad, "; ".join(bad) or f"{len(MODULES)} modules"))
    out.append(_redaction_item())
    out.append(_config_item())
    from freight_lineitems import config, pipeline
    RUNS_DIR = pipeline.RUNS_DIR                  # where run_batch writes
    _, src = config.examples_file()
    out.append(Item("worked examples", src == "dev_redacted", f"examples_source = {src} (the frozen run uses "
                    "dev_redacted, data/interim/skill/examples.json)"))
    try:
        n = len(trial_records())
        out.append(Item("trial records", True, f"{n} rows, {TRIAL_CLAIMS} claims ({TRIAL_RULE})"))
    except Exception as e:  # noqa: BLE001
        out.append(Item("trial records", False, f"{type(e).__name__}: {e}"))
    try:
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=RUNS_DIR, prefix=".readiness-", delete=True) as f:
            f.write(b"x")
            f.flush()
        free = shutil.disk_usage(RUNS_DIR).free / 1e9
        out.append(Item("runs folder writable, disk space", free >= MIN_FREE_GB,
                        f"{_rel(RUNS_DIR)} writable; {free:.1f} GB free (need {MIN_FREE_GB:.1f})"))
    except OSError as e:
        out.append(Item("runs folder writable, disk space", False, f"{type(e).__name__}: {e}"))
    from freight_lineitems import budget
    need = round(est * (test_claims + TRIAL_CLAIMS), 4)
    if group()["group"] == "local":
        out.append(Item("budget", True, "local model: no API cost"))
    else:
        with trial_ledger():
            ok, msg = budget.check_estimate(need)
        out.append(Item("budget", ok, f"test split {test_claims} claims + trial {TRIAL_CLAIMS} at ${est}/claim: {msg}"))
    return out


# ---------------------------------------------------------------------------------------------- layer 3

def layer_model(make_anthropic=None, make_local=None) -> tuple[list[Item], dict]:
    """One tiny Sonnet call, or the local server's probe and the model digest, or both (hybrid). Returns (items,
    facts for the record)."""
    g = group()["group"]
    items, facts = [], {}
    if g in ("local", "hybrid"):
        it, f = _model_local(make_local)
        items, facts = items + it, facts | f
        if any(not i.ok for i in it):
            return items, facts
    if g in ("sonnet", "hybrid"):
        it, f = _model_sonnet(make_anthropic)
        items, facts = items + it, facts | f
    return items, facts


def _model_sonnet(make_anthropic=None) -> tuple[list[Item], dict]:
    import anthropic
    from freight_lineitems.llm_client import _load_dotenv, model_settings
    model = model_settings()["model"]
    if make_anthropic is None:
        _load_dotenv()
        make_anthropic = lambda: anthropic.Anthropic(max_retries=0, timeout=30)  # noqa: E731
    try:
        r = make_anthropic().messages.create(model=model, max_tokens=8,
                                             messages=[{"role": "user", "content": "Reply with the word OK."}])
    except anthropic.APIStatusError as e:
        return [Item("API key and model", False, f"HTTP {e.status_code} ({type(e).__name__}) for model {model}")], {}
    except anthropic.APIError as e:
        return [Item("API key and model", False, f"{type(e).__name__} for model {model}")], {}
    served = getattr(r, "model", None)
    ok = served == model
    return [Item("API key and model", ok, f"model {served} (configured {model}), stop {r.stop_reason}, "
                 f"{r.usage.input_tokens} in / {r.usage.output_tokens} out tokens")], {"model_served": served}


def _model_local(make_local=None) -> tuple[list[Item], dict]:
    """The local client exactly as the run builds it (run_groups.local_client: settings from code and config, the
    start-up probe, then the digest against config/local_models.yaml)."""
    from freight_lineitems import run_groups
    try:
        entry = run_groups.local_entry()
    except Exception as e:  # noqa: BLE001
        return [Item("local model in config/local_models.yaml", False, f"{type(e).__name__}: {e}")], {}
    items = [Item("local model in config/local_models.yaml", True, f"{run_groups.LOCAL_MODEL}, digest locked "
                  f"{entry.get('digest') or 'none'}")]
    try:
        c = (make_local or run_groups.local_client)()
    except SystemExit as e:                       # LocalPreflightError: unreachable, too old, probe not valid, digest
        name = "model digest" if "digest" in str(e) else "server and start-up probe"
        return items + [Item(name, False, str(e))], {}
    except Exception as e:  # noqa: BLE001
        return items + [Item("server and start-up probe", False, f"{type(e).__name__}: {e}")], {}
    pre = getattr(c, "preflight_result", None) or {}
    items.append(Item("server and start-up probe", True, f"Ollama {pre.get('ollama_version')} (min "
                      f"{pre.get('min_version')}), probe {pre.get('probe')}, {c.url}"))
    items.append(Item("model digest", True, f"server {c.digest}, locked {entry.get('digest')}"))
    return items, {"ollama_version": pre.get("ollama_version"), "digest": c.digest}


# ---------------------------------------------------------------------------------------------- layer 4

def layer_trial(records, est: float, workers: int, make_local=None, make_sonnet=None) -> tuple[list[Item], dict]:
    """The trial run through pipeline.run_batch with the group. Counts only."""
    from freight_lineitems import pipeline
    from freight_lineitems.pipeline import CountCheckFailed, run_batch
    from freight_lineitems.history_sources import NO_HISTORY
    facts: dict = {}
    try:
        with trial_ledger():
            t0 = time.monotonic()
            run_id, results = run_batch(records, TRIAL_RUN_NAME, 0.0 if group()["group"] == "local" else est,
                                        workers=workers, prior_history=NO_HISTORY, group=group()["group"],
                                        make_local=make_local, make_sonnet=make_sonnet,
                                        note=f"task 37: readiness trial (public mock), group {group()['group']}")
            seconds = round(time.monotonic() - t0, 1)
    except CountCheckFailed as e:
        return [Item("trial run", False, f"count check failed: {e}")], facts
    except Exception as e:  # noqa: BLE001
        return [Item("trial run", False, f"{type(e).__name__}: {str(e)[:300]}")], facts
    info = json.loads((pipeline.RUNS_DIR / run_id / "run_info.json").read_text())
    c = info["counts"]
    faults = Counter(code for r in results for code in {f["code"] for f in r["judgment"]["flags"]} & set(FAULT_CODES))
    bad = sum(1 for r in results if {f["code"] for f in r["judgment"]["flags"]} & set(FAULT_CODES))
    cost = (info.get("ledger_entry") or {}).get("cost_usd")
    g = info.get("group") or {}
    by_model = Counter((r["process"].get("model_route") or {}).get("reading_model") for r in results)
    facts = {"run_id": run_id, "group": group()["group"], "claims_in": c["claims_in"], "claims_stored": c["claims_stored"],
             "shipments_in": c["shipments_in"], "shipments_stored": c["shipments_stored"], "rows": len(records),
             "claims_with_failure_flag": bad, "failure_flags": dict(faults), "cost_usd": cost, "seconds": seconds,
             "final_reading_by_model": dict(by_model), "sent_to_sonnet": g.get("sent_to_sonnet"),
             "sent_to_sonnet_because": g.get("sent_to_sonnet_because"),
             "csv_export": info.get("csv_export")}       # task 49 (F02): recorded; a failure does not fail a run
    sent = (f", {g.get('sent_to_sonnet')} claims read again by Sonnet"
            + (f" ({', '.join(f'{k} {v}' for k, v in sorted((g.get('sent_to_sonnet_because') or {}).items()))})"
               if g.get("sent_to_sonnet") else "")) if g.get("sent_on_to") else ""
    return [Item("trial run", True, f"run {run_id}, {seconds} s, cost ${cost if cost is not None else '?'}; final "
                 f"readings by model: {', '.join(f'{k} {v}' for k, v in sorted(by_model.items()))}{sent}; CSV export "
                 f"{'written' if (info.get('csv_export') or {}).get('ok') else 'FAILED (the run is kept; rebuild: ' + str((info.get('csv_export') or {}).get('rebuild')) + ')'}"),
            Item("no claim with a failure flag", bad == 0,
                 f"{bad} of {c['claims_in']}" + (f" ({', '.join(f'{k} {v}' for k, v in sorted(faults.items()))})" if faults else "")),
            Item("counts in = stored", bool(c["ok"]), f"claims {c['claims_stored']}/{c['claims_in']}, shipments "
                 f"{c['shipments_stored']}/{c['shipments_in']}")], facts


# ---------------------------------------------------------------------------------------------- driver

LAYER_NAMES = {1: "static", 2: "local", 3: "model", 4: "trial"}


def run(rehearsal: bool = False, through: int = 4, est: float = 0.02, test_claims: int = TEST_CLAIMS,
        workers: int | None = None, *, refusals=None, make_anthropic=None, make_local=None, records=None,
        out=print, group_name: str = "sonnet", make_local_trial=None, make_sonnet_trial=None) -> dict:
    """The four layers in order for one group, stopping at the first that fails or after `through`. Returns the
    record."""
    import subprocess
    global GROUP
    GROUP = group_name
    g = group()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    rec = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": commit, "rehearsal": rehearsal,
           "through": through, **g, "layers": [], "trial": None, "model_facts": None}
    out(f"readiness check: group {g['group']} (backend {g['backend']}, model {g['model']}), commit {commit[:12]}"
        + (", REHEARSAL" if rehearsal else ""))
    stop = None
    for n in (1, 2, 3, 4):
        if n > through:
            stop = f"stopped after layer {through} (--through {through}); layers {', '.join(str(k) for k in range(through + 1, 5))} not run"
            break
        out(f"layer {n} {LAYER_NAMES[n]}")
        if n == 1:
            items = layer_static(rehearsal, refusals)
        elif n == 2:
            items = layer_local(est, test_claims)
        elif n == 3:
            items, rec["model_facts"] = layer_model(make_anthropic, make_local)
        else:
            items, rec["trial"] = layer_trial(records if records is not None else trial_records(), est, workers or 6,
                                              make_local_trial, make_sonnet_trial)
        for it in items:
            out(it.line())
        failed = [it for it in items if it.counted_fail()]
        rec["layers"].append({"layer": n, "name": LAYER_NAMES[n], "ok": not failed, "items": [it.as_dict() for it in items]})
        if failed:
            stop = f"layer {n} {LAYER_NAMES[n]} failed: {', '.join(it.name for it in failed)}"
            later = list(range(n + 1, 5))
            if later:
                stop += f"; layers {', '.join(map(str, later))} not run"
            break
    ready = stop is None
    tail = " (rehearsal: tag and clean tree not counted)" if rehearsal else ""
    rec["verdict"] = ("READY" + tail) if ready else f"NOT READY: {stop}" + (" (rehearsal)" if rehearsal else "")
    READINESS_DIR.mkdir(parents=True, exist_ok=True)
    with (READINESS_DIR / "records.jsonl").open("a") as f:
        f.write(json.dumps(rec, default=str) + "\n")
    out(rec["verdict"])
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rehearsal", action="store_true", help="before the freeze: tag and clean tree reported, not counted")
    ap.add_argument("--through", type=int, default=4, choices=(1, 2, 3, 4), help="stop after this layer")
    ap.add_argument("--est", type=float, default=0.02, help="USD per claim, as run_test_once.py --est")
    ap.add_argument("--test-claims", type=int, default=TEST_CLAIMS)
    ap.add_argument("--workers", type=int, default=None, help="Sonnet workers of the trial (default 6; the local model "
                    "uses its configured slots)")
    ap.add_argument("--group", required=True, choices=("sonnet", "local", "hybrid"),
                    help="the group of the test-split run to check (run_test_once.py --group)")
    ap.add_argument("--half", type=int, choices=(1, 2), help="layer 1: check this half only (default: both halves)")
    a = ap.parse_args()
    global HALF
    HALF = a.half
    rec = run(a.rehearsal, a.through, a.est, a.test_claims, a.workers, group_name=a.group)
    return 0 if rec["verdict"].startswith("READY") else 1


if __name__ == "__main__":
    sys.exit(main())
