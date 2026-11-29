"""Task L1b step 5 (class A1): rebuild the request of a turn whose answer came back empty although tokens were
generated, render it with the server's template (_debug_render_only), and generate from the rendered prompt in raw
mode (no tool-call parser) n times with the run's seed and options, to see what the model wrote.
Usage: uv run python scratch/eval/l1b_raw_replay.py <run> [n]   Writes data/interim/eval/l1b/a1_<run>.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval")]
import l1b_eval as E  # noqa: E402

from freight_lineitems import skilltext, tools as T  # noqa: E402
from freight_lineitems.local_backend import LocalClient, to_ollama_messages, to_ollama_tools  # noqa: E402
from freight_lineitems.pipeline import system_prompt  # noqa: E402


def main() -> None:
    run, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3
    info = json.loads((E.RUNS_DIR / E.cv.replay.find_run(run) / "run_info.json").read_text())
    st = info["local_settings"]
    cl = LocalClient(st["model"], timeout_s=900)
    sp = system_prompt(None, skilltext.layout())
    out = []
    for e in E.records(run):
        tr = e["process"].get("transcript") or {}
        msgs = [{"role": "user", "content": [{"type": "text", "text": tr.get("first_user_message", "")}]}]
        for c in tr.get("calls") or []:
            if not c["content"] and (c["usage"].get("output_tokens") or 0) > 0:
                body = {"model": st["model"], "messages": to_ollama_messages([{"type": "text", "text": sp}], msgs),
                        "tools": to_ollama_tools(T.TOOLS), "stream": False, "think": st["think"],
                        "options": {"num_ctx": st["num_ctx"]}, "_debug_render_only": True}
                j = cl.http.post("/api/chat", json=body).json()
                rendered = (j.get("_debug_info") or {}).get("rendered_template")
                gens = []
                for k in range(n):
                    g = cl.http.post("/api/generate", json={"model": st["model"], "prompt": rendered, "raw": True, "stream": False,
                                                            "options": {"num_ctx": st["num_ctx"], "num_predict": 8000,
                                                                        "seed": st["seed"] + k}}).json()
                    gens.append({"seed": st["seed"] + k, "eval_count": g.get("eval_count"), "text": g.get("response", "")})
                out.append({"record_id": e["record_id"], "turn": c["turn"], "stored_output_tokens": c["usage"]["output_tokens"],
                            "rendered_tail": rendered[-200:], "generations": gens})
                break
            msgs.append({"role": "assistant", "content": c["content"]})
            if c.get("tool_results"):
                msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": t["tool_use_id"], "content": t["content"]}
                                                         for t in c["tool_results"]]})
            elif c.get("nudge_after"):
                msgs.append({"role": "user", "content": [{"type": "text", "text": c["nudge_after"]}]})
        if len(out) >= 3:
            break
    (E.OUT / f"a1_{run}.json").write_text(json.dumps(out, indent=1))
    for o in out:
        print(o["record_id"][-6:], "turn", o["turn"], "stored tokens", o["stored_output_tokens"])
        for g in o["generations"]:
            print("   seed", g["seed"], "tokens", g["eval_count"], "start:", repr(g["text"][:160]), "... end:", repr(g["text"][-120:]))


if __name__ == "__main__":
    main()
