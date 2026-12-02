"""Task 38 (audits A06 / F-05, F-16), task 41 (audits R01, R04, N-02): one check that binds the scoring to the six
test-split runs.

`verify()` reads the six committed run manifests (docs/eval/final_run_manifest_h<half>_<group>.json, written by
run_test_once.py) and checks, stopping with every problem it finds:
1. the frozen tree (task 41, N-02; the two checks of run_test_once.py): the tag `final-frozen` exists, the tracked
   tree has no changes, and HEAD differs from the tagged commit only in run manifests, so the scoring code is the
   frozen code;
2. all six exist, each is tracked and equal to HEAD, and each names the group and half of its file name;
3. the identity fields of each are present and well formed before they are compared (task 41, R04): run id, frozen
   commit and head (40 hex digits), rules version, the four SHA-256 values (64 hex digits), the claim and shipment
   counts (whole numbers >= 0), the budget cap (a number above 0; task 49, E-05);
4. the same frozen commit (= the commit the tag points to), the same SHA-256 of the test CSV, the same rules
   version (= the rules version of the frozen configuration) and the same budget cap (task 49, E-05) in all six;
5. per half, the three groups ran the same shipments (half_shipment_ids) and the same number of claims;
6. the run folder of each manifest exists, its records.jsonl and shipments.jsonl have the SHA-256 the manifest
   recorded, every record of it carries the manifest's group (process.model_route.group), and the shipments of the
   records hash to the manifest's half_shipment_ids;
7. the counts the manifest states are the counts of its run (task 41, R01): records = n_claims = n_claims_in_half,
   shipments of the records = rows of shipments.jsonl = n_shipments; no claim twice within one run;
8. per group, the two halves share no claim and no shipment;
9. per group, the claims of the two halves together equal the claims of the annotation pack's key exactly: none
   missing, none extra, each once (task 41, R01; when a key is given);
10. the annotation pack and the key agree (task 41, R01; when the pack is given): the same item ids, each once, and
   the key names each claim once.
`check_runs()` then binds the arguments of disagreements.py: --run must be the sonnet group's two runs, and
--group-run must name exactly the three groups, each with its two runs.

`pack_numbers_match()` (F-16): every item of the annotation pack has exactly the (number id, as written) pairs of the
number table its run stored, for every run, except where that claim's spaced-number step joined or split a place
(task 49, F01 / E-01: spaced_tables.py, method section 12; such a claim is compared at claim level); any other
difference is listed and stops the import or the scoring.

Counts and ids only; nothing here prints text of a claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GROUPS = ("sonnet", "local", "hybrid")
HALVES = (1, 2)
HEX40, HEX64 = re.compile(r"[0-9a-f]{40}"), re.compile(r"[0-9a-f]{64}")
SHA_FIELDS = ("records.jsonl", "shipments.jsonl", "test.csv", "half_shipment_ids")
COUNT_FIELDS = ("n_claims", "n_claims_in_half", "n_shipments")


class ManifestError(SystemExit):
    """The runs given or found are not the six committed runs (the message lists every problem)."""


def manifest_path(half: int, group: str) -> Path:
    return ROOT / "docs" / "eval" / f"final_run_manifest_h{half}_{group}.json"


def _git_code(*a: str) -> int:
    r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    if r.returncode not in (0, 1):
        raise ManifestError(f"git {' '.join(a)} failed ({r.returncode}): {r.stderr.strip()[:200]}")
    return r.returncode


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _records(run_dir: Path) -> list[dict]:
    return [json.loads(x) for x in (run_dir / "records.jsonl").read_text().splitlines() if x.strip()]


def _rows(p: Path) -> int:
    return sum(1 for x in p.read_text().splitlines() if x.strip())


def _run_dir(run_id: str) -> Path:
    from freight_lineitems.config import RUNS_DIR
    return RUNS_DIR / run_id


def frozen_tree_problems() -> list[str]:
    """Task 41 (audit N-02): the two checks run_test_once.py makes before a run, made again before the import and the
    scoring: the tag exists, the tracked tree has no changes, HEAD differs from the tag only in run manifests."""
    import run_test_once as RT
    try:
        if not RT.frozen_commit():
            return [f"the tag {RT.TAG!r} does not exist: the scoring runs on the frozen commit"]
        out = []
        moved = RT.changed_since_freeze()
        if moved:
            out.append(f"files changed since the freeze other than run manifests ({', '.join(moved[:5])}"
                       f"{' ...' if len(moved) > 5 else ''}): the scoring code must be the frozen code")
        if RT.git("status", "--porcelain", "--untracked-files=no"):
            out.append("the tracked tree has changes: the scoring code must be the frozen code")
        return out
    except RT.GitError as e:
        return [f"a git command failed, so the frozen state cannot be checked: {e}"]


def head() -> str:
    import run_test_once as RT
    return RT.git("rev-parse", "HEAD")


def load() -> dict[str, dict[int, dict]]:
    """Checks 1 and 2: group -> half -> manifest."""
    problems, out = frozen_tree_problems(), {g: {} for g in GROUPS}
    for g in GROUPS:
        for h in HALVES:
            p = manifest_path(h, g)
            rel = str(p.relative_to(ROOT))
            if not p.exists():
                problems.append(f"{rel} does not exist: all six runs come before the import and the scoring")
                continue
            if _git_code("ls-files", "--error-unmatch", rel):
                problems.append(f"{rel} is not committed")
            elif _git_code("diff", "--quiet", "HEAD", "--", rel):
                problems.append(f"{rel} differs from the committed version")
            m = json.loads(p.read_text())
            if m.get("group") != g or m.get("half") != h:
                problems.append(f"{rel} names group {m.get('group')!r} half {m.get('half')!r}, not {g} half {h}")
            out[g][h] = m
    if problems:
        raise ManifestError("manifests rejected:\n  " + "\n  ".join(problems))
    return out


def identity_problems(m: dict) -> list[str]:
    """Check 3 (task 41, R04): the identity fields of one manifest are present and well formed."""
    out = []
    if not isinstance(m.get("run_id"), str) or not m["run_id"].strip():
        out.append("run_id is missing or empty")
    for f in ("frozen_commit", "head"):
        if not isinstance(m.get(f), str) or not HEX40.fullmatch(m[f]):
            out.append(f"{f} is not a 40-digit commit id ({m.get(f)!r})")
    if not isinstance(m.get("rules_version"), str) or not m["rules_version"].strip():
        out.append(f"rules_version is missing or empty ({m.get('rules_version')!r})")
    sha = m.get("sha256") if isinstance(m.get("sha256"), dict) else {}
    for f in SHA_FIELDS:
        if not isinstance(sha.get(f), str) or not HEX64.fullmatch(sha[f]):
            out.append(f"sha256 of {f} is not a 64-digit SHA-256 ({sha.get(f)!r})")
    for f in COUNT_FIELDS:
        v = m.get(f)
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            out.append(f"{f} is not a whole number >= 0 ({v!r})")
    cap = (m.get("budget") if isinstance(m.get("budget"), dict) else {}).get("cap_usd")
    if not isinstance(cap, (int, float)) or isinstance(cap, bool) or not math.isfinite(cap) or cap <= 0:
        out.append(f"budget.cap_usd is not a number above 0 ({cap!r})")      # task 49 (E-05)
    return out


def check(out: dict[str, dict[int, dict]], key_items: dict | None = None, pack_items: list[dict] | None = None,
          frozen: str | None = None, rules: str | None = None) -> list[str]:
    """Checks 3 to 10 on the manifests `out` (group -> half -> manifest); the problems found (empty: they pass).
    `frozen` is the commit the tag points to and `rules` the frozen rules version (None: not compared)."""
    import run_test_once as RT
    problems = [f"{g} half {h}: {p}" for g in GROUPS for h in HALVES for p in identity_problems(out[g][h])]
    if problems:                                  # R04: well formed first, then compared
        return problems
    allm = [out[g][h] for g in GROUPS for h in HALVES]
    for field, want in (("frozen_commit", frozen), ("rules_version", rules)):
        vals = {m[field] for m in allm}
        if len(vals) != 1:
            problems.append(f"the six manifests differ in {field}: {sorted(vals)}")
        elif want is not None and vals != {want}:
            problems.append(f"the manifests' {field} {sorted(vals)[0]} is not the frozen one ({want})")
    caps = {m["budget"]["cap_usd"] for m in allm}
    if len(caps) != 1:                            # task 49 (E-05): one budget cap for the six runs
        problems.append(f"the six manifests differ in budget.cap_usd: {sorted(caps)}")
    if len({m["sha256"]["test.csv"] for m in allm}) != 1:
        problems.append("the six manifests differ in the SHA-256 of the test split")
    for h in HALVES:
        if len({out[g][h]["sha256"]["half_shipment_ids"] for g in GROUPS}) != 1:
            problems.append(f"half {h}: the three groups ran different shipments")
        if len({out[g][h]["n_claims_in_half"] for g in GROUPS}) != 1:
            problems.append(f"half {h}: the three groups ran different numbers of claims")
    claims_of: dict[tuple[str, int], list] = {}
    ships_of: dict[tuple[str, int], set] = {}
    for g in GROUPS:
        for h in HALVES:
            m = out[g][h]
            rd = _run_dir(m["run_id"])
            if not (rd / "records.jsonl").exists() or not (rd / "shipments.jsonl").exists():
                problems.append(f"run {m['run_id']} ({g} half {h}): its output files are missing")
                continue
            for f in ("records.jsonl", "shipments.jsonl"):
                if _sha(rd / f) != m["sha256"][f]:
                    problems.append(f"run {m['run_id']} ({g} half {h}): {f} is not the file the manifest recorded")
            recs = _records(rd)
            wrong = [r["record_id"] for r in recs if ((r.get("process") or {}).get("model_route") or {}).get("group") != g]
            if wrong:
                problems.append(f"run {m['run_id']}: {len(wrong)} records do not carry group {g} (e.g. {wrong[:2]})")
            ships = {r["facts"]["source"]["shipment_key"] for r in recs}
            if RT.half_ids_sha(ships) != m["sha256"]["half_shipment_ids"]:
                problems.append(f"run {m['run_id']} ({g} half {h}): its shipments are not the half the manifest names")
            ids = [r["record_id"] for r in recs]
            twice = sorted(c for c, n in Counter(ids).items() if n > 1)
            if twice:
                problems.append(f"run {m['run_id']} ({g} half {h}): {len(twice)} claims appear more than once "
                                f"(e.g. {twice[:3]})")
            for f in ("n_claims", "n_claims_in_half"):
                if m[f] != len(ids):
                    problems.append(f"run {m['run_id']} ({g} half {h}): the manifest states {f} {m[f]}, the run "
                                    f"has {len(ids)} claims")
            n_rows = _rows(rd / "shipments.jsonl")
            if not m["n_shipments"] == len(ships) == n_rows:
                problems.append(f"run {m['run_id']} ({g} half {h}): the manifest states n_shipments "
                                f"{m['n_shipments']}, the run has {len(ships)} shipments in its claims and {n_rows} "
                                "in shipments.jsonl")
            claims_of[(g, h)], ships_of[(g, h)] = ids, ships
    want = Counter(v["explanation"] for v in (key_items or {}).values())
    if key_items is not None:
        twice = sorted(c for c, n in want.items() if n > 1)
        if twice:
            problems.append(f"the key names {len(twice)} claims more than once (e.g. {twice[:3]})")
    for g in GROUPS:
        a, b = claims_of.get((g, 1)), claims_of.get((g, 2))
        if a is None or b is None:
            continue
        shared = set(a) & set(b)
        if shared:
            problems.append(f"group {g}: the two halves share {len(shared)} claims (e.g. {sorted(shared)[:3]})")
        both = ships_of[(g, 1)] & ships_of[(g, 2)]
        if both:
            problems.append(f"group {g}: the two halves share {len(both)} shipments (e.g. {sorted(both)[:3]})")
        if key_items is not None:
            have = Counter(a + b)
            missing, extra = sorted(set(want) - set(have)), sorted(set(have) - set(want))
            if missing:
                problems.append(f"group {g}: {len(missing)} claims of the annotation pack are in neither half "
                                f"(e.g. {missing[:3]})")
            if extra:
                problems.append(f"group {g}: {len(extra)} claims of the runs are not in the annotation pack "
                                f"(e.g. {extra[:3]}): the pack must hold every claim run, once")
    if pack_items is not None and key_items is not None:
        ids = Counter(it["item_id"] for it in pack_items)
        twice = sorted(i for i, n in ids.items() if n > 1)
        only_pack, only_key = sorted(set(ids) - set(key_items)), sorted(set(key_items) - set(ids))
        if twice:
            problems.append(f"the annotation pack holds {len(twice)} items more than once (e.g. {twice[:3]})")
        if only_pack or only_key:
            problems.append(f"the annotation pack and the key differ: {len(only_pack)} items only in the pack "
                            f"(e.g. {only_pack[:3]}), {len(only_key)} only in the key (e.g. {only_key[:3]})")
    return problems


def verify(key_items: dict | None = None, pack_items: list[dict] | None = None) -> dict[str, dict[int, dict]]:
    """group -> half -> manifest, after every check of the module docstring. `key_items` (key.json `items`: item id
    -> {explanation, rows}) adds the coverage check against the pack, `pack_items` (pack/items.jsonl) the check
    that the pack and the key agree."""
    import run_test_once as RT
    from freight_lineitems.config import RULES
    out = load()
    problems = check(out, key_items, pack_items, frozen=RT.frozen_commit(), rules=RULES["version"])
    if problems:
        raise ManifestError("manifests rejected:\n  " + "\n  ".join(problems))
    return out


def runs_of(ms: dict, group: str) -> list[str]:
    return [ms[group][h]["run_id"] for h in HALVES]


def check_runs(ms: dict, run: str, group_runs: list[str] | None) -> None:
    """--run must be the sonnet group's two runs (method 7.2); --group-run must name exactly the three groups, each
    with its two runs (in any order)."""
    problems = []
    given = [r.strip() for r in run.split(",") if r.strip()]
    if sorted(_ids(given)) != sorted(runs_of(ms, "sonnet")):
        problems.append(f"--run must be the sonnet group's two runs {runs_of(ms, 'sonnet')}, not {given}")
    names = []
    for spec in group_runs or []:
        name, _, runs = spec.partition("=")
        names.append(name)
        if name not in GROUPS:
            problems.append(f"--group-run names an unknown group {name!r}")
            continue
        rs = [r.strip() for r in runs.split(",") if r.strip()]
        if sorted(_ids(rs)) != sorted(runs_of(ms, name)):
            problems.append(f"--group-run {name}: the runs must be {runs_of(ms, name)}, not {rs}")
    if sorted(names) != sorted(GROUPS):
        problems.append(f"--group-run must name each of {', '.join(GROUPS)} exactly once (given: {names})")
    if problems:
        raise ManifestError("runs rejected:\n  " + "\n  ".join(problems))


def _ids(runs: list[str]) -> list[str]:
    """Full run ids (a run may be given by a unique part of its id, as compare_variants.replay.find_run allows)."""
    import final_check  # noqa: F401  (puts scratch/eval on the path)
    import compare_variants as cv
    return [cv.replay.find_run(r) for r in runs]


def check_group_names(group_runs: list[str] | None) -> None:
    """Outside the test split (trials): the group names must still be known and not repeated."""
    names = [s.partition("=")[0] for s in group_runs or []]
    bad = [n for n in names if n not in GROUPS]
    if bad or len(names) != len(set(names)):
        raise ManifestError(f"--group-run: unknown or repeated group names {names} (allowed: {', '.join(GROUPS)})")


def pack_numbers_match(pack_items: list[dict], key_items: dict, run_ids: list[str]) -> dict[str, list[str]]:
    """F-16: each pack item's (number id, as written) pairs equal the number table its run stored, in every run.

    Task 49 (audits F01 / E-01; method section 12): a run's table may differ from the pack only as that claim's own
    spaced-number decisions explain (spaced_tables.difference_explained: the places joined or split, same digits,
    nothing else changed), and then the pack must equal the parser's own table of the claim (the table the scoring
    compares the reference with). Every other difference is listed and stops the import or the scoring.
    Returns run id -> the claims whose table the spaced-number step changed (compared at claim level)."""
    import spaced_tables as ST
    by_claim: dict[str, dict] = {}
    problems: list[str] = []
    changed: dict[str, list[str]] = {run: [] for run in run_ids}
    for run in run_ids:
        for r in _records(_run_dir(run)):
            by_claim.setdefault(r["record_id"], {})[run] = r
    for it in pack_items:
        cid = key_items[it["item_id"]]["explanation"]
        want = [(n["number_id"], n["as_written"]) for n in it["numbers"]]
        for run, rec in (by_claim.get(cid) or {}).items():
            have = ST.pairs(rec["facts"]["number_table"])
            if have == want:
                continue
            why = ST.difference_explained(want, rec)
            if why is None and ST.pairs(ST.parser_table(rec)) != want:
                why = "the pack is not the parser's own table of the claim"
            if why is None:
                changed[run].append(cid)
                continue
            only_pack = sorted(set(want) - set(have))
            only_run = sorted(set(have) - set(want))
            problems.append(f"item {it['item_id']} in run {run}: number ids differ (only in the pack: "
                            f"{[i for i, _ in only_pack]}; only in the run: {[i for i, _ in only_run]}): {why}")
    if problems:
        raise ManifestError("the annotation pack and the runs' number tables differ:\n  " + "\n  ".join(problems[:40])
                            + (f"\n  ... {len(problems)} in all" if len(problems) > 40 else ""))
    return {run: sorted(c) for run, c in changed.items()}
