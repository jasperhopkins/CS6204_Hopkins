"""Backfill ``baseline_success`` into τ² result rows written before arm rows carried it.

The flag says whether the unperturbed recording an arm branched from solved its task; it is computed
from the saved recordings. Writes annotated copies of results/{l1,l0_tau2}.jsonl into --out.

    .venv/bin/python -m analysis.annotate_baseline runs/local_pilot/v4_timing_blind_labels --out /tmp/v4
"""

from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

from envs import tau2_adapter as t2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    run, out = Path(args.run_dir), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    gold, base = {}, {}
    for f in run.glob("recordings/*.pkl"):
        block, model, tid, seed = f.stem.split("__")
        if not tid.startswith("tau2-"):
            continue
        if tid not in gold:
            gold[tid] = t2.unmutated_digest(t2.task_by_id(tid[len("tau2-"):]))
        with f.open("rb") as fh:
            base[(block, model, tid, int(seed[1:]))] = pickle.load(fh).final.env.state_digest() == gold[tid]

    for block in ("l1", "l0_tau2"):
        src = run / "results" / f"{block}.jsonl"
        if not src.exists():
            continue
        n = 0
        with src.open() as fin, (out / src.name).open("w") as fout:
            for line in fin:
                r = json.loads(line)
                r.setdefault("baseline_success", base.get((block, r.get("model"), r.get("task"), r.get("seed"))))
                fout.write(json.dumps(r) + "\n")
                n += 1
        print(f"{block}: {n} rows -> {out / src.name}")
    solved = sum(base.values())
    print(f"recordings solved unperturbed: {solved} of {len(base)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
