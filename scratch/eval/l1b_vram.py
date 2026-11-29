"""Task L1b section 1.3: load a model with the context the runs use and report whether it is entirely in GPU memory
(/api/ps size_vram == size). Usage: uv run python scratch/eval/l1b_vram.py <model> [num_ctx]. One 1-token request."""
import json
import sys

from freight_lineitems.local_backend import LocalClient

m = sys.argv[1]
ctx = int(sys.argv[2]) if len(sys.argv) > 2 else 32768
c = LocalClient(m, timeout_s=600)
c.http.post("/api/generate", json={"model": m, "prompt": "hi", "stream": False, "options": {"num_ctx": ctx, "num_predict": 1}})
ps = [x for x in c.http.get("/api/ps").json()["models"] if x["name"] == m]
show = c.http.post("/api/show", json={"model": m}).json()
out = {"model": m, "num_ctx": ctx, "size": ps[0]["size"] if ps else None, "size_vram": ps[0]["size_vram"] if ps else None,
       "all_in_vram": bool(ps) and ps[0]["size"] == ps[0]["size_vram"],
       "vram_share": round(ps[0]["size_vram"] / ps[0]["size"], 3) if ps else None,
       "context_length": ps[0].get("context_length") if ps else None,
       "quantization": show.get("details", {}).get("quantization_level"), "capabilities": show.get("capabilities"),
       "parameters": show.get("parameters")}
print(json.dumps(out, indent=1))
