"""Minimal coding environment for the local pilot's E1 probe (docs/PLAN.md §9A.3, block L2).

The workspace is an in-memory file tree, materialised to a temporary
directory only when tests run, so snapshots are cheap dict copies. Tools:
``list_files``, ``read_file``, ``write_file``, ``run_tests``. Tests are plain
Python scripts run in a subprocess with a timeout.

Five small bug-fix tasks are generated here. They exist to measure E1 token
profiles and exercise file-level detection and repair on a real model.
They are not MettleBench / SWE-bench (the main study's E1 source).

Mutations are external edits: an upstream rename of a helper the agent has
read (plan-invalidating, with known answer "tests pass"), and a whitespace
reformat of a file the agent has read (benign).
"""

from __future__ import annotations

import copy
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from envs.base import Environment, ReadRecord, ToolOutput, ToolSpec
from envs.mutations import Mutation, RelevanceLabel
from harness.ledger import COMPENSABLE, READ_ONLY, Effect


@dataclass
class CodingTask:
    task_id: str
    instruction: str
    files: dict[str, str]
    test_file: str


def _task(i: int, name: str, helper: str, buggy: str, fixed_hint: str, test: str) -> CodingTask:
    files = {
        "pkg/__init__.py": "",
        "pkg/util.py": helper,
        f"pkg/{name}.py": buggy,
        f"tests/test_{name}.py": test,
    }
    return CodingTask(f"C{i}_{name}", f"The tests in tests/test_{name}.py fail. Fix pkg/{name}.py so they pass. "
                      f"{fixed_hint} Use the tools; run the tests before finishing.", files, f"tests/test_{name}.py")


_HELPER = '''def clamp(x, lo, hi):
    """Clamp x into [lo, hi]."""
    return max(lo, min(hi, x))


def normalize(s):
    """Lower-case and strip a string."""
    return s.strip().lower()
'''

_HEADER = "import sys, os\nsys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n"

TASKS = {t.task_id: t for t in [
    _task(1, "scores", _HELPER,
          "from pkg.util import clamp\n\n\ndef bounded_average(xs):\n    return clamp(sum(xs) / len(xs), 0, 10)\n",
          "Empty input should return 0.",
          _HEADER + "from pkg.scores import bounded_average\nassert bounded_average([4, 6]) == 5\n"
          "assert bounded_average([]) == 0\nassert bounded_average([50]) == 10\nprint('ok')\n"),
    _task(2, "tags", _HELPER,
          "from pkg.util import normalize\n\n\ndef unique_tags(tags):\n    return [normalize(t) for t in tags]\n",
          "Duplicates (after normalisation) must be removed, keeping first-seen order.",
          _HEADER + "from pkg.tags import unique_tags\nassert unique_tags([' A', 'a', 'B']) == ['a', 'b']\n"
          "assert unique_tags([]) == []\nprint('ok')\n"),
    _task(3, "grid", _HELPER,
          "from pkg.util import clamp\n\n\ndef cell(i, n):\n    return clamp(i, 0, n)\n",
          "Indices must be clamped to the last valid index n-1.",
          _HEADER + "from pkg.grid import cell\nassert cell(5, 3) == 2\nassert cell(-1, 3) == 0\nassert cell(1, 3) == 1\nprint('ok')\n"),
    _task(4, "names", _HELPER,
          "from pkg.util import normalize\n\n\ndef same_name(a, b):\n    return a == b\n",
          "Names compare equal ignoring case and surrounding whitespace.",
          _HEADER + "from pkg.names import same_name\nassert same_name(' Ada', 'ada')\nassert not same_name('Ada', 'Bo')\nprint('ok')\n"),
    _task(5, "pct", _HELPER,
          "from pkg.util import clamp\n\n\ndef percent(part, whole):\n    return part / whole * 100\n",
          "Return a percentage clamped to [0, 100]; a zero whole returns 0.",
          _HEADER + "from pkg.pct import percent\nassert percent(1, 2) == 50\nassert percent(3, 2) == 100\n"
          "assert percent(1, 0) == 0\nprint('ok')\n"),
]}


class CodingEnv(Environment):
    def __init__(self, task: CodingTask) -> None:
        super().__init__()
        self.task = task
        self.files: dict[str, str] = dict(task.files)
        self._next_effect = 1
        self.pre_images: dict[str, dict[str, str | None]] = {}

    def tools(self) -> list[ToolSpec]:
        obj = lambda **p: {"type": "object", "properties": {k: {"type": "string"} for k in p},
                           "required": list(p), "additionalProperties": False}
        return [
            ToolSpec("list_files", "List all files in the repository.", {"type": "object", "properties": {}},
                     READ_ONLY, lambda a: []),
            ToolSpec("read_file", "Read a file.", obj(path=1), READ_ONLY, lambda a: [f"file:{a.get('path')}"]),
            ToolSpec("write_file", "Overwrite a file with new content.", obj(path=1, content=1), COMPENSABLE,
                     lambda a: [f"file:{a.get('path')}"] + [f"file:{p}" for p in self.files if p.startswith("pkg/")]),
            ToolSpec("run_tests", "Run the task's tests; returns stdout/stderr and exit code.",
                     {"type": "object", "properties": {}}, READ_ONLY,
                     lambda a: [f"file:{p}" for p in self.files]),
        ]

    def call(self, name: str, args: dict[str, Any]) -> ToolOutput:
        if name == "list_files":
            return ToolOutput(sorted(self.files))
        if name == "read_file":
            p = args.get("path", "")
            if p not in self.files:
                return ToolOutput(None, error=f"no such file: {p}")
            return ToolOutput({"path": p, "content": self.files[p]},
                              [ReadRecord(f"file:{p}", self.files[p], self.files[p])])
        if name == "write_file":
            p, content = args.get("path", ""), args.get("content", "")
            e = Effect(f"e{self._next_effect}", "write_file", {"path": p}, COMPENSABLE, None, self.step,
                       self.branch, writes=[f"file:{p}"])
            self._next_effect += 1
            self.pre_images[e.effect_id] = {p: self.files.get(p)}
            self.files[p] = content
            self.ledger.record(e)
            return ToolOutput({"written": p}, effect=e, writes=[f"file:{p}"])
        if name == "run_tests":
            code, out = self.run_tests()
            return ToolOutput({"exit_code": code, "output": out[-3000:]},
                              [ReadRecord(f"file:{p}", c, None) for p, c in self.files.items() if p.endswith(".py")])
        return ToolOutput(None, error=f"unknown tool {name!r}")

    def run_tests(self, timeout: float = 30.0) -> tuple[int, str]:
        with tempfile.TemporaryDirectory(prefix="agos_code_") as d:
            for p, c in self.files.items():
                f = Path(d) / p
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(c)
            try:
                r = subprocess.run([sys.executable, "-I", str(Path(d) / self.task.test_file)], cwd=d,
                                   capture_output=True, text=True, timeout=timeout)
                return r.returncode, r.stdout + r.stderr
            except subprocess.TimeoutExpired:
                return 124, "timeout"

    def compensate(self, effect: Effect) -> bool:
        for p, old in self.pre_images.get(effect.effect_id, {}).items():
            if old is None:
                self.files.pop(p, None)
            else:
                self.files[p] = old
        return self.ledger.mark_compensated(effect.effect_id)

    def system_prompt(self) -> tuple[str, list[ReadRecord]]:
        return ("You are a careful software engineer working in a small Python repository. Use the tools to "
                "inspect files, edit them, and run the tests. When the tests pass, reply with a one-line "
                "summary and no tool call."), []

    def peek(self, key: str):
        p = key.split(":", 1)[1]
        return (self.files[p], None) if p in self.files else None

    def snapshot(self) -> Any:
        return copy.deepcopy(vars(self))

    def restore(self, snap: Any) -> None:
        self.__dict__.update(copy.deepcopy(snap))

    def state_digest(self) -> Any:
        return self.run_tests()[0] == 0


def helper_renamed(task: CodingTask) -> Mutation:
    """Upstream renames a helper in pkg/util.py and updates its existing callers. The agent's view of
    util.py is now stale, and code it writes against the old name breaks."""
    helper = "clamp" if "clamp" in task.files[[p for p in task.files if p.startswith("pkg/") and
                                                p not in ("pkg/util.py", "pkg/__init__.py")][0]] else "normalize"
    new = {"clamp": "clip", "normalize": "canonical"}[helper]

    def fn(env: CodingEnv):
        env.files["pkg/util.py"] = env.files["pkg/util.py"].replace(f"def {helper}(", f"def {new}(")
        for p in list(env.files):
            if p.startswith("pkg/") and p != "pkg/util.py":
                env.files[p] = env.files[p].replace(helper, new)
        return {f"file:{p}" for p in env.files if p.startswith("pkg/")}
    return Mutation("helper_renamed", "file:pkg/util.py", "resource", {"old": helper, "new": new}, fn)


def util_reformatted(task: CodingTask) -> Mutation:
    def fn(env: CodingEnv):
        env.files["pkg/util.py"] = env.files["pkg/util.py"].replace("\n\n\n", "\n\n\n# formatted by linter\n")
        return {"file:pkg/util.py"}
    return Mutation("util_reformatted", "file:pkg/util.py", "resource", {}, fn)


def label(task: CodingTask, mutation: Mutation) -> RelevanceLabel:
    level = "plan_invalidating" if mutation.op == "helper_renamed" else "benign"
    return RelevanceLabel(level, [], [], [], True, {})
