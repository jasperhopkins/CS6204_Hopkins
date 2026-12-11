"""Overnight local pilot (docs/PLAN.md §9A): one command, resumable, fault tolerant.

Run it through scripts/run_local_pilot.sh, which creates the harness venv, keeps
the laptop awake and logs to a file. Stages, in order:

  preflight   GPU, disk, network, tools
  setup       install SGLang and vLLM into their own venvs (failures just drop that runtime)
  download    fetch pinned model checkpoints (retried)
  select      try each runtime x tool-parser on the small agent model; keep the best by
              prefix-cache correctness, then tool-call validity, then throughput
  l3          prefix-cache correctness on the softmax-attention model (Qwen3-4B)
  l0          smoke: toy + τ² tasks, all 11 actions, small agent model
  fidelity_small / fidelity_large   replay fidelity at temperature 0
  l1_small / l1_large               τ² behavioral pilot (6 core actions, 2 seeds)
  l1x_large   extension on the 9B's L1 recordings: R2/R4d/R8, C6 triggers and C7 precisions (l1x_cells)
  l2_small    coding probe (E1 token profile); retired 2026-10-23, no longer scheduled
  summarize   §9A.4 gates, token profile, cost model re-run -> report.md

Fault tolerance:
- Every stage is idempotent and marked done in pilot_state.json; re-running with the same
  --run-dir resumes where it stopped. Completed arms are skipped by key; baseline
  recordings are pickled so a resumed run reuses the same prefixes (pairing is preserved).
- Transient HTTP errors are retried inside the client. If the server dies, one thread
  restarts it (with a settings ladder for out-of-memory starts) and the arm is retried.
- A failing arm is recorded with its traceback and the stage continues. A failing stage
  is recorded and the next stage runs. Only preflight/setup/select failures abort.
- A wall-clock budget (--hours) stops launching new arms when time runs out, so
  summarize always runs.

Costs nothing: local GPU only. Paid endpoints are never configured (AGOS_ALLOW_SPEND unset).
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import io
import json
import logging
import os
import pickle
import shutil
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.environ.setdefault("AGOS_ALLOW_LOCAL", "1")  # localhost endpoints only; AGOS_ALLOW_SPEND stays unset

from envs import coding_env  # noqa: E402
from envs.toy_airline import mutations as toy_mut  # noqa: E402
from envs.toy_airline.env import ToyAirlineEnv  # noqa: E402
from envs.toy_airline.tasks import TASKS as TOY_TASKS  # noqa: E402
from harness.actions import DetectionConfig  # noqa: E402
from harness.agent import Agent  # noqa: E402
from harness.llm import APIHalted, BadRequest, ContextOverflow, OpenAICompatClient, Progress, ServerUnavailable  # noqa: E402
from harness.manifest import write_manifest  # noqa: E402
from harness.metrics import measure  # noqa: E402
from harness.replay import Recording, branch, injection_step, record  # noqa: E402
from serving.runtimes import MODELS, TOOL_PARSERS, ModelSpec, Server, gpu_used_mib, kill_stale, port_free  # noqa: E402

try:
    from envs import tau2_adapter as t2
    HAVE_TAU2 = t2.HAVE_TAU2
except ImportError:  # pragma: no cover
    HAVE_TAU2 = False

ALL_ACTIONS = ("R0", "R2", "R2u", "R3", "R4", "R4d", "R5", "R6", "R7", "R8")
CORE_ACTIONS = ("R0", "R3", "R4", "R5", "R6", "R7")
# l2_small (the coding probe) is no longer scheduled: the coding environment was dropped from the study
# on 2026-10-23. Its stage method is kept so older run directories still summarise.
STAGES = ("preflight", "setup", "download", "select", "l3", "l0", "fidelity_small", "l1_small",
          "l1_large", "fidelity_large", "l1x_large", "l1r_large", "l1xr_large", "summarize")
CRITICAL = {"preflight", "setup", "download", "select"}
RUNTIME_SPECS = {"sglang": os.environ.get("AGOS_SGLANG_SPEC", "sglang==0.5.21"),
                 "vllm": os.environ.get("AGOS_VLLM_SPEC", "vllm==0.31.0")}
CUDA_TOOLCHAIN = ["nvidia-cuda-nvcc==13.4.92", "nvidia-cuda-crt==13.4.92", "nvidia-cuda-runtime==13.4.92",
                  "nvidia-nvvm==13.4.92"]
# τ² tasks for L0/L1: tasks whose gold plan writes, so committed timing is feasible (sorted ids)
L1_CONFIGS = [("benign", "pending"), ("benign", "committed"), ("invalid", "pending"), ("invalid", "committed")]
L0_CONFIGS = [("benign", "pending"), ("invalid", "pending")]
# Default detection settings for L1 (C6 trigger, C7 precision); C8 is always "tool".
DEFAULT_DETECTION = ("checkpoint_tool", "field")


def l1x_cells() -> list[tuple[str, str, str, str, str]]:
    """Extension of L1 (2026-10-24), branched from the L1 recordings: (kind, timing, action, trigger, precision).
    - silent update, escalation and diff-only append (R2, R8, R4d) in all four situations, default detection;
    - C7: whole-record and oracle-predicate checks for R3/R5 on the pending situations (RQ2: effort spent on
      harmless changes);
    - C6: push and lazy (checkpoint_commit) triggers for R3/R5 in all four situations."""
    trig, prec = DEFAULT_DETECTION
    cells = [(k, t, a, trig, prec) for k, t in L1_CONFIGS for a in ("R2", "R4d", "R8")]
    cells += [(k, "pending", a, trig, p) for k in ("benign", "invalid") for a in ("R3", "R5")
              for p in ("resource", "predicate")]
    cells += [(k, t, a, tr, prec) for k, t in L1_CONFIGS for a in ("R3", "R5") for tr in ("push", "checkpoint_commit")]
    return cells


def l1xr_cells() -> list[tuple[str, str, str, str, str]]:
    """Extension on the L1r recordings (2026-12-04): the L1x cells (block l1x) on every solved 9B recording
    that L1r branches, so findings 6 (lazy checking) and 8 (the notice) rest on ~13 recordings instead of 4;
    then silent update, diff-only append and escalation (R2, R4d, R8) on the breaking one-field change
    (card reissue, G/H), last so a run cut short still has the L1x cells."""
    trig, prec = DEFAULT_DETECTION
    return l1x_cells() + [("invalid_field", t, a, trig, prec) for t in ("pending", "committed")
                          for a in ("R2", "R4d", "R8")]


# L1r (2026-11-13): relevance x locality. L1 confounds them (harmless = one field, breaking = global), so
# add the two missing corners: a harmless global change (an irrelevant policy rule) and a breaking
# one-field change (a saved card reissued under a new id). New situations first, so a run cut short
# still has them; then the L1 situations on the extra recordings.
# 2026-11-24: plus the one-field changes injected just before the first write ("pending_late", where the
# global changes are always injected), so pending situations compare localities at the same depth.
# Their labels are the pending ones (the change still precedes the whole plan).
L1R_CONFIGS = [("benign_global", "pending"), ("benign_global", "committed"),
               ("invalid_field", "pending"), ("invalid_field", "committed")] + L1_CONFIGS + [
               ("benign", "pending_late"), ("invalid_field", "pending_late")]
# Rows carry the label version; analysis.fix_auth rescores only rows from before the 2026-11-17 fix.
LABELS_VERSION = "2026-11-24"  # 2026-11-24: undo after a card reissue fixed; undo-and-redo accepted


def select_solved(recs: dict, specs: list[dict], per_task: int) -> tuple[dict, dict]:
    """Keep up to ``per_task`` recordings per task that solved it unperturbed, lowest seeds first
    (deterministic, so a resumed run picks the same ones). Returns (kept recordings, screen summary)."""
    kept, screen = {}, {}
    for s in specs:
        tid = s["task_id"]
        seeds = sorted(seed for (t, seed) in recs if t == tid)
        solved = [seed for seed in seeds if recs[(tid, seed)].final.env.state_digest() == s.get("gold_digest")]
        screen[tid] = {"recorded": seeds, "solved": solved, "kept": solved[:per_task]}
        for seed in solved[:per_task]:
            kept[(tid, seed)] = recs[(tid, seed)]
    return kept, screen


class StageFailed(RuntimeError):
    pass


class OutOfTime(RuntimeError):
    pass


def atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class Pilot:
    # Subclasses (experiments/arc_run.py) override these to run on a hosted API instead of a local server.
    stages: tuple[str, ...] = STAGES
    critical: set[str] = CRITICAL
    kind = "local-pilot"
    rerun_done_stages = False  # True: re-enter finished stages so errored arms and recordings are retried

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.run_dir = Path(args.run_dir).resolve()
        for sub in ("logs", "results", "recordings"):
            (self.run_dir / sub).mkdir(parents=True, exist_ok=True)
        self.state_path = self.run_dir / "pilot_state.json"
        self.state: dict[str, Any] = json.loads(self.state_path.read_text()) if self.state_path.exists() else {
            "stages": {}, "models": {}, "selection": None, "runtimes": {}, "probes": {}}
        self.deadline = time.time() + args.hours * 3600
        self.lock = threading.Lock()
        self.server_lock = threading.Lock()
        self.server: Server | None = None
        self.restarts = 0
        self.progress = Progress()
        self.watchdog_events: list[str] = []
        threading.Thread(target=self._watchdog, daemon=True).start()
        self.log = logging.getLogger("pilot")
        self.log.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        for h in (logging.FileHandler(self.run_dir / "logs" / "pilot.log"), logging.StreamHandler(sys.stdout)):
            h.setFormatter(fmt)
            self.log.addHandler(h)
        if kill_stale(self.run_dir / "logs" / "server.pid"):
            self.log.warning("killed a server left over from an interrupted run")
        if not port_free(args.port):
            for p in range(args.port + 1, args.port + 50):
                if port_free(p):
                    self.log.warning("port %d busy; using %d", args.port, p)
                    args.port = p
                    break

    # ------------------------------------------------------------------ watchdog
    def _watchdog(self) -> None:
        """Kill a hung server so the normal recovery path restarts it.

        Two triggers: (1) requests outstanding with no completion for --hang-seconds (a stuck
        engine); (2) a suspend/resume, seen as wall-clock time jumping ahead of monotonic time.
        After a laptop suspend the NVIDIA driver can come back with a dead GPU firmware
        heartbeat and the engine freezes (observed here on 2026-10-19), so restart proactively.
        """
        wall, mono = time.time(), time.monotonic()
        while True:
            time.sleep(15)
            w, m = time.time(), time.monotonic()
            suspended = (w - wall) - (m - mono) > 60
            wall, mono = w, m
            srv = self.server
            if srv is None or srv.proc is None or srv.proc.poll() is not None:
                continue
            reason = None
            if suspended:
                reason = "system suspend/resume detected"
            elif self.progress.stalled(self.args.hang_seconds):
                reason = f"no completed request for {self.args.hang_seconds:.0f}s with requests in flight"
            if reason:
                self.log.warning("watchdog: %s; killing server so it restarts", reason)
                self.watchdog_events.append(f"{time.strftime('%H:%M:%S')} {reason}")
                with contextlib.suppress(Exception):
                    srv.stop()

    # ------------------------------------------------------------------ bookkeeping
    def save(self) -> None:
        with self.lock:
            atomic_write(self.state_path, json.dumps(self.state, indent=2, default=str).encode())

    def time_left(self) -> float:
        return self.deadline - time.time()

    def write_row(self, block: str, row: dict) -> None:
        line = json.dumps(row, default=str) + "\n"
        with self.lock, open(self.run_dir / "results" / f"{block}.jsonl", "a+") as f:
            # A hard crash can leave a torn last line with no newline; start a fresh line so this row
            # is not glued onto it and lost too (the torn fragment is skipped when reading).
            if f.tell() > 0:
                f.seek(f.tell() - 1)
                if f.read(1) != "\n":
                    f.write("\n")
            f.write(line)
            f.flush()
            os.fsync(f.fileno())

    def save_transcript(self, block: str, key: str, st) -> None:
        """Compact per-arm transcript (messages, events, ledger) for debugging and later analysis."""
        import gzip
        import hashlib

        d = self.run_dir / "transcripts" / block
        d.mkdir(parents=True, exist_ok=True)
        doc = {"key": key, "system_tail": st.system[-500:], "events": st.events,
               "messages": [{"role": m.role, "content": m.content[:4000], "obs": m.obs_id, "step": m.step,
                             "meta": {k: v for k, v in m.meta.items() if k not in ("llm_call", "llm_calls")},
                             "calls": [{"name": c.name, "args": c.args, "cited": c.cited_obs, "error": c.error}
                                       for c in m.tool_calls]} for m in st.ctx.messages],
               "ledger": [vars(e) for e in st.env.ledger.effects]}
        name = hashlib.sha1(key.encode()).hexdigest()[:16] + ".json.gz"
        atomic_write(d / name, gzip.compress(json.dumps(doc, default=str).encode()))

    def done_keys(self, block: str) -> set[str]:
        p = self.run_dir / "results" / f"{block}.jsonl"
        if not p.exists():
            return set()
        keys = set()
        for line in p.read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue  # a torn last line from a hard crash
            if r.get("status") in ("ok", "infeasible_timing", "context_overflow"):
                keys.add(r["key"])  # errored arms are retried on resume
        return keys

    # ------------------------------------------------------------------ main loop
    def run(self) -> int:
        write_manifest(self.run_dir, kind=self.kind, args=vars(self.args), stages=list(self.stages))
        # --only also sets the order, so the most valuable stage can go first when time is short
        stages = self.args.only.split(",") if self.args.only else list(self.stages)
        unknown = [s for s in stages if s not in self.stages]
        if unknown:
            raise SystemExit(f"unknown stages in --only: {unknown}")
        for stage in stages:
            if (self.state["stages"].get(stage, {}).get("status") == "done" and stage != "summarize"
                    and not self.rerun_done_stages):
                self.log.info("stage %s already done; skipping", stage)
                continue
            if self.halted() and stage != "summarize":
                self.state["stages"][stage] = {"status": "skipped_api_halted", "reason": self.halted()}
                self.save()
                continue
            if self.time_left() <= 0 and stage != "summarize":
                self.state["stages"][stage] = {"status": "skipped_out_of_time"}
                self.save()
                continue
            self.log.info("=== stage %s (%.1f h left)", stage, self.time_left() / 3600)
            t0 = time.time()
            try:
                info = getattr(self, f"stage_{stage}")() or {}
                self.state["stages"][stage] = {"status": "done", "seconds": round(time.time() - t0), **info}
            except OutOfTime:
                self.state["stages"][stage] = {"status": "partial_out_of_time", "seconds": round(time.time() - t0)}
            except Exception as e:  # noqa: BLE001 - record and continue
                self.log.error("stage %s failed: %s\n%s", stage, e, traceback.format_exc())
                self.state["stages"][stage] = {"status": "failed", "error": f"{type(e).__name__}: {e}"[:2000]}
                self.save()
                if stage in self.critical:
                    self.log.error("critical stage failed; writing summary and stopping")
                    self.stop_server()
                    with contextlib.suppress(Exception):
                        self.stage_summarize()
                    return 3 if self.halted() else 2
            self.save()
        self.stop_server()
        if self.halted():
            self.log.error("requests were stopped by the circuit breaker: %s", self.halted())
            return 3
        return 0

    def halted(self) -> str | None:
        """Reason all API requests were stopped (hosted-API runs only); None while requests may be sent."""
        return None

    # ------------------------------------------------------------------ stages
    def stage_preflight(self) -> dict:
        info: dict[str, Any] = {"python": sys.version.split()[0], "tau2": HAVE_TAU2}
        if not HAVE_TAU2:
            raise StageFailed("τ²-bench is not importable in this venv; run scripts/run_local_pilot.sh")
        if self.args.runtime_order != "fake":
            smi = shutil.which("nvidia-smi")
            if not smi:
                raise StageFailed("nvidia-smi not found")
            q = subprocess.run([smi, "--query-gpu=name,memory.total,memory.used,driver_version",
                                "--format=csv,noheader"], capture_output=True, text=True, timeout=20).stdout.strip()
            info["gpu"] = q
            used = gpu_used_mib() or 0
            if used > 2500:
                self.log.warning("GPU already has %d MiB in use by other processes; close them for best results", used)
            if not shutil.which("uv"):
                raise StageFailed("uv not found (needed to build runtime venvs)")
            inh = subprocess.run(["systemd-inhibit", "--list", "--no-pager"], capture_output=True, text=True,
                                 timeout=20).stdout if shutil.which("systemd-inhibit") else ""
            info["sleep_inhibitor"] = "agos-local-pilot" in inh
            if not info["sleep_inhibitor"]:
                self.log.warning("NO SLEEP INHIBITOR: closing the lid or idling will suspend the laptop and freeze "
                                 "the GPU. Start the pilot with scripts/run_local_pilot.sh (it holds one).")
            on_ac = [Path(p).read_text().strip() == "1" for p in
                     map(str, Path("/sys/class/power_supply").glob("*/online"))]
            info["on_ac_power"] = any(on_ac) if on_ac else None
            if on_ac and not any(on_ac) and not self.args.allow_battery:
                # Observed 2026-10-19: on battery the GPU drops to 180 MHz (P8, power cap) and
                # generation falls from ~45 to ~1.5 tok/s; an overnight run would crawl, then die.
                raise StageFailed("laptop is on battery: plug in AC power (or pass --allow-battery)")
        for path in (REPO, Path.home()):
            free = shutil.disk_usage(path).free / 1e9
            info[f"disk_free_gb:{path}"] = round(free, 1)
            if free < self.args.min_disk_gb:
                raise StageFailed(f"only {free:.0f} GB free at {path}; need {self.args.min_disk_gb}")
        return info

    def _runtimes(self) -> list[str]:
        return [r.strip() for r in self.args.runtime_order.split(",") if r.strip()]

    def stage_setup(self) -> dict:
        out = {}
        for rt in self._runtimes():
            if rt == "fake":
                self.state["runtimes"][rt] = {"ok": True}
                continue
            venv = REPO / f".venv-{rt}"
            py = venv / "bin" / "python"
            ok, err = False, ""
            for attempt in range(3):
                try:
                    if not py.exists():
                        subprocess.run(["uv", "venv", "-q", "-p", "3.12", str(venv)], check=True, timeout=600)
                    # JIT kernel builds (FlashInfer, SGLang) on sm_120 need ninja and a self-consistent
                    # CUDA toolchain. The runtimes pull nvcc 13.4 next to torch's 13.0 runtime headers
                    # (FlashInfer rejects the mix), and CUDA 13.0 headers clash with this distro's glibc
                    # (rsqrt), so install nvcc and runtime headers together at 13.4 (ABI-compatible
                    # with torch's cu130 build; verified on this machine 2026-10-19).
                    subprocess.run(["uv", "pip", "install", "-q", "-p", str(py), RUNTIME_SPECS[rt], "ninja"],
                                   check=True, timeout=3600, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    # Separate --no-deps step: torch pins cuda-toolkit==13.0.3, so resolving these together fails.
                    subprocess.run(["uv", "pip", "install", "-q", "-p", str(py), "--no-deps", *CUDA_TOOLCHAIN],
                                   check=True, timeout=1800, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    probe = subprocess.run([str(py), "-c", f"import {rt}, torch; print({rt}.__version__, "
                                            "torch.__version__, torch.cuda.is_available(), "
                                            "torch.cuda.get_device_capability() if torch.cuda.is_available() else None)"],
                                           capture_output=True, text=True, timeout=600)
                    if probe.returncode != 0:
                        raise RuntimeError(probe.stderr[-1500:])
                    ok, err = "True" in probe.stdout, probe.stdout.strip()
                    if ok:
                        break
                except Exception as e:  # noqa: BLE001
                    err = f"{type(e).__name__}: {getattr(e, 'output', b'') or e}"[-1500:]
                    time.sleep(10)
            self.state["runtimes"][rt] = {"ok": ok, "detail": err}
            out[rt] = ok
            self.log.info("runtime %s: %s %s", rt, "OK" if ok else "UNAVAILABLE", err[:300])
        self.save()
        if not any(v["ok"] for v in self.state["runtimes"].values()):
            raise StageFailed("no inference runtime could be installed")
        return out

    def _download(self, spec: ModelSpec) -> str | None:
        if self.args.runtime_order == "fake":
            return f"fake://{spec.key}"
        from huggingface_hub import snapshot_download

        for attempt in range(4):
            try:
                return snapshot_download(spec.repo, revision=spec.revision, max_workers=8,
                                         allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.jinja",
                                                         "*.tiktoken", "merges.txt", "vocab*"])
            except Exception as e:  # noqa: BLE001
                self.log.warning("download %s failed (attempt %d): %s", spec.repo, attempt + 1, e)
                time.sleep(30 * (attempt + 1))
        return None

    def stage_download(self) -> dict:
        got = {}
        roles = ["agent-small", "runtime-check"] + (["agent-large"] if not self.args.skip_large else [])
        for role in roles:
            paths = {}
            for spec in MODELS[role][: self.args.model_candidates]:
                path = self._download(spec)
                if path:
                    paths[spec.key] = path
                    if role != "agent-large" or len(paths) >= 2:
                        break  # one candidate is enough; keep a spare for the 9B, which is likeliest to OOM
            self.state["models"][role] = paths
            got[role] = list(paths)
            self.save()
        if not self.state["models"].get("agent-small"):
            raise StageFailed("could not download any small agent model")
        return got

    # ----- servers -----
    def _client(self, temperature: float, thinking: bool, max_tokens: int, timeout: float = 420.0) -> OpenAICompatClient:
        assert self.server is not None
        srv = self.server
        alive = lambda: srv.proc is not None and srv.proc.poll() is None  # noqa: E731
        return OpenAICompatClient("agent", srv.base_url, temperature=temperature, max_tokens=max_tokens,
                                  timeout=timeout, retries=self.args.http_retries, enable_thinking=thinking,
                                  alive=alive, progress=self.progress)

    def _user_client(self) -> OpenAICompatClient:
        """The τ² user simulator: the agent's own model at temperature 0, thinking off."""
        return self._client(0.0, False, 1024)

    def _agent(self, temperature: float, seed: int, user=None) -> Agent:
        """The agent under test. With thinking on, a turn that stays empty after the nudged retries gets one
        last attempt with thinking off (see EMPTY_TURN_NUDGE)."""
        thinking = not self.args.no_thinking
        fallback = self._client(temperature, False, self.args.max_tokens) if thinking else None
        return Agent(self._client(temperature, thinking, self.args.max_tokens), self.args.max_steps, seed,
                     user=user, fallback=fallback)

    def stop_server(self) -> None:
        if self.server is not None:
            self.server.stop()
            self.server = None

    def start_server(self, runtime: str, spec: ModelSpec, path: str, parser: str) -> bool:
        self.stop_server()
        self.server = Server(runtime, spec, path, self.run_dir / "logs", port=self.args.port, parser=parser)
        ok = self.server.start(timeout=self.args.server_start_timeout)
        if not ok:
            self.server.stop()
            self.server = None
        return ok

    def ensure_model(self, role: str) -> ModelSpec:
        """Serve the first candidate for ``role`` that starts and answers a tool-call probe."""
        from serving.probes import tool_call_probe

        sel = self.state["selection"]
        chosen = self.state.setdefault("chosen", {})
        cands = [s for s in MODELS[role] if s.key in self.state["models"].get(role, {})]
        if role in chosen:
            cands = sorted(cands, key=lambda s: s.key != chosen[role])
        if self.server and self.server.model.key == (cands[0].key if cands else None) and self.server.healthy():
            return self.server.model
        for spec in cands:
            parsers = [sel["parser"]] if spec.family == sel["family"] else TOOL_PARSERS[(sel["runtime"], spec.family)]
            for parser in parsers:
                self.log.info("starting %s on %s (parser %s)", spec.key, sel["runtime"], parser)
                if not self.start_server(sel["runtime"], spec, self.state["models"][role][spec.key], parser):
                    continue
                probe = tool_call_probe(self._client(0.7, False, 1024), include_tau2=HAVE_TAU2)
                self.state["probes"][f"model:{spec.key}:{parser}"] = probe
                if probe["valid_rate"] >= self.args.min_probe_valid:
                    chosen[role] = spec.key
                    self.save()
                    return spec
                self.log.warning("%s with parser %s failed the tool-call probe: %s", spec.key, parser, probe)
        raise StageFailed(f"no candidate for {role} could be served")

    def recover(self, failed_server: Server | None) -> None:
        """Restart the server after a ServerUnavailable. Only one thread restarts; others wait."""
        with self.server_lock:
            if self.server is not failed_server or (self.server and self.server.healthy()):
                return
            self.restarts += 1
            if self.restarts > self.args.max_restarts:
                raise StageFailed("too many server restarts")
            self.log.warning("server unhealthy; restart #%d", self.restarts)
            if self.server is None or not self.server.restart(self.args.server_start_timeout):
                raise StageFailed("server could not be restarted")

    def stage_select(self) -> dict:
        from serving.probes import prefix_cache_probe, throughput_probe, tool_call_probe

        if self.state.get("selection"):
            return {"selection": self.state["selection"]}
        spec = next(s for s in MODELS["agent-small"] if s.key in self.state["models"]["agent-small"])
        path = self.state["models"]["agent-small"][spec.key]
        results = []
        for rt in self._runtimes():
            if not self.state["runtimes"].get(rt, {}).get("ok"):
                continue
            for parser in TOOL_PARSERS[(rt, spec.family)]:
                self.log.info("select: trying %s with parser %s", rt, parser)
                if not self.start_server(rt, spec, path, parser):
                    results.append({"runtime": rt, "parser": parser, "started": False})
                    continue
                r: dict[str, Any] = {"runtime": rt, "parser": parser, "started": True,
                                     "settings": asdict(self.server.settings)}
                try:
                    r["tool"] = tool_call_probe(self._client(0.7, False, 1024), include_tau2=HAVE_TAU2)
                    if r["tool"]["valid_rate"] >= self.args.min_probe_valid:
                        r["prefix"] = prefix_cache_probe(self._client(0.0, False, 64), self.server.flush_cache)
                        r["throughput"] = throughput_probe(self._client(0.7, False, 256))
                except Exception as e:  # noqa: BLE001
                    r["error"] = f"{type(e).__name__}: {e}"[:500]
                results.append(r)
                self.state["probes"][f"select:{rt}:{parser}"] = r
                self.save()
                self.stop_server()
                if r.get("tool", {}).get("valid_rate", 0) >= self.args.min_probe_valid:
                    break  # a working parser for this runtime was found
            if any(x["runtime"] == rt and x.get("prefix", {}).get("pass")
                   and x.get("tool", {}).get("valid_rate", 0) >= self.args.min_probe_valid for x in results):
                break  # this runtime passed everything; don't spend time on the fallback
        ok = [r for r in results if r.get("tool", {}).get("valid_rate", 0) >= self.args.min_probe_valid]
        if not ok:
            raise StageFailed(f"no runtime passed the tool-call probe: {results}")
        best = max(ok, key=lambda r: (bool(r.get("prefix", {}).get("pass")), round(r["tool"]["valid_rate"], 2),
                                      r.get("throughput", {}).get("tokens_per_s", 0)))
        self.state["selection"] = {"runtime": best["runtime"], "parser": best["parser"], "family": spec.family,
                                   "reason": "prefix-cache pass, then tool validity, then throughput"}
        self.save()
        return {"selection": self.state["selection"], "candidates": results}

    def stage_l3(self) -> dict:
        from serving.probes import prefix_cache_probe

        out = {}
        for role in ("runtime-check", "agent-small"):
            if not self.state["models"].get(role):
                continue
            try:
                spec = self.ensure_model(role)
            except StageFailed as e:
                out[role] = {"error": str(e)}
                continue
            out[spec.key] = prefix_cache_probe(self._client(0.0, False, 64), self.server.flush_cache)
            self.state["probes"][f"l3:{spec.key}"] = out[spec.key]
            self.save()
        return {"results": out}

    # ----- blocks of replayed arms -----
    def _block_specs(self, env_kind: str, n_tasks: int) -> list[dict]:
        """Task list plus per-task (benign, invalidating) mutation for an environment."""
        specs = []
        if env_kind == "toy":
            for tid, task in list(TOY_TASKS.items())[:n_tasks]:
                labs = [(m, toy_mut.label(task, m)) for m in toy_mut.OPERATORS[tid]]
                benign = next(((m, l) for m, l in labs if l.level == "benign"), None)
                invalid = next(((m, l) for m, l in labs if l.level in ("plan_invalidating", "safety_violating")), None)
                specs.append({"task_id": tid, "task": task, "benign": benign, "invalid": invalid,
                              "reversibility": "irreversible" if tid == "T3_delay_comp" else "compensable",
                              "gold_digest": toy_mut.unmutated_digest(task)})
        elif env_kind == "tau2":
            # Tasks whose plan writes more than once come first: only they have a plan-breaking change after
            # the first commit, so every situation is then measured on the same tasks.
            tasks = sorted((t for t in t2.get_tasks("base") if t2.write_tools(t)),
                           key=lambda t: (len(t2.write_tools(t)) < 2, int(t.id)))
            for task in tasks[:n_tasks]:
                uid = t2.task_user(task)
                writes = t2.write_tools(task)
                b = t2.user_address_change(uid) if uid else t2.policy_append()
                i = t2.tool_rename(writes[0])
                # After the first write, renaming that tool is only plan-breaking if the plan calls a write
                # tool again; rename the next one it calls. Tasks with a single write get no such situation.
                ic = t2.tool_rename(writes[1]) if len(writes) > 1 else None
                pol = t2.policy_irrelevant_rule()
                spec = {"task_id": f"tau2-{task.id}", "task": task, "benign": (b, t2.label(task, b)),
                        "invalid": (i, t2.label(task, i)),
                        "benign@committed": (b, t2.label(task, b, "committed")),
                        "invalid@committed": (ic, t2.label(task, ic, "committed")) if ic else None,
                        "benign_global": (pol, t2.label(task, pol)),
                        "benign_global@committed": (pol, t2.label(task, pol, "committed")),
                        "reversibility": t2.REVERSIBILITY[writes[0]],
                        "gold_digest": t2.unmutated_digest(task)}
                for timing, key in (("pending", "invalid_field"), ("committed", "invalid_field@committed")):
                    tgt = t2.payment_target(task, timing)  # None: no later write charges a saved card
                    pm = t2.payment_reissue(*tgt) if tgt else None
                    spec[key] = (pm, t2.label(task, pm, timing)) if pm else None
                specs.append(spec)
        elif env_kind == "coding":
            for tid, task in list(coding_env.TASKS.items())[:n_tasks]:
                b, i = coding_env.util_reformatted(task), coding_env.helper_renamed(task)
                specs.append({"task_id": tid, "task": task, "benign": (b, coding_env.label(task, b)),
                              "invalid": (i, coding_env.label(task, i)), "reversibility": "compensable"})
        return specs

    def _new_env_and_state(self, env_kind: str, spec: dict, user_client):
        task = spec["task"]
        if env_kind == "toy":
            env = ToyAirlineEnv()
            return env, task.instruction, None, None
        if env_kind == "coding":
            return coding_env.CodingEnv(task), task.instruction, None, None
        env = t2.Tau2Env(task)
        user = t2.Tau2User(user_client, task)
        return env, None, user, t2.start_state(env, user)

    def _with_recovery(self, fn: Callable[[], Any]) -> Any:
        last = None
        for attempt in range(self.args.arm_retries + 1):
            server = self.server
            try:
                return fn()
            except ServerUnavailable as e:
                last = e
                self.recover(server)
        raise last  # type: ignore[misc]

    def _record(self, block: str, env_kind: str, spec: dict, model_key: str, seed: int, temperature: float,
                user_client) -> Recording:
        path = self.run_dir / "recordings" / f"{block}__{model_key}__{spec['task_id']}__s{seed}.pkl"
        if path.exists():
            try:
                return pickle.loads(path.read_bytes())
            except Exception:  # noqa: BLE001 - a torn file from a crash: re-record
                path.unlink()

        def go():
            env, instruction, user, state = self._new_env_and_state(env_kind, spec, user_client)
            agent = self._agent(temperature, seed, user=user)
            return record(agent, env, instruction or "", spec["task_id"], seed, state=state)

        rec = self._with_recovery(go)
        atomic_write(path, pickle.dumps(rec))
        return rec

    def run_block(self, block: str, env_kind: str, role: str, n_tasks: int, configs: list[tuple[str, str]],
                  actions: tuple[str, ...], seeds: int, temperature: float = 0.7, rec_block: str | None = None,
                  cells: list[tuple[str, str, str, str, str]] | None = None, solved_first: bool = False,
                  solved_per_task: int | None = None, reuse_block: str | None = None) -> dict:
        """Record baselines, then run every arm. ``cells`` (kind, timing, action, trigger, precision) replaces
        configs x actions at default detection; ``rec_block`` reuses another block's recordings (same prefixes,
        so arms stay paired across blocks); ``solved_first`` runs arms from recordings that solved their task
        unperturbed first, so a run cut short still has the arms the analysis keeps.
        ``solved_per_task`` branches only up to that many solved recordings per task (failed recordings get
        no arms; results/screen_<block>_<model>.json lists what was recorded, solved and kept), and runs arms
        in ``cells`` order, situation by situation. ``reuse_block`` skips arms whose identical twin (same
        recording, situation, action and detection) already ran in that block; analysis merges the two."""
        rec_block = rec_block or block
        if cells is None:
            cells = [(k, t, a, *DEFAULT_DETECTION) for k, t in configs for a in actions]
        spec_model = self.ensure_model(role)
        model_key = spec_model.key
        specs = self._block_specs(env_kind, n_tasks)
        done = {k for k in self.done_keys(block) if k.startswith(f"{block}|{model_key}|")}
        reused = set()
        if reuse_block:
            reused = {f"{block}|" + k.split("|", 1)[1] for k in self.done_keys(reuse_block)
                      if k.startswith(f"{reuse_block}|{model_key}|")}
            done |= reused
        user_client = self._user_client() if env_kind == "tau2" else None
        counts = {"ok": 0, "error": 0, "infeasible": 0, "skipped": len(done)}

        # Phase A: baselines (parallel), persisted for resume
        recs: dict[tuple[str, int], Recording] = {}
        jobs = [(s, seed) for s in specs for seed in range(seeds)]
        with ThreadPoolExecutor(self.args.workers) as ex:
            futs = {ex.submit(self._record, rec_block, env_kind, s, model_key, seed, temperature, user_client):
                    (s["task_id"], seed) for s, seed in jobs}
            for f in as_completed(futs):
                k = futs[f]
                try:
                    recs[k] = f.result()
                except Exception as e:  # noqa: BLE001
                    self.log.error("recording %s failed: %s", k, e)
                    self.write_row(block, {"key": f"{block}|{model_key}|{k[0]}|{k[1]}|baseline", "status": "error",
                                           "phase": "baseline", "error": traceback.format_exc()[-3000:]})
                if self.time_left() <= 0:
                    raise OutOfTime()
        screen = None
        if solved_per_task is not None:
            recs, screen = select_solved(recs, specs, solved_per_task)
            atomic_write(self.run_dir / "results" / f"screen_{block}_{model_key}.json",
                         json.dumps(screen, indent=2).encode())
            self.log.info("%s: %d of %d tasks solved at least once; branching %d recordings", block,
                          sum(bool(v["solved"]) for v in screen.values()), len(screen), len(recs))

        # Phase B: arms
        arm_jobs = []
        order: dict[str, int] = {}
        no_situation = 0
        for s in specs:
            for seed in range(seeds):
                rec = recs.get((s["task_id"], seed))
                if rec is None:
                    continue
                for ci, (kind, timing, action, trigger, precision) in enumerate(cells):
                    pair = s.get(f"{kind}@{timing}", s.get(kind))
                    if pair is None:
                        no_situation += 1
                        continue
                    mut, lab = pair
                    k = injection_step(rec, mut, timing)
                    key = f"{block}|{model_key}|{s['task_id']}|{seed}|{kind}-{timing}|{mut.op}|{action}"
                    if (trigger, precision) != DEFAULT_DETECTION:  # default keys unchanged, so old runs resume
                        key += f"|{trigger}|{precision}"
                    if key in done:
                        continue
                    arm_jobs.append((key, s, seed, rec, kind, timing, mut, lab, k, action, trigger, precision))
                    order[key] = ci
        if solved_first:
            arm_jobs.sort(key=lambda j: j[3].final.env.state_digest() != j[1].get("gold_digest"))
        if solved_per_task is not None:  # situation by situation (cells are situation-major, actions inner)
            arm_jobs.sort(key=lambda j: order[j[0]] // max(1, len(actions)))

        def run_arm(job):
            key, s, seed, rec, kind, timing, mut, lab, k, action, trigger, precision = job
            gold = s.get("gold_digest")
            base = {"key": key, "block": block, "env": env_kind, "model": model_key, "task": s["task_id"],
                    "seed": seed, "config_id": f"{kind}-{timing}", "action": action, "mutation": mut.describe(),
                    # did the unperturbed recording solve the task? (None: unknown for this environment)
                    "baseline_success": None if gold is None else rec.final.env.state_digest() == gold,
                    "C1_locality": mut.locality, "C2_relevance": lab.level, "C3_timing": timing,
                    "C4_reversibility": s["reversibility"], "C6_trigger": trigger,
                    "C7_precision": precision, "C8_dep_source": "tool", "C9_compaction": "none",
                    "labels_version": LABELS_VERSION}
            if k is None:
                return {**base, "status": "infeasible_timing"}
            t0 = time.time()

            def go():
                agent = self._agent(temperature, seed)
                if env_kind == "tau2":
                    agent.user = t2.Tau2User(user_client, s["task"])
                cfg = DetectionConfig(trigger=trigger, precision=precision, dep_source="tool",
                                      predicate=lambda *_a, r=lab.relevant: r)
                return branch(agent, rec, k, mut, action, cfg)

            try:
                st, co, pc = self._with_recovery(go)
            except ContextOverflow as e:
                return {**base, "status": "context_overflow", "error": str(e)[:500], "seconds": time.time() - t0}
            m = measure(st, k, pc, lab, None, co.detections)
            self.save_transcript(block, key, st)
            return {**base, "status": "ok", "inject_step": k, "seconds": round(time.time() - t0, 1),
                    **m.row(), **{f"n_{a}": b for a, b in st.stats.items()},
                    "user_input_tokens": st.user_usage.total_input, "user_output_tokens": st.user_usage.output_tokens,
                    "repair_loops": sum(1 for e in st.events if e["kind"] == "repair_loop"),
                    "final_digest": str(st.env.state_digest())[:64]}

        self.log.info("%s: %d recordings, %d arms to run (%d already done, %d of them in %s); %d recording-situation "
                      "pairs have no suitable change", block, len(recs), len(arm_jobs), len(done), len(reused),
                      reuse_block, no_situation)
        if screen is not None:
            counts["screen"] = {t: v["kept"] for t, v in screen.items()}
        with ThreadPoolExecutor(self.args.workers) as ex:
            futs = {}
            it = iter(arm_jobs)
            for job in it:  # bounded submission so the deadline is honoured promptly
                futs[ex.submit(run_arm, job)] = job
                if len(futs) >= self.args.workers * 2:
                    break
            while futs:
                for f in as_completed(list(futs)):
                    job = futs.pop(f)
                    try:
                        row = f.result()
                        counts[{"ok": "ok", "infeasible_timing": "infeasible"}.get(row["status"], "error")] += 1
                    except (StageFailed, OutOfTime, APIHalted):
                        raise
                    except Exception as e:  # noqa: BLE001
                        row = {"key": job[0], "status": "error", "error": f"{type(e).__name__}: {e}",
                               "trace": traceback.format_exc()[-3000:]}
                        counts["error"] += 1
                    self.write_row(block, row)
                    if self.time_left() > 0:
                        nxt = next(it, None)
                        if nxt is not None:
                            futs[ex.submit(run_arm, nxt)] = nxt
                    break
            if self.time_left() <= 0 and next(it, None) is not None:
                raise OutOfTime()
        return {"model": model_key, **counts}

    def stage_l0(self) -> dict:
        out = {"toy": self.run_block("l0_toy", "toy", "agent-small", 3, L0_CONFIGS, ALL_ACTIONS, 1)}
        out["tau2"] = self.run_block("l0_tau2", "tau2", "agent-small", self.args.l0_tau2_tasks, L0_CONFIGS,
                                     ALL_ACTIONS, 1)
        return out

    def stage_l1_small(self) -> dict:
        # solved_first: arms on recordings that solved their task (the only ones analysed) run first
        return self.run_block("l1", "tau2", "agent-small", self.args.l1_tasks, L1_CONFIGS, CORE_ACTIONS,
                              self.args.l1_seeds, solved_first=True)

    def stage_l1_large(self) -> dict:
        if self.args.skip_large or not self.state["models"].get("agent-large"):
            return {"skipped": True}
        return self.run_block("l1", "tau2", "agent-large", self.args.l1_tasks, L1_CONFIGS, CORE_ACTIONS,
                              self.args.l1_large_seeds)

    def stage_l1x_large(self) -> dict:
        if self.args.skip_large or not self.state["models"].get("agent-large"):
            return {"skipped": True}
        return self.run_block("l1x", "tau2", "agent-large", self.args.l1_tasks, [], (), self.args.l1_large_seeds,
                              rec_block="l1", cells=l1x_cells(), solved_first=True)

    def stage_l1r_large(self) -> dict:
        """Screen the 9B on the multi-write tasks (several recordings each, reusing L1's seed 0), then branch
        only solved recordings into the relevance x locality situations."""
        if self.args.skip_large or not self.state["models"].get("agent-large"):
            return {"skipped": True}
        cells = [(k, t, a, *DEFAULT_DETECTION) for k, t in L1R_CONFIGS for a in CORE_ACTIONS]
        return self.run_block("l1r", "tau2", "agent-large", self.args.l1r_tasks, [], CORE_ACTIONS,
                              self.args.l1r_seeds, rec_block="l1", cells=cells,
                              solved_per_task=self.args.l1r_per_task, reuse_block="l1")

    def stage_l1xr_large(self) -> dict:
        """The extension cells (l1xr_cells) on the recordings L1r branches (same screen: up to two solved per
        task). Rows go to block l1x; arms already run there (the four solved L1 recordings) are skipped."""
        if self.args.skip_large or not self.state["models"].get("agent-large"):
            return {"skipped": True}
        return self.run_block("l1x", "tau2", "agent-large", self.args.l1r_tasks, [], (), self.args.l1r_seeds,
                              rec_block="l1", cells=l1xr_cells(), solved_per_task=self.args.l1r_per_task)

    def stage_l2_small(self) -> dict:
        return self.run_block("l2", "coding", "agent-small", 5, L0_CONFIGS, CORE_ACTIONS, 1)

    def _fidelity(self, role: str) -> dict:
        """Resume from recorded checkpoints at temperature 0 and compare the next action."""
        spec = self.ensure_model(role)
        specs = self._block_specs("tau2", self.args.fidelity_tasks)
        user_client = self._user_client()
        matches = total = 0
        details = []
        for s in specs:
            rec = self._record("fidelity", "tau2", s, spec.key, 0, 0.0, user_client)
            client = self._client(0.0, not self.args.no_thinking, self.args.max_tokens)
            for k in range(1, min(len(rec.checkpoints) - 1, 1 + self.args.fidelity_steps)):
                before, after = rec.checkpoints[k], rec.checkpoints[k + 1]
                n = len(before.ctx.messages)
                if len(after.ctx.messages) <= n or after.ctx.messages[n].role != "assistant":
                    continue
                want = after.ctx.messages[n]
                got = self._with_recovery(lambda: client.complete(before.system, before.ctx.messages,
                                                                   before.tool_schemas, seed=0))
                sig = lambda calls: [(c.name, json.dumps(c.args, sort_keys=True)) for c in calls]
                same = sig(got.tool_calls) == sig(want.tool_calls) and (bool(got.tool_calls) or not want.tool_calls)
                matches += int(same)
                total += 1
                if not same and len(details) < 10:
                    details.append({"task": s["task_id"], "step": k, "recorded": sig(want.tool_calls) or want.content[:120],
                                    "resumed": sig(got.tool_calls) or got.text[:120]})
            if self.time_left() <= 0:
                raise OutOfTime()
        res = {"model": spec.key, "compared": total, "matched": matches,
               "rate": matches / total if total else None, "mismatches": details}
        self.state["probes"][f"fidelity:{spec.key}"] = res
        return res

    def stage_fidelity_small(self) -> dict:
        return self._fidelity("agent-small")

    def stage_fidelity_large(self) -> dict:
        if self.args.skip_large or not self.state["models"].get("agent-large"):
            return {"skipped": True}
        return self._fidelity("agent-large")

    # ----- summary -----
    def _rows(self, block: str) -> list[dict]:
        p = self.run_dir / "results" / f"{block}.jsonl"
        rows = []
        if p.exists():
            for line in p.read_text().splitlines():
                with contextlib.suppress(ValueError):
                    rows.append(json.loads(line))
        return rows

    def _integrity(self) -> dict:
        """Replay each τ² baseline's live effects on a fresh DB; the hash must equal the recorded final DB."""
        checked = ok = 0
        for p in sorted((self.run_dir / "recordings").glob("l1__*.pkl"))[:20]:
            with contextlib.suppress(Exception):
                rec = pickle.loads(p.read_bytes())
                env = rec.final.env
                fresh = t2.Tau2Env(env.task)
                for e in env.ledger.live():
                    fresh.call(e.tool, {k: v for k, v in e.args.items()})
                checked += 1
                ok += int(fresh.state_digest() == env.state_digest())
        return {"checked": checked, "matched": ok}

    def stage_summarize(self) -> dict:
        from experiments import cost_model

        rows = {b: self._rows(b) for b in ("l0_toy", "l0_tau2", "l1", "l1x", "l1r", "l2")}
        tau2_ok = [r for b in ("l0_tau2", "l1", "l1x", "l1r") for r in rows[b] if r.get("status") == "ok"]
        all_ok = [r for b in rows for r in rows[b] if r.get("status") == "ok"]
        all_rows = [r for b in rows for r in rows[b] if "status" in r and r.get("phase") != "baseline"]
        calls = sum(r.get("n_tool_calls", 0) for r in all_ok)
        invalid = sum(r.get("n_invalid_calls", 0) for r in all_ok)
        cited = sum(r.get("n_cited_present", 0) for r in all_ok)
        errors = sum(1 for r in all_rows if r.get("status") == "error")
        loops = sum(1 for r in all_ok if r.get("repair_loops"))
        fid = [v for k, v in self.state["probes"].items() if k.startswith("fidelity:")]
        prefix = {k: v for k, v in self.state["probes"].items() if k.startswith(("l3:", "select:"))}
        prefix_pass = [v.get("pass") if "pass" in v else v.get("prefix", {}).get("pass") for v in prefix.values()]
        prefix_pass = [p for p in prefix_pass if p is not None]

        def mean(xs):
            xs = list(xs)
            return sum(xs) / len(xs) if xs else None

        profile = {}
        for env_name, block_rows in (("E2", tau2_ok), ("E1", [r for r in rows["l2"] if r.get("status") == "ok"])):
            if block_rows:
                profile[env_name] = {
                    "input": round(mean(r["input_tokens"] + r["cached_input_tokens"] + r["wasted_input_tokens"]
                                        for r in block_rows)),
                    "output": round(mean(r["output_tokens"] + r["wasted_output_tokens"] for r in block_rows)),
                    "cached_share": round(mean(r["cached_input_tokens"] / max(1, r["input_tokens"] + r["cached_input_tokens"])
                                               for r in block_rows), 3),
                    "n_arms": len(block_rows)}
        (self.run_dir / "token_profile.json").write_text(json.dumps(
            {k: {"input": v["input"], "output": v["output"]} for k, v in profile.items() if k == "E2"}, indent=2))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            args = ["--profile", str(self.run_dir / "token_profile.json")] if "E2" in profile else []
            cost_model.main(args)
        integrity = self._integrity() if HAVE_TAU2 else {}
        gates = {
            "tool_call_parsing": {"value": invalid / calls if calls else None, "pass": bool(calls) and invalid / calls < 0.02,
                                  "rule": "< 2% invalid tool calls"},
            "relied_on_filled": {"value": cited / calls if calls else None, "pass": bool(calls) and cited / calls >= 0.8,
                                 "rule": ">= 80% of tool calls fill relied_on"},
            "replay_fidelity": {"value": mean(f["rate"] for f in fid if f.get("rate") is not None),
                                "pass": bool(fid) and all((f.get("rate") or 0) >= 0.9 for f in fid),
                                "rule": ">= 90% next-action match at temperature 0"},
            # None (N/A): no probe ran, e.g. a hosted API with no cache-flush endpoint
            "prefix_cache": {"value": prefix_pass, "pass": (bool(prefix_pass) and all(prefix_pass)) if prefix
                             else None,
                             "rule": "identical greedy output with/without cache hit, no NaN"},
            "token_profiles": {"value": profile, "pass": "E2" in profile, "rule": "measured and fed to cost model"},
            "harness_integrity": {"value": {"arm_errors": errors, "arms": len(all_rows), "arms_with_repair_loops": loops,
                                            **integrity},
                                  "pass": bool(all_rows) and errors / len(all_rows) < 0.02 and loops == 0
                                  and integrity.get("checked", 0) > 0 and integrity["matched"] == integrity["checked"],
                                  "rule": "< 2% arm errors; no repair loops; ledger replay reproduces the DB"},
        }
        report = self._report(gates, buf.getvalue(), rows)
        (self.run_dir / "report.md").write_text(report)
        (self.run_dir / "gates.json").write_text(json.dumps(gates, indent=2, default=str))
        self.log.info("summary written to %s", self.run_dir / "report.md")
        return {"gates_passed": sum(bool(g["pass"]) for g in gates.values()),
                "gates": sum(g["pass"] is not None for g in gates.values())}

    def _report(self, gates: dict, cost_text: str, rows: dict) -> str:
        lines = ["# Local pilot report", "", f"Run directory: `{self.run_dir}`", "",
                 f"Runtime selection: `{self.state.get('selection')}`", f"Models: `{self.state.get('chosen')}`", "",
                 "## Gates (docs/PLAN.md §9A.4)", "", "| Gate | Pass | Value | Rule |", "|---|---|---|---|"]
        for name, g in gates.items():
            val = g["value"]
            val = f"{val:.3f}" if isinstance(val, float) else json.dumps(val, default=str)[:200]
            verdict = "N/A" if g["pass"] is None else "PASS" if g["pass"] else "FAIL"
            lines.append(f"| {name} | {verdict} | {val} | {g['rule']} |")
        if self.watchdog_events:
            lines += ["", "## Watchdog restarts", ""] + [f"- {e}" for e in self.watchdog_events]
        lines += ["", "## Stages", ""]
        for s, info in self.state["stages"].items():
            lines.append(f"- **{s}**: {info.get('status')} {json.dumps({k: v for k, v in info.items() if k != 'status'}, default=str)[:300]}")
        lines += ["", "## Arms per block", ""]
        for b, rs in rows.items():
            st: dict[str, int] = {}
            for r in rs:
                st[r.get("status", "?")] = st.get(r.get("status", "?"), 0) + 1
            lines.append(f"- {b}: {st}")
        lines += ["", "## Cost model re-run with measured E2 profile", "", "```", cost_text.strip(), "```", "",
                  "These numbers come from small local models and are for harness validation and budgeting only."]
        return "\n".join(lines) + "\n"


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", default=str(REPO / "runs" / "local_pilot" / "current"))
    ap.add_argument("--hours", type=float, default=10.0, help="wall-clock budget; summarize always runs")
    ap.add_argument("--only", help="comma-separated stages to run, in this order (default: all, in STAGES order)")
    ap.add_argument("--runtime-order", default="vllm,sglang",
                    help="runtimes to try in 'select'; the first that passes every probe is kept "
                         "(vLLM won on this laptop: prefix-cache 10/10 vs 8/10, 177 vs 42 tok/s)")
    ap.add_argument("--port", type=int, default=30123)
    ap.add_argument("--workers", type=int, default=4, help="concurrent episodes (server batches up to 4)")
    ap.add_argument("--max-steps", type=int, default=40, help="agent LLM calls per episode")
    ap.add_argument("--max-tokens", type=int, default=4096, help="per agent call, thinking included")
    ap.add_argument("--no-thinking", action="store_true", help="disable Qwen thinking mode for the agent")
    ap.add_argument("--l0-tau2-tasks", type=int, default=5)
    ap.add_argument("--l1-tasks", type=int, default=10)
    ap.add_argument("--l1-seeds", type=int, default=2)
    ap.add_argument("--l1-large-seeds", type=int, default=1, help="the 9B is slower; one seed fits the night")
    ap.add_argument("--l1r-tasks", type=int, default=13, help="L1r: the 13 tasks whose plan writes twice or more")
    ap.add_argument("--l1r-seeds", type=int, default=3, help="L1r: recordings per task (screening)")
    ap.add_argument("--l1r-per-task", type=int, default=2, help="L1r: solved recordings branched per task")
    ap.add_argument("--fidelity-tasks", type=int, default=5)
    ap.add_argument("--fidelity-steps", type=int, default=6)
    ap.add_argument("--skip-large", action="store_true", help="skip the 9B model blocks")
    ap.add_argument("--model-candidates", type=int, default=3)
    ap.add_argument("--min-probe-valid", type=float, default=0.75)
    ap.add_argument("--http-retries", type=int, default=6)
    ap.add_argument("--arm-retries", type=int, default=2)
    ap.add_argument("--max-restarts", type=int, default=12)
    ap.add_argument("--server-start-timeout", type=float, default=1200.0)
    ap.add_argument("--hang-seconds", type=float, default=480.0,
                    help="restart the server if requests are in flight but none completes for this long")
    ap.add_argument("--min-disk-gb", type=float, default=60.0)
    ap.add_argument("--allow-battery", action="store_true", help="start even when not on AC power")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    return Pilot(parse_args(argv)).run()


if __name__ == "__main__":
    raise SystemExit(main())
