"""Cross-model figure for the final report: success of each core strategy on harmless vs breaking changes.

One panel per change type; within a strategy, one point per model (shape = model, colour = strategy, as in the
other report figures), with 95% task-clustered bootstrap intervals. Solved recordings only. The 4B has only
situations A-D, so its harmless points are A, B and its breaking points C, D.

    .venv/bin/python -m analysis.model_comparison --out report/figures/final/model_comparison.pdf \\
        --input R/results/l1.jsonl qwen3.5-4b "Qwen3.5-4B" --input ... (one per model, in plotting order)
"""

from __future__ import annotations

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from analysis import regime  # noqa: E402
from analysis.pilot_figures import ACTION_COLORS, INK, INK_2, SURFACE, _style, ci, task_bootstrap  # noqa: E402
from analysis.report_figures import L1R_SITUATIONS  # noqa: E402

CODE = {cid: code for code, cid, _, _ in L1R_SITUATIONS}
GROUPS = [("Harmless change (A, B, E, F, A')", {"A", "B", "E", "F", "A'"}),
          ("Breaking change (C, D, G, H, G')", {"C", "D", "G", "H", "G'"})]
ACTIONS = ["R0", "R3", "R4", "R5", "R6", "R7"]
NAMES = {"R0": "Ignore", "R3": "Replace\n& flag", "R4": "Append\n& reason", "R5": "Selective\nrecompute",
         "R6": "Rewind", "R7": "Fork"}
SHAPES = ["o", "s", "^", "D"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", nargs=3, action="append", required=True, metavar=("PATHS", "MODEL", "LABEL"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    models = []
    for path, model, label in args.input:
        rows = [r for r in regime.load(path, solved_baseline=True) if r["model"] == model
                and r["config_id"] in CODE and r["action"] in ACTIONS
                and (r.get("C6_trigger"), r.get("C7_precision")) in (("checkpoint_tool", "field"), (None, None))]
        models.append((label, rows))

    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6), sharey=True, facecolor=SURFACE)
    n = len(models)
    width = 0.72
    for ax, (title, codes) in zip(axes, GROUPS):
        _style(ax)
        ax.grid(axis="x", visible=False)
        for m, (label, rows) in enumerate(models):
            sel = [r for r in rows if CODE[r["config_id"]] in codes]
            boot = task_bootstrap(sel, lambda r: float(r["success"]))
            for i, a in enumerate(ACTIONS):
                if a not in boot:
                    continue
                s, lo, hi = ci(boot[a])
                x = i - width / 2 + width * (m + 0.5) / n
                col = ACTION_COLORS[a]
                ax.plot([x, x], [lo, hi], color=col, linewidth=1, alpha=0.5, zorder=2)
                ax.scatter([x], [s], s=22, marker=SHAPES[m], color=col, edgecolor=SURFACE, linewidth=0.6, zorder=3)
        ax.set_xticks(range(len(ACTIONS)))
        ax.set_xticklabels([NAMES[a] for a in ACTIONS], fontsize=7, color=INK_2)
        ax.set_title(title, fontsize=8, color=INK, loc="left")
        ax.set_ylim(-0.03, 1.05)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=7)
    axes[0].set_ylabel("task success", fontsize=7.5, color=INK_2)
    handles = [plt.Line2D([], [], marker=SHAPES[m], linestyle="", color=INK_2, markersize=4.5, label=label)
               for m, (label, _) in enumerate(models)]
    fig.legend(handles=handles, loc="lower center", ncol=n, frameon=False, fontsize=7, labelcolor=INK_2,
               title="within each strategy, left to right:", title_fontsize=6.5, handletextpad=0.2, columnspacing=1.5)
    fig.tight_layout(rect=(0, 0.13, 1, 1))
    fig.savefig(args.out, facecolor=SURFACE)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
