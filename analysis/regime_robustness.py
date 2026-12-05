"""How robust is the regime map? Weight sensitivity and the held-out rule test (RQ1b).

1. Weight sensitivity. The profile weights (regime.PROFILES) were published in the midpoint report on
   2026-10-25, before any L1r data existed, and are not changed. To show how much the winners depend on them,
   every weight of a profile is multiplied by an independent random factor between 1/2 and 2 (log-uniform),
   2,000 times, and the winner of each situation is recomputed on the full data. Reported per profile and
   situation: how often the winner is unchanged, and how often the coarser choice ("ignore" vs "repair") is.
3. Escalation credit (reported next to the main map, decided 2026-12-04). By default an escalation (R8) is a
   failure. The proposal's alternative: escalating counts as a success when the change breaks the plan (handing
   over is then correct) and as a failure when it is harmless; the profile's flat escalation penalty (the human's
   time) applies either way. The table gives each profile's winners with and without that credit, with R8 arms
   from the extension (block l1x, default detection) added to the core arms.
2. RQ1b. Leave one situation out, fit a depth-2 rule over the situation variables (C1 locality, C2 relevance,
   C3 timing) on the rest, and compare the utility of the rule's choice on the left-out situation with the best
   fixed strategy (regime.held_out). Positive gain means situation-dependent choice beats one fixed strategy.

    .venv/bin/python -m analysis.regime_robustness --out report/figures/robustness.md \\
        runs/local_pilot/current/results/l1.jsonl,runs/local_pilot/current/annotated/l1r.jsonl qwen3.5-9b-gptq4
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np

from analysis import regime
from analysis.report_figures import L1R_SITUATIONS

NAMES = {"R0": "Ignore", "R3": "Replace and flag", "R4": "Append and reason", "R5": "Selective recompute",
         "R6": "Rewind", "R7": "Fork"}


def winners(rows: list[dict], weights: dict, scales: dict, codes: dict[str, str]) -> dict[str, str]:
    table = regime.config_table(rows, weights, scales)
    return {code: max(sorted(table[cid]["u"]), key=table[cid]["u"].get) for code, cid in codes.items()
            if cid in table}


def sensitivity(rows: list[dict], codes: dict[str, str], n: int = 2000, seed: int = 0) -> list[str]:
    scales = regime.axis_scales(rows)
    rng = np.random.default_rng(seed)
    out = ["## 1. Weight sensitivity", "",
           f"Each weight multiplied by an independent log-uniform factor in [1/2, 2]; {n} draws per profile. "
           "'same' = the winner with the published weights; 'same choice' = Ignore stays Ignore, or a repair "
           "stays a repair.", ""]
    for prof, weights in regime.PROFILES.items():
        base = winners(rows, weights, scales, codes)
        same, coarse, alt = Counter(), Counter(), {c: Counter() for c in base}
        for _ in range(n):
            w = {k: v * float(np.exp(rng.uniform(np.log(0.5), np.log(2)))) for k, v in weights.items()}
            win = winners(rows, w, scales, codes)
            for c, a in win.items():
                same[c] += a == base[c]
                coarse[c] += (a == "R0") == (base[c] == "R0")
                alt[c][a] += 1
        out += [f"### {prof}", "", "| situation | winner (published weights) | same | same choice | other winners |",
                "|---|---|---|---|---|"]
        for c in base:
            others = ", ".join(f"{a} {k / n:.0%}" for a, k in alt[c].most_common() if a != base[c])
            out.append(f"| {c} | {base[c]} ({NAMES.get(base[c], base[c])}) | {same[c] / n:.0%} | "
                       f"{coarse[c] / n:.0%} | {others or '-'} |")
        out.append("")
    return out


def rq1b(rows: list[dict]) -> list[str]:
    scales = regime.axis_scales(rows)
    out = ["## 2. RQ1b: does a two-question rule beat the best fixed strategy on a left-out situation?", "",
           "Gain is the left-out situation's mean utility of the rule's choice minus the best fixed strategy's "
           "(bootstrap over situations). The rule shown is fitted on all situations.", "",
           "| profile | best fixed | situations | mean gain [95% CI] |", "|---|---|---|---|"]
    trees = []
    for prof, weights in regime.PROFILES.items():
        table = regime.config_table(rows, weights, scales)
        ho = regime.held_out(table)
        fixed = regime.best_fixed(table)
        if ho.get("n"):
            out.append(f"| {prof} | {fixed} ({NAMES.get(fixed, fixed)}) | {ho['n']} | {ho['mean_gain']:+.2f} "
                       f"[{ho['ci95'][0]:+.2f}, {ho['ci95'][1]:+.2f}] |")
        trees += [f"**{prof}**", "", "```", regime.fit_tree(table).describe().rstrip(), "```", ""]
    return out + ["", "Rules fitted on all situations:", ""] + trees


def credited(r: dict) -> dict:
    return {**r, "success": r["C2_relevance"] != "benign"} if r["action"] == "R8" else r


def escalation(rows: list[dict], esc: list[dict], codes: dict[str, str]) -> list[str]:
    plain = rows + esc
    credit = rows + [credited(r) for r in esc]
    out = ["## 3. Escalation credit", "",
           f"{len(esc)} escalation (R8) arms; without credit they are failures, with credit they succeed exactly "
           "when the change breaks the plan. The flat escalation penalty applies in both. Scales are those of the "
           "main map (core arms), so 'no credit' differs from the main map only where R8 wins.", "",
           "| profile | " + " | ".join(codes) + " |", "|---|" + "---|" * len(codes)]
    scales = regime.axis_scales(rows)  # the main map's scales, so "no credit" differs from it only by R8
    for prof, weights in regime.PROFILES.items():
        a = winners(plain, weights, scales, codes)
        b = winners(credit, weights, scales, codes)
        out.append(f"| {prof}: no credit | " + " | ".join(a.get(c, "-") for c in codes) + " |")
        out.append(f"| {prof}: credit | " + " | ".join(
            (f"**{b[c]}**" if b.get(c) != a.get(c) else b.get(c, "-")) for c in codes) + " |")
    sit = {cid: c for c, cid in codes.items()}
    by = {}
    for r in esc:
        by.setdefault(sit[r["config_id"]], []).append(r)
    out += ["", "R8 arms per situation: " + ", ".join(f"{c} {len(by.get(c, []))}" for c in codes), ""]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("model")
    ap.add_argument("--out", required=True)
    ap.add_argument("--draws", type=int, default=2000)
    ap.add_argument("--escalation", help="result file with R8 arms (the l1x block) for the escalation-credit table")
    args = ap.parse_args(argv)
    codes = {code: cid for code, cid, _, _ in L1R_SITUATIONS}
    rows = [r for r in regime.load(args.path, solved_baseline=True)
            if r["model"] == args.model and r["config_id"] in codes.values()
            and (r.get("C6_trigger"), r.get("C7_precision")) == ("checkpoint_tool", "field")]
    present = {r["config_id"] for r in rows}
    codes = {c: cid for c, cid in codes.items() if cid in present}
    out = [f"# Regime-map robustness ({args.model}; {len(rows)} arms, solved recordings only)", ""]
    out += sensitivity(rows, codes, args.draws) + rq1b(rows)
    if args.escalation:
        esc = [r for r in regime.load(args.escalation, solved_baseline=True)
               if r["model"] == args.model and r["action"] == "R8" and r["config_id"] in codes.values()
               and (r.get("C6_trigger"), r.get("C7_precision")) == ("checkpoint_tool", "field")]
        out += escalation(rows, esc, codes)
    Path(args.out).write_text("\n".join(out))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
