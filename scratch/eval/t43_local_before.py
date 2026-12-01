"""Task 43: the local group's reading of the claims with digits separated by spaces, with the code of bec14f3 (before
task 43), for the "no new silent misread" comparison. Run inside a checkout of bec14f3 (it imports that checkout's
code); no API call (the local model on the GPU machine, $0).

  cd <checkout of bec14f3> && uv run python <this file> --ids-from <t43 worktree>/data/interim/eval/t43 --out <dir>
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from freight_lineitems import budget, features, pipeline, run_groups, skilltext
from freight_lineitems.records import group_explanations, load_dev, load_mock_r3, load_mock_r4
from freight_lineitems.tools import load_examples


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids-from", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    src = Path(a.ids_from)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    first, _ = run_groups.readers("local", 4)
    cl, kw = first.client, first.kw
    lay = skilltext.layout()
    ex = load_examples()
    library = features.example_library() if lay == "routed" else None
    sp = pipeline.system_prompt(None, lay)
    for s, tag in (("dev", "sonnet_dev_final"), ("mock3", "sonnet_mock3"), ("mock4new", "sonnet_mock4new")):
        ids = {json.loads(x)["record_id"] for x in (src / tag / "results.jsonl").read_text().splitlines() if x.strip()}
        recs = load_dev() if s == "dev" else load_mock_r3() if s == "mock3" else load_mock_r4(rounds=("round_04_new",))
        reps = [g[0] for g in group_explanations(recs) if g[0].record_id in ids]
        book = budget.UsageBook()

        def one(r):
            prep = pipeline.prepare(r)
            mo = pipeline.run_model(prep, cl, kw, book, sp, ex, set(), lay, library)
            return run_groups.mark(pipeline.assemble(prep, mo), "local", kw["model"])
        with ThreadPoolExecutor(max_workers=first.workers) as pool:
            res = list(pool.map(one, reps))
        with (out / f"local_before_{s}.jsonl").open("w") as f:
            for r in res:
                f.write(json.dumps(r, default=str) + "\n")
        print(s, len(res), book.usages()[0].as_dict() if book.usages() else None)


if __name__ == "__main__":
    main()
