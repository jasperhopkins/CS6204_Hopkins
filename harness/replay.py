"""Counterfactual prefix replay (docs/PLAN.md §3.6).

1. ``record``: run the agent once with no mutation and keep a full checkpoint
   (environment, proxy, context, usage) after every step.
2. ``injection_step``: choose the step that matches a timing level (C3).
3. ``branch``: restore that checkpoint, apply the mutation, and run one repair
   strategy forward. Every strategy starts from the same restored state, which
   gives paired comparisons and identical (cacheable) prefixes.

Checkpoints are deep copies held in memory, which is fine for the toy
environment. Container-backed environments (E1) should implement
snapshot/restore with overlayfs or git worktrees and keep only references here.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from envs.base import Environment
from envs.mutations import Mutation
from harness.actions import Coordinator, DetectionConfig, Fork, compact_context
from harness.agent import Agent, EpisodeState

TIMINGS = ("pending", "pending_late", "committed", "in_flight")


@dataclass
class Recording:
    task_id: str
    seed: int
    checkpoints: list[EpisodeState] = field(default_factory=list)  # index k = state after step k
    final: EpisodeState | None = None

    def effect_steps(self) -> list[int]:
        return sorted({e.step for e in self.final.env.ledger.effects}) if self.final else []

    def read_steps(self, key: str) -> list[int]:
        steps = []
        for k, st in enumerate(self.checkpoints):
            if any(v.key == key for m in st.ctx.observations() for v in m.read_set):
                steps.append(k)
        return steps


def record(agent: Agent, env: Environment, instruction: str, task_id: str, seed: int,
           state: EpisodeState | None = None) -> Recording:
    """``state`` lets an adapter supply its own opening (τ²: agent greeting, then the user speaks)."""
    state = state if state is not None else Agent.start(env, instruction)
    rec = Recording(task_id, seed, [copy.deepcopy(state)])
    while not state.done and state.step < agent.max_steps:
        agent.step(state)
        rec.checkpoints.append(copy.deepcopy(state))
    rec.final = state
    return rec


def injection_step(rec: Recording, mutation: Mutation, timing: str) -> int | None:
    """Return k such that the mutation is applied after step k, or None if infeasible.

    pending:   after the target has been read (or after the last read if it never is),
               before the first effect is committed
    pending_late: just before the first effect, whatever the target. Global changes (policy, tool registry)
               are always injected there, so this puts one-field changes at the same depth and keeps
               locality (C1) from being confounded with how much of the episode is left
    committed: right after the first effect is committed
    in_flight: systems family only (needs a live, concurrent injector)
    """
    effects = rec.effect_steps()
    last = len(rec.checkpoints) - 1  # the agent is done after this step; nothing left to perturb
    if timing == "pending":
        horizon = effects[0] if effects else last
        if mutation.target in ("policy:main", "registry:tools"):
            k = horizon - 1  # read at step 0 via the system prompt; inject as late as possible
        else:
            reads = [k for k in rec.read_steps(mutation.target) if 0 < k < horizon]
            k = reads[0] if reads else horizon - 1
        return k if 1 <= k < last else None
    if timing == "pending_late":
        k = (effects[0] if effects else last) - 1
        return k if 1 <= k < last else None
    if timing == "committed":
        return effects[0] if effects and effects[0] < last else None
    return None


def branch(
    agent: Agent,
    rec: Recording,
    k: int,
    mutation: Mutation,
    action: str,
    cfg: DetectionConfig,
    validator=None,
) -> tuple[EpisodeState, Coordinator, int]:
    """Replay one (configuration, action) arm. Returns (final state, coordinator, prefix call id)."""
    state = copy.deepcopy(rec.checkpoints[k])
    prefix_call = max((c.call_id for c in state.llm_calls), default=0)
    agent._call_ids = max(agent._call_ids, prefix_call)
    if cfg.compaction_keep is not None:
        state.log("compaction", compacted=compact_context(state, cfg.compaction_keep))
    mutation.apply(state.env, state.proxy)
    state.log("mutation", **mutation.describe())
    co = Coordinator.for_action(agent, cfg, action, validator)
    agent.run(state, co)
    if co.forked is not None and isinstance(co.repair, Fork):
        co.repair.resolve(co, state)  # the original branch hit the step limit without finishing
    return state, co, prefix_call
