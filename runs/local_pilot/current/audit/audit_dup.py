import json, gzip, hashlib, sys, collections
sys.path.insert(0, ".")
from analysis import regime
R = "runs/local_pilot/current/"
files = {"l1": R + "results/l1.jsonl", "l1r": R + "annotated/l1r.jsonl", "l1x": R + "results/l1x.jsonl"}
def doc(block, key):
    return json.loads(gzip.decompress(open(R + f"transcripts/{block}/" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".json.gz", "rb").read()))
lim = collections.defaultdict(lambda: [0, 0, 0])
for block, f in files.items():
    for r in regime.load(f, solved_baseline=True):
        hit = r["steps_after_injection"] + r["inject_step"] >= 40
        lim[(r["model"], r["task"])][0] += 1; lim[(r["model"], r["task"])][1] += hit; lim[(r["model"], r["task"])][2] += hit and r["success"]
        d = doc(block, r["key"])
        live = collections.Counter(json.dumps([e["tool"], e["args"]], sort_keys=True) for e in d["ledger"] if not e.get("compensated"))
        dup = [k for k, n in live.items() if n > 1]
        if dup:
            t = json.loads(dup[0])
            print(f"DUP {r['key']} success={r['success']} auth_risk={r['auth_risk']} tool={t[0]} args={json.dumps(t[1])[:120]}")
print("\n40-step limit by (model, task): arms, hit, hit&success")
for k, v in sorted(lim.items()):
    if v[1]: print(k, v)
