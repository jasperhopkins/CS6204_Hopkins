"""Environment interface the harness drives (docs/PLAN.md §3.1, §3.5).

An adapter (toy airline, τ²-bench, coding repo, ARE) exposes:
- tools with a declared kind, reversibility and the resource keys a call may read
  (the latter is the *tool-declared* dependency source, C8);
- ``call`` returning the tool output plus the resources it read;
- ``peek`` to fetch a resource's current state without side effects (this is the
  one comparison detection performs, docs/PLAN.md §3.5);
- ``snapshot`` / ``restore`` for counterfactual replay (§3.6);
- ``compensate`` for Rewind/Fork undo of recorded effects.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any, Callable

from harness.ledger import READ_ONLY, Effect, EffectLedger


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema for the arguments
    reversibility: str = READ_ONLY
    declared_reads: Callable[[dict[str, Any]], list[str]] | None = None  # tool-declared deps

    def to_schema(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "input_schema": self.parameters}


@dataclass
class ReadRecord:
    """One resource as observed by one tool call."""

    key: str
    value: Any  # whole resource (for the resource-level hash)
    projection: Any = None  # the fields actually returned to the agent
    native: str | None = None  # ETag / row version when the source has one


@dataclass
class ToolOutput:
    content: Any  # JSON-serialisable result shown to the agent
    reads: list[ReadRecord] = field(default_factory=list)
    effect: Effect | None = None
    error: str | None = None
    writes: list[str] = field(default_factory=list)  # keys this call itself changed (not staleness)


class Environment(abc.ABC):
    """Base class. Subclasses own their state; the ledger is shared with the harness."""

    def __init__(self) -> None:
        self.ledger = EffectLedger()
        self.step = 0
        self.branch = "main"

    # ----- tools -----
    @abc.abstractmethod
    def tools(self) -> list[ToolSpec]: ...

    def tool(self, name: str) -> ToolSpec | None:
        return next((t for t in self.tools() if t.name == name), None)

    def former_tool(self, name: str) -> ToolSpec | None:
        """The spec of a tool that a registry change renamed away from ``name`` (``tool_aliases``: new name ->
        old name), under its old name; None if ``name`` was never renamed. The agent's cached tool list keeps
        the old name until a repair refreshes it, so a call under the old name is still the agent's attempt at
        that tool: whether it writes must come from here, not from the current registry (2026-12-04)."""
        for new, old in getattr(self, "tool_aliases", {}).items():
            if old == name and new != name:
                spec = self.tool(new)
                if spec is not None:
                    return ToolSpec(name, spec.description, spec.parameters, spec.reversibility, spec.declared_reads)
        return None

    @abc.abstractmethod
    def call(self, name: str, args: dict[str, Any]) -> ToolOutput: ...

    # ----- context sources outside tool calls -----
    @abc.abstractmethod
    def system_prompt(self) -> tuple[str, list[ReadRecord]]:
        """The policy / system-prompt text and the resources it was built from."""

    # ----- detection -----
    @abc.abstractmethod
    def peek(self, key: str) -> tuple[Any, str | None] | None:
        """Current (value, native_version) of a resource, or None if it no longer exists."""

    # ----- replay -----
    @abc.abstractmethod
    def snapshot(self) -> Any: ...

    @abc.abstractmethod
    def restore(self, snap: Any) -> None: ...

    # ----- undo -----
    def compensate(self, effect: Effect) -> bool:
        """Undo one effect. Default: not supported, so the effect stays live."""
        return False

    # ----- grading -----
    @abc.abstractmethod
    def state_digest(self) -> Any:
        """A comparable summary of task-relevant final state, used by graders."""
