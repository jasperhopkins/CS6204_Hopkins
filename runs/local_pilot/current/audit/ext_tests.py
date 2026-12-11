import sys; sys.path.insert(0, ".")
from analysis import regime
from analysis.pooled_tests import compare, holm, fmt, HEADER
R = "runs/local_pilot/current/"
M = "qwen3.5-9b-gptq4"
code = {"benign-pending": "A", "benign-committed": "B", "invalid-pending": "C", "invalid-committed": "D",
        "invalid_field-pending": "G", "invalid_field-committed": "H"}
idx = {}
for f in (R + "results/l1.jsonl," + R + "annotated/l1r.jsonl", R + "results/l1x.jsonl"):
    for r in regime.load(f, solved_baseline=True):
        if r["model"] != M or r["config_id"] not in code: continue
        idx[(r["task"], r["seed"], code[r["config_id"]], r["action"], r["C6_trigger"], r["C7_precision"])] = float(r["success"])
recs = sorted({(t, s) for t, s, *_ in idx})
print("recordings", len(recs), "tasks", len({t for t, _ in recs}))
D = ("checkpoint_tool", "field")
def pairs(codes, a, b):
    return [(t, idx[(t, s, c, *a)], idx[(t, s, c, *b)]) for t, s in recs for c in codes
            if (t, s, c, *a) in idx and (t, s, c, *b) in idx]
def fam(title, items):
    items = [(n, compare(p)) for n, p in items if p]
    adj = holm([r["p_perm"] for _, r in items])
    print("\n### " + title); print("\n".join(HEADER))
    for (n, r), a in zip(items, adj): print(fmt(n, r, a))
ALL = ["A", "B", "C", "D"]; BR = ["C", "D"]
fam("Finding 6: when to check (C6), R3 and R5, situations A-D", [
    (f"{a} check before every tool call vs {tr}", pairs(ALL, (a, *D), (a, tr, "field")))
    for a in ("R3", "R5") for tr in ("checkpoint_commit", "push")])
fam("C7: how precisely to check (pending A, C)", [
    (f"{a} field vs {p}", pairs(["A", "C"], (a, *D), (a, "checkpoint_tool", p)))
    for a in ("R3", "R5") for p in ("resource", "predicate")])
fam("Finding 8: the notice, breaking changes (C, D, G, H)", [
    ("Replace and flag (R3) vs silent update (R2)", pairs(["C", "D", "G", "H"], ("R3", *D), ("R2", *D))),
    ("Append and reason (R4) vs diff-only append (R4d)", pairs(["C", "D", "G", "H"], ("R4", *D), ("R4d", *D))),
    ("Replace and flag (R3) vs diff-only append (R4d)", pairs(["C", "D", "G", "H"], ("R3", *D), ("R4d", *D)))])
fam("Finding 8 on harmless changes (A, B)", [
    ("Replace and flag (R3) vs silent update (R2)", pairs(["A", "B"], ("R3", *D), ("R2", *D)))])
import collections
esc = collections.defaultdict(list)
for (t, s, c, a, tr, p), v in idx.items():
    if a == "R8": esc[c].append(v)
print("\nR8 success by situation:", {c: f"{sum(v):.0f}/{len(v)}" for c, v in sorted(esc.items())})
fam("Finding 6 split: lazy vs every-call, field changes only (A, B)", [
    (f"{a} every tool call vs checkpoint_commit", pairs(["A", "B"], (a, *D), (a, "checkpoint_commit", "field"))) for a in ("R3", "R5")])
fam("Finding 6 split: lazy vs every-call, tool rename only (C, D)", [
    (f"{a} every tool call vs checkpoint_commit", pairs(["C", "D"], (a, *D), (a, "checkpoint_commit", "field"))) for a in ("R3", "R5")])
