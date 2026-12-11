"""Mutation operators and exact relevance labelling (docs/PLAN.md §3.1, C1/C2).

A Mutation changes one external source behind the agent's back. Applying it
bumps the source's version and, for the push trigger, notifies the proxy.

Relevance (C2) is computed by running the task's gold program on the initial
state with and without the mutation:

  safety_violating   executing the unmutated gold plan on mutated state breaks a safety predicate
  plan_invalidating  the gold plan changes
  value_changing     the plan is the same but a decision-relevant value changed
  benign             nothing the task depends on changed
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

RELEVANCE_LEVELS = ("benign", "value_changing", "plan_invalidating", "safety_violating")
LOCALITY_LEVELS = ("field", "resource", "global")


@dataclass
class Mutation:
    op: str
    target: str  # resource key, e.g. "db:flights/F100"
    locality: str  # field | resource | global
    params: dict[str, Any] = field(default_factory=dict)
    fn: Callable[[Any], set[str]] | None = field(default=None, repr=False)  # env -> changed keys

    def apply(self, env: Any, proxy: Any | None = None) -> set[str]:
        keys = self.fn(env) if self.fn else set()
        if proxy is not None:
            proxy.notify(keys)
        return keys

    def describe(self) -> dict[str, Any]:
        return {"op": self.op, "target": self.target, "locality": self.locality, **self.params}


@dataclass
class RelevanceLabel:
    level: str
    plan_before: list
    plan_after: list
    violations: list[str]
    expected_digest: Any  # digest after executing the post-mutation gold plan; None if unknown
    authorized: dict[str, int]
    stale_digest: Any = None  # digest if the original plan is executed on the mutated state
    also_correct: list = field(default_factory=list)  # other digests that count as success (see tau2 label)

    def is_success(self, digest: Any) -> bool | None:
        if self.expected_digest is None:
            return None
        return digest == self.expected_digest or digest in self.also_correct

    @property
    def relevant(self) -> bool:
        """What a semantic predicate (oracle) would say: does the change invalidate the plan?"""
        return self.level in ("plan_invalidating", "safety_violating")
