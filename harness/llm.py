"""LLM clients with per-call usage logging (PLAN.md §3.4).

Three clients share one interface:
- ``MockLLM``: a scripted policy, free, used for every test and dry run.
- ``AnthropicClient``: Claude via the Anthropic SDK (adaptive thinking, fixed effort).
- ``OpenAICompatClient``: self-hosted SGLang/vLLM endpoints.

The two real clients refuse to construct unless spending is explicitly enabled
(see ``require_spend_permission``). Nothing in this repository enables it.
"""

from __future__ import annotations

import http.client
import json
import os
import random
import threading
import time
import urllib.error
import urllib.request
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
    "description": ("Ids of the earlier tool results (shown as [obs3] etc.) whose content this call relies on. "
                    "Use [] if none."),
}


def with_citation_field(tool_schemas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add the model-declared dependency field (C8 = model) to every tool schema.

    It is marked required: small open models skip optional parameters (Qwen3.5-4B filled an
    optional relied_on 0% of the time in the runtime probe). A missing citation is counted
    separately and never makes a call invalid.
    """
    out = []
    for t in tool_schemas:
        t = json.loads(json.dumps(t))
        schema = t["input_schema"]
        schema.setdefault("properties", {})["relied_on"] = _CITE_FIELD
        schema["required"] = list(dict.fromkeys(list(schema.get("required", [])) + ["relied_on"]))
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
            ToolCall(b.id, b.name, {k: v for k, v in b.input.items() if k != "relied_on"},
                     list(b.input.get("relied_on", [])), "relied_on" in b.input)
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

class ServerUnavailable(RuntimeError):
    """The endpoint stayed unreachable or kept failing after all retries; the caller should restart it."""


class ContextOverflow(RuntimeError):
    """The request exceeded the server's context window. Retrying cannot help."""


class BadRequest(RuntimeError):
    """A 4xx other than rate limiting: a bug in the request, not a transient fault."""


def _schema_errors(args: dict[str, Any], schema: dict[str, Any] | None) -> str | None:
    if schema is None:
        return "unknown tool"
    missing = [k for k in schema.get("required", []) if k not in args and k != "relied_on"]
    if missing:
        return f"missing required arguments: {missing}"
    extra = set(args) - set(schema.get("properties", {})) - {"relied_on"}
    if extra and schema.get("additionalProperties") is False:
        return f"unexpected arguments: {sorted(extra)}"
    return None


class Progress:
    """Shared, thread-safe record of in-flight requests to one server, for hang detection.

    A watchdog asks ``stalled(t)``: true when requests are outstanding but none has completed
    (and none was sent to an idle server) for ``t`` seconds.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.inflight = 0
        self.last_event = time.monotonic()

    def start(self) -> None:
        with self._lock:
            if self.inflight == 0:
                self.last_event = time.monotonic()
            self.inflight += 1

    def done(self) -> None:
        with self._lock:
            self.inflight = max(0, self.inflight - 1)
            self.last_event = time.monotonic()

    def stalled(self, seconds: float) -> bool:
        with self._lock:
            return self.inflight > 0 and time.monotonic() - self.last_event > seconds


class OpenAICompatClient:
    """Self-hosted SGLang / vLLM endpoint over the OpenAI chat-completions API.

    Standard library only, so it runs in any venv. Transient failures
    (connection refused, timeouts, 429, 5xx) are retried with exponential
    backoff; persistent ones raise ServerUnavailable so an orchestrator can
    restart the server. Every tool call is validated (JSON, known tool,
    required arguments). Invalid calls come back with ``ToolCall.error`` set
    instead of raising, so the harness can count them (the §9A.4 parse-rate gate)
    and show the model an error, as a production harness would.
    """

    def __init__(self, model: str, base_url: str = "http://127.0.0.1:30000/v1", temperature: float = 0.7,
                 max_tokens: int = 4096, timeout: float = 600.0, retries: int = 6, backoff: float = 2.0,
                 enable_thinking: bool = True, extra_body: dict[str, Any] | None = None,
                 alive: Callable[[], bool] | None = None, progress: Progress | None = None) -> None:
        local = base_url.startswith(("http://localhost", "http://127.0.0.1"))
        require_spend_permission(f"OpenAI-compatible endpoint {base_url}", local=local)
        self.model, self.base_url = model, base_url.rstrip("/")
        self.temperature, self.max_tokens, self.timeout = temperature, max_tokens, timeout
        self.retries, self.backoff = retries, backoff
        self.enable_thinking, self.extra_body = enable_thinking, extra_body or {}
        self.alive = alive  # liveness of the server process: lets retries stop at once if it died
        self.progress = progress
        self.stats = {"requests": 0, "retries": 0, "failures": 0}
        self._lock = threading.Lock()

    # ----- transport -----
    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = self.base_url + path
        body = json.dumps(payload).encode()
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            if attempt and self.alive is not None and not self.alive():
                break  # the server process has exited; retrying cannot help, the caller must restart it
            if attempt:
                with self._lock:
                    self.stats["retries"] += 1
                time.sleep(min(60.0, self.backoff * 2 ** (attempt - 1)) * (0.75 + 0.5 * random.random()))
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            try:
                with self._lock:
                    self.stats["requests"] += 1
                if self.progress is not None:
                    self.progress.start()
                try:
                    with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                        return json.loads(resp.read())
                finally:
                    if self.progress is not None:
                        self.progress.done()
            except urllib.error.HTTPError as e:
                text = e.read().decode(errors="replace")[:2000]
                if e.code == 400 and any(w in text.lower() for w in ("context length", "maximum context",
                                                                     "too long", "max_model_len", "exceeds")):
                    raise ContextOverflow(text) from e
                if e.code in (429, 500, 502, 503, 504):
                    last = e
                    continue
                raise BadRequest(f"HTTP {e.code}: {text}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, OSError) as e:
                last = e
                continue
            except json.JSONDecodeError as e:  # truncated body from a dying server
                last = e
                continue
        with self._lock:
            self.stats["failures"] += 1
        raise ServerUnavailable(f"{url} failed after {self.retries + 1} attempts: {last!r}")

    # ----- chat -----
    def complete(self, system: str, messages: list[Message], tools: list[dict[str, Any]], seed: int) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": to_openai_messages(system, messages),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "seed": seed,
            "chat_template_kwargs": {"enable_thinking": self.enable_thinking},
            **self.extra_body,
        }
        if tools:
            payload["tools"] = [{"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""), "parameters": t["input_schema"]}}
                for t in tools]
            payload["tool_choice"] = "auto"
        data = self.post("/chat/completions", payload)
        return parse_openai_response(data, {t["name"]: t["input_schema"] for t in tools}, self.model)


def to_openai_messages(system: str, messages: list[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for m in messages:
        if m.role == "assistant":
            msg: dict[str, Any] = {"role": "assistant", "content": m.content or ""}
            if m.tool_calls:
                msg["tool_calls"] = [
                    {"id": c.id, "type": "function",
                     "function": {"name": c.name, "arguments": json.dumps({**c.args, "relied_on": c.cited_obs})}}
                    for c in m.tool_calls]
            out.append(msg)
        elif m.role == "tool":
            out.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": f"[{m.obs_id}] {m.content}"})
        elif m.role == "user":
            out.append({"role": "user", "content": m.content})
        else:  # runtime notices from repairs; chat templates allow one system message, so send as user text
            out.append({"role": "user", "content": f"[runtime notice] {m.content}"})
    return out


def parse_openai_response(data: dict[str, Any], schemas: dict[str, dict[str, Any]], model: str) -> LLMResponse:
    choice = data["choices"][0]["message"]
    text = choice.get("content") or ""
    if "</think>" in text:  # reasoning parser not active: drop the thinking span from the visible text
        text = text.split("</think>", 1)[1].strip()
    calls = []
    for i, tc in enumerate(choice.get("tool_calls") or []):
        fn = tc.get("function") or {}
        name, raw = fn.get("name") or "", fn.get("arguments")
        err = None
        try:
            args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
            if not isinstance(args, dict):
                raise ValueError("arguments are not a JSON object")
        except (ValueError, TypeError) as e:
            args, err = {}, f"arguments are not valid JSON ({e})"
        present = "relied_on" in args
        cited = args.pop("relied_on", None)
        cited = [str(c) for c in cited] if isinstance(cited, list) else []
        if err is None:
            err = _schema_errors(args, schemas.get(name))
        calls.append(ToolCall(tc.get("id") or f"call_{i}", name, args, cited, present, err))
    u = data.get("usage") or {}
    cached = ((u.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
    usage = Usage(max(0, u.get("prompt_tokens", 0) - cached), cached, 0, u.get("completion_tokens", 0))
    return LLMResponse(text, calls, usage, model, raw=data)
