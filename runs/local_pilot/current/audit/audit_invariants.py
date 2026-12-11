"""Automated audit over every ok arm's transcript (solved-baseline arms only, the ones analysed)."""
import json, gzip, hashlib, sys, collections
sys.path.insert(0, ".")
from analysis import regime
R = "runs/local_pilot/current/"
files = {"l1": R + "results/l1.jsonl", "l1r": R + "annotated/l1r.jsonl", "l1x": R + "results/l1x.jsonl"}
EXPECT = {"R6": "rewind", "R5": "recompute", "R7": "fork", "R3": "repair", "R4": "repair", "R4d": "repair",
          "R2": "repair"}
c = collections.Counter(); ex = collections.defaultdict(list); steps = collections.defaultdict(list)
def note(k, key, extra=""):
    c[k] += 1
    if len(ex[k]) < 4: ex[k].append(key + (" " + extra if extra else ""))
for block, f in files.items():
    for r in regime.load(f, solved_baseline=True):
        name = hashlib.sha1(r["key"].encode()).hexdigest()[:16] + ".json.gz"
        try: d = json.loads(gzip.decompress(open(R + f"transcripts/{block}/{name}", "rb").read()))
        except FileNotFoundError: note("missing transcript", r["key"]); continue
        c["arms"] += 1
        ev = d["events"]; kinds = collections.Counter(e["kind"] for e in ev)
        a = r["action"]
        stale = any(e["kind"] == "check" and e.get("stale") for e in ev)
        if kinds["mutation"] != 1: note("mutation events != 1", r["key"], str(kinds["mutation"]))
        if any(e.get("compensation_failed") for e in d["ledger"]): note("compensation failed", r["key"])
        if a in EXPECT and stale and not kinds[EXPECT[a]] and not kinds["gate_refused"]:
            note(f"{a}: stale detected but no '{EXPECT[a]}' event", r["key"])
        if a != "R0" and r["C2_relevance"] != "benign" and not stale and r["C7_precision"] != "predicate":
            note(f"breaking change never detected ({a}, {r['C6_trigger']}/{r['C7_precision']})", r["key"])
        if a == "R0" and any(kinds[k] for k in ("rewind", "recompute", "fork", "repair")):
            note("Ignore arm has a repair event", r["key"])
        if a == "R7" and kinds["fork"] and not kinds["fork_resolved"]: note("fork never resolved", r["key"])
        if r["escalated"] != (a == "R8" and stale): note("escalated mismatch", r["key"], f"esc={r['escalated']} stale={stale}")
        if r["success"] and r["escalated"]: note("success while escalated", r["key"])
        if a == "R6":
            for e in ev:
                if e["kind"] == "rewind" and e["removed"] == 0: note("rewind removed nothing", r["key"])
        live = collections.Counter(json.dumps([e["tool"], e["args"]], sort_keys=True) for e in d["ledger"]
                                   if not e.get("compensated"))
        if any(n > 1 for n in live.values()): note(f"identical live write twice ({a})", r["key"])
        irr_dropped = [e for e in d["ledger"] if e.get("reversibility") == "irreversible" and not e.get("compensated")
                       and a in ("R5", "R6") and e["step"] <= r["inject_step"]]
        last = max([e["step"] for e in ev] + [m["step"] for m in d["messages"]])
        steps[a].append(last - r["inject_step"])
        if r["steps_after_injection"] + r["inject_step"] >= 40: note(f"hit 40-step limit ({a})", r["key"])
        c[f"auth_risk>0 ({a})"] += r["auth_risk"] > 0
print(json.dumps(dict(sorted(c.items())), indent=0))
for k, v in ex.items(): print("\n" + k); print("\n".join("   " + x for x in v))
