"""Design matrices for the behavioral family (docs/PLAN.md §4).

docs/PLAN.md asks for a "resolution-IV fractional factorial / orthogonal array" in
24 runs over C1–C4, C6–C9. That design does not exist: a strength-2
orthogonal array needs a run count divisible by 3·3 = 9 for every pair of
3-level factors, and 24 is not. This script therefore builds a
**D-optimal main-effects design** by coordinate exchange over the full
factorial. It reports how far it is from orthogonal (max |correlation| between
main-effect columns and D-efficiency), so the reduction can be stated honestly
in the preregistration. Use ``--runs 36`` for a design closer to orthogonal.

It also writes one-factor-at-a-time (OFAT) sweeps around a base configuration
for C7, C8 and C10, as docs/PLAN.md §4 specifies.

Usage:
  python -m experiments.design --runs 24 --seed 0 --out experiments/design_behavioral.csv
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import sys
from pathlib import Path

import numpy as np

FACTORS: dict[str, list[str]] = {
    "C1_locality": ["field", "resource", "global"],
    "C2_relevance": ["benign", "value_changing", "plan_invalidating", "safety_violating"],
    "C3_timing": ["pending", "committed"],  # "in_flight" is systems-family only
    "C4_reversibility": ["read_only", "compensable", "irreversible"],
    "C6_trigger": ["push", "checkpoint_tool", "checkpoint_commit"],  # eager → lazy validation
    "C7_precision": ["resource", "field", "predicate"],
    "C8_dep_source": ["conservative", "tool", "model"],
    "C9_compaction": ["none", "compacted"],
}

BASE = {
    "C1_locality": "field", "C2_relevance": "plan_invalidating", "C3_timing": "pending",
    "C4_reversibility": "compensable", "C6_trigger": "checkpoint_tool", "C7_precision": "field",
    "C8_dep_source": "tool", "C9_compaction": "none",
}
OFAT = {
    "C7_precision": FACTORS["C7_precision"],
    "C8_dep_source": FACTORS["C8_dep_source"],
    "C10_frequency": ["single", "poisson_p90"],  # Poisson rate calibrated from E0 (SWE-chat upper decile)
}


def effect_code(levels: list[int], n_levels: int) -> np.ndarray:
    """Sum-to-zero (effect) coding: L-1 columns per factor."""
    x = np.zeros((len(levels), n_levels - 1))
    for i, l in enumerate(levels):
        if l == n_levels - 1:
            x[i, :] = -1
        else:
            x[i, l] = 1
    return x


def model_matrix(rows: np.ndarray, sizes: list[int]) -> np.ndarray:
    cols = [np.ones((rows.shape[0], 1))]
    for j, n in enumerate(sizes):
        cols.append(effect_code(rows[:, j].tolist(), n))
    return np.hstack(cols)


def logdet(x: np.ndarray) -> float:
    sign, ld = np.linalg.slogdet(x.T @ x)
    return ld if sign > 0 else -np.inf


def d_optimal(sizes: list[int], runs: int, seed: int, iters: int = 30, sample: int = 400) -> np.ndarray:
    rng = np.random.default_rng(seed)
    full = np.array(list(itertools.product(*[range(n) for n in sizes])))
    design = full[rng.choice(len(full), runs, replace=False)]
    best = logdet(model_matrix(design, sizes))
    for _ in range(iters):
        improved = False
        for i in range(runs):
            cand = full[rng.choice(len(full), sample, replace=False)]
            for c in cand:
                trial = design.copy()
                trial[i] = c
                ld = logdet(model_matrix(trial, sizes))
                if ld > best + 1e-9:
                    design, best, improved = trial, ld, True
        if not improved:
            break
    return design


def diagnostics(design: np.ndarray, sizes: list[int]) -> dict[str, float]:
    x = model_matrix(design, sizes)
    p = x.shape[1]
    ld = logdet(x)
    d_eff = float(np.exp(ld / p) / design.shape[0]) if np.isfinite(ld) else 0.0
    z = x[:, 1:]
    corr = np.corrcoef(z, rowvar=False)
    # ignore correlations between columns of the same factor (structural in effect coding)
    owner = np.concatenate([[j] * (n - 1) for j, n in enumerate(sizes)])
    mask = owner[:, None] != owner[None, :]
    balance = min(np.bincount(design[:, j], minlength=n).min() / (design.shape[0] / n) for j, n in enumerate(sizes))
    return {"runs": int(design.shape[0]), "params": int(p), "d_efficiency": round(d_eff, 3),
            "max_abs_corr_between_factors": round(float(np.abs(corr[mask]).max()), 3),
            "worst_level_balance": round(float(balance), 3)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=24)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="experiments/design_behavioral.csv")
    ap.add_argument("--ofat-out", default="experiments/design_ofat.csv")
    args = ap.parse_args(argv)

    names = list(FACTORS)
    sizes = [len(FACTORS[n]) for n in names]
    design = d_optimal(sizes, args.runs, args.seed)
    diag = diagnostics(design, sizes)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config_id"] + names)
        for i, row in enumerate(design):
            w.writerow([f"cfg{i:02d}"] + [FACTORS[n][v] for n, v in zip(names, row)])
    with Path(args.ofat_out).open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config_id", "varied"] + names + ["C10_frequency"])
        i = 0
        for factor, levels in OFAT.items():
            for lv in levels:
                row = {**BASE, "C10_frequency": "single"}
                row[factor] = lv
                w.writerow([f"ofat{i:02d}", factor] + [row[n] for n in names] + [row["C10_frequency"]])
                i += 1
    json.dump(diag, sys.stdout, indent=2)
    print(f"\nwrote {out} and {args.ofat_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
