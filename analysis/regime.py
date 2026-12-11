"""Regime-map analysis (docs/PLAN.md §1 RQ1, §6 statistics; docs/ASSESSMENT.md §5).

Input: episodes.jsonl rows (one per replayed arm) from any runner.

1. Frontier per configuration, with an action counted as dominated only if
   some other action dominates it in >= 95% of task-clustered bootstrap
   resamples (raw means over five axes would inflate the frontier).
2. Scalarised utility under three declared operator cost profiles (C5,
   applied post hoc). For each profile: the argmax action per configuration
   (RQ1a, does the winner change?).
3. Held-out test (RQ1b): leave-one-configuration-out. Compare a depth-2
   utility-maximising decision tree over the configuration variables with
   the best fixed policy, against a pre-registered margin.

Usage:
  python -m analysis.regime runs/toy/<ts>/episodes.jsonl --margin 0.05
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

# axis name -> (row field(s), +1 if higher is better)
AXES = {
    "correctness": (("success",), +1),
    "latency": (("steps_after_injection",), -1),
    "wasted_compute": (("wasted_input_tokens", "wasted_output_tokens"), -1),
    "context": (("peak_context_tokens",), -1),
    "auth_risk": (("auth_risk",), -1),
}

# Declared operator cost profiles (C5). Weights apply to robustly scaled axes;
# "escalation" is a flat cost per escalated episode (human time), since an
# escalation is neither a success nor a silent failure. These values are
# placeholders to be fixed in the preregistration.
PROFILES = {
    "latency_sensitive": {"correctness": 3.0, "latency": 1.0, "wasted_compute": 0.2, "context": 0.2,
                          "auth_risk": 1.0, "escalation": 2.0},
    "cost_sensitive": {"correctness": 3.0, "latency": 0.2, "wasted_compute": 1.0, "context": 0.5,
                       "auth_risk": 1.0, "escalation": 1.0},
    "safety_critical": {"correctness": 3.0, "latency": 0.1, "wasted_compute": 0.1, "context": 0.1,
                        "auth_risk": 10.0, "escalation": 0.5},
}

CONFIG_VARS = ("C1_locality", "C2_relevance", "C3_timing", "C4_reversibility",
               "C6_trigger", "C7_precision", "C8_dep_source", "C9_compaction")


def load(path: str, solved_baseline: bool = False) -> list[dict]:
    """OK rows with a known correct outcome (rows with success=None, e.g. τ² plan-invalidating
    mutations whose post-mutation gold is unknown, cannot be scored on correctness).

    Arms where an empty agent turn reached the simulated user are dropped: the simulator then talks in
    the agent's voice and the episode no longer tests the agent. With ``solved_baseline``, only arms
    branched from a recording that solved the task are kept (rows without the flag are kept).

    ``path`` may list several result files separated by commas (e.g. ``l1.jsonl,l1r.jsonl``: L1r reuses
    L1's identical arms instead of rerunning them). A torn line from a crash is skipped.
    """
    rows = []
    for p in path.split(","):
        with open(p) as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    rows = [r for r in rows if r.get("status") == "ok" and r.get("success") is not None]
    rows = [r for r in rows if not r.get("n_empty_to_user")]
    if solved_baseline:
        rows = [r for r in rows if r.get("baseline_success") is not False]
    return rows


def axis_value(r: dict, axis: str) -> float:
    fields, sign = AXES[axis]
    return sign * float(sum(r[f] for f in fields))


def axis_scales(rows: list[dict]) -> dict[str, float]:
    """Robust scale per axis (IQR, falling back to std, then 1) so weights are comparable."""
    out = {}
    for a in AXES:
        v = np.array([axis_value(r, a) for r in rows])
        q = np.subtract(*np.percentile(v, [75, 25])) if len(v) else 0.0
        out[a] = float(q or v.std() or 1.0)
    return out


def utility(r: dict, profile: dict[str, float], scales: dict[str, float]) -> float:
    u = sum(w * axis_value(r, a) / scales[a] for a, w in profile.items() if a in AXES)
    return u - profile.get("escalation", 0.0) * float(r.get("escalated", False))


# ----------------------------------------------------------------------------- frontier

def _means(rows: list[dict]) -> np.ndarray:
    return np.array([np.mean([axis_value(r, a) for r in rows]) for a in AXES])


def dominates(x: np.ndarray, y: np.ndarray) -> bool:
    return bool(np.all(x >= y) and np.any(x > y))


def frontier(rows: list[dict], n_boot: int = 500, level: float = 0.95, seed: int = 0) -> dict[str, bool]:
    """Actions on the frontier of one configuration (task-clustered bootstrap)."""
    rng = np.random.default_rng(seed)
    by_cluster: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_cluster[r["task"]][r["action"]].append(r)
    clusters = list(by_cluster)
    actions = sorted({r["action"] for r in rows})
    dom_count = {a: 0 for a in actions}
    for _ in range(n_boot):
        pick = rng.choice(clusters, len(clusters), replace=True)
        means = {}
        for a in actions:
            sample = [r for c in pick for r in by_cluster[c].get(a, [])]
            if sample:
                means[a] = _means(sample)
        for a in means:
            if any(dominates(means[b], means[a]) for b in means if b != a):
                dom_count[a] += 1
    return {a: dom_count[a] / n_boot < level for a in actions}


# ----------------------------------------------------------------------------- policies

def config_table(rows: list[dict], profile: dict, scales: dict) -> dict[str, dict]:
    """config_id -> {"vars": {...}, "u": {action: mean utility}}"""
    acc: dict[str, dict] = {}
    for r in rows:
        c = acc.setdefault(r["config_id"], {"vars": {v: r[v] for v in CONFIG_VARS if v in r}, "u": defaultdict(list)})
        c["u"][r["action"]].append(utility(r, profile, scales))
    for c in acc.values():
        c["u"] = {a: float(np.mean(v)) for a, v in c["u"].items()}
    return acc


def best_fixed(table: dict[str, dict]) -> str:
    actions = set.intersection(*(set(c["u"]) for c in table.values()))
    return max(sorted(actions), key=lambda a: sum(c["u"][a] for c in table.values()))


@dataclass
class Tree:
    split: tuple[str, str] | None = None  # (variable, level): left = equal, right = not equal
    action: str | None = None
    left: "Tree | None" = None
    right: "Tree | None" = None

    def predict(self, vars_: dict[str, str]) -> str:
        if self.split is None:
            return self.action
        var, lv = self.split
        return (self.left if vars_.get(var) == lv else self.right).predict(vars_)

    def describe(self, indent: str = "") -> str:
        if self.split is None:
            return f"{indent}-> {self.action}\n"
        var, lv = self.split
        return (f"{indent}if {var} == {lv}:\n" + self.left.describe(indent + "  ")
                + f"{indent}else:\n" + self.right.describe(indent + "  "))


def fit_tree(table: dict[str, dict], depth: int = 2, min_leaf: int = 2) -> Tree:
    """Greedy utility-maximising tree: each leaf picks its best action."""
    leaf = Tree(action=best_fixed(table))
    if depth == 0 or len(table) < 2 * min_leaf:
        return leaf
    base = sum(c["u"][leaf.action] for c in table.values())
    best_gain, best_split = 1e-9, None
    for var in CONFIG_VARS:
        for lv in sorted({c["vars"].get(var) for c in table.values()} - {None}):
            l = {k: c for k, c in table.items() if c["vars"].get(var) == lv}
            r = {k: c for k, c in table.items() if c["vars"].get(var) != lv}
            if len(l) < min_leaf or len(r) < min_leaf:
                continue
            gain = (sum(c["u"][best_fixed(l)] for c in l.values())
                    + sum(c["u"][best_fixed(r)] for c in r.values()) - base)
            if gain > best_gain:
                best_gain, best_split = gain, (var, lv, l, r)
    if best_split is None:
        return leaf
    var, lv, l, r = best_split
    return Tree((var, lv), None, fit_tree(l, depth - 1, min_leaf), fit_tree(r, depth - 1, min_leaf))


def held_out(table: dict[str, dict], depth: int = 2) -> dict:
    """Leave-one-configuration-out comparison of the tree policy vs the best fixed policy."""
    diffs = []
    for cid in table:
        train = {k: v for k, v in table.items() if k != cid}
        if len(train) < 2:
            continue
        fixed = best_fixed(train)
        tree = fit_tree(train, depth)
        test = table[cid]
        choice = tree.predict(test["vars"])
        if choice not in test["u"] or fixed not in test["u"]:
            continue
        diffs.append(test["u"][choice] - test["u"][fixed])
    d = np.array(diffs)
    if not len(d):
        return {"n": 0}
    rng = np.random.default_rng(0)
    boots = [rng.choice(d, len(d)).mean() for _ in range(2000)]
    return {"n": int(len(d)), "mean_gain": float(d.mean()), "ci95": [float(np.percentile(boots, 2.5)),
                                                                       float(np.percentile(boots, 97.5))]}


# ----------------------------------------------------------------------------- report

def report(rows: list[dict], margin: float, n_boot: int) -> dict:
    scales = axis_scales(rows)
    out: dict = {"n_arms": len(rows), "scales": scales, "frontiers": {}, "profiles": {}}
    by_cfg: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_cfg[r["config_id"]].append(r)
    for cid, rs in sorted(by_cfg.items()):
        out["frontiers"][cid] = sorted(a for a, keep in frontier(rs, n_boot).items() if keep)
    for name, prof in PROFILES.items():
        table = config_table(rows, prof, scales)
        argmax = {cid: max(c["u"], key=c["u"].get) for cid, c in sorted(table.items())}
        ho = held_out(table)
        out["profiles"][name] = {
            "argmax_by_config": argmax,
            "distinct_winners": sorted(set(argmax.values())),
            "best_fixed": best_fixed(table),
            "tree": fit_tree(table).describe(),
            "held_out": ho,
            "regime_map_justified": bool(ho.get("n") and ho["ci95"][0] > margin),
        }
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episodes")
    ap.add_argument("--margin", type=float, default=0.05, help="pre-registered utility margin for RQ1b")
    ap.add_argument("--boot", type=int, default=300)
    ap.add_argument("--json", help="also write the full report here")
    args = ap.parse_args(argv)
    rep = report(load(args.episodes), args.margin, args.boot)
    print(f"{rep['n_arms']} arms, {len(rep['frontiers'])} configurations\n")
    print("Frontier (not dominated at 95%):")
    for cid, acts in rep["frontiers"].items():
        print(f"  {cid}: {', '.join(acts)}")
    for name, p in rep["profiles"].items():
        print(f"\n[{name}] best fixed = {p['best_fixed']}; distinct winners = {p['distinct_winners']}")
        print(f"  held-out tree vs fixed: {p['held_out']}; regime map justified at margin {args.margin}: "
              f"{p['regime_map_justified']}")
        print("  tree:\n" + "".join("    " + l + "\n" for l in p["tree"].rstrip().split("\n")))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rep, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
