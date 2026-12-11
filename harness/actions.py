"""Detection scheduling (C6) and the repair strategies R0–R8 (docs/PLAN.md §5).

The Coordinator is the agent's hook object. At each trigger point it runs the
proxy's single version comparison at the configured precision (C7). When that
finds stale reads it hands the report to the configured repair strategy.

Layer A (what happens to affected pending work) is applied mechanically: the
call that triggered a checkpoint is withheld whenever a repair runs, and
R5/R6 drop or compensate affected work using the dependency record (C8).
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Callable

from harness.agent import Agent, EpisodeState
from harness.context import Message, ToolCall
from harness.ledger import READ_ONLY
from harness.llm import with_citation_field
from harness.proxy import Predicate, StaleReport

FLAG = "[SUPERSEDES EARLIER VALUE]"

# checkpoint_commit is lazy validation: check only before a write (any non-read-only tool) and at task end.
TRIGGERS = ("push", "checkpoint_tool", "checkpoint_commit", "checkpoint_end", "periodic")
DEP_SOURCES = ("conservative", "tool", "model")
REPAIRS = ("R0", "R2", "R2u", "R3", "R4", "R4d", "R5", "R6", "R7", "R8")
REPAIR_NAMES = {
    "R0": "Ignore", "R2": "Silent-update (gated)", "R2u": "Silent-update (ungated)",
    "R3": "Replace-and-flag", "R4": "Append-and-reason (full)", "R4d": "Append-and-reason (diff)",
    "R5": "Selective recompute", "R6": "Rewind", "R7": "Fork", "R8": "Escalate",
}


@dataclass
class DetectionConfig:
    trigger: str = "checkpoint_tool"
    precision: str = "resource"
    period: int = 3  # for trigger == "periodic"
    dep_source: str = "conservative"  # C8, used by R5 and the R2 validity gate
    predicate: Predicate | None = None  # for precision == "predicate" and the Fork validator
    compaction_keep: int | None = None  # C9: compact all but the last K observations (provenance lost)


# ----------------------------------------------------------------------------- helpers

def refresh_observation(state: EpisodeState, idx: int) -> Message | None:
    """Re-issue the read that produced ctx.messages[idx]; return a fresh tool message (not inserted)."""
    msg = state.ctx.messages[idx]
    call = _call_for(state, idx)
    if call is None:
        return None
    spec = state.env.tool(call.name)
    if spec is None or spec.reversibility != READ_ONLY:
        return None
    obs_id, out, versions = state.proxy.call(call.name, call.args)
    content = json.dumps({"error": out.error} if out.error else out.content, default=str)
    return Message("tool", content, tool_call_id=msg.tool_call_id, obs_id=obs_id, read_set=versions, step=state.step)


def _call_for(state: EpisodeState, idx: int) -> ToolCall | None:
    a = state.ctx.assistant_index_for_obs(idx)
    call_id = state.ctx.messages[idx].tool_call_id
    return next((c for c in state.ctx.messages[a].tool_calls if c.id == call_id), None)


def refresh_system(state: EpisodeState, keys: set[str]) -> bool:
    """Refresh the policy prompt and/or cached tool registry if they are among the stale keys."""
    changed = False
    sys_keys = {v.key for v in state.system_read_set}
    if keys & sys_keys:
        text, reads = state.env.system_prompt()
        state.system = text
        state.system_read_set = state.proxy.stamp(reads, state.step)
        changed = True
    if "registry:tools" in keys:
        state.tool_schemas = with_citation_field([t.to_schema() for t in state.env.tools()])
    return changed


def stale_obs_indices(state: EpisodeState, keys: set[str]) -> list[int]:
    return [i for i, m in enumerate(state.ctx.messages)
            if m.obs_id and not m.meta.get("superseded") and any(v.key in keys for v in m.read_set)]


def _diff(old: str, new: str) -> Any:
    try:
        o, n = json.loads(old), json.loads(new)
    except ValueError:
        return new
    if isinstance(o, dict) and isinstance(n, dict):
        d = {k: v for k, v in n.items() if o.get(k) != v}
        if "_resource" in n:
            d["_resource"] = n["_resource"]
        return d
    return n


def compact_context(state: EpisodeState, keep: int) -> int:
    """C9: compact every observation except the last ``keep``.

    Content is kept as a summary but the read-set is dropped, so detection can no
    longer see those spans and dependencies through them become unknown, as when
    a real harness summarises old turns.
    """
    obs = [m for m in state.ctx.messages if m.obs_id and m.read_set]
    victims = obs[:-keep] if keep else obs
    for m in victims:
        m.content = "[compacted] " + m.content
        m.read_set = []
        m.meta["provenance_lost"] = True
    return len(victims)


def message_deps(state: EpisodeState, a_idx: int, source: str) -> set[str]:
    """Resource keys an assistant turn depended on, by dependency-record source (C8).

    If any earlier span lost its provenance to compaction, the turn may depend on
    anything (REVISE's 'unknown provenance' case), so it is treated conservatively.
    """
    msgs = state.ctx.messages
    if any(m.meta.get("provenance_lost") for m in msgs[:a_idx]):
        return {"*"} | {v.key for v in state.system_read_set} | {k for m in msgs for k in (v.key for v in m.read_set)}
    if source == "conservative":
        keys = {v.key for v in state.system_read_set}
        for m in msgs[:a_idx]:
            keys |= {v.key for v in m.read_set}
        return keys
    keys: set[str] = set()
    for c in msgs[a_idx].tool_calls:
        if source == "tool":
            spec = state.env.tool(c.name)
            if spec and spec.declared_reads:
                keys |= set(spec.declared_reads(c.args))
        else:  # model-declared
            for oid in c.cited_obs:
                i = state.ctx.find_obs(oid)
                if i is not None:
                    keys |= {v.key for v in msgs[i].read_set}
    return keys


def depends_on(deps: set[str], report: StaleReport) -> bool:
    """Whether a dependency set intersects what the report found stale.

    A dependency is a resource key, optionally narrowed to top-level fields as
    ``key#field1,field2`` (tool-declared reads). A narrowed dependency only hits
    when a changed path lies under one of its fields, so at field precision a
    change to a field the tool never reads (a user's address, for a booking) is
    not a dependency. ``*`` on either side means unknown, which always hits.
    """
    if "*" in deps:
        return True
    for d in deps:
        key, _, fields = d.partition("#")
        changed = report.stale.get(key)
        if changed is None:
            continue
        if not fields or "*" in changed:
            return True
        for f in fields.split(","):
            base = f"$.{f}"
            if any(p == base or p.startswith((base + ".", base + "[")) for p in changed):
                return True
    return False


def compensate_messages(state: EpisodeState, removed: list[Message]) -> int:
    """Undo live effects produced by removed tool results (Saga-style compensation)."""
    n = 0
    ids = {m.meta.get("effect") for m in removed if m.meta.get("effect")}
    for e in list(state.env.ledger.effects):
        if e.effect_id in ids and not e.compensated:
            state.env.compensate(e)
            state.proxy.acknowledge(_effect_keys(e))
            n += 1
    return n


def _effect_keys(e) -> list[str]:
    if e.writes:
        return list(e.writes)
    keys = [f"db:users/{e.args.get('user_id')}"] if "user_id" in e.args else []
    if "flight_id" in e.args:
        keys.append(f"db:flights/{e.args['flight_id']}")
    if "reservation_id" in e.args:
        keys.append(f"db:reservations/{e.args['reservation_id']}")
    return keys


def discard_calls(state: EpisodeState, removed: list[Message]) -> None:
    ids = {i for m in removed for i in (m.meta.get("llm_calls") or [m.meta.get("llm_call")]) if i}
    for c in state.llm_calls:
        if c.call_id in ids:
            c.discarded = True


# ----------------------------------------------------------------------------- repairs

class Repair:
    code = "?"

    def apply(self, co: "Coordinator", state: EpisodeState, report: StaleReport) -> None:
        raise NotImplementedError


class Ignore(Repair):
    code = "R0"

    def apply(self, co, state, report):
        pass


class ReplaceInPlace(Repair):
    """R2 / R2u / R3: overwrite stale observations; R3 also flags the change."""

    def __init__(self, flag: bool, gated: bool) -> None:
        self.flag, self.gated = flag, gated
        self.code = "R3" if flag else ("R2" if gated else "R2u")

    def apply(self, co, state, report):
        if self.gated and not co.silent_update_valid(state, report):
            state.log("gate_refused", fallback="R3")
            return ReplaceInPlace(flag=True, gated=False).apply(co, state, report)
        notes = []
        if refresh_system(state, report.keys):
            notes.append("the policy / tool registry was updated")
        for i in stale_obs_indices(state, report.keys):
            old = state.ctx.messages[i]
            fresh = refresh_observation(state, i)
            if fresh is None:
                continue
            fresh.obs_id = old.obs_id  # same span, new content
            fresh.content = (FLAG + " " + fresh.content) if self.flag else fresh.content
            fresh.meta = {**old.meta, "repair": self.code}
            state.ctx.messages[i] = fresh
            notes.append(f"{old.obs_id} was replaced with its current value")
        if self.flag and notes:
            state.ctx.add(Message("system", f"{FLAG} External state changed: " + "; ".join(notes) +
                                  ". Re-check any decision that relied on them.", step=state.step,
                                  meta={"repair": self.code}))


class AppendAndReason(Repair):
    """R4 / R4d: keep the stale observation, append the new value (full or diff)."""

    def __init__(self, diff: bool) -> None:
        self.diff = diff
        self.code = "R4d" if diff else "R4"

    def apply(self, co, state, report):
        if refresh_system(state, report.keys):
            # The system prompt is replaced in every arm: it cannot be duplicated in place.
            state.ctx.add(Message("system", "Policy update: " + state.system.split("POLICY ", 1)[-1],
                                  step=state.step, meta={"repair": self.code}))
        for i in stale_obs_indices(state, report.keys):
            old = state.ctx.messages[i]
            fresh = refresh_observation(state, i)
            if fresh is None:
                continue
            body = _diff(old.content, fresh.content) if self.diff else json.loads(fresh.content)
            note = Message("system", f"Update to {old.obs_id}: {json.dumps(body, default=str)}",
                           obs_id=fresh.obs_id, read_set=fresh.read_set, step=state.step,
                           meta={"repair": self.code})
            old.meta["superseded"] = True  # detection now tracks the appended copy
            state.ctx.add(note)


class SelectiveRecompute(Repair):
    """R5 (REVISE-style): refresh stale reads in place, drop only the dependent turns."""

    code = "R5"

    def apply(self, co, state, report):
        refresh_system(state, report.keys)
        idxs = stale_obs_indices(state, report.keys)
        first = min(idxs) if idxs else 1
        for i in idxs:
            fresh = refresh_observation(state, i)
            if fresh is not None:
                fresh.obs_id, fresh.meta = state.ctx.messages[i].obs_id, {**state.ctx.messages[i].meta, "repair": "R5"}
                state.ctx.messages[i] = fresh
        msgs = state.ctx.messages
        drop: set[int] = set()
        # Agent turns after a dropped tool result (until the user speaks again) were built on that
        # result, e.g. "your booking is confirmed". Keeping them would let the agent believe dropped
        # work is done, so they go too.
        tainted = False
        for a in range(first + 1, len(msgs)):
            m = msgs[a]
            if m.role == "user":
                tainted = False
            if m.role != "assistant" or a in drop:
                continue
            if tainted or depends_on(message_deps(state, a, co.cfg.dep_source), report):
                drop.add(a)
                ids = {c.id for c in m.tool_calls}
                drop |= {j for j in range(a + 1, len(msgs)) if msgs[j].tool_call_id in ids}
                tainted = tainted or bool(ids)
        removed = [msgs[j] for j in sorted(drop)]
        compensate_messages(state, removed)
        discard_calls(state, removed)
        state.ctx.messages = [m for j, m in enumerate(msgs) if j not in drop]
        state.log("recompute", dropped=len(removed), dep_source=co.cfg.dep_source)


class Rewind(Repair):
    """R6: truncate to just before the first stale read, compensate the suffix's effects, regenerate."""

    code = "R6"

    def apply(self, co, state, report):
        sys_stale = refresh_system(state, report.keys)
        idxs = stale_obs_indices(state, report.keys)
        # Never cut into the opening: keep everything up to and including the user's first
        # message (τ² opens with the agent's greeting, so that is message 1, not 0).
        opening = next((i + 1 for i, m in enumerate(state.ctx.messages) if m.role == "user"), 1)
        if sys_stale or not idxs:
            cut = opening
        else:
            cut = max(opening, state.ctx.assistant_index_for_obs(min(idxs)))
        removed = state.ctx.truncate(cut)
        n = compensate_messages(state, removed)
        discard_calls(state, removed)
        state.log("rewind", cut=cut, removed=len(removed), compensated=n)


class Escalate(Repair):
    code = "R8"

    def apply(self, co, state, report):
        state.escalated, state.done = True, True
        state.final_answer = "ESCALATED: external state changed under " + ", ".join(sorted(report.keys))


class Fork(Repair):
    """R7: hedge under relevance uncertainty.

    Branch A continues as if nothing happened (bet: the change is benign).
    Branch B is a deep copy repaired with R3. Effects are buffered per branch
    (each branch gets its own environment copy, Atomix-style), so only the
    survivor's effects materialize. A validator picks the survivor when A
    finishes; the loser's LLM calls count as wasted compute. Branches run in
    parallel, so logical latency is the longer of the two.
    """

    code = "R7"

    def __init__(self, validator: Callable[[EpisodeState, EpisodeState], bool] | None = None) -> None:
        self.validator = validator  # (A, B) -> True if B (the repaired branch) should survive

    def apply(self, co, state, report):
        b = copy.deepcopy(state)
        b.branch = state.branch + "/fork"
        b.env.branch = b.branch
        last = next((m for m in reversed(b.ctx.messages) if m.role == "assistant"), None)
        if last is not None:
            answered = {m.tool_call_id for m in b.ctx.messages if m.role == "tool"}
            Agent._withhold(b, last, [c for c in last.tool_calls if c.id not in answered])
        ReplaceInPlace(flag=True, gated=False).apply(co, b, report)
        co.forked = b
        co.fork_point = max((c.call_id for c in state.llm_calls), default=0)
        co.repair_after_fork = Ignore()
        state.log("fork", stale=sorted(report.keys))

    def resolve(self, co: "Coordinator", a: EpisodeState) -> None:
        b = co.forked
        co.forked = None
        sub = Coordinator(co.agent, co.cfg, ReplaceInPlace(flag=True, gated=False))
        a_steps = a.step
        co.agent.run(b, sub, max_steps=co.agent.max_steps)
        relevant = self.validator(a, b) if self.validator else bool(co.cfg.predicate and co.cfg.predicate("", None, None))
        winner, loser = (b, a) if relevant else (a, b)
        loser_ids = {c.call_id for c in loser.llm_calls if c.call_id > co.fork_point}
        merged = {c.call_id: c for c in a.llm_calls}
        merged.update({c.call_id: c for c in b.llm_calls if c.call_id > co.fork_point})
        for cid in loser_ids:
            merged[cid].discarded = True
        events = a.events + [e for e in b.events if e not in a.events]
        if winner is b:
            a.__dict__.update(b.__dict__)
        a.llm_calls = sorted(merged.values(), key=lambda c: c.call_id)
        a.events = events
        a.step = max(a_steps, b.step)
        a.log("fork_resolved", survivor="repaired" if winner is b else "original")


def make_repair(code: str, validator=None) -> Repair:
    return {
        "R0": lambda: Ignore(),
        "R2": lambda: ReplaceInPlace(flag=False, gated=True),
        "R2u": lambda: ReplaceInPlace(flag=False, gated=False),
        "R3": lambda: ReplaceInPlace(flag=True, gated=False),
        "R4": lambda: AppendAndReason(diff=False),
        "R4d": lambda: AppendAndReason(diff=True),
        "R5": lambda: SelectiveRecompute(),
        "R6": lambda: Rewind(),
        "R7": lambda: Fork(validator),
        "R8": lambda: Escalate(),
    }[code]()


# ----------------------------------------------------------------------------- coordinator

@dataclass
class Coordinator:
    """Agent hooks implementing a detection schedule plus one repair strategy."""

    agent: Agent
    cfg: DetectionConfig
    repair: Repair
    forked: EpisodeState | None = None
    fork_point: int = 0
    repair_after_fork: Repair | None = None
    detections: int = 0
    repairs: int = 0
    _last_stale: tuple | None = None
    _repeats: int = 0
    log: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def for_action(cls, agent: Agent, cfg: DetectionConfig, code: str, validator=None) -> "Coordinator":
        return cls(agent, cfg, make_repair(code, validator))

    @property
    def active_repair(self) -> Repair:
        return self.repair_after_fork or self.repair

    def _detect_and_repair(self, state: EpisodeState, only_keys: set[str] | None = None) -> bool:
        if isinstance(self.active_repair, Ignore):
            return False  # Ignore never pays for detection
        report = state.proxy.check(state.all_read_sets(), self.cfg.precision, self.cfg.predicate, only_keys)
        state.log("check", peeks=report.peeks, stale=sorted(report.keys))
        if not report:
            self._last_stale, self._repeats = None, 0
            return False
        # Safety net: a repair should clear what it detected. Seeing the identical stale set again and
        # again means the comparison itself is wrong (a harness bug), so stop repairing rather than
        # withholding every call until the step limit. Logged so the report can flag it.
        sig = tuple(sorted((k, tuple(sorted(v))) for k, v in report.stale.items()))
        self._repeats = self._repeats + 1 if sig == self._last_stale else 0
        self._last_stale = sig
        if self._repeats >= 2:
            state.log("repair_loop", stale=sorted(report.keys))
            return False
        self.detections += 1
        self.repairs += 1
        state.log("repair", action=self.active_repair.code, stale=sorted(report.keys))
        self.active_repair.apply(self, state, report)
        return True

    def silent_update_valid(self, state: EpisodeState, report: StaleReport) -> bool:
        """The validity gate for R2: no committed effect may depend on a stale key."""
        msgs = state.ctx.messages
        for a, m in enumerate(msgs):
            if m.role != "assistant":
                continue
            effectful = any(msgs[j].meta.get("effect") for j in range(a + 1, len(msgs))
                            if msgs[j].tool_call_id in {c.id for c in m.tool_calls})
            if effectful and depends_on(message_deps(state, a, self.cfg.dep_source), report):
                return False
        return True

    # ----- hooks -----
    def before_llm(self, state: EpisodeState) -> None:
        if self.cfg.trigger == "push":
            keys = state.proxy.drain_notifications()
            if keys:
                self._detect_and_repair(state, only_keys=keys)
        elif self.cfg.trigger == "periodic" and state.step > 0 and state.step % self.cfg.period == 0:
            self._detect_and_repair(state)

    def before_tool(self, state: EpisodeState, call: ToolCall, writes: bool) -> bool:
        fire = self.cfg.trigger == "checkpoint_tool" or (self.cfg.trigger == "checkpoint_commit" and writes)
        if fire and self._detect_and_repair(state):
            # Fork's original branch bets the change is benign and proceeds; every other
            # repair withholds the pending call (Layer A).
            return isinstance(self.repair, Fork) and self.forked is not None
        return True

    def on_finish(self, state: EpisodeState) -> bool:
        if self.cfg.trigger in ("checkpoint_end", "checkpoint_tool", "checkpoint_commit") \
                and not state.done and self._detect_and_repair(state):
            return state.done  # Escalate ends the episode; other repairs continue it
        if self.forked is not None and isinstance(self.repair, Fork):
            self.repair.resolve(self, state)
            return True
        return True
