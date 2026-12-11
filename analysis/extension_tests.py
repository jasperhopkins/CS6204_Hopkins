"""Paired tests for the extension (l1x) across models: the notice, when to check (C6), how precisely (C7).

Each extension arm is paired with the arm on the same recording and situation that differs in one setting only;
the reference arms (default detection: every tool call, field precision) come from the main design files.
Exploratory: each line is its own test (task sign-flip permutation, exact McNemar), with no Holm correction.

    .venv/bin/python -m analysis.extension_tests --out report/figures/final/extension_tests.md \\
        --run runs/local_pilot/current qwen3.5-9b-gptq4 "Qwen3.5-9B" --run runs/arc/gpt-oss-120b gpt-oss-120b ...
"""

from __future__ import annotations

import argparse
from pathlib import Path

from analysis import regime
from analysis.pooled_tests import HEADER, compare, fmt
from analysis.report_figures import L1R_SITUATIONS

CODE = {cid: code for code, cid, _, _ in L1R_SITUATIONS}
DEFAULT = ("checkpoint_tool", "field")


def load(run: str, model: str) -> dict:
    res = Path(run) / "results"
    ann = Path(run) / "annotated" / "l1r.jsonl"
    files = [res / "l1.jsonl", ann if ann.exists() else res / "l1r.jsonl", res / "l1x.jsonl"]
    rows = regime.load(",".join(str(p) for p in files if p.exists()), solved_baseline=True)
    idx = {}
    for r in rows:
        if r["model"] != model or r["config_id"] not in CODE:
            continue
        det = (r.get("C6_trigger") or DEFAULT[0], r.get("C7_precision") or DEFAULT[1])
        idx[(r["task"], r["seed"], CODE[r["config_id"]], r["action"], det)] = float(r["success"])
    return idx


def pairs(idx, codes, a, b):
    """a, b: (action, (trigger, precision)); same recording and situation."""
    return [(t, idx[(t, s, c, *a)], idx[(t, s, c, *b)]) for (t, s, c, act, det) in idx
            if (act, det) == a and c in codes and (t, s, c, *b) in idx]


def section(idx: dict) -> list[str]:
    d = DEFAULT
    brk, ad = ["C", "D", "G", "H"], ["A", "B", "C", "D"]
    items = [
        ("Notice: Replace and flag vs Silent update, breaking (C, D, G, H)", pairs(idx, brk, ("R3", d), ("R2", d))),
        ("Notice: Replace and flag vs Silent update, harmless (A, B)", pairs(idx, ["A", "B"], ("R3", d), ("R2", d))),
        ("Full record vs changed fields: Append (R4) vs R4d, A-D, G, H", pairs(idx, ad + ["G", "H"], ("R4", d), ("R4d", d))),
    ]
    for a, name in (("R3", "Replace and flag"), ("R5", "Selective recompute")):
        items += [
            (f"{name}: every tool call vs lazy (A-D)", pairs(idx, ad, (a, d), (a, ("checkpoint_commit", "field")))),
            (f"{name}: every tool call vs immediately (A-D)", pairs(idx, ad, (a, d), (a, ("push", "field")))),
            (f"{name}: field vs stated condition (A, C)", pairs(idx, ["A", "C"], (a, d), (a, ("checkpoint_tool", "predicate")))),
            (f"{name}: field vs whole record (A, C)", pairs(idx, ["A", "C"], (a, d), (a, ("checkpoint_tool", "resource")))),
        ]
    return HEADER + [fmt(n, compare(p)) for n, p in items if p] + [""]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", nargs=3, action="append", required=True, metavar=("RUN_DIR", "MODEL", "LABEL"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    out = ["# Extension tests (paired, task-clustered; exploratory, uncorrected)", "",
           "Left minus right, same recording and situation; solved recordings only.", ""]
    for run, model, label in args.run:
        out += [f"## {label}", ""] + section(load(run, model))
    Path(args.out).write_text("\n".join(out))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
