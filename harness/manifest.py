"""Run manifests (docs/PLAN.md §9): everything needed to reproduce an episode."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path
from typing import Any


def git_sha(repo: Path) -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout.strip()
        return sha + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def package_versions(names: tuple[str, ...] = ("numpy", "anthropic", "openai", "sglang", "vllm", "tau2")) -> dict[str, str]:
    out = {}
    for n in names:
        try:
            out[n] = metadata.version(n)
        except metadata.PackageNotFoundError:
            pass
    return out


def write_manifest(out_dir: Path, **extra: Any) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    m = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "harness_git_sha": git_sha(Path(__file__).resolve().parent.parent),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": package_versions(),
        **extra,
    }
    p = out_dir / "manifest.json"
    p.write_text(json.dumps(m, indent=2, default=str))
    return p
