"""Minimal ReAct-style tool-calling loop with hook points for detection and repair.

One *step* = one LLM call plus execution of the tool calls it emitted. If the
model replies with text only and a simulated user is attached (τ²-bench), the
user answers and the loop continues; the episode ends when the user stops.
Hooks:
- ``before_llm(state)``: runs before every LLM call (push / periodic triggers fire here)
- ``before_tool(state, call, spec) -> bool``: runs before every tool call; returning
  False blocks the call (checkpoint triggers and Validate-at-commit fire here)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from envs.base import Environment
from harness.context import Context, Message, ToolCall
from harness.ledger import READ_ONLY
from harness.llm import CallRecord, LLMClient, Usage, with_citation_field
from harness.proxy import ResourceProxy
from harness.versioning import ResourceVersion


@dataclass
class EpisodeState:
    env: Environment
    proxy: ResourceProxy
    ctx: Context
    system: str
    system_read_set: list[ResourceVersion]
    tool_schemas: list[dict[str, Any]] = field(default_factory=list)  # cached like an MCP tools/list
    branch: str = "main"
    step: int = 0
    llm_calls: list[CallRecord] = field(default_factory=list)
    done: bool = False
    escalated: bool = False
    final_answer: str | None = None
    peak_tokens: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)  # detection / repair log
    user_usage: Usage = field(default_factory=Usage)  # simulator tokens, kept out of agent compute
    stats: dict[str, int] = field(default_factory=lambda: {"tool_calls": 0, "invalid_calls": 0,
                                                           "cited_present": 0, "user_turns": 0,
                                                           "empty_turns": 0, "empty_fallbacks": 0,
                                                           "empty_to_user": 0})

    def all_read_sets(self) -> list[ResourceVersion]:
        out = list(self.system_read_set)
        for m in self.ctx.observations():
            if not m.meta.get("superseded"):
                out.extend(m.read_set)
        return out

    def log(self, kind: str, **kw: Any) -> None:
        self.events.append({"kind": kind, "step": self.step, "branch": self.branch, **kw})


class Hooks(Protocol):
    def before_llm(self, state: EpisodeState) -> None: ...

    def before_tool(self, state: EpisodeState, call: ToolCall, writes: bool) -> bool: ...

    def on_finish(self, state: EpisodeState) -> bool:
        """Return False to reject the model's final answer and keep going."""
        ...


class NoHooks:
    def before_llm(self, state: EpisodeState) -> None:
        pass

    def before_tool(self, state: EpisodeState, call: ToolCall, writes: bool) -> bool:
        return True

    def on_finish(self, state: EpisodeState) -> bool:
        return True


class UserChannel(Protocol):
    def respond(self, state: EpisodeState) -> tuple[str | None, Usage]:
        """The simulated user's next message, or None when the user ends the conversation."""
        ...


# Sent (but not kept in context) when a turn has neither text nor a tool call. Qwen3.5 sometimes ends
# its turn inside the thinking block ("Let me inform the user...") with finish_reason=stop; passing
# that empty turn on makes the τ² user simulator answer in the agent's voice.
EMPTY_TURN_NUDGE = "Your last turn ended without a message to the user or a tool call. Reply to the user now, or call a tool."
# If every nudged retry is still empty, one last attempt goes to `fallback` (for Qwen3.5, the same model with
# thinking off, which cannot end inside a thinking block). An empty turn that survives even that is counted
# in stats["empty_to_user"] so analysis can drop the arm.


class Agent:
    def __init__(self, llm: LLMClient, max_steps: int = 30, seed: int = 0, user: UserChannel | None = None,
                 empty_retries: int = 2, fallback: LLMClient | None = None) -> None:
        self.llm, self.max_steps, self.seed, self.user = llm, max_steps, seed, user
        self.empty_retries, self.fallback = empty_retries, fallback
        self._call_ids = 0

    def _complete(self, state: EpisodeState) -> tuple[Any, list[int]]:
        """One agent turn. Every attempt is a real call and is recorded as compute."""
        ids = []
        messages = state.ctx.messages
        clients = [self.llm] * (1 + self.empty_retries) + ([self.fallback] if self.fallback is not None else [])
        for attempt, llm in enumerate(clients):
            if attempt == 1 + self.empty_retries:
                state.stats["empty_fallbacks"] = state.stats.get("empty_fallbacks", 0) + 1  # .get: older pickled states
            resp = llm.complete(state.system, messages, state.tool_schemas, seed=self.seed + attempt)
            self._call_ids += 1
            ids.append(self._call_ids)
            state.llm_calls.append(CallRecord(self._call_ids, state.branch, state.step, resp.usage))
            if resp.tool_calls or (resp.text or "").strip():
                break
            state.stats["empty_turns"] += 1
            messages = state.ctx.messages + [Message("system", EMPTY_TURN_NUDGE, step=state.step)]
        else:
            state.stats["empty_to_user"] = state.stats.get("empty_to_user", 0) + 1
        return resp, ids

    @staticmethod
    def start(env: Environment, instruction: str, branch: str = "main") -> EpisodeState:
        proxy = ResourceProxy(env)
        system, reads = env.system_prompt()
        state = EpisodeState(env, proxy, Context(), system, proxy.stamp(reads, 0),
                             tool_schemas=with_citation_field([t.to_schema() for t in env.tools()]), branch=branch)
        state.ctx.add(Message("user", instruction, step=0))
        return state

    def step(self, state: EpisodeState, hooks: Hooks | None = None) -> None:
        hooks = hooks or NoHooks()
        hooks.before_llm(state)
        if state.done:
            return
        resp, call_ids = self._complete(state)
        state.step += 1
        state.env.step = state.step
        state.ctx.add(Message("assistant", resp.text, list(resp.tool_calls), step=state.step,
                              meta={"llm_call": call_ids[-1], "llm_calls": call_ids}))
        if not resp.tool_calls:
            if self.user is not None:
                reply, usage = self.user.respond(state)
                state.user_usage = state.user_usage + usage
                if reply is not None:
                    state.stats["user_turns"] += 1
                    state.ctx.add(Message("user", reply, step=state.step))
                    return
            if hooks.on_finish(state):
                state.done, state.final_answer = True, state.final_answer or resp.text
            return
        assistant_msg = state.ctx.messages[-1]
        for n, call in enumerate(resp.tool_calls):
            state.stats["tool_calls"] += 1
            state.stats["cited_present"] += int(call.cited_present)
            if call.error is not None:
                state.stats["invalid_calls"] += 1
                state.ctx.add(Message("tool", json.dumps({"error": f"invalid tool call: {call.error}"}),
                                      tool_call_id=call.id, obs_id=state.proxy.new_obs_id(), step=state.step))
                continue
            # A call under a tool's old name (renamed since the agent's tool list was cached) is still the
            # agent's attempt at that tool, so it counts as a write if the tool writes. Before 2026-12-04 it
            # counted as a read and the lazy (checkpoint_commit) check never fired on it.
            spec = state.env.tool(call.name) or state.env.former_tool(call.name)
            writes = spec is not None and spec.reversibility != READ_ONLY
            if not hooks.before_tool(state, call, writes):
                # A repair ran. This call and the rest of the turn were decided on stale
                # context, so all of them are withheld (Layer A: Avoid).
                if not state.done:
                    self._withhold(state, assistant_msg, resp.tool_calls[n:])
                break
            obs_id, out, versions = state.proxy.call(call.name, call.args)
            content = json.dumps({"error": out.error} if out.error else out.content, default=str)
            state.ctx.add(Message("tool", content, tool_call_id=call.id, obs_id=obs_id, read_set=versions,
                                  step=state.step, meta={"effect": out.effect.effect_id if out.effect else None}))
        state.peak_tokens = max(state.peak_tokens, state.ctx.tokens())

    @staticmethod
    def _withhold(state: EpisodeState, assistant_msg: Message, calls: list[ToolCall]) -> None:
        """Insert withheld results right after the turn's existing results (before any repair notices).
        If the repair removed the turn itself (Rewind, Selective recompute), there is nothing to close."""
        msgs = state.ctx.messages
        a = next((i for i, m in enumerate(msgs) if m is assistant_msg), None)
        if a is None:
            return
        ids = {c.id for c in assistant_msg.tool_calls}
        pos = a + 1
        while pos < len(msgs) and msgs[pos].role == "tool" and msgs[pos].tool_call_id in ids:
            pos += 1
        err = json.dumps({"error": "call withheld by runtime: context was stale"})
        for k, c in enumerate(calls):
            msgs.insert(pos + k, Message("tool", err, tool_call_id=c.id, obs_id=state.proxy.new_obs_id(),
                                         step=state.step, meta={"withheld": True}))

    def run(self, state: EpisodeState, hooks: Hooks | None = None, max_steps: int | None = None) -> EpisodeState:
        limit = max_steps if max_steps is not None else self.max_steps
        while not state.done and state.step < limit:
            self.step(state, hooks)
        return state


def total_usage(calls: list[CallRecord], discarded: bool | None = None) -> Usage:
    u = Usage()
    for c in calls:
        if discarded is None or c.discarded == discarded:
            u = u + c.usage
    return u
