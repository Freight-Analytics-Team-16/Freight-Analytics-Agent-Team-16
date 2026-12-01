"""Task L5: GPU offload evidence per model from the archived server logs (llama-server load lines), beside /api/ps
size_vram == size (0.40.19's llama.cpp runner reports a /api/ps size below the file size for the Gemma E models).
Usage: uv run python scratch/eval/l5_offload.py <log dir> <model>=<blob prefix> ...  -> data/interim/eval/l5/offload.json"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
blobs = {b: m for m, b in (a.split("=") for a in sys.argv[2:])}
seen: dict = {}
for f in sorted(glob.glob(str(Path(sys.argv[1]) / "*.log"))):
    cur = None
    for line in open(f, errors="replace"):
        m = re.search(r"starting llama-server.*?sha256-([0-9a-f]{12})", line)
        if m:
            cur = m.group(1)
            continue
        for pat in (r"offloaded \d+/\d+ layers to GPU", r"CPU\w* model buffer size = +[\d.]+ MiB",
                    r"CUDA0 model buffer size = +[\d.]+ MiB", r"n_seq_max += \d+"):
            m = re.search(pat, line)
            if m and cur in blobs:
                seen.setdefault(blobs[cur], set()).add(re.sub(" +", " ", m.group(0)))
out = {k: sorted(v) for k, v in seen.items()}
(ROOT / "data" / "interim" / "eval" / "l5" / "offload.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
