"""LLM clients with per-call usage logging (PLAN.md §3.4).

Three clients share one interface:
- ``MockLLM``: a scripted policy, free, used for every test and dry run.
- ``AnthropicClient``: Claude via the Anthropic SDK (adaptive thinking, fixed effort).
- ``OpenAICompatClient``: self-hosted SGLang/vLLM endpoints.

The two real clients refuse to construct unless spending is explicitly enabled
(see ``require_spend_permission``). Nothing in this repository enables it.
"""

from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from harness.context import Message, ToolCall, estimate_tokens


class SpendNotAllowed(RuntimeError):
    pass


def require_spend_permission(what: str, local: bool = False) -> None:
    """Block any client that can cost money unless the operator opted in.

    API calls need AGOS_ALLOW_SPEND=1. A self-hosted endpoint on localhost needs
    AGOS_ALLOW_LOCAL=1 (it is free only if you already own the GPU).
    """
    if os.environ.get("AGOS_ALLOW_SPEND") == "1":
        return
    if local and os.environ.get("AGOS_ALLOW_LOCAL") == "1":
        return
    var = "AGOS_ALLOW_LOCAL=1 (local GPU) or AGOS_ALLOW_SPEND=1" if local else "AGOS_ALLOW_SPEND=1"
    raise SpendNotAllowed(f"{what} can incur cost; set {var} to enable it deliberately.")


@dataclass
class Usage:
    input_tokens: int = 0  # uncached input
    cached_input_tokens: int = 0  # cache reads
    cache_write_tokens: int = 0
    output_tokens: int = 0  # includes thinking where the provider bills it as output

    @property
    def total_input(self) -> int:
        return self.input_tokens + self.cached_input_tokens + self.cache_write_tokens

    def __add__(self, o: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + o.input_tokens,
            self.cached_input_tokens + o.cached_input_tokens,
            self.cache_write_tokens + o.cache_write_tokens,
            self.output_tokens + o.output_tokens,
        )


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall]
    usage: Usage
    model: str
    raw: Any = None


@dataclass
class CallRecord:
    """One logged LLM call. ``discarded`` is set later if its output is thrown away."""

    call_id: int
    branch: str
    step: int
    usage: Usage
    discarded: bool = False


class LLMClient(Protocol):
    model: str

    def complete(self, system: str, messages: list[Message], tools: list[dict[str, Any]], seed: int) -> LLMResponse: ...


# --------------------------------------------------------------------------- mock

MockPolicy = Callable[[str, list[Message], list[dict[str, Any]], random.Random], tuple[str, list[ToolCall]]]


@dataclass
class MockLLM:
    """Deterministic scripted 'model'. Token usage is estimated from text length and
    cache hits are simulated as the longest shared prefix with the previous call, so
    wasted-compute and footprint plumbing can be exercised offline."""

    policy: MockPolicy
    model: str = "mock"
    _last_prefix: list[str] = field(default_factory=list)

    def complete(self, system: str, messages: list[Message], tools: list[dict[str, Any]], seed: int) -> LLMResponse:
        # Same seed for every call: draws happen in message order, so a fixed prefix gives fixed beliefs.
        rng = random.Random(seed)
        text, calls = self.policy(system, messages, tools, rng)
        chunks = [system] + [_render(m) for m in messages]
        shared = 0
        for a, b in zip(chunks, self._last_prefix):
            if a != b:
                break
            shared += 1
        self._last_prefix = chunks
        cached = sum(estimate_tokens(c) for c in chunks[:shared])
        total = sum(estimate_tokens(c) for c in chunks)
        out = estimate_tokens(text + json.dumps([c.args for c in calls]))
        return LLMResponse(text, calls, Usage(total - cached, cached, 0, out), self.model)


def _render(m: Message) -> str:
    return f"{m.role}:{m.content}:{[(c.name, c.args) for c in m.tool_calls]}"


# --------------------------------------------------------------------------- Anthropic

_CITE_FIELD = {
    "type": "array",
    "items": {"type": "string"},
    "description": "Observation ids (e.g. obs3) whose content this call relies on.",
}


def with_citation_field(tool_schemas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add the model-declared dependency field (C8 = model) to every tool schema."""
    out = []
    for t in tool_schemas:
        t = json.loads(json.dumps(t))
        t["input_schema"].setdefault("properties", {})["relied_on"] = _CITE_FIELD
        out.append(t)
    return out


class AnthropicClient:
    """Claude Messages API. Thinking blocks are not resent (see harness/context.py)."""

    def __init__(self, model: str = "claude-sonnet-5", effort: str = "medium", max_tokens: int = 16000) -> None:
        require_spend_permission(f"Anthropic API ({model})")
        import anthropic

        self.client = anthropic.Anthropic()
        self.model, self.effort, self.max_tokens = model, effort, max_tokens

    def complete(self, system: str, messages: list[Message], tools: list[dict[str, Any]], seed: int) -> LLMResponse:
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system}],
            messages=to_anthropic_messages(messages),
            tools=tools,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            cache_control={"type": "ephemeral"},
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [
            ToolCall(b.id, b.name, {k: v for k, v in b.input.items() if k != "relied_on"}, list(b.input.get("relied_on", [])))
            for b in resp.content
            if b.type == "tool_use"
        ]
        u = resp.usage
        usage = Usage(
            input_tokens=u.input_tokens,
            cached_input_tokens=u.cache_read_input_tokens or 0,
            cache_write_tokens=u.cache_creation_input_tokens or 0,
            output_tokens=u.output_tokens,
        )
        return LLMResponse(text, calls, usage, self.model, raw=resp)


def to_anthropic_messages(messages: list[Message]) -> list[dict[str, Any]]:
    """Convert harness messages; consecutive tool results are merged into one user turn."""
    out: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "assistant":
            content: list[dict[str, Any]] = []
            if m.content:
                content.append({"type": "text", "text": m.content})
            for c in m.tool_calls:
                content.append({"type": "tool_use", "id": c.id, "name": c.name, "input": {**c.args, "relied_on": c.cited_obs}})
            out.append({"role": "assistant", "content": content or [{"type": "text", "text": "(no output)"}]})
        elif m.role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": f"[{m.obs_id}] {m.content}"}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) and out[-1].get("_tool"):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block], "_tool": True})
        else:  # user, or harness notes injected by repairs
            text = m.content if m.role == "user" else f"[runtime notice] {m.content}"
            if out and out[-1]["role"] == "user" and out[-1].get("_tool"):
                out[-1]["content"].append({"type": "text", "text": text})
            else:
                out.append({"role": "user", "content": [{"type": "text", "text": text}]})
    for o in out:
        o.pop("_tool", None)
    return out


# --------------------------------------------------------------------------- OpenAI-compatible

class OpenAICompatClient:
    """SGLang / vLLM OpenAI-compatible chat endpoint (requires the ``openai`` package)."""

    def __init__(self, model: str, base_url: str = "http://localhost:30000/v1", temperature: float = 0.7) -> None:
        local = base_url.startswith(("http://localhost", "http://127.0.0.1"))
        require_spend_permission(f"OpenAI-compatible endpoint {base_url}", local=local)
        from openai import OpenAI

        self.client = OpenAI(base_url=base_url, api_key=os.environ.get("AGOS_ENDPOINT_KEY", "EMPTY"))
        self.model, self.temperature = model, temperature

    def complete(self, system: str, messages: list[Message], tools: list[dict[str, Any]], seed: int) -> LLMResponse:
        msgs: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for m in messages:
            if m.role == "assistant":
                msgs.append({
                    "role": "assistant",
                    "content": m.content or None,
                    "tool_calls": [
                        {"id": c.id, "type": "function",
                         "function": {"name": c.name, "arguments": json.dumps({**c.args, "relied_on": c.cited_obs})}}
                        for c in m.tool_calls
                    ] or None,
                })
            elif m.role == "tool":
                msgs.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": f"[{m.obs_id}] {m.content}"})
            else:
                msgs.append({"role": "user", "content": m.content if m.role == "user" else f"[runtime notice] {m.content}"})
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=msgs,
            tools=[{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                     "parameters": t["input_schema"]}} for t in tools],
            temperature=self.temperature,
            seed=seed,
        )
        choice = resp.choices[0].message
        calls = []
        for tc in choice.tool_calls or []:
            args = json.loads(tc.function.arguments or "{}")
            cited = list(args.pop("relied_on", []) or [])
            calls.append(ToolCall(tc.id, tc.function.name, args, cited))
        u = resp.usage
        cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
        usage = Usage(u.prompt_tokens - cached, cached, 0, u.completion_tokens)
        return LLMResponse(choice.content or "", calls, usage, self.model, raw=resp)
