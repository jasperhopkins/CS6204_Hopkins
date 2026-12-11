import json, gzip, hashlib, sys, collections
sys.path.insert(0, ".")
from analysis import regime
R = "runs/local_pilot/current/"
files = {"l1": R + "results/l1.jsonl", "l1r": R + "annotated/l1r.jsonl", "l1x": R + "results/l1x.jsonl"}
def doc(block, key):
    return json.loads(gzip.decompress(open(R + f"transcripts/{block}/" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".json.gz", "rb").read()))
c = collections.Counter(); shown = 0
for block, f in files.items():
    for r in regime.load(f, solved_baseline=True):
        d = doc(block, r["key"])
        bad = [e for e in d["ledger"] if e.get("compensation_failed")]
        if bad:
            c[(r["model"], r["task"], r["action"], tuple(sorted({e["tool"] for e in bad})), r["success"])] += 1
            if shown < 2:
                shown += 1
                print(r["key"], "success", r["success"]); print(json.dumps(bad[0])[:900])
for k, v in sorted(c.items()): print(v, k)
