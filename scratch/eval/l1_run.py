"""Task L1: run the main flow on the L1 record sets with whichever backend llm_client selects (FL_LLM_BACKEND).

Same steps as pipeline.run_batch, built from the same functions (prepare, screen.screen, run_model, assemble,
finish_batch, write_outputs), with three additions the experiment needs and nothing else changed:
1. a wall-clock limit (--hours): work is handed out by whole shipments; no new shipment starts after the limit, so
   every shipment that is in the output has all its explanations read;
2. shipments of all sets are interleaved in a seeded random order, so a run stopped by the limit still covers
   every set in proportion;
3. every finished explanation is appended to a checkpoint file, and the seconds it took are kept in
   l1_timing.jsonl next to the run.
One run directory per set (dev / mock3 / mock4new), so the evaluation scripts read them like any stored run.
Local runs write a zero-cost entry to the budget ledger, as run_batch does for every run.

Usage (selection from scratch/eval/l1_select.py):
  FL_LLM_BACKEND=ollama FL_LOCAL_MODEL=gemma4:e4b-it-qat \
    uv run python scratch/eval/l1_run.py --tag e4b --sets smoke_dev --workers 2
  ... --sets formal_dev_rows formal_mock3_rows formal_mock4new_rows --hours 4
Prints aggregates only.
"""

from __future__ import annotations

import argparse
import json
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from freight_lineitems import budget, features, llm_client, screen, skilltext
from freight_lineitems.config import RUNS_DIR
from freight_lineitems.pipeline import assemble, finish_batch, prepare, run_model, run_record, system_prompt, write_outputs
from freight_lineitems.records import group_explanations, load_dev, load_mock_r3, load_mock_r4
from freight_lineitems.schemas import Diagnostic  # noqa: F401
from freight_lineitems.checks import diag
from freight_lineitems.tools import load_examples
from freight_lineitems.history_sources import NO_HISTORY

ROOT = Path(__file__).resolve().parents[2]
SEL = ROOT / "data" / "interim" / "eval" / "l1" / "selection.json"
SOURCE = {"smoke_dev": "dev", "formal_dev_rows": "dev", "formal_mock3_rows": "mock3", "formal_mock4new_rows": "mock4new"}
SHORT = {"smoke_dev": "Smoke", "formal_dev_rows": "Dev", "formal_mock3_rows": "Mock3", "formal_mock4new_rows": "Mock4new"}


def load(set_name: str, ids: list[str]):
    src = SOURCE[set_name]
    recs = load_dev() if src == "dev" else load_mock_r3() if src == "mock3" else load_mock_r4(rounds=("round_04_new",))
    want = set(ids)
    out = [r for r in recs if r.record_id in want]
    assert len(out) == len(want), f"{set_name}: {len(want) - len(out)} ids not found"
    return out


def server_snapshot(cl, what: str) -> dict:
    """L1b: the model's quantization, default parameters and capabilities (/api/show), or what is loaded and how
    much of it is in GPU memory (/api/ps). Empty for the Anthropic backend and the Sonnet shim."""
    if not hasattr(cl, "settings") or cl.url.endswith(".invalid"):
        return {}
    try:
        if what == "show":
            j = cl.http.post("/api/show", json={"model": cl.model}).json()
            tags = {m["name"]: m for m in cl.http.get("/api/tags").json().get("models", [])}
            return {"ollama_version": cl.http.get("/api/version").json().get("version"),
                    "digest": (tags.get(cl.model) or {}).get("digest"),
                    "preflight": getattr(cl, "preflight_result", None),
                    "show": {"details": j.get("details"), "parameters": j.get("parameters"),
                             "capabilities": j.get("capabilities")}}
        return {"ps_at_end": [{k: m.get(k) for k in ("name", "size", "size_vram", "context_length")}
                              for m in cl.http.get("/api/ps").json().get("models", [])]}
    except Exception as e:  # noqa: BLE001
        return {what + "_error": f"{type(e).__name__}: {e}"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--sets", nargs="+", required=True, choices=list(SOURCE))
    ap.add_argument("--hours", type=float, default=None)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=2611)
    ap.add_argument("--shim", choices=["sonnet"], default=None,
                    help="L1b step 3: Sonnet through the local backend (scratch/eval/l1b_sonnet_shim.py)")
    ap.add_argument("--cap-usd", type=float, default=1.0, help="with --shim: stop calling the API at this cost")
    ap.add_argument("--server-settings", default="", help="L1b: the Ollama server settings in use, for the record")
    a = ap.parse_args()
    sel = json.loads(SEL.read_text())
    t_start = time.time()
    deadline = t_start + a.hours * 3600 if a.hours else None
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    shim = None
    if a.shim == "sonnet":
        from l1b_sonnet_shim import SonnetTransport
        from freight_lineitems.local_backend import LocalClient
        shim = SonnetTransport(a.cap_usd)
        cl = LocalClient("claude-sonnet-5-5", url="http://sonnet-shim.invalid", transport=shim)
        kw = llm_client.request_kwargs() | {"model": "local:claude-sonnet-5-5"}
    else:
        cl, kw = llm_client.client(), llm_client.request_kwargs()
    server = server_snapshot(cl, "show") | {"settings": a.server_settings}
    lay = skilltext.layout()
    ex = load_examples()
    library = features.example_library() if lay == "routed" else None
    sp = system_prompt(None, lay)
    use_screen = screen.enabled()

    sets = {}
    for s in a.sets:
        recs = load(s, sel[s])
        reps = [g[0] for g in group_explanations(recs)]
        run_id = f"{stamp}-L1{SHORT[s]}{a.tag}-{uuid.uuid4().hex[:4]}"
        out_dir = RUNS_DIR / run_id
        out_dir.mkdir(parents=True, exist_ok=True)
        preps = [prepare(r) for r in reps]           # Presidio sequentially (not thread-safe)
        if hasattr(cl, "raw_log") and not cl.raw_log and not sets:
            cl.raw_log = str(out_dir / "raw_answers.jsonl")
        sets[s] = {"records": recs, "preps": preps, "run_id": run_id, "dir": out_dir, "book": budget.UsageBook(),
                   "results": {}, "timing": []}
    units = []                                       # (set, [preps of one shipment])
    for s, d in sets.items():
        by_ship: dict[str, list] = {}
        for p in d["preps"]:
            by_ship.setdefault(p["rec"].shipment_key, []).append(p)
        units += [(s, v) for _, v in sorted(by_ship.items())]
    random.Random(a.seed).shuffle(units)
    lock = threading.Lock()
    skipped = {s: 0 for s in sets}

    def one(s: str, prep: dict) -> dict:
        d = sets[s]
        t0 = time.time()
        scr = None
        if use_screen:
            try:
                scr = screen.screen(prep["redacted"], cl, kw, d["book"])
            except Exception as e:  # noqa: BLE001
                scr = {"result": None, "quote_found": None, "calls": [], "error": f"{type(e).__name__}: {str(e)[:200]}"}
        t1 = time.time()
        try:
            mo = run_model(prep, cl, kw, d["book"], sp, ex, set(), lay, library)
            if use_screen:
                mo["screening"] = scr
            res = assemble(prep, mo)
        except Exception as e:  # noqa: BLE001
            res = assemble(prep, None, [diag("RUN.MODEL.ERROR", "run", {"error": type(e).__name__, "message": str(e)[:300]}, "3")]
                           + screen.diagnostics(scr))
        t2 = time.time()
        with lock:
            d["results"][prep["rec"].record_id] = res
            d["timing"].append({"record_id": prep["rec"].record_id, "screen_s": round(t1 - t0, 2),
                                "reading_s": round(t2 - t1, 2), "total_s": round(t2 - t0, 2)})
            with (d["dir"] / "checkpoint.jsonl").open("a") as f:
                f.write(json.dumps(res, default=str, ensure_ascii=False) + "\n")
            n = sum(len(x["results"]) for x in sets.values())
            if n % 10 == 0:
                print(f"[{time.strftime('%H:%M:%S')}] {n} explanations done, {round((time.time() - t_start) / 60, 1)} min", flush=True)
        return res

    def unit(u):
        s, preps = u
        if deadline and time.time() > deadline:
            with lock:
                skipped[s] += len(preps)
            return
        for p in preps:
            one(s, p)

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(unit, units))

    server |= server_snapshot(cl, "ps")
    if shim is not None:
        first = next(iter(sets.values()))
        budget.append_entry(first["run_id"] + "-sonnet-shim", shim.book.usages(), started_at=started,
                            note=f"L1b step 3: Sonnet through the local backend; API calls refused at the cap: {shim.refused}",
                            n_records=sum(len(x["results"]) for x in sets.values()), estimate_usd=a.cap_usd)
    for s, d in sets.items():
        done_ids = set(d["results"])
        results = [d["results"][p["rec"].record_id] for p in d["preps"] if p["rec"].record_id in done_ids]
        done_ships = {p["rec"].shipment_key for p in d["preps"] if p["rec"].record_id in done_ids}
        rows = [r for r in d["records"] if r.shipment_key in done_ships]
        with (d["dir"] / "records_before_duplicates.jsonl").open("w") as f:
            for r in results:
                f.write(json.dumps(r, default=str, ensure_ascii=False) + "\n")
        entry = budget.append_entry(d["run_id"], d["book"].usages(), note=f"L1 local run ({kw['model']}); no API cost",
                                    started_at=started, n_records=len(results), estimate_usd=0.0)
        results, ships = finish_batch(rows, results, prior_history=NO_HISTORY)
        write_outputs(d["dir"], d["run_id"], d["run_id"], rows, results, ships, kw, prior_history=NO_HISTORY, relation_suggestions=None)
        (d["dir"] / "l1_timing.jsonl").write_text("".join(json.dumps(t) + "\n" for t in d["timing"]))
        info = {"run_id": d["run_id"], "n_records": len(rows), "n_explanations": len(results), "n_shipments": len(ships),
                "n_explanations_planned": len(d["preps"]), "n_explanations_not_started": skipped[s],
                "hours_limit": a.hours, "wall_seconds": round(time.time() - t_start, 1), "workers": a.workers,
                "ledger_entry": entry, "run_record": run_record(kw), "model_settings": kw,
                "local_settings": cl.settings() if hasattr(cl, "settings") else None, "server": server,
                "raw_log": getattr(cl, "raw_log", None), "shim_cost_usd": round(shim.book.cost(), 6) if shim else None}
        (d["dir"] / "run_info.json").write_text(json.dumps(info, default=str, indent=1))
        print(s, d["run_id"], {k: info[k] for k in ("n_explanations", "n_explanations_planned", "n_explanations_not_started")})
    print("wall minutes", round((time.time() - t_start) / 60, 1))


if __name__ == "__main__":
    main()
