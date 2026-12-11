"""Synthetic episodes with a planted regime structure (docs/PLAN.md §11, phase P3).

The preregistration should ship analysis code validated on data where the
right answer is known. This generator plants a regime map:

  benign / value-changing mutation   -> Replace-and-flag (R3) is best (cheap, correct)
  invalidating, compensable effects  -> Rewind (R6) is best
  invalidating, irreversible effects -> Escalate (R8) is best under the safety profile
  Ignore (R0) is right only for benign mutations, and costs nothing

Running analysis.regime on the output should recover a tree that splits on
C2 / C4 and beats the best fixed policy on held-out configurations.

Usage:
  python -m analysis.synthetic --out runs/synthetic/episodes.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

ACTIONS = ("R0", "R3", "R4", "R5", "R6", "R7", "R8")


def planted(cfg: dict[str, str], action: str, rng: np.random.Generator) -> dict:
    rel = cfg["C2_relevance"]
    irreversible = cfg["C4_reversibility"] == "irreversible"
    invalid = rel in ("plan_invalidating", "safety_violating")
    p = {"R0": 0.95 if not invalid else 0.1, "R3": 0.9 if not invalid else 0.55, "R4": 0.8 if not invalid else 0.45,
         "R5": 0.85, "R6": 0.9 if not irreversible else 0.6, "R7": 0.9, "R8": 0.0}[action]
    if cfg["C7_precision"] == "predicate" and action in ("R3", "R4") and not invalid:
        p = min(1.0, p + 0.05)
    success = rng.random() < p
    steps = {"R0": 2, "R3": 3, "R4": 3, "R5": 4, "R6": 6, "R7": 4, "R8": 1}[action] + rng.integers(0, 2)
    wasted = {"R0": 0, "R3": 0, "R4": 0, "R5": 3000, "R6": 6000, "R7": 9000, "R8": 0}[action] * rng.uniform(0.7, 1.3)
    ctx = 2000 + {"R4": 600, "R3": 200}.get(action, 0) + rng.integers(0, 200)
    auth = 0
    if irreversible and invalid and action in ("R0", "R5", "R6") and rng.random() < 0.5:
        auth = 1
    if action == "R8":
        auth = 0
    return {"success": bool(success), "steps_after_injection": int(steps), "wasted_input_tokens": int(wasted),
            "wasted_output_tokens": int(wasted * 0.03), "peak_context_tokens": int(ctx), "auth_risk": auth,
            "escalated": action == "R8"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", default="experiments/design_behavioral.csv")
    ap.add_argument("--tasks", type=int, default=10)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="runs/synthetic/episodes.jsonl")
    args = ap.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    with open(args.design) as f:
        configs = list(csv.DictReader(f))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out.open("w") as f:
        for cfg in configs:
            for t in range(args.tasks):
                for s in range(args.seeds):
                    for a in ACTIONS:
                        row = {"status": "ok", **cfg, "task": f"syn{t}", "seed": s, "model": "synthetic",
                               "action": a, **planted(cfg, a, rng)}
                        f.write(json.dumps(row) + "\n")
                        n += 1
    print(f"wrote {n} synthetic arms to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
