"""Numbers for the L1 extension (block l1x): restored strategies and the C6 / C7 sweeps.

Each l1x arm branches from the same 9B recording as a default-detection arm in L1 or L1r, so the files are
joined per recording: R0/R3/R4/R5 at default detection (checkpoint_tool, field) come from l1.jsonl and the
rescored L1r file (annotated/l1r.jsonl if present) and R3/R5 serve as the reference level of each sweep. Since
2026-12-04 l1x also covers the 13 L1r recordings (stage l1xr_large) and the card reissue (G, H). Writes a markdown file of per-situation tables (mean success, tokens, steps after the change,
detections), using only arms from recordings that solved their task unless --all-baselines.

    .venv/bin/python -m analysis.extension_numbers runs/local_pilot/current --out report/figures/extension.md
    .venv/bin/python -m analysis.extension_numbers runs/arc/gpt-oss-120b --model gpt-oss-120b --out ...
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from analysis import regime
from analysis.pilot_figures import ci, task_bootstrap, total_tokens
from analysis.report_figures import L1R_SITUATIONS

MODEL = "qwen3.5-9b-gptq4"


def table(rows: list[dict], group) -> list[str]:
    out = ["| arm | n | tasks | success | tokens k | steps | detections |", "|---|---|---|---|---|---|---|"]
    keyed = {}
    for r in rows:
        keyed.setdefault(group(r), []).append(r)
    succ = task_bootstrap([{**r, "action": group(r)} for r in rows], lambda r: float(r["success"]))
    for g in sorted(keyed):
        rs = keyed[g]
        s, s_lo, s_hi = ci(succ[g])
        out.append(f"| {g} | {len(rs)} | {len({r['task'] for r in rs})} | {s:.0%} [{s_lo:.0%}, {s_hi:.0%}] | "
                   f"{np.mean([total_tokens(r) for r in rs]) / 1e3:.0f} | "
                   f"{np.mean([r['steps_after_injection'] for r in rs]):.1f} | "
                   f"{np.mean([r['detections'] for r in rs]):.1f} |")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--all-baselines", action="store_true", help="keep arms whose recording failed unperturbed")
    ap.add_argument("--model", default=MODEL, help="model key in the rows (ARC runs: e.g. gpt-oss-120b)")
    args = ap.parse_args(argv)
    model = args.model
    res = Path(args.run_dir) / "results"
    solved = not args.all_baselines
    ext = [r for r in regime.load(str(res / "l1x.jsonl"), solved_baseline=solved) if r["model"] == model]
    tasks = {r["task"] for r in ext}
    recs = {(r["task"], r["seed"]) for r in ext}
    # reference arms: same recordings, default detection (L1r reuses L1's identical arms, so no duplicates)
    l1r = Path(args.run_dir) / "annotated" / "l1r.jsonl"
    l1r = l1r if l1r.exists() else res / "l1r.jsonl"
    ref_files = ",".join(str(p) for p in (res / "l1.jsonl", l1r) if p.exists())
    ref = [r for r in regime.load(ref_files, solved_baseline=solved)
           if r["model"] == model and (r["task"], r["seed"]) in recs
           and (r["C6_trigger"], r["C7_precision"]) == ("checkpoint_tool", "field")]

    label = lambda r: f"{r['action']} {r['C6_trigger']}/{r['C7_precision']}"  # noqa: E731
    out = [f"# L1 extension ({model}; {'solved recordings only' if solved else 'all recordings'})", "",
           f"extension arms: {len(ext)} on {len(tasks)} tasks, {len(recs)} recordings", ""]
    for code, cid, _tim, title in L1R_SITUATIONS:
        in_sit = lambda r, cid=cid: r["config_id"] == cid  # noqa: E731
        e = [r for r in ext if in_sit(r)]
        if not e:
            continue
        sweep = [r for r in e if r["action"] in ("R3", "R5")]
        base = [r for r in ref if in_sit(r) and r["action"] in ("R0", "R3", "R4", "R5")]
        out += [f"## {code}: {title}", "", "### Restored strategies (default detection) vs core", ""]
        out += table([r for r in e if r["action"] not in ("R3", "R5")] + base, label) + [""]
        out += ["### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)", ""]
        out += table(sweep + [r for r in base if r["action"] in ("R3", "R5")], label) + [""]
    Path(args.out).write_text("\n".join(out))
    print(f"wrote {args.out} ({len(ext)} extension arms)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
