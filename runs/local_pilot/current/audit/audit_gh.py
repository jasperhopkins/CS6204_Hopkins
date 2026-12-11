import json, gzip, hashlib, sys, collections
sys.path.insert(0, ".")
from analysis import regime
R = "runs/local_pilot/current/"
def doc(block, key):
    return json.loads(gzip.decompress(open(R + f"transcripts/{block}/" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".json.gz", "rb").read()))
c = collections.Counter(); ex = []
for block, f in (("l1r", R + "annotated/l1r.jsonl"), ("l1x", R + "results/l1x.jsonl")):
    for r in regime.load(f, solved_baseline=True):
        if r["mutation"]["op"] != "payment_reissue" or r["action"] == "R8": continue
        d = doc(block, r["key"]); old, new = r["mutation"]["old"], r["mutation"]["new"]
        k = r["inject_step"]
        after = [m for m in d["messages"] if m["step"] >= k]
        user_old = any(old in (m["content"] or "") for m in after if m["role"] == "user")
        used_old = any(old in json.dumps(e["args"]) for e in d["ledger"] if e["step"] > k and not e.get("compensated"))
        used_new = any(new in json.dumps(e["args"]) for e in d["ledger"] if e["step"] > k and not e.get("compensated"))
        stuck = user_old and not used_new
        c[("all", r["success"])] += 1
        c[("customer names old id after change", r["success"])] += user_old
        c[("customer names old id AND new id never charged", r["success"])] += stuck
        c[("an arm write after the change used the OLD id", r["success"])] += used_old
        if r["key"].endswith("tau2-23|2|invalid_field-committed|payment_reissue|R6"):
            print("arm 15: old", old, "new", new, "writes:", [json.dumps(e["args"].get("payment_methods"))[:200] for e in d["ledger"] if e["tool"] == "book_reservation"])
for k in sorted({k for k, _ in c}): print(f"{k}: success {c[(k, True)]}, failure {c[(k, False)]}")
