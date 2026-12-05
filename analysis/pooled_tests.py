"""Pooled significance tests for the main claims (final report), on paired arms.

Per-cell intervals (about 13 arms) are too wide to rank strategies, so the claims are tested on situations
pooled by design variable. Every comparison is paired: both sides come from the same recordings (one recording
gives an arm in every situation and for every strategy), and the unit of inference is the task, since recordings
and situations of one task are correlated. Two tests per comparison:

- task-level sign-flip permutation test (exact over all 2^T sign patterns for T tasks): the statistic is the mean
  over tasks of the per-task mean paired difference; this is the primary test;
- exact McNemar test on the discordant arm pairs (treats pairs as independent, so it is optimistic; reported for
  comparison with the power estimate in the midpoint report).

Families of tests are Holm-corrected. 95% intervals are task-clustered bootstrap intervals of the pooled
difference. Only arms from recordings that solved their task unperturbed are used (as everywhere else).

    .venv/bin/python -m analysis.pooled_tests --out report/figures/pooled_tests.md \\
        --input runs/local_pilot/current/results/l1.jsonl,runs/local_pilot/current/annotated/l1r.jsonl \\
            qwen3.5-9b-gptq4 "Qwen3.5-9B" \\
        --input runs/local_pilot/current/results/l1.jsonl qwen3.5-4b "Qwen3.5-4B"
"""

from __future__ import annotations

import argparse
import itertools
from collections import defaultdict
from math import comb
from pathlib import Path

import numpy as np

from analysis import regime
from analysis.report_figures import L1R_SITUATIONS

CID = {code: cid for code, cid, _, _ in L1R_SITUATIONS}
HARMLESS = ["A", "B", "E", "F", "A'"]
BREAKING = ["C", "D", "G", "H", "G'"]
COMMITTED = ["B", "D", "F", "H"]
NAMES = {"R0": "Ignore", "R3": "Replace and flag", "R4": "Append and reason", "R5": "Selective recompute",
         "R6": "Rewind", "R7": "Fork"}


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value for b and c discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def sign_flip(per_task: dict[str, float]) -> float:
    """Two-sided exact sign-flip permutation p-value of the mean of per-task differences."""
    d = np.array(list(per_task.values()), dtype=float)
    if len(d) == 0 or not d.any():
        return 1.0
    obs = abs(d.mean())
    signs = np.array(list(itertools.product((1, -1), repeat=len(d))))
    return float(np.mean(np.abs((signs * d).mean(axis=1)) >= obs - 1e-12))


def cluster_ci(pairs: list[tuple[str, float, float]], n_boot: int = 4000, seed: int = 0) -> tuple[float, float]:
    by_task = defaultdict(list)
    for t, x, y in pairs:
        by_task[t].append(x - y)
    tasks = list(by_task)
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(n_boot):
        pick = rng.choice(len(tasks), len(tasks))
        stats.append(np.mean([v for i in pick for v in by_task[tasks[i]]]))
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def holm(ps: list[float]) -> list[float]:
    order = np.argsort(ps)
    out, running = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = running
    return out


def compare(pairs: list[tuple[str, float, float]]) -> dict:
    """pairs: (task, x, y) with x, y in [0, 1] (a success, or a recording's mean success over situations)."""
    per_task = defaultdict(list)
    for t, x, y in pairs:
        per_task[t].append(x - y)
    per_task = {t: float(np.mean(v)) for t, v in per_task.items()}
    b = sum(1 for _, x, y in pairs if x == 1 and y == 0)
    c = sum(1 for _, x, y in pairs if x == 0 and y == 1)
    binary = all(v in (0, 1) for _, x, y in pairs for v in (x, y))
    lo, hi = cluster_ci(pairs)
    return {"n": len(pairs), "tasks": len(per_task), "x": np.mean([p[1] for p in pairs]),
            "y": np.mean([p[2] for p in pairs]), "diff": np.mean([p[1] - p[2] for p in pairs]), "lo": lo, "hi": hi,
            "p_perm": sign_flip(per_task), "p_mcnemar": mcnemar_exact(b, c) if binary else None}


def index(rows: list[dict]) -> dict:
    """(task, seed, situation code, action) -> success, default detection only."""
    code_of = {cid: code for code, cid in CID.items()}
    out = {}
    for r in rows:
        code = code_of.get(r["config_id"])
        if code and (r.get("C6_trigger"), r.get("C7_precision")) in (("checkpoint_tool", "field"), (None, None)):
            out[(r["task"], r["seed"], code, r["action"])] = float(r["success"])
    return out


def recordings(idx: dict) -> set[tuple[str, int]]:
    return {(t, s) for t, s, _, _ in idx}


def arm_pairs(idx: dict, codes: list[str], a: str, b: str) -> list[tuple[str, float, float]]:
    """Same recording and situation, strategy a vs strategy b."""
    return [(t, idx[(t, s, c, a)], idx[(t, s, c, b)]) for t, s in sorted(recordings(idx)) for c in codes
            if (t, s, c, a) in idx and (t, s, c, b) in idx]


def group_pairs(idx: dict, action: str, left: list[str], right: list[str]) -> list[tuple[str, float, float]]:
    """Same recording and strategy, mean success over situations in `left` vs `right` (both must be present)."""
    out = []
    for t, s in sorted(recordings(idx)):
        x = [idx[(t, s, c, action)] for c in left if (t, s, c, action) in idx]
        y = [idx[(t, s, c, action)] for c in right if (t, s, c, action) in idx]
        if x and y:
            out.append((t, float(np.mean(x)), float(np.mean(y))))
    return out


def fmt(name: str, r: dict, p_adj: float | None = None) -> str:
    mc = "" if r["p_mcnemar"] is None else f"{r['p_mcnemar']:.3f}"
    adj = "" if p_adj is None else f"{p_adj:.3f}"
    return (f"| {name} | {r['n']} | {r['tasks']} | {r['x']:.0%} | {r['y']:.0%} | {r['diff']:+.0%} "
            f"[{r['lo']:+.0%}, {r['hi']:+.0%}] | {r['p_perm']:.3f} | {adj} | {mc} |")


HEADER = ["| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | "
          "p (Holm) | p (McNemar, exact) |", "|---|---|---|---|---|---|---|---|---|"]


def family(title: str, items: list[tuple[str, list]], note: str = "") -> list[str]:
    items = [(n, compare(p)) for n, p in items if p]
    if not items:
        return []
    adj = holm([r["p_perm"] for _, r in items]) if len(items) > 1 else [None]
    out = [f"### {title}", ""] + ([note, ""] if note else []) + HEADER
    out += [fmt(n, r, a) for (n, r), a in zip(items, adj)]
    return out + [""]


def report(idx: dict, label: str) -> list[str]:
    present = {c for _, _, c, _ in idx}
    h = [c for c in HARMLESS if c in present]
    br = [c for c in BREAKING if c in present]
    out = [f"## {label}", "", f"recordings: {len(recordings(idx))} on {len({t for t, _ in recordings(idx)})} tasks; "
           f"situations: {', '.join(sorted(present))}", ""]
    out += family("1. Relevance: does ignoring a change fail only when the change breaks the plan?",
                  [(f"Ignore: harmless ({', '.join(h)}) vs breaking ({', '.join(br)})",
                    group_pairs(idx, "R0", h, br))],
                  "Per recording: Ignore's mean success over the harmless situations minus over the breaking ones.")
    loc = []
    if {"E", "F"} & present:
        loc.append(("Ignore, harmless: one field (A, B, A') vs global (E, F)",
                    group_pairs(idx, "R0", ["A", "B", "A'"], ["E", "F"])))
    if {"G", "H"} & present:
        loc.append(("Ignore, breaking: one field (G, H, G') vs global (C, D)",
                    group_pairs(idx, "R0", ["G", "H", "G'"], ["C", "D"])))
    out += family("2. Locality: within a relevance level, does one field vs global matter for Ignore?", loc,
                  "A difference near zero with a narrow interval supports 'relevance, not locality'.")
    com = [c for c in COMMITTED if c in present]
    out += family(f"3. Rewind after the agent has acted (committed situations: {', '.join(com)})",
                  [(f"{NAMES[a]} vs Rewind", arm_pairs(idx, com, a, "R6")) for a in ("R3", "R4", "R5", "R7")])
    out += family(f"4. Each repair vs Ignore on breaking changes ({', '.join(br)})",
                  [(f"{NAMES[a]} vs Ignore", arm_pairs(idx, br, a, "R0")) for a in ("R3", "R4", "R5", "R6", "R7")])
    out += family(f"5. Ranking the main repairs on breaking changes ({', '.join(br)})",
                  [(f"{NAMES[a]} vs {NAMES[b]}", arm_pairs(idx, br, a, b))
                   for a, b in itertools.combinations(("R3", "R4", "R5", "R7"), 2)],
                  "Expected to be inconclusive at this sample size; reported so the report does not over-rank.")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", nargs=3, action="append", metavar=("PATH", "MODEL", "LABEL"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exclude-task", action="append", default=[],
                    help="drop a task (sensitivity check, e.g. tau2-18, whose baseline nearly fills the 40-step cap)")
    args = ap.parse_args(argv)
    out = ["# Pooled tests (paired, task-clustered)", "",
           "Left and right are mean success; the difference is left minus right. p (task permutation) is the "
           "primary test; Holm corrects it within each numbered family.", ""]
    if args.exclude_task:
        out += [f"Excluded tasks (sensitivity check): {', '.join(args.exclude_task)}", ""]
    for path, model, label in args.input:
        rows = [r for r in regime.load(path, solved_baseline=True)
                if r["model"] == model and r["task"] not in args.exclude_task]
        out += report(index(rows), label)
    Path(args.out).write_text("\n".join(out))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
