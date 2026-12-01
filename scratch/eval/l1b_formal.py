"""Task L1b section 3: plan and run the formal comparison by the pre-registered rule (supplement L1b-2 order),
reading the step-4 summary. Per model: the best setting (S1-S3, fewest mean format failures; ties: more total
agreements, then shorter median time) and S0, each only if it passed the smoke gate; at most 4 h per run and 10 h in
total; a run whose estimate exceeds the remaining hours is skipped. Seed 7.
Usage: uv run python scratch/eval/l1b_formal.py plan | run"""
from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "interim" / "eval" / "l1b"
LOG = OUT / "logs"
SEL = json.loads((ROOT / "data" / "interim" / "eval" / "l1" / "selection.json").read_text())
ORDER = [("12b", "gemma4:12b-it-qat"), ("gptoss", "gpt-oss:20b"), ("ministral", "ministral-3:14b"), ("qwen36", "qwen3.6:35b-a3b")]
ENV = {"S0": {}, "S1": {"FL_LOCAL_OUTPUT": "schema"}, "S2": {"FL_LOCAL_THINK": "1"}, "S3": {"FL_LOCAL_TEMPERATURE": "0"}}
TOTAL_H, RUN_H = 10.0, 4.0


def n_explanations() -> int:
    """Explanations the formal sets hand to the model (shipment mates included), as the runner groups them."""
    sys.path.insert(0, str(ROOT / "scratch" / "eval"))
    import l1_run
    from freight_lineitems.records import group_explanations
    return sum(len(group_explanations(l1_run.load(s, SEL[s]))) for s in ("formal_dev_rows", "formal_mock3_rows", "formal_mock4new_rows"))


def plan() -> list[dict]:
    rows = json.loads((OUT / "summary.json").read_text())["rows"]
    by = {(r["model"], r["setting"]): r for r in rows}
    out = []
    for short, tag in ORDER:
        cands = [by[(short, s)] for s in ("S1", "S2", "S3") if (short, s) in by and by[(short, s)]["smoke_gate_pass"]]
        cands.sort(key=lambda r: (statistics.mean(r["format_failures"]), -statistics.mean(r["sum_agrees"]),
                                  statistics.mean(r["sec_median"])))
        picks = ([cands[0]["setting"]] if cands else []) + (["S0"] if (short, "S0") in by and by[(short, "S0")]["smoke_gate_pass"] else [])
        for s in picks:
            r = by[(short, s)]
            st = r["settings"] or {}
            out.append({"short": short, "model": tag, "setting": s, "num_ctx": st.get("num_ctx", 32768),
                        "sec_median": statistics.mean(r["sec_median"])})
        for s in ("S0", "S1", "S2", "S3"):
            if (short, s) in by and s not in picks:
                out.append({"short": short, "model": tag, "setting": s, "skip": "not the best setting" if by[(short, s)]["smoke_gate_pass"] and s != "S0" else "smoke gate failed" if not by[(short, s)]["smoke_gate_pass"] else "not picked"})
    return out


def workers_of(short: str) -> int:
    for p in (4, 2, 1):
        for ctx in (32768, 24576, 16384):
            f = LOG / f"vram_{short}_p{p}_{ctx}.json"
            if f.exists() and f.stat().st_size and json.loads(f.read_text())["all_in_vram"]:
                return p
    return 1


def ctx_of(short: str) -> int:
    for p in (4, 2, 1):
        for ctx in (32768, 24576, 16384):
            f = LOG / f"vram_{short}_p{p}_{ctx}.json"
            if f.exists() and f.stat().st_size and (json.loads(f.read_text())["all_in_vram"] or short == "qwen36"):
                return ctx
    return 32768


def setp(p: int) -> None:
    subprocess.run(["ssh", "gpu-host", "Copy-Item C:\\ProgramData\\Remote-Admin\\ollama-server.log "
                    "(\"C:\\ProgramData\\Remote-Admin\\ollama-server.\" + (Get-Date -Format yyyyMMdd-HHmmss) + \".log\")"], check=False)
    subprocess.run(["ssh", "gpu-host", f"Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL={p}'; "
                    "powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1"], check=True)


def run() -> None:
    pl = plan()
    n = n_explanations()
    used = 0.0
    log = []
    for x in pl:
        if "skip" in x:
            log.append(x)
            continue
        p, ctx = workers_of(x["short"]), ctx_of(x["short"])
        est_h = x["sec_median"] * n / p / 3600
        left = TOTAL_H - used
        if est_h > left:
            log.append(x | {"skip": f"estimate {est_h:.1f} h exceeds the {left:.1f} h left"})
            continue
        hours = min(RUN_H, left)
        setp(p)
        tag = f"{x['short']}{x['setting']}f"
        env = os.environ | {"FL_LLM_BACKEND": "ollama", "FL_LOCAL_MODEL": x["model"], "FL_LOCAL_URL": "http://192.0.2.2:11434",
                            "FL_LOCAL_SEED": "7", "FL_LOCAL_NUM_CTX": str(ctx)} | ENV[x["setting"]]
        srv = f"FLASH_ATTENTION=1 KV_CACHE_TYPE=f16 MAX_LOADED_MODELS=1 NUM_PARALLEL={p} num_ctx={ctx} KEEP_ALIVE=30m Ollama 0.40.16 RTX4080"
        t0 = time.time()
        print(time.strftime("%H:%M"), "formal start", tag, f"p={p} ctx={ctx} est {est_h:.2f} h limit {hours:.2f} h", flush=True)
        with open(LOG / f"formal_{tag}.log", "w") as f:
            subprocess.run(["uv", "run", "python", "scratch/eval/l1_run.py", "--tag", tag, "--sets", "formal_dev_rows",
                            "formal_mock3_rows", "formal_mock4new_rows", "--hours", f"{hours:.3f}", "--workers", str(p),
                            "--server-settings", srv], env=env, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
        used += (time.time() - t0) / 3600
        latest = lambda part: sorted(d.name for d in (ROOT / "data" / "interim" / "runs").glob(f"*-L1{part}{tag}-*"))[-1]  # noqa: E731
        with open(LOG / f"formal_{tag}.json", "w") as f:
            subprocess.run(["uv", "run", "python", "scratch/eval/l1_eval.py", "formal", "--tag", tag, "--dev", latest("Dev"),
                            "--mock3", latest("Mock3"), "--mock4new", latest("Mock4new")], stdout=f, stderr=subprocess.DEVNULL, cwd=ROOT)
        log.append(x | {"ran": tag, "hours": round((time.time() - t0) / 3600, 2), "p": p, "num_ctx": ctx})
        print(time.strftime("%H:%M"), "formal done", tag, f"{(time.time() - t0) / 60:.0f} min; total {used:.2f} h", flush=True)
    (OUT / "formal_plan.json").write_text(json.dumps({"explanations_estimate_basis": n, "total_hours": round(used, 2), "runs": log}, indent=1))
    print(json.dumps(log, indent=1))


if __name__ == "__main__":
    {"plan": lambda: print(json.dumps(plan(), indent=1)), "run": run}[sys.argv[1]]()
