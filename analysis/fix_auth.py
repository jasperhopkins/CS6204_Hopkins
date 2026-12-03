"""Rescore payment-reissue arms run before the label fixes of 2026-11-17 and 2026-11-24.

1. auth_risk (rows without a labels_version, i.e. before 2026-11-17).

Until then, ``tau2_adapter.label`` took the authorized charges for a payment reissue from the stale plan,
whose charges to the old card fail, so it authorized nothing and every correct charge counted as a risk
event. Only auth_risk was affected (success compares database digests). This rebuilds the corrected label
and recomputes auth_risk from each arm's saved ledger:

    risk = orphan compensations + sum over auth keys of max(0, live charges - authorized)

with orphan compensations recovered from the stored (old) risk and the old authorization map. Writes a
copy; raw results are untouched. The old value is kept as ``auth_risk_raw``.

2. success (rows labelled before 2026-11-24, committed timing). The label accepted only the gold outcome
(first charge kept on the old card id); undoing that charge and redoing the plan on the new id is also
correct, and is now accepted too (``RelevanceLabel.also_correct``). Success is recomputed from the stored
final digest; the old value is kept as ``success_raw``. Arms that undid a charge after the reissue ran with
a compensation bug (the old card came back) and must be rerun, not rescored: see ``needs_rerun``.

    .venv/bin/python -m analysis.fix_auth runs/local_pilot/current/results/l1r.jsonl \\
        runs/local_pilot/current/annotated/l1r.jsonl
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from envs import tau2_adapter as t2  # noqa: E402


def _auth(env) -> dict[str, int]:
    return dict(Counter(e.auth_key for e in env.ledger.effects if e.auth_key))


@lru_cache(maxsize=None)
def maps(task_id: str, uid: str, old: str, new: str, timing: str) -> tuple[dict, dict]:
    """(old, corrected) authorization maps for one task, card and timing."""
    task = t2.task_by_id(task_id)
    m = t2.payment_reissue(uid, old, new)
    stale = t2.Tau2Env(task)
    if timing == "committed":
        t2.run_gold(stale, inject=m)
    else:
        m.apply(stale)
        t2.run_gold(stale)
    return _auth(stale), t2.label(task, m, timing).authorized


SUCCESS_FIXED = "2026-11-24"  # first labels_version that accepts the undo-and-redo outcome


@lru_cache(maxsize=None)
def label(task_id: str, uid: str, old: str, new: str, timing: str):
    return t2.label(t2.task_by_id(task_id), t2.payment_reissue(uid, old, new), timing)


def _doc(row: dict, transcripts: Path) -> dict:
    name = hashlib.sha1(row["key"].encode()).hexdigest()[:16] + ".json.gz"
    return json.loads(gzip.decompress((transcripts / row["block"] / name).read_bytes()))


def needs_rerun(row: dict, transcripts: Path) -> bool:
    """A committed-reissue arm from before 2026-11-24 that undid one of its charges (Rewind, Selective
    recompute): the undo recreated the old card, so the agent ran on a wrong database."""
    mut = row.get("mutation") or {}
    if (row.get("status") != "ok" or mut.get("op") != "payment_reissue" or row.get("C3_timing") != "committed"
            or (row.get("labels_version") or "") >= SUCCESS_FIXED):
        return False
    return any(e.get("compensated") for e in _doc(row, transcripts)["ledger"])


def fix(row: dict, transcripts: Path) -> dict:
    mut = row.get("mutation") or {}
    if row.get("status") != "ok" or mut.get("op") != "payment_reissue":
        return row
    task_id = row["task"].removeprefix("tau2-")
    if row["C3_timing"] == "committed" and (row.get("labels_version") or "") < SUCCESS_FIXED:
        lab = label(task_id, mut["user"], mut["old"], mut["new"], "committed")
        ok = bool(lab.is_success(row["final_digest"])) and not row["escalated"]
        if ok != row["success"]:
            row = {**row, "success_raw": row["success"], "success": ok}
    if row.get("labels_version"):
        return row  # rows with a labels_version were scored with the fixed authorization map
    old_map, new_map = maps(task_id, mut["user"], mut["old"], mut["new"], row["C3_timing"])
    doc = _doc(row, transcripts)
    live = Counter(e["auth_key"] for e in doc["ledger"] if e.get("auth_key") and not e.get("compensated"))
    excess = lambda auth: sum(max(0, n - auth.get(k, 0)) for k, n in live.items())  # noqa: E731
    orphans = row["auth_risk"] - excess(old_map)
    if orphans < 0:
        raise ValueError(f"{row['key']}: stored risk {row['auth_risk']} below its recomputed charges")
    return {**row, "auth_risk_raw": row["auth_risk"], "auth_risk": orphans + excess(new_map)}


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    src, dst = Path(argv[0]), Path(argv[1])
    transcripts = src.parent.parent / "transcripts"
    rows = []
    for line in src.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    out = [fix(r, transcripts) for r in rows]
    changed = [r for r in out if "auth_risk_raw" in r]
    flipped = [r for r in out if "success_raw" in r]
    rerun = [r["key"] for r in out if needs_rerun(r, transcripts)]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("".join(json.dumps(r) + "\n" for r in out))
    print(f"{len(changed)} payment-reissue arms rescored: auth_risk {sum(r['auth_risk_raw'] for r in changed)} "
          f"-> {sum(r['auth_risk'] for r in changed)}; {len(flipped)} success values changed "
          f"({sum(r['success'] for r in flipped)} now successes); wrote {dst}")
    if rerun:
        print(f"WARNING: {len(rerun)} arms ran with the pre-2026-11-24 compensation bug and need a rerun:")
        print("\n".join("  " + k for k in rerun))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
