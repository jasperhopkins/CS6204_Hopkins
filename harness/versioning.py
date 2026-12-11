"""Resource versions and the version store (docs/PLAN.md §3.5).

Every read through the resource proxy produces a ResourceVersion. A version
carries a resource-level fingerprint plus a field-level fingerprint for every
leaf the read returned, so the same recorded read can be checked at either
precision level (C7) without re-recording.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def fingerprint(value: Any) -> str:
    """Short, stable content hash. Strings are hashed as-is, everything else as canonical JSON."""
    data = value if isinstance(value, str) else canonical_json(value)
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def flatten_paths(value: Any, prefix: str = "$") -> dict[str, Any]:
    """Map each JSON leaf to a JSONPath-like key, e.g. ``$.flights[0].price``.

    Plain text (files) is split into ``$#L<n>`` line keys so line-range locality
    (E1) uses the same machinery as JSON fields (E2).
    """
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            out.update(flatten_paths(v, f"{prefix}.{k}"))
        return out or {prefix: {}}
    if isinstance(value, list):
        out = {}
        for i, v in enumerate(value):
            out.update(flatten_paths(v, f"{prefix}[{i}]"))
        return out or {prefix: []}
    if isinstance(value, str) and "\n" in value:
        return {f"{prefix}#L{i + 1}": line for i, line in enumerate(value.split("\n"))}
    return {prefix: value}


@dataclass(frozen=True)
class ResourceVersion:
    """Version of one resource as observed by one read.

    ``native`` holds an ETag / DB version column when the source provides one;
    otherwise ``resource_hash`` is the fingerprint of the returned content.
    """

    key: str  # e.g. "db:flights/HAT001", "file:src/app.py", "registry:tools", "policy:main"
    resource_hash: str
    field_hashes: dict[str, str] = field(default_factory=dict, hash=False, compare=False)
    native: str | None = None
    logical_time: int = 0

    @classmethod
    def of(
        cls,
        key: str,
        value: Any,
        native: str | None = None,
        logical_time: int = 0,
        projection: Any = None,
    ) -> "ResourceVersion":
        """``value`` is the whole resource; ``projection`` is the part the read returned.

        The resource hash covers the whole resource (or uses the native version);
        field hashes cover only the projection, because only those fields reached
        the agent's context.
        """
        shown = value if projection is None else projection
        return cls(
            key=key,
            resource_hash=native or fingerprint(value),
            field_hashes={p: fingerprint(v) for p, v in flatten_paths(shown).items()},
            native=native,
            logical_time=logical_time,
        )

    def changed_fields(self, other: "ResourceVersion") -> set[str]:
        """Field paths whose hash differs (added and removed paths count as changed)."""
        paths = set(self.field_hashes) | set(other.field_hashes)
        return {p for p in paths if self.field_hashes.get(p) != other.field_hashes.get(p)}


class VersionStore:
    """Current version of every resource the environment exposes.

    The environment calls ``bump`` whenever it (or a mutation injector) writes a
    resource; the proxy compares recorded read versions against ``current``.
    """

    def __init__(self) -> None:
        self._current: dict[str, ResourceVersion] = {}
        self.clock = 0

    def bump(self, key: str, value: Any, native: str | None = None) -> ResourceVersion:
        self.clock += 1
        v = ResourceVersion.of(key, value, native=native, logical_time=self.clock)
        self._current[key] = v
        return v

    def delete(self, key: str) -> None:
        self.clock += 1
        self._current[key] = ResourceVersion(key=key, resource_hash="<deleted>", logical_time=self.clock)

    def current(self, key: str) -> ResourceVersion | None:
        return self._current.get(key)

    def snapshot(self) -> dict[str, ResourceVersion]:
        return dict(self._current)

    def restore(self, snap: dict[str, ResourceVersion], clock: int | None = None) -> None:
        self._current = dict(snap)
        if clock is not None:
            self.clock = clock
