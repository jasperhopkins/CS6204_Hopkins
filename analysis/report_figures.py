"""Figures, tables and numbers for the midpoint report (report/main.tex, Section 6).

Reads L1 results (annotated with ``baseline_success``; see analysis.annotate_baseline) for one or more
models, possibly from different runs (one ``--input PATH MODEL LABEL`` each; LABEL names the figure row and
table row), and writes into --out:
  pareto_l1.pdf   success vs total tokens, one row per model, one panel per situation (Figure 2)
  regime.tex      table body: winning action and P(best) per profile, situation and model
  numbers.md      every number quoted in the text, per model, situation and action

By default only arms branched from a recording that solved its task unperturbed are used
(--all-baselines keeps every arm). Intervals are 95% task-clustered bootstrap CIs.

    .venv/bin/python -m analysis.report_figures --out report/figures \\
        --input runs/local_pilot/v4_timing_blind_labels/annotated/l1.jsonl qwen3.5-4b "Qwen3.5-4B (pilot 2)" \\
        --input runs/local_pilot/current/results/l1.jsonl qwen3.5-9b-gptq4 "Qwen3.5-9B (rerun)"
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis import regime  # noqa: E402
from analysis.pilot_figures import (ACTION_COLORS, INK, INK_2, SURFACE, _style, ci,  # noqa: E402
                                    frontier_2d, task_bootstrap, total_tokens)
from harness.actions import REPAIR_NAMES  # noqa: E402

# (code, config_id, timing, title). Situations are selected by config_id, which names the change type, not
# by the relevance label: L1r adds a second harmless and a second breaking change with the same labels.
SITUATIONS = [("A", "benign-pending", "pending", "address change, pending"),
              ("B", "benign-committed", "committed", "address change, committed"),
              ("C", "invalid-pending", "pending", "tool rename, pending"),
              ("D", "invalid-committed", "committed", "tool rename, committed")]
# L1r: relevance (harmless / breaking) x locality (one field / global) x timing.
L1R_SITUATIONS = SITUATIONS + [("E", "benign_global-pending", "pending", "policy rule added, pending"),
                               ("F", "benign_global-committed", "committed", "policy rule added, committed"),
                               ("G", "invalid_field-pending", "pending", "card reissued, pending"),
                               ("H", "invalid_field-committed", "committed", "card reissued, committed"),
                               # the one-field changes injected where the global ones are (before the first write)
                               ("A'", "benign-pending_late", "pending_late", "address change, late pending"),
                               ("G'", "invalid_field-pending_late", "pending_late", "card reissued, late pending")]
# Shape is a second cue next to colour: six hues cannot all be told apart pairwise (all-pairs CVD check).
MARKERS = {"R0": "o", "R3": "s", "R4": "^", "R5": "D", "R6": "v", "R7": "P"}
PROFILE_NAMES = {"latency_sensitive": "Latency-sensitive", "cost_sensitive": "Cost-sensitive",
                 "safety_critical": "Safety-critical"}


def by_situation(rows: list[dict]) -> dict[str, list[dict]]:
    out = defaultdict(list)
    for code, cid, _, _ in SITUATIONS:
        out[code] = [r for r in rows if r["config_id"] == cid]
    return out


FRONTIER_LEVEL: float | None = 0.95  # --frontier point sets None (the ordinary, point-estimate frontier)


def panel(ax, rows: list[dict]) -> None:
    """Success vs total tokens per action: colour = action, filled = on the Pareto frontier
    (by default, not dominated in 95% of bootstrap resamples; with --frontier point, by the point estimates)."""
    succ = task_bootstrap(rows, lambda r: float(r["success"]))
    tok = task_bootstrap(rows, total_tokens)
    keep = frontier_2d(succ, tok, FRONTIER_LEVEL)
    for a in sorted(succ):
        s, s_lo, s_hi = ci(succ[a])
        t, t_lo, t_hi = (x / 1e3 for x in ci(tok[a]))
        col = ACTION_COLORS[a]
        ax.errorbar(t, s, yerr=[[s - s_lo], [s_hi - s]], xerr=[[t - t_lo], [t_hi - t]], fmt="none", ecolor=col,
                    elinewidth=0.8, alpha=0.35, capsize=0)
        ax.scatter([t], [s], s=30, marker=MARKERS[a], color=col if keep[a] else SURFACE, edgecolor=col,
                   linewidth=1.3, zorder=3)
    ax.set_ylim(-0.05, 1.08)
    _style(ax)
    ax.tick_params(labelsize=6.5)


def pareto(models: dict[str, dict[str, list[dict]]], path: Path) -> None:
    # At most 5 panels per row; more situations (L1r has 10) wrap onto further rows, each titled.
    cols = min(len(SITUATIONS), 5)
    per_model = -(-len(SITUATIONS) // cols)
    nrows = len(models) * per_model
    fig, axes = plt.subplots(nrows, cols, figsize=(7.0 if cols <= 4 else 8.5, 1.6 * nrows + 0.55 + 0.15 * (per_model > 1) * nrows),
                             squeeze=False, facecolor=SURFACE, sharey=True)
    for i, (model, sits) in enumerate(models.items()):
        for k, (code, _, _, title) in enumerate(SITUATIONS):
            row, j = i * per_model + k // cols, k % cols
            ax = axes[row, j]
            panel(ax, sits[code])
            if row == 0 or per_model > 1:
                ax.set_title(f"{code}: {title}", fontsize=7 if cols <= 4 else 6.5, color=INK, loc="left")
            if j == 0:
                ax.set_ylabel(f"{model}\nsuccess rate", fontsize=7, color=INK_2)
            if row == nrows - 1:
                ax.set_xlabel("tokens per episode (k)", fontsize=7, color=INK_2)
    acts = sorted({r["action"] for sits in models.values() for rs in sits.values() for r in rs})
    handles = [plt.Line2D([], [], marker=MARKERS[a], linestyle="", color=ACTION_COLORS[a], markersize=5,
                          label=f"{a} {REPAIR_NAMES[a].split(' (')[0]}") for a in acts]
    handles.append(plt.Line2D([], [], marker="o", linestyle="", color=INK_2, markerfacecolor=SURFACE,
                              markeredgewidth=1.2, markersize=5, label="hollow = dominated"))
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=6.5,
               labelcolor=INK_2, handletextpad=0.3, columnspacing=1.4)
    fig.tight_layout(rect=(0, 0.1, 1, 1), h_pad=0.5, w_pad=0.3)
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)


def regime_cells(sits: dict[str, list[dict]], scales: dict) -> dict[tuple[str, str], tuple[str, float]]:
    out = {}
    for prof, weights in regime.PROFILES.items():
        for code, *_ in SITUATIONS:
            u = task_bootstrap(sits[code], lambda r: regime.utility(r, weights, scales))
            acts = sorted(u)
            mat = np.vstack([u[a] for a in acts])
            win = int(np.nanargmax(mat[:, 0]))
            p_best = float(np.mean(np.nanargmax(mat[:, 1:], axis=0) == win))
            out[(prof, code)] = (acts[win], p_best)
    return out


def regime_tex(cells: dict[str, dict], path: Path) -> None:
    lines = []
    for prof in regime.PROFILES:
        for k, (model, c) in enumerate(cells.items()):
            name = PROFILE_NAMES[prof] if k == 0 else ""
            row = [name, model]
            for code, *_ in SITUATIONS:
                win, p = c[(prof, code)]
                cell = f"{win} ({p:.2f})"
                row.append(f"\\textbf{{{cell}}}" if p >= 0.8 else cell)
            lines.append(" & ".join(row) + r"\\")
        lines.append(r"\addlinespace")
    path.write_text("\n".join(lines[:-1]) + "\n")


def numbers(models: dict[str, dict[str, list[dict]]], all_rows: dict[str, list[dict]]) -> str:
    out = ["# Numbers for Section 6", ""]
    for model, sits in models.items():
        kept = sum(len(v) for v in sits.values())
        base = all_rows[model]
        recs = {(r["task"], r["seed"]): r.get("baseline_success") for r in base}
        out += [f"## {model}", f"arms used: {kept} of {len(base)}; recordings solved unperturbed: "
                f"{sum(1 for v in recs.values() if v)} of {len(recs)}", ""]
        for code, _, _, title in SITUATIONS:
            rows = sits[code]
            out += [f"### {code}: {title} ({len({r['task'] for r in rows})} tasks)", "",
                    "| action | n | success | tokens k | steps | wasted k | auth-risk events | escalated |",
                    "|---|---|---|---|---|---|---|---|"]
            succ = task_bootstrap(rows, lambda r: float(r["success"]))
            tok = task_bootstrap(rows, total_tokens)
            for a in sorted(succ):
                rs = [r for r in rows if r["action"] == a]
                s, s_lo, s_hi = ci(succ[a])
                t, t_lo, t_hi = ci(tok[a])
                out.append(f"| {a} | {len(rs)} | {s:.0%} [{s_lo:.0%}, {s_hi:.0%}] | {t / 1e3:.0f} [{t_lo / 1e3:.0f}, "
                           f"{t_hi / 1e3:.0f}] | {np.mean([r['steps_after_injection'] for r in rs]):.1f} | "
                           f"{np.mean([r['wasted_input_tokens'] + r['wasted_output_tokens'] for r in rs]) / 1e3:.0f} | "
                           f"{sum(r['auth_risk'] for r in rs)} | {sum(bool(r['escalated']) for r in rs)} |")
            out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", nargs=3, action="append", required=True, metavar=("PATH", "MODEL", "LABEL"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--all-baselines", action="store_true", help="keep arms whose recording failed unperturbed")
    ap.add_argument("--situations", choices=("l1", "l1r"), default="l1",
                    help="l1r adds E-H (policy rule, card reissue); give PATH as l1.jsonl,l1r.jsonl")
    ap.add_argument("--frontier", choices=("bootstrap", "point"), default="bootstrap",
                    help="hollow = dominated in 95%% of bootstrap resamples (midpoint report) or by the point estimates")
    args = ap.parse_args(argv)
    global SITUATIONS, FRONTIER_LEVEL
    FRONTIER_LEVEL = None if args.frontier == "point" else 0.95
    if args.situations == "l1r":
        SITUATIONS = L1R_SITUATIONS
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    kept, all_rows = {}, {}
    for path, model, label in args.input:
        all_rows[label] = [r for r in regime.load(path) if r["model"] == model]
        kept[label] = [r for r in regime.load(path, solved_baseline=not args.all_baselines) if r["model"] == model]
        if not kept[label]:
            raise SystemExit(f"no usable {model} rows in {path}")
    models = {label: by_situation(rs) for label, rs in kept.items()}

    pareto(models, out / "pareto_l1.pdf")
    regime_tex({label: regime_cells(models[label], regime.axis_scales(kept[label])) for label in models},
               out / "regime.tex")
    (out / "numbers.md").write_text(numbers(models, all_rows))
    print(f"wrote pareto_l1.pdf, regime.tex and numbers.md to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
