"""Each strategy's success against a restart baseline, and its costs beyond success (final report, 9B).

Arms branch only from recordings that solved their task, but the 9B solves 14 of its 39 recordings. A run that starts
over should fall back to the task's normal solve rate. The baseline for an arm is that rate measured on the task's
*other* recordings (leave-one-out, so the arm's own lucky recording is excluded). Reported: observed success, the
baseline, and their difference with a task-clustered bootstrap interval, per situation group; then mean tokens,
steps after the change, peak context, wasted tokens and the share of runs with a duplicate or unauthorized write.

    .venv/bin/python -m analysis.base_rate_check > report/figures/final/base_rate.md
    .venv/bin/python -m analysis.base_rate_check runs/arc/gpt-oss-120b/ results/l1r.jsonl gpt-oss-120b > ...
"""
import json, collections, numpy as np, sys
sys.path.insert(0, ".")
from analysis import regime
from analysis.report_figures import L1R_SITUATIONS
from analysis.pilot_figures import total_tokens
R, FILES, MODEL = (sys.argv[1:4] if len(sys.argv) > 3 else
                   ("runs/local_pilot/current/", "results/l1.jsonl,annotated/l1r.jsonl", "qwen3.5-9b-gptq4"))
code = {cid: c for c, cid, _, _ in L1R_SITUATIONS}
scr = json.load(open(R + f"results/screen_l1r_{MODEL}.json"))
def loo(t, s):  # solve rate of the task's other recordings
    v = scr[t]; others = [x for x in v["recorded"] if x != s]
    return sum(x in v["solved"] for x in others) / len(others)
rows = [r for r in regime.load(",".join(R + f for f in FILES.split(",")), solved_baseline=True)
        if r["model"] == MODEL and r["config_id"] in code
        and (r.get("C6_trigger"), r.get("C7_precision")) in (("checkpoint_tool", "field"), (None, None))]
NAMES = {"R0": "Ignore", "R3": "Replace and flag", "R4": "Append and reason", "R5": "Selective recompute", "R6": "Rewind", "R7": "Fork"}
def boot(pairs, n=4000, seed=0):
    by = collections.defaultdict(list)
    for t, d in pairs: by[t].append(d)
    ts = list(by); rng = np.random.default_rng(seed)
    st = [np.mean([v for i in rng.choice(len(ts), len(ts)) for v in by[ts[i]]]) for _ in range(n)]
    return np.percentile(st, [2.5, 97.5])
groups = {"all ten": list(code.keys()), "global changes (C, D, E, F): Rewind restarts from the top":
          [cid for cid, c in code.items() if c in "CDEF"], "breaking (C, D, G, H, G')": [cid for cid, c in code.items() if c in ("C", "D", "G", "H", "G'")],
          "committed (B, D, F, H)": [cid for cid, c in code.items() if c in "BDFH"]}
print("expected = leave-one-out unperturbed solve rate of the same task (other recordings)\n")
for g, cids in groups.items():
    print("##", g)
    for a in NAMES:
        rs = [r for r in rows if r["action"] == a and r["config_id"] in cids]
        obs = np.mean([r["success"] for r in rs]); exp = np.mean([loo(r["task"], r["seed"]) for r in rs])
        lo, hi = boot([(r["task"], r["success"] - loo(r["task"], r["seed"])) for r in rs])
        print(f"  {NAMES[a]:20s} n={len(rs):3d} observed {obs:5.0%}  expected-if-restart {exp:5.0%}  diff {obs-exp:+5.0%} [{lo:+.0%}, {hi:+.0%}]")
print("\n## other metrics, all ten situations (means)")
print(f"  {'':20s} {'tokens(k)':>9s} {'steps':>6s} {'peakctx(k)':>10s} {'wasted(k)':>9s} {'risk>0':>7s} {'success':>7s}")
for a in NAMES:
    rs = [r for r in rows if r["action"] == a]
    print(f"  {NAMES[a]:20s} {np.mean([total_tokens(r) for r in rs])/1e3:9.0f} {np.mean([r['steps_after_injection'] for r in rs]):6.1f} "
          f"{np.mean([r['peak_context_tokens'] for r in rs])/1e3:10.1f} {np.mean([r['wasted_input_tokens']+r['wasted_output_tokens'] for r in rs])/1e3:9.0f} "
          f"{np.mean([r['auth_risk']>0 for r in rs]):7.0%} {np.mean([r['success'] for r in rs]):7.0%}")
