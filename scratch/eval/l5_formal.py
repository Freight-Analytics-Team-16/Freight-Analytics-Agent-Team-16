"""Task L5 section 5 (Supplement L5): formal comparison. Each smoke entrant past the gate, with its chosen setting,
seed 7, the L1 sets; in screening rank order; at most 4 h per run and 10 h in total; a run whose estimate
(smoke seconds per explanation x 360 explanations / p) exceeds the hours left is skipped and named.
Reads data/interim/eval/l5/summary.json (l5_summary.py). Output schema path (3.8) for every model.
Usage: uv run python scratch/eval/l5_formal.py plan | run [short ...]
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
L5 = ROOT / "data" / "interim" / "eval" / "l5"
LOG = L5 / "logs"
RANK = [("e4b", "gemma4:e4b-it-qat"), ("12b", "gemma4:12b-it-qat"), ("e2b", "gemma4:e2b-it-q4_K_M"),
        ("bolt", "nemotron-3.5-bolt:e4b"), ("granite", "granite4.1:8b")]
ENV = {"A": {"FL_LOCAL_THINK": "0", "FL_LOCAL_TEMPERATURE": "default"},
       "B": {"FL_LOCAL_THINK": "1", "FL_LOCAL_TEMPERATURE": "default"},
       "C": {"FL_LOCAL_THINK": "0", "FL_LOCAL_TEMPERATURE": "0"}}
TOTAL_H, RUN_H, N_EST = 10.0, 4.0, 360


def plan(only: list[str] | None = None) -> list[dict]:
    summ = json.loads((L5 / "summary.json").read_text())
    out = []
    for short, tag in RANK:
        if only and short not in only:
            continue
        m = summ.get(short)
        if not m or "chosen_three_seeds" not in m:
            out.append({"short": short, "model": tag, "skip": "no complete smoke result"})
            continue
        c = m["chosen_three_seeds"]
        if not c["gate_pass"]:
            out.append({"short": short, "model": tag, "skip": f"smoke gate failed ({c['format_failure_pct']}% format failure)"})
            continue
        p = m["slots"]["p"]
        out.append({"short": short, "model": tag, "setting": m["chosen"], "p": p, "sec_median": c["sec_median_pooled"],
                    "estimate_h": round(c["sec_median_pooled"] * N_EST / p / 3600, 2)})
    return out


def setp(p: int) -> None:
    subprocess.run(["ssh", "gpu-host", "Copy-Item C:\\ProgramData\\Remote-Admin\\ollama-server.log "
                    "(\"C:\\ProgramData\\Remote-Admin\\ollama-server.\" + (Get-Date -Format yyyyMMdd-HHmmss) + \".log\")"], check=False)
    subprocess.run(["ssh", "gpu-host", f"Set-Content -LiteralPath C:\\ProgramData\\Remote-Admin\\ollama-settings.txt -Value 'OLLAMA_NUM_PARALLEL={p}'; "
                    "powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\Remote-Admin\\restart-ollama.ps1"], check=True)


def run(only: list[str] | None = None) -> None:
    used, log = 0.0, []
    for x in plan(only):
        if "skip" in x:
            log.append(x)
            print(time.strftime("%H:%M"), "formal skip", x["short"], x["skip"], flush=True)
            continue
        left = TOTAL_H - used
        if x["estimate_h"] > left:
            log.append(x | {"skip": f"estimate {x['estimate_h']:.2f} h exceeds the {left:.2f} h left"})
            print(time.strftime("%H:%M"), "formal skip", x["short"], log[-1]["skip"], flush=True)
            continue
        hours = min(RUN_H, left)
        setp(x["p"])
        ver = json.loads(subprocess.run(["curl", "-s", "http://192.0.2.2:11434/api/version"], capture_output=True, text=True).stdout)["version"]
        tag = f"L5{x['short']}F"
        env = os.environ | {"FL_LLM_BACKEND": "ollama", "FL_LOCAL_MODEL": x["model"], "FL_LOCAL_URL": "http://192.0.2.2:11434",
                            "FL_LOCAL_SEED": "7", "FL_LOCAL_NUM_CTX": "32768", "FL_LOCAL_OUTPUT": "schema"} | ENV[x["setting"]]
        srv = f"FLASH_ATTENTION=1 KV_CACHE_TYPE=f16 MAX_LOADED_MODELS=1 NUM_PARALLEL={x['p']} num_ctx=32768 KEEP_ALIVE=30m Ollama {ver} RTX4080"
        t0 = time.time()
        print(time.strftime("%H:%M"), "formal start", tag, f"setting {x['setting']} p={x['p']} est {x['estimate_h']:.2f} h limit {hours:.2f} h", flush=True)
        with open(LOG / f"formal_{tag}.log", "w") as f:
            subprocess.run(["uv", "run", "python", "scratch/eval/l1_run.py", "--tag", tag, "--sets", "formal_dev_rows",
                            "formal_mock3_rows", "formal_mock4new_rows", "--hours", f"{hours:.3f}", "--workers", str(x["p"]),
                            "--server-settings", srv], env=env, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
        used += (time.time() - t0) / 3600
        runs = lambda part: sorted(d.name for d in (ROOT / "data" / "interim" / "runs").glob(f"*-L1{part}{tag}-*"))  # noqa: E731
        try:
            with open(LOG / f"formal_{tag}.json", "w") as f, open(LOG / f"formal_{tag}.err", "w") as fe:
                subprocess.run(["uv", "run", "python", "scratch/eval/l1_eval.py", "formal", "--tag", tag, "--dev", runs("Dev")[-1],
                                "--mock3", runs("Mock3")[-1], "--mock4new", runs("Mock4new")[-1]], stdout=f, stderr=fe, cwd=ROOT)
        except IndexError:
            print(time.strftime("%H:%M"), "formal", tag, "missing run directories", flush=True)
        log.append(x | {"ran": tag, "hours": round((time.time() - t0) / 3600, 2)})
        print(time.strftime("%H:%M"), "formal done", tag, f"{(time.time() - t0) / 60:.0f} min; total {used:.2f} h", flush=True)
    (L5 / "formal_plan.json").write_text(json.dumps({"total_hours": round(used, 2), "runs": log}, indent=1))
    print(json.dumps(log, indent=1))


if __name__ == "__main__":
    only = sys.argv[2:] or None
    {"plan": lambda: print(json.dumps(plan(only), indent=1)), "run": lambda: run(only)}[sys.argv[1]]()
