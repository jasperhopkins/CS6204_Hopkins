"""The agent's context window as an explicit, editable object.

Each tool-result message carries an observation id and the read-set
(ResourceVersions) it was built from, so repair strategies can find, replace,
flag or truncate the spans that depend on a stale resource.

Thinking blocks are deliberately not stored or resent. R2/R3/R5/R6 edit earlier
turns, and current Claude models bind thinking blocks to an unedited history
("preserved thinking"), so resending them would make edited arms invalid or
rejected. Dropping them in every arm keeps the comparison paired.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any

from harness.versioning import ResourceVersion


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]
    cited_obs: list[str] = field(default_factory=list)  # model-declared dependencies (C8)
    cited_present: bool = False  # whether the model filled the relied_on field at all
    error: str | None = None  # set when the model emitted an unparseable or invalid call


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant" | "tool"
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    obs_id: str | None = None
    read_set: list[ResourceVersion] = field(default_factory=list)
    step: int = 0
    meta: dict[str, Any] = field(default_factory=dict)  # e.g. {"repair": "R3", "llm_call": 7}


def estimate_tokens(text: str) -> int:
    """Rough count (~4 chars/token). Real runs use provider usage fields instead."""
    return max(1, len(text) // 4)


@dataclass
class Context:
    messages: list[Message] = field(default_factory=list)

    def add(self, msg: Message) -> Message:
        self.messages.append(msg)
        return msg

    def clone(self) -> "Context":
        return Context(messages=copy.deepcopy(self.messages))

    def tokens(self) -> int:
        total = 0
        for m in self.messages:
            total += estimate_tokens(m.content)
            for tc in m.tool_calls:
                total += estimate_tokens(json.dumps(tc.args))
        return total

    def observations(self) -> list[Message]:
        return [m for m in self.messages if m.obs_id is not None]

    def find_obs(self, obs_id: str) -> int | None:
        return next((i for i, m in enumerate(self.messages) if m.obs_id == obs_id), None)

    def obs_reading(self, keys: set[str]) -> list[Message]:
        return [m for m in self.observations() if any(v.key in keys for v in m.read_set)]

    def truncate(self, n: int) -> list[Message]:
        """Keep the first ``n`` messages; return the removed suffix."""
        removed = self.messages[n:]
        self.messages = self.messages[:n]
        return removed

    def assistant_index_for_obs(self, obs_idx: int) -> int:
        """Index of the assistant message whose tool call produced the observation at ``obs_idx``."""
        call_id = self.messages[obs_idx].tool_call_id
        for i in range(obs_idx - 1, -1, -1):
            if any(tc.id == call_id for tc in self.messages[i].tool_calls):
                return i
        return obs_idx
