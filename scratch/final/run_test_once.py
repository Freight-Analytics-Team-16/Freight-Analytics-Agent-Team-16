"""Task 25 section 3.2, method step 2 (docs/eval/final_check_method.md section 1; task 37: section 7): run the frozen
system on the held-out test split and write the manifest. THE PROJECT OWNER RUNS THIS; it calls the model API and
costs money (the Sonnet and hybrid groups), or uses the GPU machine (the local and hybrid groups).

Task 37: the test split is cut into two halves (`test_half`, method 7.1: whole shipments, by a salted hash of the
shipment id, each shipment to the half with fewer claims so far), and each half is run once by each of three groups
(freight_lineitems/run_groups.py): `sonnet` (the default path, unchanged), `local` (gemma4:e2b only) and `hybrid`
(gemma4:e2b first, Model unsure and No reading claims read again by Sonnet). Six runs, six manifests. The group and
the half are named on the command line (`--group`, `--half`); no environment variable selects or configures a group,
and the local backend's settings are fixed in run_groups.py. Before the test split is read, a local or hybrid run
builds the local client: the server must pass the start-up check and the model's digest must equal the one locked in
config/local_models.yaml, or the run is refused.

Refuses unless all hold:
- --owner-allows-held-out-split is given and FL_ALLOW_TEST_SPLIT=1 is set;
- the tag `final-frozen` exists, the tracked tree has no changes, and HEAD differs from the tagged commit only in
  run manifests (docs/eval/final_run_manifest_h*.json): the run is the frozen system, and the manifests of earlier
  runs may be committed in between;
- no behaviour-changing environment variable is set, in the environment or in .env (FL_SCREENING, FL_LLM_BACKEND,
  FL_LOCAL_MODEL, ...: the one list `pipeline.BEHAVIOUR_ENV`, which run_record records as env_overrides; tasks 30, 31).
  This holds for every group: the local groups need none of them;
- no variable that changes where the Anthropic client sends its requests or how it authenticates is set, in the
  environment or in .env (every ANTHROPIC_* other than ANTHROPIC_API_KEY, the proxy variables, SSL_CERT_FILE /
  SSL_CERT_DIR; task 38, audit A04 / F-07), and .env does not name FL_ALLOW_TEST_SPLIT or FL_ALLOW_RAW;
- the frozen assets match docs/eval/frozen_assets.json, written at the freeze by scratch/final/freeze_assets.py
  (task 38, audit A05 / F-04): the worked examples come from the redacted dev file (never the synthetic fallback)
  and the examples file, the skill folder and the system prompt have the SHA-256 recorded there;
- every run manifest already written is committed and equal to HEAD (task 38, audit F-06);
- every git command succeeds (task 38, audit F-13: a failing git command refuses the run);
- the one-run manifest of the design before task 37 (docs/eval/final_run_manifest.json) does not exist;
- no manifest exists yet for this half and group (one run each). If an earlier attempt of the same half and group
  died before writing its manifest, the attempt's run directory is kept, counted in the new manifest, and the run may
  be started once more (method: "rerun once"); a third attempt is refused.

Writes docs/eval/final_run_manifest_h<half>_<group>.json (tracked; ids, counts, costs and checksums, no text): tag,
frozen commit and HEAD, group, half, run id, number of claims and shipments, claims read again by Sonnet (hybrid),
cost, earlier attempts, the SHA-256 of records.jsonl, shipments.jsonl and the test CSV, and the SHA-256 of the half's
sorted shipment ids. Task 38 adds: --est and --workers; the budget (ledger file, spent before, cap, reserved, this
run's cost); the claims with a No reading flag by code and the screening failures (F-10); the claims stopped by the
budget, before any model call and part-way (A09; task 41, R03 / N-06); the three frozen-asset fingerprints (A05); the Anthropic client's base URL (A04); the Ollama version
and the model names the API returned (F-15). Commit it before the next run and before importing the annotation.

Budget (task 38, audit A01 / F-01): the run appends its ledger entry to the git-ignored budget.FINAL_LEDGER, never
to the tracked docs/autorun/budget_ledger.jsonl, so the tracked tree stays the frozen commit; its budget check reads
the tracked ledger (spent up to the freeze) plus FINAL_LEDGER (the earlier test-split runs). Task 41 (audit N-01):
the reservation (--est x claims) is checked when the run starts; during the run a new model call is stopped only
when the cumulative spending (both ledgers, this run's measured cost and a margin for the calls in flight) would pass
the budget cap (pipeline._CapGuard); the claims stopped are sent to a person (RUN.MODEL.ERROR, stage budget). The
sonnet and hybrid groups refuse an --est below EST_MIN (0.01), so a mistyped estimate cannot make the reservation
meaningless.

Usage (owner only), once per half and group, in the order of docs/eval/test_day_runbook.md:
  FL_ALLOW_TEST_SPLIT=1 uv run python scratch/final/run_test_once.py --owner-allows-held-out-split --group sonnet --half 1 --est 0.03
  uv run python scratch/final/run_test_once.py --check --group local --half 1   # read-only: no test read, no model call
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
MANIFEST = ROOT / "docs" / "eval" / "final_run_manifest.json"     # the one-run design before task 37: must not exist
TAG, RUN_NAME = "final-frozen", "finalTest"
GROUPS = ("sonnet", "local", "hybrid")          # = freight_lineitems.run_groups.GROUPS (checked in the tests)
HALVES = (1, 2)
HALF_SALT = "test-half-v1:"                      # method 7.1


class GitError(RuntimeError):
    """A git command failed (task 38, audit F-13): the run is refused, never treated as 'no change'."""


def git(*a: str, ok: tuple[int, ...] = (0,)) -> str:
    r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    if r.returncode not in ok:
        raise GitError(f"git {' '.join(a)} failed ({r.returncode}): {r.stderr.strip()[:200]}")
    return r.stdout.strip()


def git_code(*a: str) -> int:
    """The return code of a git command whose code is the answer (diff --quiet, ls-files --error-unmatch); a code
    other than 0 or 1 is an error."""
    r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    if r.returncode not in (0, 1):
        raise GitError(f"git {' '.join(a)} failed ({r.returncode}): {r.stderr.strip()[:200]}")
    return r.returncode


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_path(half: int, group: str) -> Path:
    return ROOT / "docs" / "eval" / f"final_run_manifest_h{half}_{group}.json"


def run_name(half: int, group: str) -> str:
    """The run name of one half and group, by which its earlier attempts are found: finalTest1Sonnet, finalTest2Hybrid."""
    return f"{RUN_NAME}{half}{group.capitalize()}"


def earlier_attempts(half: int, group: str) -> list[str]:
    from freight_lineitems.config import RUNS_DIR
    if not RUNS_DIR.is_dir():                     # task 32: a clean checkout has no runs folder yet (no attempt)
        return []
    name = run_name(half, group)
    return sorted(p.name for p in RUNS_DIR.iterdir() if p.is_dir() and f"-{name}-" in p.name)


def frozen_commit() -> str | None:
    """The commit the tag points to (None when the tag does not exist)."""
    return git("rev-parse", "--verify", "--quiet", f"refs/tags/{TAG}^{{commit}}", ok=(0, 1)) or None


def changed_since_freeze() -> list[str]:
    """Tracked files that differ between the tagged commit and HEAD, other than the run manifests of task 37."""
    names = git("diff", "--name-only", TAG, "HEAD").splitlines()
    return [n for n in names if n and not (n.startswith("docs/eval/final_run_manifest_h") and n.endswith(".json"))]


def test_half(records: list, half: int) -> list:
    """Method 7.1: the rows of one half of the test split. Whole shipments (every row of a shipment in the same half),
    taken in the order of sha256(HALF_SALT + shipment id); each shipment goes to the half with fewer claims so far
    (half 1 on a tie). Reads only the shipment ids and the grouping of rows into claims, never the text."""
    from freight_lineitems.records import group_explanations
    by: dict[str, list] = {}
    for r in records:
        by.setdefault(r.shipment_key, []).append(r)
    order = sorted(by, key=lambda k: hashlib.sha256((HALF_SALT + k).encode()).hexdigest())
    n = {1: 0, 2: 0}
    out: dict[int, list] = {1: [], 2: []}
    for k in order:
        h = 1 if n[1] <= n[2] else 2
        out[h] += by[k]
        n[h] += len(group_explanations(by[k]))
    return out[half]


def half_ids_sha(shipment_ids) -> str:
    """SHA-256 of the sorted shipment ids of one half, one per line (the manifest's half_shipment_ids)."""
    return hashlib.sha256("\n".join(sorted(shipment_ids)).encode()).hexdigest()


# Task 38 (audit A04 / F-07): variables that change where the Anthropic client sends requests or how it authenticates
# (anthropic SDK: ANTHROPIC_BASE_URL, ANTHROPIC_AUTH_TOKEN, ANTHROPIC_CUSTOM_HEADERS, ANTHROPIC_PROFILE,
# ANTHROPIC_CONFIG_DIR, the identity-federation and cloud-provider variables, ...; httpx: the proxy and CA variables).
# Every ANTHROPIC_* name is refused except the key itself, so a variable a later SDK adds is refused too.
ROUTE_ENV_ALLOWED = ("ANTHROPIC_API_KEY",)
ROUTE_ENV_EXACT = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy",
                   "SSL_CERT_FILE", "SSL_CERT_DIR")
OFFICIAL_BASE_URL = "https://api.anthropic.com"


def route_variable(name: str) -> bool:
    return (name.startswith("ANTHROPIC_") and name not in ROUTE_ENV_ALLOWED) or name in ROUTE_ENV_EXACT


def manifests_on_disk() -> list[Path]:
    return sorted((ROOT / "docs" / "eval").glob("final_run_manifest_h*_*.json"))


def manifest_problems() -> list[str]:
    """Task 38 (audit F-06): every run manifest already written must be committed and equal to HEAD before the next
    run (method 7.1: "each with its own manifest committed before the next run")."""
    out = []
    for m in manifests_on_disk():
        rel = str(m.relative_to(ROOT))
        if git_code("ls-files", "--error-unmatch", rel):
            out.append(f"{rel} is not committed: commit each run's manifest before the next run")
        elif git_code("diff", "--quiet", "HEAD", "--", rel):
            out.append(f"{rel} differs from the committed version: commit it before the next run")
    return out


def refusals(half: int | None = None, group: str | None = None) -> list[str]:
    """Why a run would be refused (empty: it would run). The manifest and attempt checks of one half and group need
    both (the readiness check passes them per half, task 38 T-14). A failing git command is itself a refusal (F-13)."""
    try:
        return _refusals(half, group)
    except GitError as e:
        return [f"a git command failed, so the frozen state cannot be checked: {e}"]


def _refusals(half: int | None, group: str | None) -> list[str]:
    import os
    out = []
    if MANIFEST.exists():
        out.append(f"{MANIFEST.relative_to(ROOT)} exists: the test split has been run already (the one-run design)")
    if half is not None and group is not None:
        m = manifest_path(half, group)
        if m.exists():
            rel = m.relative_to(ROOT) if m.is_relative_to(ROOT) else Path("docs/eval") / m.name
            out.append(f"{rel} exists: half {half} has been run by group {group} already (one run each)")
        if len(earlier_attempts(half, group)) >= 2:
            out.append(f"two attempts exist already ({earlier_attempts(half, group)}): no third attempt")
    if not frozen_commit():
        out.append(f"HEAD is not tagged {TAG!r}: freeze and tag first (method step 1)")
    else:
        moved = changed_since_freeze()
        if moved:
            out.append(f"HEAD is not tagged {TAG!r}: files changed since the freeze other than run manifests "
                       f"({', '.join(moved[:5])}{' ...' if len(moved) > 5 else ''})")
    if git("status", "--porcelain", "--untracked-files=no"):
        out.append("the tracked tree has changes: the run must be the frozen commit")
    out += manifest_problems()
    # task 30 section 10: no behaviour-changing environment variable (the list pipeline.run_record records)
    from freight_lineitems.pipeline import run_record
    try:
        env = run_record({}).get("env_overrides") or {}
    except ValueError as e:                       # an invalid value: the variable is set all the same
        env = {}
        out.append(f"a behaviour-changing environment variable has an invalid value ({e}); unset it")
    # task 31 section 5: the same list (pipeline.BEHAVIOUR_ENV, the only entry), also when .env would set one. A
    # variable named in .env is reported by name only; no value of .env is printed. (Task 38: .env no longer puts any
    # of them into the environment, but naming one there is still refused, so .env cannot hide a setting.)
    from freight_lineitems.pipeline import behaviour_env_in_dotenv
    in_dotenv = behaviour_env_in_dotenv()
    for k, v in sorted(env.items()):
        if k in in_dotenv:
            out.append(f"{k} is set (also named in .env): it changes how the run behaves; unset it so the run uses the "
                       "frozen configuration")
        else:
            out.append(f"{k}={v!r} is set: it changes how the run behaves; unset it so the run uses the frozen configuration")
    for k in in_dotenv:
        if k not in env:
            out.append(f"{k} is set in .env: it changes how the run behaves; remove it from .env so the run uses the "
                       "frozen configuration")
    # task 38 (A04 / F-07): where the model client sends requests and how it authenticates; the read gates in .env
    from freight_lineitems.llm_client import dotenv_forbidden, dotenv_names
    for k in sorted(k for k in os.environ if route_variable(k)):
        out.append(f"{k} is in the environment: it changes where the model client sends requests or how it "
                   "authenticates; unset it")
    for k in sorted({k for k in dotenv_names() if route_variable(k)}):
        out.append(f"{k} is named in .env: it changes where the model client sends requests or how it "
                   "authenticates; remove it from .env")
    for k in dotenv_forbidden():
        out.append(f"{k} is named in .env: the read gates are never set in a file; remove it from .env")
    # task 38 (A05 / F-04): the worked examples, the skill folder and the system prompt are the frozen ones
    import freeze_assets
    out += freeze_assets.problems()
    return out


def _estimate(v: str) -> float:
    from freight_lineitems.budget import check_estimate_value
    try:
        return check_estimate_value(float(v))
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))


EST_MIN = 0.01        # task 41 (audit N-01): the lowest --est the sonnet and hybrid groups accept (USD per claim)


def estimate_problems(group: str | None, est: float) -> list[str]:
    """Task 41 (audit N-01): the sonnet and hybrid groups pay for Sonnet calls; an estimate below EST_MIN is refused."""
    if group in ("sonnet", "hybrid") and est < EST_MIN:
        return [f"--est {est} is below {EST_MIN} USD per claim: the {group} group reads with Sonnet (about $0.014 per "
                "claim); use the runbook's --est 0.03"]
    return []


def cap_problems(environ=None) -> list[str]:
    """Task 49 (audits E-05 / E-14): a formal run needs FL_BUDGET_CAP_USD set (the runbook's 180), as a finite number
    above 0, so that the six runs cannot fall back to the default cap of budget.py without anyone noticing."""
    import math
    import os
    v = (os.environ if environ is None else environ).get("FL_BUDGET_CAP_USD")
    if v is None or not v.strip():
        return ["FL_BUDGET_CAP_USD is not set: export it as the runbook says (step 0) before every run"]
    try:
        cap = float(v)
    except ValueError:
        return [f"FL_BUDGET_CAP_USD is not a number ({v!r})"]
    if not math.isfinite(cap) or cap <= 0:
        return [f"FL_BUDGET_CAP_USD must be a finite number above 0 ({v!r})"]
    return []


def _workers(v: str) -> int:
    n = int(v)
    if n < 1:
        raise argparse.ArgumentTypeError("--workers must be at least 1")
    return n


def sonnet_base_url() -> str:
    """The base URL of the Anthropic client a run would build (no request is sent; task 38, audit A04)."""
    from freight_lineitems import llm_client
    return str(llm_client.anthropic_client().base_url)


def claim_counts(results: list[dict]) -> dict:
    """Task 38 (audit F-10): claims with a No reading flag (and by code), claims whose screening call failed, claims
    the budget stopped, and the claims by the review types of their own flags. Task 41 (R03 / N-06): a claim stopped
    by the budget, before any model call (model_calls 0) or part-way, counts in claims_stopped_by_budget (and in one
    of the two parts), never as a screening failure."""
    from collections import Counter
    no_read, by_type = Counter(), Counter()
    n_no = screen_failed = stopped = before = 0
    for r in results:
        fl = r["judgment"]["flags"]
        nr = sorted({f["code"] for f in fl if f.get("review_type") == "NO_READING"})
        n_no += bool(nr)
        no_read.update(nr)
        by_type.update({f["review_type"] for f in fl if f.get("review_type")})
        screen_failed += any(f["code"] == "RUN.SCREEN.FAILED" for f in fl)
        stop = [d for d in r["judgment"].get("diagnostics") or []
                if d.get("code") == "RUN.MODEL.ERROR" and (d.get("evidence") or {}).get("stage") == "budget"]
        stopped += bool(stop)
        before += any((d.get("evidence") or {}).get("model_calls") == 0 for d in stop)
    return {"claims_with_no_reading": n_no, "no_reading_by_code": dict(sorted(no_read.items())),
            "claims_with_screening_failed": screen_failed, "claims_stopped_by_budget": stopped,
            "claims_stopped_by_budget_before_any_call": before, "claims_stopped_by_budget_part_way": stopped - before,
            "claims_by_review_type": dict(sorted(by_type.items()))}


def main(argv: list[str] | None = None, *, make_local=None, make_sonnet=None) -> dict | None:
    """`make_local` / `make_sonnet` replace the readers' construction; only tests and the rehearsal in a temporary
    clone pass them (not reachable from the command line or the environment)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner-allows-held-out-split", action="store_true")
    ap.add_argument("--group", choices=GROUPS, help="sonnet, local or hybrid (method 7.1); required to run")
    ap.add_argument("--half", type=int, choices=HALVES, help="1 or 2 (method 7.1); required to run")
    ap.add_argument("--est", type=_estimate, default=0.03, help="estimated USD per claim for the budget check, a "
                    "finite number >= 0, at least 0.01 for the sonnet and hybrid groups (round-4 mock: $1.71 for 122 "
                    "explanations = $0.014; task 41: the runbook uses 0.03); the local group books 0, the hybrid group "
                    "reserves the Sonnet estimate for every claim; recorded in the manifest")
    ap.add_argument("--workers", type=_workers, default=6, help="Sonnet workers (the local model uses its configured "
                    "slots); recorded in the manifest")
    ap.add_argument("--check", action="store_true", help="only list what would be refused; reads nothing of the test split")
    a = ap.parse_args(argv)
    problems = refusals(a.half, a.group)
    missing = [] if a.group and a.half else ["--group and --half are required to run (method 7.1)"]
    missing += estimate_problems(a.group, a.est)
    missing += cap_problems()
    if a.check:
        print("would run" if not problems + missing else "would refuse:\n  " + "\n  ".join(problems + missing))
        return None
    if problems + missing:
        raise SystemExit("refused:\n  " + "\n  ".join(problems + missing))
    from freight_lineitems import budget, run_groups
    from freight_lineitems.local_backend import LocalPreflightError
    if a.group in ("local", "hybrid"):           # before the test split is read: server, probe and digest
        try:
            (make_local or run_groups.local_client)()
        except LocalPreflightError as e:
            raise SystemExit(f"refused:\n  local model check failed: {e}")
    if a.group in ("sonnet", "hybrid") and make_sonnet is None:   # task 38 (A04): the client's address, before any read
        url = sonnet_base_url()
        if url.rstrip("/") != OFFICIAL_BASE_URL:
            raise SystemExit(f"refused:\n  the Anthropic client would send requests to {url}, not {OFFICIAL_BASE_URL}")
    import final_check as F
    import freeze_assets
    from freight_lineitems.config import PROTECTED_READS, RUNS_DIR
    from freight_lineitems.pipeline import run_batch
    from freight_lineitems.records import group_explanations
    before = earlier_attempts(a.half, a.group)
    records = test_half(F.load_split("test", a.owner_allows_held_out_split), a.half)   # refuses without both switches
    est = 0.0 if a.group == "local" else a.est
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with budget.side_ledger(budget.FINAL_LEDGER):     # task 38 (A01 / F-01): the tracked ledger is never written
        spent_before = budget.spent_usd()
        run_id, results = run_batch(records, run_name(a.half, a.group), est, workers=a.workers, group=a.group,
                                    note=f"task 37: final test run, half {a.half}, group {a.group} (once)",
                                    make_local=make_local, make_sonnet=make_sonnet, stop_at_cap=True)
    rd = RUNS_DIR / run_id
    info = json.loads((rd / "run_info.json").read_text())
    g = info.get("group") or {}
    sonnet_facts = (g.get("first") if a.group == "sonnet" else g.get("sent_on_to")) or {}
    entry = info.get("ledger_entry") or {}
    manifest = {
        "method": "docs/eval/final_check_method.md", "tag": TAG, "frozen_commit": frozen_commit(),
        "head": git("rev-parse", "HEAD"), "group": a.group, "half": a.half,
        "started_at": started, "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_id": run_id, "n_records": info.get("n_records"), "n_claims": info.get("n_explanations"),
        "n_shipments": info.get("n_shipments"), "cost_usd": entry.get("cost_usd"),
        "est_usd_per_claim": est, "est_argument": a.est, "workers": a.workers,
        "budget": {"ledger": str(budget.FINAL_LEDGER.relative_to(ROOT)),
                   "tracked_ledger": str(budget.LEDGER.relative_to(ROOT)), "spent_before_usd": spent_before,
                   "cap_usd": budget.CAP_USD, "reserved_usd": entry.get("estimate_usd"),
                   "cost_usd": entry.get("cost_usd"), "stop": info.get("budget_stop")},
        **claim_counts(results), "earlier_attempts": before,
        "first_model": (g.get("first") or {}).get("model"), "local_digest": (g.get("first") or {}).get("digest"),
        "ollama_version": ((g.get("first") or {}).get("preflight") or {}).get("ollama_version"),
        "sonnet_base_url": sonnet_facts.get("base_url") if a.group != "local" else None,
        "models_returned": sorted({u["model"] for u in entry.get("usage") or []}),
        "sent_to_sonnet": g.get("sent_to_sonnet"), "sent_to_sonnet_because": g.get("sent_to_sonnet_because"),
        "n_claims_in_half": len(group_explanations(records)),
        "frozen_assets": freeze_assets.fingerprints(),
        "sha256": {"records.jsonl": sha256(rd / "records.jsonl"), "shipments.jsonl": sha256(rd / "shipments.jsonl"),
                   "test.csv": sha256(PROTECTED_READS[0]),
                   "half_shipment_ids": half_ids_sha({r.shipment_key for r in records})},
        "rules_version": (info.get("run_record") or {}).get("rules"),
        # task 49 (F02 / E-04): the CSV export is derived and never fails the run; a failure is recorded here and in
        # run_info.json, and the files are rebuilt from the JSON exports without a model call
        "csv_export": info.get("csv_export"),
    }
    m = manifest_path(a.half, a.group)
    m.write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps(manifest, indent=1))
    print(f"\nNext: git add {m.relative_to(ROOT)} && git commit -m 'final test run manifest: half {a.half}, {a.group}'")
    return manifest


if __name__ == "__main__":
    main()
