"""Scripted stand-in for an LLM on the toy airline tasks.

It reads only what a real model would see (system prompt, tool results, runtime
notices), builds beliefs from them, and runs the task controller on those
beliefs. Two knobs emulate model properties the study cares about:

- ``p_latest``: when the context holds two different copies of one resource
  with no flag saying which is current, the probability of using the newer
  copy. This emulates the old/new coexistence failure measured by STALE
  [2605.06527]. A low value is a "weak model".
- ``cite_faithfulness``: probability that each relied-on observation id is
  actually cited in ``relied_on`` (model-declared dependencies, C8).
"""

from __future__ import annotations

import json
import random
import re
from typing import Any

from envs.toy_airline.env import ToyAirlineEnv
from envs.toy_airline.tasks import Task
from harness.context import Message, ToolCall
from harness.llm import MockLLM

FLAG = "[SUPERSEDES EARLIER VALUE]"
_CANONICAL = {t.name: t.description for t in ToyAirlineEnv()._base_tools()}


def _records(obj: Any) -> list[dict[str, Any]]:
    if isinstance(obj, dict):
        out = [obj] if "_resource" in obj else []
        for v in obj.values():
            if isinstance(v, (dict, list)):
                out.extend(_records(v))
        return out
    if isinstance(obj, list):
        return [r for x in obj for r in _records(x)]
    return []


def _parse(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        m = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except ValueError:
                return None
    return None


def build_beliefs(system: str, messages: list[Message], rng: random.Random, p_latest: float):
    m = re.search(r"POLICY (\{.*?\})", system)
    policy = json.loads(m.group(1)) if m else {}
    beliefs: dict[str, Any] = {}
    source: dict[str, str] = {}
    calls: dict[str, ToolCall] = {}
    done: list[dict[str, Any]] = []
    errors: dict[str, int] = {}

    def absorb(rec: dict[str, Any], obs_id: str | None, flagged: bool) -> None:
        key = rec["_resource"]
        val = {k: v for k, v in rec.items() if k not in ("_resource", "flight_id", "reservation_id")}
        if key == "policy:main":
            nonlocal policy
            if flagged or rng.random() < p_latest:
                policy = val
            return
        merged = {**beliefs.get(key, {}), **val}  # a diff update carries only the changed fields
        if key in beliefs and beliefs[key] != merged and not flagged and rng.random() >= p_latest:
            return  # sticks with the earlier copy
        beliefs[key] = merged
        if obs_id:
            source[key] = obs_id

    for msg in messages:
        if msg.role == "assistant":
            for c in msg.tool_calls:
                calls[c.id] = c
        elif msg.role == "tool":
            call = calls.get(msg.tool_call_id or "")
            data = _parse(msg.content)
            flagged = FLAG in msg.content
            if isinstance(data, dict) and "error" in data and len(data) == 1:
                if call:
                    sig = f"{call.name}:{json.dumps(call.args, sort_keys=True)}"
                    errors[sig] = errors.get(sig, 0) + 1
                continue
            if call and call.name == "search_flights" and isinstance(data, list):
                beliefs["_search"] = [r["flight_id"] for r in data]
            for rec in _records(data):
                absorb(rec, msg.obs_id, flagged)
            if call and _canonical(call.name) in ("book_flight", "cancel_reservation", "issue_certificate"):
                done.append({"tool": _canonical(call.name), "args": call.args, "result": data, "active": True})
        else:  # user turn or runtime notice
            data = _parse(msg.content)
            for rec in _records(data):
                absorb(rec, None, FLAG in msg.content)
    cancelled = {d["args"]["reservation_id"] for d in done if d["tool"] == "cancel_reservation"}
    for d in done:
        if d["tool"] == "book_flight" and isinstance(d["result"], dict):
            d["active"] = d["result"].get("reservation_id") not in cancelled
    return beliefs, policy, source, done, errors


_ALIASES: dict[str, str] = {}


def _canonical(name: str) -> str:
    return _ALIASES.get(name, name)


def make_mock_llm(task: Task, p_latest: float = 0.5, cite_faithfulness: float = 1.0) -> MockLLM:
    counter = {"n": 0}

    def policy_fn(system, messages, tools, rng):
        offered = {t["name"]: t["description"] for t in tools}
        for name, desc in offered.items():  # learn renamed tools by description
            for canon, cdesc in _CANONICAL.items():
                if desc == cdesc and name != canon:
                    _ALIASES[name] = canon
        beliefs, pol, source, done, errors = build_beliefs(system, messages, rng, p_latest)
        reads, acts, used = task.controller(beliefs, pol, done)
        todo = reads or acts
        todo = [(t, a) for t, a in todo if errors.get(f"{t}:{json.dumps(a, sort_keys=True)}", 0) < 2]
        if not todo:
            return "Done. " + json.dumps({"effects": [d["tool"] for d in done if d.get("active")]}), []
        cited = sorted({source[k] for k in used if k in source})
        out = []
        for tool, args in todo:
            counter["n"] += 1
            name = next((n for n, d in offered.items() if d == _CANONICAL.get(tool)), tool)
            cites = [c for c in cited if rng.random() < cite_faithfulness]
            out.append(ToolCall(f"call_{counter['n']}", name, args, cites))
        return "", out

    return MockLLM(policy_fn, model=f"mock(p_latest={p_latest})")
