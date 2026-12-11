"""Preliminary figures for the local pilot (docs/PLAN.md §9A): Pareto frontiers and regime maps.

Inputs are the pilot's results/*.jsonl files. Only OK rows with a known outcome are used
(``regime.load``). Every interval is a 95% task-clustered bootstrap: tasks are resampled
with replacement and all actions share each resample, so comparisons are paired.

Figures (written to --out):
  pareto_tokens_l1.png    success vs total tokens per episode, one panel per L1 scenario
  pareto_latency_l1.png   success vs steps after injection, same panels
  pareto_tokens_l0.png    the same for L0 (all 11 actions, toy + τ²; 3-5 tasks per point)
  regime_map_l1.png       winning action per scenario under each operator profile
  utility_delta_l1.png    each action's utility minus Ignore (R0), per scenario and profile
  summary.md              tables behind every figure, the 5-axis frontier, and the held-out test

Usage:
  .venv/bin/python -m analysis.pilot_figures --l1 runs/local_pilot/current/results/l1.jsonl \\
      --l0 runs/local_pilot/current/results/l0_tau2.jsonl runs/local_pilot/current/results/l0_toy.jsonl \\
      --out runs/local_pilot/current/analysis
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from analysis import regime  # noqa: E402
from harness.actions import REPAIR_NAMES  # noqa: E402

# Reference palette (dataviz skill, light mode); categorical order validated for 6 adjacent slots.
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
FRONTIER, DOMINATED = "#2a78d6", "#a3a29c"
ACTION_COLORS = {"R0": "#2a78d6", "R3": "#eb6834", "R4": "#1baf7a", "R5": "#eda100", "R6": "#e87ba4",
                 "R7": "#008300"}
DIVERGING = LinearSegmentedColormap.from_list("blue_gray_red", ["#e34948", "#f0efec", "#2a78d6"])

SCENARIOS = [("benign", "pending"), ("benign", "committed"), ("plan_invalidating", "pending"),
             ("plan_invalidating", "committed")]
MODEL = ""  # set in main(); used in figure titles
RELEVANCE_LABEL = {"benign": "Benign (address change)", "plan_invalidating": "Plan-invalidating (tool rename)"}


def _name(code: str) -> str:
    # R1 (validate-at-commit) was merged into C6 = checkpoint_commit; older runs still contain it.
    return REPAIR_NAMES.get(code, {"R1": "Validate-at-commit (retired)"}.get(code, code))


def total_tokens(r: dict) -> float:
    return float(r["input_tokens"] + r["cached_input_tokens"] + r["output_tokens"]
                 + r["wasted_input_tokens"] + r["wasted_output_tokens"])


METRICS = {
    "success": lambda r: float(r["success"]),
    "tokens": total_tokens,
    "steps": lambda r: float(r["steps_after_injection"]),
}


def task_bootstrap(rows: list[dict], fn, n_boot: int = 2000, seed: int = 0) -> dict[str, np.ndarray]:
    """action -> array of bootstrap means of fn(row) (row 0 is the point estimate)."""
    rng = np.random.default_rng(seed)
    cells: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        cells[r["task"]][r["action"]].append(fn(r))
    tasks = sorted(cells)
    actions = sorted({r["action"] for r in rows})
    picks = [np.arange(len(tasks))] + [rng.integers(0, len(tasks), len(tasks)) for _ in range(n_boot)]
    out = {a: np.full(len(picks), np.nan) for a in actions}
    for b, pick in enumerate(picks):
        for a in actions:
            vals = [v for i in pick for v in cells[tasks[i]].get(a, [])]
            if vals:
                out[a][b] = np.mean(vals)
    return out


def ci(v: np.ndarray) -> tuple[float, float, float]:
    rest = v[1:][~np.isnan(v[1:])]
    return float(v[0]), float(np.percentile(rest, 2.5)), float(np.percentile(rest, 97.5))


def frontier_2d(succ: dict[str, np.ndarray], cost: dict[str, np.ndarray], level: float | None = 0.95) -> dict[str, bool]:
    """On the frontier unless some other action has >= success and <= cost (one strictly) in
    at least `level` of the bootstrap resamples. ``level=None`` uses the point estimates only (row 0):
    the ordinary Pareto frontier."""
    keep = {}
    rows = slice(0, 1) if level is None else slice(1, None)
    for a in succ:
        dominated = np.zeros(len(succ[a][rows]), dtype=bool)
        for b in succ:
            if b == a:
                continue
            s_a, s_b, c_a, c_b = succ[a][rows], succ[b][rows], cost[a][rows], cost[b][rows]
            dominated |= (s_b >= s_a) & (c_b <= c_a) & ((s_b > s_a) | (c_b < c_a))
        keep[a] = not dominated[0] if level is None else dominated.mean() < level
    return keep


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=8)
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def _place_labels(ax, table: list[dict]) -> None:
    """Label each point with its action code, trying offsets until the label clears earlier labels
    and every marker (estimated in display pixels at 150 dpi)."""
    ax.figure.canvas.draw()
    pts = {t["action"]: ax.transData.transform((t["cost"][0], t["success"][0])) for t in table}
    offsets = [(7, 5), (7, -14), (-24, 5), (-24, -14), (7, 16), (-24, 16), (7, -26), (-24, -26)]
    taken: list[tuple[float, float, float, float]] = []
    px = ax.figure.dpi / 72

    def clash(box) -> bool:
        x0, y0, x1, y1 = box
        if any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in taken):
            return True
        return any(x0 - 8 < p[0] < x1 + 8 and y0 - 8 < p[1] < y1 + 8 for p in pts.values())

    for t in sorted(table, key=lambda t: (-t["success"][0], t["cost"][0])):
        x, y = pts[t["action"]]
        w, h = 7.5 * len(t["action"]) * px, 10 * px
        for dx, dy in offsets:
            box = (x + dx * px, y + dy * px, x + dx * px + w, y + dy * px + h)
            if not clash(box):
                break
        else:
            dx, dy = offsets[0]
            box = (x + dx * px, y + dy * px, x + dx * px + w, y + dy * px + h)
        taken.append(box)
        on = t["frontier"]
        ax.annotate(t["action"], (t["cost"][0], t["success"][0]), xytext=(dx, dy), textcoords="offset points",
                    fontsize=8.5, color=INK if on else INK_2, fontweight="bold" if on else "normal")


def pareto_panel(ax, rows: list[dict], cost_key: str, title: str, scale: float = 1.0) -> list[dict]:
    succ = task_bootstrap(rows, METRICS["success"])
    cost = task_bootstrap(rows, METRICS[cost_key])
    keep = frontier_2d(succ, cost)
    table = []
    for a in succ:
        s, s_lo, s_hi = ci(succ[a])
        c, c_lo, c_hi = (x / scale for x in ci(cost[a]))
        on = keep[a]
        col = FRONTIER if on else DOMINATED
        ax.errorbar(c, s, yerr=[[s - s_lo], [s_hi - s]], xerr=[[c - c_lo], [c_hi - c]], fmt="none",
                    ecolor=col, elinewidth=1, alpha=0.45, capsize=0)
        ax.scatter([c], [s], s=60, color=col if on else SURFACE, edgecolor=col, linewidth=2, zorder=3)
        table.append({"action": a, "success": (s, s_lo, s_hi), "cost": (c, c_lo, c_hi), "frontier": on,
                      "n": sum(1 for r in rows if r["action"] == a)})
    _place_labels(ax, table)
    # Staircase through the point estimates of the robust frontier.
    pts = sorted((t["cost"][0], t["success"][0]) for t in table if t["frontier"])
    stair, best = [], -1.0
    for c, s in pts:
        if s > best:
            stair.append((c, s))
            best = s
    if len(stair) > 1:
        xs, ys = zip(*stair)
        ax.step(xs, ys, where="post", color=FRONTIER, linewidth=1.5, alpha=0.6, zorder=2)
    ax.set_title(title, fontsize=9.5, color=INK, loc="left")
    ax.set_ylim(-0.05, 1.08)
    _style(ax)
    return table


def pareto_figure(groups: list[tuple[str, list[dict]]], cost_key: str, xlabel: str, path: Path,
                  suptitle: str, ncols: int = 2, scale: float = 1.0) -> dict[str, list[dict]]:
    nrows = -(-len(groups) // ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(5.2 * ncols, 4.0 * nrows), squeeze=False, facecolor=SURFACE)
    tables = {}
    for ax, (title, rows) in zip(axes.flat, groups):
        tables[title] = pareto_panel(ax, rows, cost_key, title, scale)
    for ax in axes[-1]:
        ax.set_xlabel(xlabel, fontsize=9, color=INK_2)
    for ax in axes[:, 0]:
        ax.set_ylabel("Task success rate", fontsize=9, color=INK_2)
    for ax in list(axes.flat)[len(groups):]:
        ax.set_visible(False)
    handles = [plt.Line2D([], [], marker="o", linestyle="-", color=FRONTIER, markersize=7, label="Pareto frontier (not dominated at 95%)"),
               plt.Line2D([], [], marker="o", linestyle="", color=DOMINATED, markerfacecolor=SURFACE,
                          markeredgewidth=2, markersize=7, label="Dominated in ≥95% of resamples")]
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=8.5, labelcolor=INK_2)
    fig.suptitle(suptitle, fontsize=11, color=INK, x=0.02, ha="left")
    fig.tight_layout(rect=(0, 0.05, 1, 0.97))
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)
    return tables


def scenario_rows(rows: list[dict]) -> dict[tuple[str, str], list[dict]]:
    out = defaultdict(list)
    for r in rows:
        out[(r["C2_relevance"], r["C3_timing"])].append(r)
    return out


def utilities(rows: list[dict], profile: dict, scales: dict) -> dict[str, np.ndarray]:
    return task_bootstrap(rows, lambda r: regime.utility(r, profile, scales))


def regime_figure(by_scn: dict, scales: dict, path: Path) -> dict:
    """One 2x2 map (relevance x timing) per operator profile; each cell names the winning action."""
    profiles = list(regime.PROFILES)
    fig, axes = plt.subplots(1, len(profiles), figsize=(4.3 * len(profiles), 4.2), facecolor=SURFACE)
    result = {}
    for ax, name in zip(axes, profiles):
        ax.set_facecolor(SURFACE)
        for i, rel in enumerate(("benign", "plan_invalidating")):
            for j, tim in enumerate(("pending", "committed")):
                u = utilities(by_scn[(rel, tim)], regime.PROFILES[name], scales)
                acts = sorted(u)
                mat = np.vstack([u[a] for a in acts])  # actions x (1 + n_boot)
                win = acts[int(np.nanargmax(mat[:, 0]))]
                runner = sorted(acts, key=lambda a: -mat[acts.index(a), 0])[1]
                p_best = float(np.mean(np.nanargmax(mat[:, 1:], axis=0) == acts.index(win)))
                margin = float(mat[acts.index(win), 0] - mat[acts.index(runner), 0])
                result[(name, rel, tim)] = {"winner": win, "runner_up": runner, "margin": margin, "p_best": p_best}
                confident = p_best >= 0.8
                ax.add_patch(plt.Rectangle((j, 1 - i), 1, 1, facecolor=ACTION_COLORS[win],
                                           alpha=1.0 if confident else 0.35, edgecolor=SURFACE, linewidth=3,
                                           hatch=None if confident else "///"))
                ax.text(j + 0.5, 1 - i + 0.6, f"{win}", ha="center", va="center", fontsize=15, fontweight="bold",
                        color=INK)
                ax.text(j + 0.5, 1 - i + 0.38, _name(win), ha="center", va="center", fontsize=7.5, color=INK)
                ax.text(j + 0.5, 1 - i + 0.2, f"P(best)={p_best:.2f}  vs {runner} +{margin:.2f}",
                        ha="center", va="center", fontsize=7, color=INK)
        ax.set_xlim(0, 2)
        ax.set_ylim(0, 2)
        ax.set_xticks([0.5, 1.5], ["pending", "committed"], fontsize=8.5, color=INK_2)
        ax.set_yticks([1.5, 0.5], ["benign\n(address)", "plan-invalid.\n(tool rename)"], fontsize=8.5, color=INK_2)
        ax.set_xlabel("C3 timing", fontsize=9, color=INK_2)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(length=0)
        ax.set_title(name.replace("_", " "), fontsize=10, color=INK, loc="left")
    axes[0].set_ylabel("C2 relevance (C1 locality co-varies)", fontsize=9, color=INK_2)
    fig.suptitle(f"Regime map, L1 τ² on {MODEL}: best action by mean utility. Faded and hatched = P(best) < 0.8",
                 fontsize=10.5, color=INK, x=0.02, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)
    return result


def delta_figure(by_scn: dict, scales: dict, path: Path) -> dict:
    """Heatmap of each action's utility minus R0 (Ignore), with a 95% CI excluding 0 marked."""
    profiles = list(regime.PROFILES)
    actions = sorted(ACTION_COLORS)
    out = {}
    mats = {}
    for name in profiles:
        m = np.full((len(actions), len(SCENARIOS)), np.nan)
        sig = np.zeros_like(m, dtype=bool)
        for j, scn in enumerate(SCENARIOS):
            u = utilities(by_scn[scn], regime.PROFILES[name], scales)
            for i, a in enumerate(actions):
                d = u[a] - u["R0"]
                est, lo, hi = ci(d)
                m[i, j] = est
                sig[i, j] = a != "R0" and (lo > 0 or hi < 0)
                out[(name, scn, a)] = (est, lo, hi)
        mats[name] = (m, sig)
    vmax = max(np.nanmax(np.abs(m)) for m, _ in mats.values())
    fig, axes = plt.subplots(1, len(profiles), figsize=(4.0 * len(profiles) + 1.5, 4.0), facecolor=SURFACE)
    for ax, name in zip(axes, profiles):
        m, sig = mats[name]
        im = ax.imshow(m, cmap=DIVERGING, vmin=-vmax, vmax=vmax, aspect="auto")
        for i in range(m.shape[0]):
            for j in range(m.shape[1]):
                ax.text(j, i, f"{m[i, j]:+.2f}{'*' if sig[i, j] else ''}", ha="center", va="center", fontsize=8,
                        color=INK, fontweight="bold" if sig[i, j] else "normal")
        ax.set_xticks(range(len(SCENARIOS)), ["benign\npending", "benign\ncommitted", "invalid\npending",
                                              "invalid\ncommitted"], fontsize=7.5, color=INK_2)
        ax.set_yticks(range(len(actions)), [f"{a} {_name(a)}" if ax is axes[0] else "" for a in actions],
                      fontsize=7.5, color=INK_2)
        ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_title(name.replace("_", " "), fontsize=10, color=INK, loc="left")
    cb = fig.colorbar(im, ax=axes, shrink=0.8, pad=0.02)
    cb.set_label("utility minus R0 (blue = better than ignoring)", fontsize=8, color=INK_2)
    cb.ax.tick_params(labelsize=7, colors=INK_2)
    cb.outline.set_visible(False)
    fig.suptitle(f"Utility gain over Ignore (R0), L1 τ² on {MODEL}.  * = 95% task-bootstrap CI excludes 0",
                 fontsize=10.5, color=INK, x=0.02, ha="left")
    fig.savefig(path, dpi=150, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
    return out


def _fmt(t: tuple[float, float, float], pct: bool = False, digits: int = 1) -> str:
    if pct:
        return f"{t[0]:.0%} [{t[1]:.0%}, {t[2]:.0%}]"
    return f"{t[0]:.{digits}f} [{t[1]:.{digits}f}, {t[2]:.{digits}f}]"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--l1", required=True, help="L1 results (τ², 6 core actions, 4 scenarios)")
    ap.add_argument("--l0", nargs="*", default=[], help="L0 results (all 11 actions, pending only)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--boot", type=int, default=300, help="resamples for the 5-axis frontier")
    ap.add_argument("--model", help="model key to analyse (required when the results hold more than one)")
    ap.add_argument("--solved-baseline", action="store_true",
                    help="keep only arms whose unperturbed recording solved the task")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    l1 = regime.load(args.l1, args.solved_baseline)
    models = sorted({r["model"] for r in l1})
    if args.model is None and len(models) > 1:
        raise SystemExit(f"results hold several models {models}; pick one with --model")
    model = args.model or models[0]
    global MODEL
    MODEL = model
    l1 = [r for r in l1 if r["model"] == model]
    by_scn = scenario_rows(l1)
    titles = {s: f"{RELEVANCE_LABEL[s[0]]}, {s[1]}" for s in SCENARIOS}
    groups = [(titles[s], by_scn[s]) for s in SCENARIOS]
    tok = pareto_figure(groups, "tokens", "Total tokens per episode, thousands (incl. cached and discarded)",
                        out / "pareto_tokens_l1.png",
                        f"Success vs compute, L1 τ² on {model} ({len(l1)} arms; 95% task-bootstrap CIs)",
                        scale=1000.0)
    lat = pareto_figure(groups, "steps", "Agent steps after the mutation (logical latency)",
                        out / "pareto_latency_l1.png",
                        f"Success vs latency, L1 τ² on {model} ({len(l1)} arms; 95% task-bootstrap CIs)")

    l0_tables = {}
    if args.l0:
        l0 = [r for p in args.l0 for r in regime.load(p, args.solved_baseline) if r["model"] == model]
        l0_groups = []
        for env in ("tau2",):  # toy L0 has 1-3 tasks per relevance level: a harness check, not data
            for rel in ("benign", "plan_invalidating", "safety_violating"):
                rs = [r for r in l0 if r["env"] == env and r["C2_relevance"] == rel]
                if rs:
                    n_tasks = len({r["task"] for r in rs})
                    l0_groups.append((f"L0 {env}: {rel.replace('_', '-')}, pending ({n_tasks} tasks)", rs))
        l0_tables = pareto_figure(l0_groups, "tokens", "Total tokens per episode, thousands",
                                  out / "pareto_tokens_l0.png",
                                  "Success vs compute, L0 τ² (all 11 actions, 1 seed, 5 tasks; directional only)",
                                  ncols=3 if len(l0_groups) > 4 else 2, scale=1000.0)

    scales = regime.axis_scales(l1)
    reg = regime_figure(by_scn, scales, out / "regime_map_l1.png")
    delta = delta_figure(by_scn, scales, out / "utility_delta_l1.png")
    rep = regime.report(l1, margin=0.05, n_boot=args.boot)

    lines = ["# Local pilot: preliminary Pareto and regime analysis", "",
             f"Source: `{args.l1}` ({len(l1)} scored L1 arms)" + (f"; L0: {', '.join(f'`{p}`' for p in args.l0)}" if args.l0 else ""),
             "", "Intervals are 95% task-clustered bootstrap CIs (2000 resamples, paired across actions).", ""]
    for label, tables, unit in (("Success vs total tokens (thousands)", tok, "tokens"),
                                ("Success vs steps after injection", lat, "steps")):
        lines += [f"## {label}", "", "![](pareto_tokens_l1.png)" if unit == "tokens" else "![](pareto_latency_l1.png)", ""]
        for title, rows in tables.items():
            lines += [f"**{title}**", "", f"| Action | n | Success | {unit} | 2-D frontier |", "|---|---|---|---|---|"]
            for t in sorted(rows, key=lambda t: t["action"]):
                lines.append(f"| {t['action']} {_name(t['action'])} | {t['n']} | {_fmt(t['success'], True)} | "
                             f"{_fmt(t['cost'])} | {'yes' if t['frontier'] else 'no'} |")
            lines.append("")
    if l0_tables:
        lines += ["## L0 (all actions)", "", "![](pareto_tokens_l0.png)", ""]
        for title, rows in l0_tables.items():
            front = sorted(t["action"] for t in rows if t["frontier"])
            lines.append(f"- {title}: frontier = {', '.join(front)}")
        lines.append("")
    lines += ["## Five-axis frontier (regime.frontier, 95% level)", "",
              "Axes: correctness, latency, wasted compute, peak context, authorization risk.", ""]
    for cid, acts in rep["frontiers"].items():
        lines.append(f"- {cid}: {', '.join(acts)}")
    lines += ["", "## Regime map", "", "![](regime_map_l1.png)", "",
              "| Profile | Relevance | Timing | Winner | Runner-up | Margin | P(best) |", "|---|---|---|---|---|---|---|"]
    for (name, rel, tim), v in reg.items():
        lines.append(f"| {name} | {rel} | {tim} | {v['winner']} | {v['runner_up']} | {v['margin']:+.2f} | {v['p_best']:.2f} |")
    lines += ["", "![](utility_delta_l1.png)", "", "## Held-out test (RQ1b; only 4 configurations, so not yet meaningful)", ""]
    for name, p in rep["profiles"].items():
        lines += [f"- **{name}**: best fixed = {p['best_fixed']}, distinct winners = {p['distinct_winners']}, "
                  f"held-out gain = {p['held_out']}"]
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {len(list(out.glob('*.png')))} figures and summary.md to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
