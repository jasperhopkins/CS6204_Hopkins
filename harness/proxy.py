"""Resource proxy: version-stamps every read and performs detection (docs/PLAN.md §3.5).

Detection is one comparison: the version recorded when a span was built vs the
resource's current version. What varies is *when* the comparison runs (C6,
handled by harness.detection) and *how precisely* it compares (C7, here):

- ``resource``:  any change to the resource (native version or whole-resource hash)
- ``field``:     only changes to fields that were actually returned to the agent
- ``predicate``: field-level changes that a task-declared semantic predicate says
                 matter (oracle upper bound, following [2609.29522])
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from envs.base import Environment, ToolOutput
from harness.versioning import ResourceVersion, fingerprint, flatten_paths

PRECISIONS = ("resource", "field", "predicate")

# predicate(key, recorded_version, current_value) -> True if the change matters to the task
Predicate = Callable[[str, ResourceVersion, Any], bool]


@dataclass
class StaleReport:
    stale: dict[str, set[str]] = field(default_factory=dict)  # key -> changed field paths ({"*"} = whole resource)
    peeks: int = 0  # source re-fetches spent on detection

    def __bool__(self) -> bool:
        return bool(self.stale)

    @property
    def keys(self) -> set[str]:
        return set(self.stale)


class ResourceProxy:
    def __init__(self, env: Environment) -> None:
        self.env = env
        self._next_obs = 1
        self.read_log: list[tuple[str, ResourceVersion]] = []  # (obs_id, version) in read order
        self.notifications: set[str] = set()  # keys pushed by the source (push trigger)
        self.total_peeks = 0
        # Versions observed right after the agent's own writes. A read is compared
        # against these instead, so an agent never invalidates itself.
        self.acknowledged: dict[str, ResourceVersion] = {}

    # ----- reads -----
    def stamp(self, reads, logical_time: int) -> list[ResourceVersion]:
        return [
            ResourceVersion.of(r.key, r.value, native=r.native, logical_time=logical_time, projection=r.projection)
            for r in reads
        ]

    def call(self, name: str, args: dict[str, Any]) -> tuple[str, ToolOutput, list[ResourceVersion]]:
        out = self.env.call(name, args)
        obs_id = self.new_obs_id()
        versions = self.stamp(out.reads, self.env.step)
        self.read_log.extend((obs_id, v) for v in versions)
        self.acknowledge(out.writes)
        return obs_id, out, versions

    def acknowledge(self, keys) -> None:
        for key in keys:
            cur = self.env.peek(key)
            if cur is None:
                self.acknowledged.pop(key, None)
            else:
                self.acknowledged[key] = ResourceVersion.of(key, cur[0], native=cur[1], logical_time=self.env.step)

    def new_obs_id(self) -> str:
        self._next_obs += 1
        return f"obs{self._next_obs - 1}"

    # ----- push channel -----
    def notify(self, keys: set[str]) -> None:
        """Called by a source (or mutation injector) when it changes; push trigger only."""
        self.notifications |= keys

    def drain_notifications(self) -> set[str]:
        keys, self.notifications = self.notifications, set()
        return keys

    # ----- detection -----
    def check(
        self,
        read_set: list[ResourceVersion],
        precision: str = "resource",
        predicate: Predicate | None = None,
        only_keys: set[str] | None = None,
    ) -> StaleReport:
        if precision not in PRECISIONS:
            raise ValueError(f"unknown precision {precision!r}")
        report = StaleReport()
        seen: dict[str, tuple[Any, str | None] | None] = {}
        for v in read_set:
            if only_keys is not None and v.key not in only_keys:
                continue
            if v.key not in seen:
                seen[v.key] = self.env.peek(v.key)
                report.peeks += 1
            cur = seen[v.key]
            ack = self.acknowledged.get(v.key)
            if ack is not None and ack.logical_time >= v.logical_time:
                # The agent itself wrote this resource after reading it, so its own write is the
                # reference, compared over the write's paths (the read's paths may no longer exist,
                # e.g. a 9-line file the agent replaced with 1 line).
                changed = self._compare(ack, cur, precision, only_paths=set(ack.field_hashes))
            else:
                changed = self._compare(v, cur, precision, only_paths=set(v.field_hashes))
            if changed and precision == "predicate":
                if predicate is None:
                    raise ValueError("precision='predicate' needs a task predicate")
                if not predicate(v.key, v, None if cur is None else cur[0]):
                    changed = set()
            if changed:
                report.stale.setdefault(v.key, set()).update(changed)
        self.total_peeks += report.peeks
        return report

    @staticmethod
    def _compare(ref: ResourceVersion, cur: tuple[Any, str | None] | None, precision: str,
                 only_paths: set[str]) -> set[str]:
        if cur is None:
            return {"*"}  # deleted
        value, native = cur
        if precision == "resource":
            now = native or fingerprint(value)
            return {"*"} if now != ref.resource_hash else set()
        current_fields = flatten_paths(value)
        changed = {p for p in only_paths
                   if p not in current_fields or fingerprint(current_fields[p]) != ref.field_hashes.get(p)}
        # Text (a policy, a file) is always read whole, so lines added since the read are part of what changed.
        # JSON reads may be projections (search results), where a path absent from the read was never shown,
        # so added JSON paths are not counted. (Before 2026-11-17 added lines were missed too: an appended
        # policy rule was never detected at field precision.)
        if any(p.startswith("$#L") for p in only_paths):
            changed |= {p for p in current_fields if p.startswith("$#L") and p not in only_paths}
        return changed
