"""Launch and supervise a local inference server (SGLang, vLLM, or a fake for tests).

A Server owns one subprocess in its own process group. ``start`` walks a
ladder of progressively more conservative settings (smaller batch, FP8 KV
cache, eager mode, shorter context) until the server comes up healthy, which
handles out-of-memory starts on a 12 GB laptop GPU. ``restart`` reuses the
settings that last worked.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class ModelSpec:
    key: str  # short name used in run logs, e.g. "qwen3.5-4b"
    repo: str  # Hugging Face repo id
    revision: str  # pinned commit
    family: str  # "qwen3.5" (hybrid attention, qwen3_coder tool format) or "qwen3"
    note: str = ""


# Candidates per role, tried in order (first that downloads and starts wins).
MODELS: dict[str, list[ModelSpec]] = {
    "agent-small": [
        ModelSpec("qwen3.5-4b", "Qwen/Qwen3.5-4B", "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a", "qwen3.5", "BF16"),
        ModelSpec("qwen3.5-4b-fp8", "RedHatAI/Qwen3.5-4B-FP8-dynamic", "397b7ba47a99b3221ebfc0cfc5a279118cb733ad",
                  "qwen3.5", "FP8 fallback if BF16 does not fit"),
        ModelSpec("qwen3.5-2b", "Qwen/Qwen3.5-2B", "15852e8c16360a2fea060d615a32b45270f8a8fc", "qwen3.5",
                  "last resort"),
    ],
    "agent-large": [
        ModelSpec("qwen3.5-9b-gptq4", "mssfj/Qwen3.5-9B-GPTQ-INT4", "d44718f79ab5dd3e46ce546d25168bb7ac6a175e",
                  "qwen3.5", "4-bit GPTQ, smallest 9B checkpoint (7.7 GB)"),
        ModelSpec("qwen3.5-9b-autoround4", "Intel/Qwen3.5-9B-int4-AutoRound",
                  "29688b8959bebb6d019ddd8f174a5b4bfd670456", "qwen3.5", "4-bit AutoRound"),
        ModelSpec("qwen3.5-9b-nvfp4", "AxionML/Qwen3.5-9B-NVFP4", "97aef92393f126bf649f310cd40861be8dad3279",
                  "qwen3.5", "Blackwell-native FP4"),
    ],
    "runtime-check": [
        ModelSpec("qwen3-4b", "Qwen/Qwen3-4B", "1cfa9a7208912126459214e8b04321603b3df60c", "qwen3",
                  "softmax attention, like the systems-family Qwen3-14B"),
    ],
}

TOOL_PARSERS = {  # candidates per (runtime, family); the selection probe keeps the first that works
    ("vllm", "qwen3.5"): ["qwen3_coder", "hermes"],
    ("vllm", "qwen3"): ["hermes"],
    ("sglang", "qwen3.5"): ["qwen3_coder", "qwen25"],
    ("sglang", "qwen3"): ["qwen25", "qwen"],
    ("fake", "qwen3.5"): ["fake"],
    ("fake", "qwen3"): ["fake"],
}


@dataclass
class Settings:
    max_len: int = 32768
    mem_util: float = 0.88
    max_seqs: int = 8
    kv_fp8: bool = False
    eager: bool = False


LADDER = [
    # FP8 KV cache is deliberately absent: it makes FlashInfer JIT-compile kernels at startup, which
    # fails on this machine (pip nvcc vs bundled CUDA headers). Memory is saved by lowering
    # concurrency and context instead. Qwen3.5's per-request linear-attention state is large, so
    # concurrency is the main lever.
    Settings(32768, 0.90, 4, False, False),
    Settings(24576, 0.92, 4, False, False),
    Settings(16384, 0.92, 4, False, False),
    Settings(16384, 0.92, 2, False, True),
]


def venv_python(runtime: str) -> str:
    if runtime == "fake":
        return sys.executable
    return str(REPO / f".venv-{runtime}" / "bin" / "python")


def cuda_env(runtime: str, env: dict) -> dict:
    """Point CUDA_HOME at the CUDA toolkit that ships inside the runtime's pip wheels.

    This laptop has the NVIDIA driver but no system CUDA toolkit. SGLang imports deep_gemm
    at startup, which asserts that CUDA_HOME exists, and JIT kernels need nvcc. The
    nvidia-*-cu13 wheels that torch pulls in include nvcc, so the toolkit is used from there.
    """
    if runtime == "fake":
        return env
    venv_bin = Path(venv_python(runtime)).parent
    env["PATH"] = f"{venv_bin}{os.pathsep}{env.get('PATH', '')}"  # ninja (JIT kernel builds) lives here
    if env.get("CUDA_HOME"):
        return env
    lib = venv_bin.parent / "lib"
    for cand in sorted(lib.glob("python3.*/site-packages/nvidia/cu1*")):
        if (cand / "bin" / "nvcc").exists():
            link_unversioned_libs(cand / "lib")
            env["CUDA_HOME"] = str(cand)
            env["PATH"] = f"{cand / 'bin'}{os.pathsep}{env.get('PATH', '')}"
            for var in ("LD_LIBRARY_PATH", "LIBRARY_PATH"):  # runtime loader and JIT link step
                env[var] = f"{cand / 'lib'}{os.pathsep}{env.get(var, '')}"
            break
    return env


def link_unversioned_libs(lib: Path) -> None:
    """pip's CUDA wheels ship libcudart.so.13 but not libcudart.so, so a JIT build's ``-lcudart``
    fails to link. Add the unversioned symlinks a system toolkit would have."""
    for so in lib.glob("lib*.so.*"):
        name = so.name.split(".so.")[0] + ".so"
        link = lib / name
        if not link.exists() and ".alt." not in so.name and "builtins" not in so.name:
            try:
                link.symlink_to(so.name)
            except OSError:
                pass


def build_command(runtime: str, model_path: str, port: int, s: Settings, parser: str) -> tuple[list[str], dict]:
    env = cuda_env(runtime, dict(os.environ))
    py = venv_python(runtime)
    if runtime == "vllm":
        env["VLLM_SERVER_DEV_MODE"] = "1"  # enables /reset_prefix_cache for the cache-correctness probe
        cmd = [str(Path(py).parent / "vllm"), "serve", model_path, "--served-model-name", "agent", "--host", "127.0.0.1", "--port", str(port),
               "--max-model-len", str(s.max_len), "--gpu-memory-utilization", str(s.mem_util),
               "--max-num-seqs", str(s.max_seqs), "--enable-prefix-caching", "--seed", "0",
               "--enable-auto-tool-choice", "--tool-call-parser", parser, "--reasoning-parser", "qwen3",
               "--enable-prompt-tokens-details", "--language-model-only"]
        if s.kv_fp8:
            cmd += ["--kv-cache-dtype", "fp8"]
        if s.eager:
            cmd += ["--enforce-eager"]
    elif runtime == "sglang":
        cmd = [py, "-m", "sglang.launch_server", "--model-path", model_path, "--served-model-name", "agent",
               "--host", "127.0.0.1", "--port", str(port), "--context-length", str(s.max_len),
               "--mem-fraction-static", str(round(s.mem_util - 0.06, 2)), "--max-running-requests", str(s.max_seqs),
               "--tool-call-parser", parser, "--reasoning-parser", "qwen3", "--enable-cache-report",
               "--random-seed", "0"]  # --language-model-only is rejected for Qwen3.5 in SGLang 0.5.21
        if s.kv_fp8:
            cmd += ["--kv-cache-dtype", "fp8_e5m2"]
        if s.eager:
            cmd += ["--disable-cuda-graph"]
    elif runtime == "fake":
        cmd = [py, "-m", "serving.fake_server", "--port", str(port), "--model-path", model_path]
    else:
        raise ValueError(runtime)
    return cmd, env


def http_get(url: str, timeout: float = 5.0) -> int:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0


def http_post(url: str, payload: dict | None = None, timeout: float = 30.0) -> int:
    req = urllib.request.Request(url, data=json.dumps(payload or {}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0


def _proc_start(pid: int) -> str | None:
    """Kernel start time of ``pid`` (clock ticks since boot), or None if it is gone."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    return stat.rsplit(")", 1)[1].split()[19]  # field 22; comm may contain spaces


def write_pid_file(pid_file: Path, pid: int) -> None:
    """Record ``pid`` with its start time so a reused PID is never mistaken for our server."""
    pid_file.write_text(f"{pid} {_proc_start(pid) or ''}".strip())


def _is_our_server(pid: int, start: str | None) -> bool:
    try:
        if os.getpgid(pid) != pid:  # servers are launched as their own group leader
            return False
    except ProcessLookupError:
        return False
    if start is not None:
        return _proc_start(pid) == start
    # Legacy pid file (PID only): require the command line to point into this repo.
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return False
    return str(REPO) in cmdline


def kill_stale(pid_file: Path) -> bool:
    """Kill a server left behind by a previous, hard-killed orchestrator (its own process group).

    Returns True only if such a server was still running and was signalled."""
    try:
        fields = pid_file.read_text().split()
        pid, start = int(fields[0]), (fields[1] if len(fields) > 1 else None)
    except (OSError, ValueError, IndexError):
        return False
    pid_file.unlink(missing_ok=True)
    if not _is_our_server(pid, start):
        return False
    try:
        os.killpg(pid, signal.SIGTERM)
        for _ in range(60):
            time.sleep(1)
            os.killpg(pid, 0)
            if _is_zombie(pid):  # exited, just not reaped yet
                break
        else:
            os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    return True


def _is_zombie(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True


def port_free(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def gpu_used_mib() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return int(out.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


@dataclass
class Server:
    runtime: str
    model: ModelSpec
    model_path: str
    log_dir: Path
    port: int = 30000
    parser: str = ""
    settings: Settings | None = None
    proc: subprocess.Popen | None = field(default=None, repr=False)
    starts: int = 0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def describe(self) -> dict:
        return {"runtime": self.runtime, "model": asdict(self.model), "parser": self.parser,
                "settings": asdict(self.settings) if self.settings else None, "starts": self.starts}

    def healthy(self) -> bool:
        return self.proc is not None and self.proc.poll() is None and \
            http_get(f"http://127.0.0.1:{self.port}/v1/models") == 200

    def _launch(self, s: Settings, timeout: float) -> bool:
        cmd, env = build_command(self.runtime, self.model_path, self.port, s, self.parser)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.starts += 1
        stamp = time.strftime("%H%M%S")
        logf = open(self.log_dir / f"server_{self.runtime}_{self.model.key}_{self.parser}_{stamp}_{self.starts:02d}.log", "w")
        logf.write("$ " + " ".join(cmd) + "\n")
        logf.flush()
        self.proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=str(REPO),
                                     start_new_session=True)
        write_pid_file(self.log_dir / "server.pid", self.proc.pid)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                return False
            if http_get(f"http://127.0.0.1:{self.port}/v1/models") == 200:
                self.settings = s
                return True
            time.sleep(3)
        return False

    def start(self, timeout: float = 900.0, ladder: list[Settings] | None = None) -> bool:
        """Try each rung until one comes up healthy. Startup includes CUDA-graph capture and can take minutes."""
        for s in ([self.settings] if self.settings else []) + list(ladder or LADDER):
            self.stop()
            if self._launch(s, timeout):
                return True
            self.stop()
        return False

    def restart(self, timeout: float = 900.0) -> bool:
        return self.start(timeout)

    def stop(self) -> None:
        if self.proc is None:
            return
        if self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=60)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                    self.proc.wait(timeout=30)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    pass
        self.proc = None
        self._wait_gpu_released()

    @staticmethod
    def _wait_gpu_released(limit_mib: int = 2500, timeout: float = 90.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            used = gpu_used_mib()
            if used is None or used < limit_mib:
                return
            time.sleep(3)

    def flush_cache(self) -> bool:
        root = f"http://127.0.0.1:{self.port}"
        if self.runtime == "sglang":
            return http_post(root + "/flush_cache") in (200, 204)
        if self.runtime == "vllm":
            return http_post(root + "/reset_prefix_cache") in (200, 204)
        return http_post(root + "/flush_cache") in (200, 204)
