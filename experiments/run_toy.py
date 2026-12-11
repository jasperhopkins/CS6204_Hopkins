"""Dry-run the full behavioral pipeline on the toy airline environment with the mock LLM.

This is the end-to-end rehearsal of docs/PLAN.md §3.6 + §7 at zero cost:
record a baseline per (task, seed, model), restore at the injection step for
every design configuration, branch every repair action, measure the five axes,
and write one JSONL row per arm.

Model capability (C11) is emulated with the mock's ``p_latest`` knob. The
numbers it produces exercise the pipeline and the analysis code. They are
**not** findings.

Usage:
  python -m experiments.run_toy --design experiments/design_behavioral.csv --seeds 3 --out runs/toy
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

from envs.toy_airline.env import ToyAirlineEnv
from envs.toy_airline.mock_agent import make_mock_llm
from envs.toy_airline.mutations import OPERATORS, label, unmutated_digest
from envs.toy_airline.tasks import TASKS
from harness.actions import REPAIRS, DetectionConfig
from harness.agent import Agent
from harness.manifest import write_manifest
from harness.metrics import measure
from harness.replay import branch, injection_step, record

TASK_REVERSIBILITY = {"T1_book_cheapest": "compensable", "T2_cancel": "compensable", "T3_delay_comp": "irreversible"}
MODELS = {"mock-weak": 0.2, "mock-strong": 0.9}  # p_latest stand-ins for the capability ladder
CORE_ACTIONS = ("R0", "R3", "R4", "R5", "R6", "R7")


def instances(cfg: dict[str, str]):
    """All (task, mutation, label) triples matching a configuration's C1, C2 and C4."""
    for tid, task in TASKS.items():
        if TASK_REVERSIBILITY[tid] != cfg["C4_reversibility"]:
            continue
        for mut in OPERATORS[tid]:
            lab = label(task, mut)
            if mut.locality == cfg["C1_locality"] and lab.level == cfg["C2_relevance"]:
                yield tid, task, mut, lab


def detection_config(cfg: dict[str, str], lab) -> DetectionConfig:
    return DetectionConfig(
        trigger=cfg["C6_trigger"],
        precision=cfg["C7_precision"],
        dep_source=cfg["C8_dep_source"],
        compaction_keep=1 if cfg["C9_compaction"] == "compacted" else None,
        predicate=lambda *_a, r=lab.relevant: r,  # oracle semantic predicate (E2 gives exact labels)
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", default="experiments/design_behavioral.csv")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--actions", choices=["all", "core"], default="all")
    ap.add_argument("--out", default="runs/toy")
    ap.add_argument("--max-steps", type=int, default=20)
    args = ap.parse_args(argv)

    with open(args.design) as f:
        configs = list(csv.DictReader(f))
    actions = REPAIRS if args.actions == "all" else CORE_ACTIONS
    out_dir = Path(args.out) / time.strftime("%Y%m%d-%H%M%S")
    write_manifest(out_dir, kind="toy-dry-run", design=args.design, seeds=args.seeds, actions=list(actions),
                   models=MODELS, llm="MockLLM (no API calls)")

    recordings = {}
    rows = skipped = 0
    with (out_dir / "episodes.jsonl").open("w") as fout:
        for cfg in configs:
            matched = list(instances(cfg))
            if not matched:
                skipped += 1
                fout.write(json.dumps({"config_id": cfg["config_id"], "status": "no_instance", **cfg}) + "\n")
                continue
            for model, p_latest in MODELS.items():
                for seed in range(args.seeds):
                    for tid, task, mut, lab in matched:
                        key = (tid, model, seed)
                        if key not in recordings:
                            agent = Agent(make_mock_llm(task, p_latest=p_latest), args.max_steps, seed)
                            recordings[key] = (agent, record(agent, ToyAirlineEnv(), task.instruction, tid, seed),
                                               unmutated_digest(task))
                        agent, rec, ud = recordings[key]
                        k = injection_step(rec, mut, cfg["C3_timing"])
                        if k is None:
                            fout.write(json.dumps({"config_id": cfg["config_id"], "status": "infeasible_timing",
                                                   "task": tid, "mutation": mut.describe(), **cfg}) + "\n")
                            continue
                        for action in actions:
                            dcfg = detection_config(cfg, lab)
                            st, co, pc = branch(agent, rec, k, mut, action, dcfg)
                            m = measure(st, k, pc, lab, ud, co.detections)
                            fout.write(json.dumps({
                                "config_id": cfg["config_id"], "status": "ok", **cfg,
                                "task": tid, "model": model, "seed": seed, "action": action,
                                "mutation": mut.describe(), "relevance": lab.level, "inject_step": k,
                                **m.row()}) + "\n")
                            rows += 1
    print(f"wrote {rows} arms to {out_dir/'episodes.jsonl'} ({skipped} configs had no toy instance)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
