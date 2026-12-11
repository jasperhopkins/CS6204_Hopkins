import json, gzip, hashlib, sys, random, collections
sys.path.insert(0, ".")
from analysis import regime
R = "runs/local_pilot/current/"
files = {"l1": R + "results/l1.jsonl", "l1r": R + "annotated/l1r.jsonl", "l1x": R + "results/l1x.jsonl"}
rows = []
for b, f in files.items():
    rows += [{**r, "_b": b} for r in regime.load(f, solved_baseline=True) if r["model"] == "qwen3.5-9b-gptq4"]
CODE = {"benign-pending": "A", "benign-committed": "B", "invalid-pending": "C", "invalid-committed": "D",
        "benign_global-pending": "E", "benign_global-committed": "F", "invalid_field-pending": "G",
        "invalid_field-committed": "H", "benign-pending_late": "A'", "invalid_field-pending_late": "G'"}
DEF = ("checkpoint_tool", "field")
rnd = random.Random(20261204)
def pick(sit, act, succ=None, det=DEF, cond=lambda r: True):
    c = [r for r in rows if CODE.get(r["config_id"]) == sit and r["action"] == act and (r["C6_trigger"], r["C7_precision"]) == det
         and (succ is None or r["success"] == succ) and cond(r)]
    return rnd.choice(c) if c else None
sample = []
for sit in "BDFH":
    for s in (True, False):
        sample += [pick(sit, "R6", s), pick(sit, "R5", s)]
sample += [pick("D", "R7"), pick("H", "R7"), pick("C", "R8"), pick("G", "R8"), pick("D", "R2"),
           pick("C", "R3", det=("checkpoint_commit", "field")), pick("E", "R0"), pick("G", "R0"), pick("G'", "R3")]
risk = [r for r in rows if r["auth_risk"] > 0 and r["action"] in ("R0", "R3", "R4")]
sample += rnd.sample(risk, 3)
sample = [s for s in sample if s]
def render(r, width=160):
    d = json.loads(gzip.decompress(open(R + f"transcripts/{r['_b']}/" + hashlib.sha1(r['key'].encode()).hexdigest()[:16] + ".json.gz", "rb").read()))
    k = r["inject_step"]
    out = [f"=== {CODE[r['config_id']]} {r['action']} {r['C6_trigger']}/{r['C7_precision']} | {r['key']}",
           f"relevance={r['C2_relevance']} success={r['success']} escalated={r['escalated']} auth_risk={r['auth_risk']} inject_step={k} steps_after={r['steps_after_injection']}"]
    first_user = next((m["content"] for m in d["messages"] if m["role"] == "user"), "")
    out.append("USER TASK: " + first_user[:300].replace("\n", " "))
    for e in d["events"]:
        if e["kind"] != "check" or e.get("stale"):
            out.append("EVENT " + json.dumps({x: y for x, y in e.items() if x not in ("branch",)})[:width])
    for m in d["messages"]:
        if m["step"] < k - 1: continue
        calls = "; ".join(f"{c['name']}({json.dumps(c['args'])[:90]}){' ERR:' + str(c['error'])[:60] if c.get('error') else ''}" for c in m["calls"])
        txt = (m["content"] or "").replace("\n", " ").strip()
        if m["role"] == "tool" and not m["meta"].get("repair") and '"error"' not in txt[:12]:
            continue
        tag = f"[{m['step']}] {m['role']}{' (' + m['meta'].get('repair') + ')' if m['meta'].get('repair') else ''}"
        out.append(f"{tag}: {txt[:width]}" + (f" || CALLS {calls}" if calls else ""))
    import pickle
    rec = pickle.load(open(R + f"recordings/l1__qwen3.5-9b-gptq4__{r['task']}__s{r['seed']}.pkl", "rb"))
    w = lambda e: f"{e['tool']}({json.dumps(e['args'], sort_keys=True)[:140]})"
    base = [w(vars(e)) for e in rec.final.env.ledger.effects]
    arm = [w(e) for e in d["ledger"] if not e.get("compensated")]
    bl = [vars(e) for e in rec.final.env.ledger.effects]
    al = [e for e in d["ledger"] if not e.get("compensated")]
    out.append("BASELINE WRITES: " + ", ".join(e["tool"] for e in bl) + " | ARM LIVE WRITES: " + ", ".join(e["tool"] for e in al))
    for i, (b, a) in enumerate(zip(bl, al)):
        if b["tool"] == a["tool"]:
            diff = {k: (b["args"].get(k), a["args"].get(k)) for k in b["args"].keys() | a["args"].keys() if b["args"].get(k) != a["args"].get(k)}
            if diff: out.append(f"  DIFF write {i} {b['tool']}: " + json.dumps(diff)[:400])
    out.append("LEDGER: " + "; ".join(f"{e['tool']}@{e['step']}{' COMP' if e.get('compensated') else ''}{' COMPFAIL' if e.get('compensation_failed') else ''}" for e in d["ledger"]))
    return "\n".join(out)
lo, hi = int(sys.argv[1]), int(sys.argv[2])
print(f"sample size {len(sample)}")
for r in sample[lo:hi]: print(render(r)); print()
