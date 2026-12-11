"""Cost model from docs/PLAN.md §10 as code, so the budget can be re-estimated from pilot data.

Every number is an assumption from docs/PLAN.md §10.1 unless overridden. After the
pilot, pass measured token profiles with ``--profile measured.json``, a file
mapping env -> {"input": tokens_per_episode, "output": tokens_per_episode}
(``analysis/summarize.py`` writes one from run logs).

This script only does arithmetic; it calls no API.

Usage:
  python -m experiments.cost_model                       # docs/PLAN.md defaults
  python -m experiments.cost_model --gpu-price 1.6 --batch --core-actions
  python -m experiments.cost_model --profile runs/pilot/token_profile.json
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass

# Prices checked against the claude-api skill model table (cached 2026-10-06). Verify before spending.
PRICES = {  # $/MTok: input, output, cache read, cache write (5-minute TTL = 1.25x input)
    "claude-sonnet-5": (2.00, 10.00, 0.20, 2.50),
    "claude-sonnet-5-5": (2.00, 10.00, 0.20, 2.50),
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
}
PROFILE = {"E1": {"input": 300_000, "output": 9_600}, "E2": {"input": 96_000, "output": 3_200},
           "E3": {"input": 200_000, "output": 5_000}}
EPISODES_PER_GPU_HOUR = {  # docs/PLAN.md §10.1, after the 50% utilisation derate
    "9B": {"E1": 400, "E2": 1200}, "14B": {"E1": 275, "E2": 800}, "27B": {"E1": 170, "E2": 500, "E3": 300},
    "122B": {"E1": 100, "E2": 300},
}


@dataclass
class Assumptions:
    cache_hit: float = 0.85
    action_mix: float = 1.25
    gpu_price: float = 3.00
    batch: bool = False
    actions: int = 9


def api_episode_cost(model: str, env: str, a: Assumptions, profile=PROFILE) -> float:
    inp, out, cread, cwrite = PRICES[model]
    eff_in = a.cache_hit * cread + (1 - a.cache_hit) * cwrite
    p = profile[env]
    cost = (p["input"] / 1e6 * eff_in + p["output"] / 1e6 * out) * a.action_mix
    return cost * (0.5 if a.batch else 1.0)


def gpu_episode_cost(size: str, env: str, a: Assumptions, profile=PROFILE) -> float:
    rate = EPISODES_PER_GPU_HOUR[size][env]
    scale = profile[env]["input"] / PROFILE[env]["input"]  # throughput scales ~inversely with tokens
    return a.gpu_price / rate * scale


def budget(a: Assumptions, profile=PROFILE) -> list[tuple[str, float]]:
    k = a.actions / 9
    n_open = 40 * 24 * 9 * 3 * k  # tasks x configs x actions x seeds, per env
    n_frontier = 20 * 12 * 9 * 2 * k
    rows = [
        ("E0 trace mining (CPU)", 25.0),
        ("Pilot (E2: 27B + Sonnet 5, + 20 GPU-h debugging)",
         720 * api_episode_cost("claude-sonnet-5", "E2", a, profile) + (720 / 500 + 20) * a.gpu_price),
        ("Core-open 9B (E1+E2)", n_open * (gpu_episode_cost("9B", "E1", a, profile) + gpu_episode_cost("9B", "E2", a, profile))),
        ("Core-open 27B (E1+E2)", n_open * (gpu_episode_cost("27B", "E1", a, profile) + gpu_episode_cost("27B", "E2", a, profile))),
        ("User simulator for E2 (27B)", 45 * a.gpu_price * k),
        ("Core-frontier Sonnet 5 (E1+E2)", n_frontier * (api_episode_cost("claude-sonnet-5", "E1", a, profile)
                                                         + api_episode_cost("claude-sonnet-5", "E2", a, profile))),
        ("OFAT sweeps (27B, E2)", 4300 * k * gpu_episode_cost("27B", "E2", a, profile)),
        ("Systems family (Qwen3-14B, 120 GPU-h secure tier)", 120 * 3.49),
        ("CPU sandbox host", 420.0),
    ]
    core = sum(c for _, c in rows)
    rows.append(("== core subtotal", core))
    ext = [
        ("Extended 122B-A10B (E1+E2)", n_open * (gpu_episode_cost("122B", "E1", a, profile) + gpu_episode_cost("122B", "E2", a, profile))),
        ("Spot-check Opus 5.5", 540 * k * (api_episode_cost("claude-opus-5-5", "E1", a, profile) + api_episode_cost("claude-opus-5-5", "E2", a, profile))),
        ("External E3 (27B + Sonnet 5)", 1920 * api_episode_cost("claude-sonnet-5", "E3", a, profile) + 12 * a.gpu_price),
    ]
    rows += ext
    rows.append(("== full subtotal", core + sum(c for _, c in ext)))
    rows.append(("== full + 25% contingency", (core + sum(c for _, c in ext)) * 1.25))
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpu-price", type=float, default=3.00)
    ap.add_argument("--cache-hit", type=float, default=0.85)
    ap.add_argument("--batch", action="store_true", help="Anthropic Batch API (-50%%) for frontier runs")
    ap.add_argument("--core-actions", action="store_true", help="6-action core set instead of 9")
    ap.add_argument("--profile", help="JSON with measured per-episode tokens per env")
    args = ap.parse_args(argv)
    profile = dict(PROFILE)
    if args.profile:
        with open(args.profile) as f:
            profile.update(json.load(f))
    a = Assumptions(cache_hit=args.cache_hit, gpu_price=args.gpu_price, batch=args.batch,
                    actions=6 if args.core_actions else 9)
    print("Per-episode cost (USD):")
    for env in ("E1", "E2", "E3"):
        print(f"  {env}: sonnet-5 ${api_episode_cost('claude-sonnet-5', env, a, profile):.3f}  "
              f"opus-5.5 ${api_episode_cost('claude-opus-5-5', env, a, profile):.3f}  "
              f"27B ${gpu_episode_cost('27B', env, a, profile):.4f}")
    print("\nBudget by block (USD):")
    for name, cost in budget(a, profile):
        print(f"  {name:55s} {cost:>10,.0f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
