"""Run the τ² study on larger models through Virginia Tech's ARC LLM API (free for VT users).

Docs: https://docs.arc.vt.edu/ai/011_llm_api_arc_vt_edu.html. Start it through scripts/run_arc.sh, which
asks for the API key once, keeps the laptop awake and logs to a file. One process runs one model; the
script can start two at once (ARC allows 10 concurrent requests per model, 20 per user in total).

Stages, in order (``--only`` picks and orders a subset):

  probe      key, network, model listed, reasoning parameter accepted, tool-call validity (aborts if any fail)
  l1r        the 9B's L1r design: 3 recordings on each of the 13 multi-write tasks, up to 2 solved ones per
             task branched into the 10 situations (A-H, A', G') x 6 core strategies. Rows: results/l1r.jsonl
  l1xr       the extension cells (lazy/push checks, check precision, notice ablation R2/R4d, escalation R8)
             on the same recordings. Rows: results/l1x.jsonl
  fidelity   replay fidelity at temperature 0 (a diagnostic: hosted APIs batch requests, so expect < 90%)
  summarize  gates, token profile -> report.md

Same harness, labels, recordings layout and row format as the local runs, so every script in analysis/
reads the results; the model key is the ARC model id in lower case (e.g. ``gpt-oss-120b``).
The customer (τ² user simulator) is the agent's own model at temperature 0, as in the local runs, unless
--user-model names another. gpt-oss-120b is a poor customer: it appends τ²'s ###STOP### to ordinary replies,
which ends episodes early (2026-12-07), so its agent runs use DeepSeek-V4.1-Flash as the customer.

API safety (harness.llm.Breaker, one per process; tests/test_arc.py): at most --workers (< 10) requests in
flight and --max-rpm (120) started per minute; one process per model, agent or customer (lock files; --wait queues); a rejected key stops every
request at once; 5 rejected requests in a row stop every request; 20 failures in a row (429/5xx/timeouts) pause
all requests 10 min (doubling to 1 h), after which one more failure pauses again; 8 h of pauses, or 50 failed
episodes, stop every request. A stopped run sends nothing more, skips its remaining API stages and exits 3.

Fault tolerance (same as the local pilot): every arm is written as it finishes and skipped on resume;
recordings are pickled. Unlike the local pilot, finished stages are re-entered on every start, so arms or
recordings that errored are retried by simply running the command again. Transient HTTP errors (429, 5xx,
timeouts) are retried with backoff (honouring ARC's retry_after_s); if they persist, the breaker pauses the
run instead of failing arms.

Analysis (R = runs/arc/gpt-oss-120b, M = gpt-oss-120b; rows need no rescoring, they carry current labels):

    python -m analysis.report_figures --frontier point --situations l1r --out OUT --input R/results/l1r.jsonl M "LABEL"
    python -m analysis.extension_numbers R --model M --out OUT/extension.md
    python -m analysis.pooled_tests --out OUT/pooled.md --input R/results/l1r.jsonl M "LABEL"
    python -m analysis.regime_robustness --escalation R/results/l1x.jsonl --out OUT/robustness.md R/results/l1r.jsonl M
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from experiments import local_pilot as lp  # noqa: E402
from harness.context import Message  # noqa: E402
from harness.llm import ARC_BASE_URL, APIHalted, BadRequest, Breaker, OpenAICompatClient  # noqa: E402
from serving.runtimes import ModelSpec  # noqa: E402

# Chosen 2026-12-07 for the final report (see scripts/run_arc.sh): gpt-oss-120b is the main model (strong
# τ² tool use, fast MoE, not fair-queued); DeepSeek-V4.1-Flash is a second family on its own concurrency
# pool. GLM-5.3 is fair-queued behind the web UI (9-minute queue timeouts), too slow to finish by Friday.
DEFAULT_MODEL = "gpt-oss-120b"
NON_STREAMING_MAX_TOKENS = 8000  # ARC rejects larger max_tokens without streaming (HTTP 413)
ARC_PER_MODEL_CONCURRENCY = 10  # ARC: requests in flight per user per model (20 across all models)


def model_key(model_id: str) -> str:
    return model_id.lower().replace("/", "_")


def read_key(args: argparse.Namespace) -> str:
    key = os.environ.get("ARC_API_KEY", "").strip()
    if not key and args.key_file and Path(args.key_file).exists():
        key = Path(args.key_file).read_text().strip()
    if not key and args.base_url.rstrip("/") == ARC_BASE_URL:
        raise SystemExit("No ARC API key: set ARC_API_KEY or put it in .arc_key (scripts/run_arc.sh does this). "
                         "Make one at https://llm.arc.vt.edu > Settings > Account > API keys.")
    return key


class ArcPilot(lp.Pilot):
    stages = ("probe", "l1r", "l1xr", "fidelity", "summarize")
    critical = {"probe"}
    kind = "arc"
    rerun_done_stages = True

    def __init__(self, args: argparse.Namespace) -> None:
        if args.base_url.rstrip("/") == ARC_BASE_URL:
            os.environ["AGOS_ALLOW_ARC"] = "1"  # free for VT users; opens no paid endpoint
        self.api_key = read_key(args)
        super().__init__(args)
        self._lock_files = self._acquire_locks(args)
        self._lock_file = self._lock_files[0]
        self.breaker = Breaker(max_rpm=args.max_rpm, trip_after=args.trip_after, cooldown=args.cooldown,
                               max_paused=args.outage_hours * 3600, log=self.log.warning)
        self.key = model_key(args.model)
        self.spec = ModelSpec(self.key, args.model, "arc-api", "arc", f"ARC LLM API at {args.base_url}")
        self.state["models"]["agent"] = {self.key: args.model}
        self.state["chosen"] = {"agent": self.key}
        self.state["selection"] = {"runtime": "arc-api", "base_url": args.base_url, "model": args.model,
                                   "user_model": args.user_model}
        self.save()

    def _acquire_locks(self, args: argparse.Namespace) -> list:
        """One process per model: lock this run directory and, for each model this run calls (agent and
        customer), <lock-dir>/<model>/arc.lock, which is also the lock of that model's default run directory.
        So no two processes ever send to the same model, and per-model requests in flight stay at most
        --workers (< 10). With --wait, block until the processes holding them exit; otherwise refuse."""
        import fcntl

        paths = {(self.run_dir / "arc.lock").resolve()}
        for m in {args.model, args.user_model}:
            paths.add((Path(args.lock_dir) / model_key(m) / "arc.lock").resolve())
        files = []
        for path in sorted(paths, key=str):  # one global order, so two waiting runs cannot deadlock
            path.parent.mkdir(parents=True, exist_ok=True)
            f = open(path, "a")  # noqa: SIM115 - held for the process lifetime
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if not args.wait:
                    raise SystemExit(f"another arc_run process is using {path.parent} (same model or run directory); "
                                     "not starting a second (use --wait to start when it finishes)") from None
                self.log.info("waiting for %s: another run is using that model; starting when it exits", path)
                fcntl.flock(f, fcntl.LOCK_EX)
                self.log.info("got %s", path)
            files.append(f)
        # the run-directory lock first, so tests and callers can release it
        files.sort(key=lambda f: Path(f.name).resolve() != (self.run_dir / "arc.lock").resolve())
        return files

    def release_locks(self) -> None:
        """Release every lock (process exit does this too)."""
        for f in self._lock_files:
            f.close()

    # ------------------------------------------------------------------ clients
    def _client(self, temperature: float, thinking: bool, max_tokens: int, timeout: float | None = None,
                model: str | None = None) -> OpenAICompatClient:
        extra: dict = {}
        if not self.state.get("no_effort_param"):
            effort = self.args.reasoning_effort if thinking else self.args.light_effort
            if effort:
                extra["reasoning_effort"] = effort
        return OpenAICompatClient(model or self.args.model, self.args.base_url, temperature=temperature,
                                  max_tokens=min(max_tokens, NON_STREAMING_MAX_TOKENS),
                                  timeout=timeout or self.args.request_timeout, retries=self.args.http_retries,
                                  backoff=self.args.backoff, enable_thinking=thinking, extra_body=extra,
                                  progress=self.progress, api_key=self.api_key, template_kwargs=False,
                                  breaker=self.breaker)

    def halted(self) -> str | None:
        return self.breaker.halted

    def _user_client(self) -> OpenAICompatClient:
        return self._client(0.0, False, self.args.user_max_tokens, model=self.args.user_model)

    def ensure_model(self, role: str) -> ModelSpec:
        return self.spec

    def stop_server(self) -> None:
        pass

    def _list_models(self) -> list[str]:
        data = self._client(0.0, False, 16).get("/models")
        return [m.get("id") for m in data.get("data", [])]

    def recover(self, failed_server) -> None:
        """Called after an arm's requests kept failing. Wait until the API answers again (one thread
        waits; the others then find it healthy at once), so an outage pauses the run instead of
        erroring every arm."""
        if self.breaker.halted:
            raise APIHalted(self.breaker.halted)
        with self.server_lock:
            self.restarts += 1
            if self.restarts > self.args.max_restarts:
                self.breaker._halt(f"episodes failed {self.restarts} times; giving up (rerun the command to resume)")
                raise APIHalted(self.breaker.halted)
            give_up = time.time() + self.args.outage_hours * 3600
            waited = False
            while True:
                try:
                    self._list_models()
                    if waited:
                        self.log.warning("API reachable again")
                    return
                except APIHalted:
                    raise
                except Exception as e:  # noqa: BLE001
                    if time.time() > give_up:
                        self.breaker._halt(f"API unreachable for {self.args.outage_hours} h: {e}")
                        raise APIHalted(self.breaker.halted) from e
                    if not waited:
                        self.log.warning("API not answering (%s); waiting for it, checking every minute", e)
                    waited = True
                    time.sleep(self.args.outage_poll)

    # ------------------------------------------------------------------ stages
    def stage_probe(self) -> dict:
        import urllib.error

        from serving.probes import tool_call_probe

        if not lp.HAVE_TAU2:
            raise lp.StageFailed("τ²-bench is not importable; run scripts/run_arc.sh (it sets up .venv)")
        try:
            ids = self._list_models()
        except urllib.error.HTTPError as e:
            hint = " (check the API key)" if e.code in (401, 403) else ""
            raise lp.StageFailed(f"listing models failed: HTTP {e.code}{hint}") from e
        except OSError as e:
            raise lp.StageFailed(f"cannot reach {self.args.base_url}: {e} (on campus or VPN?)") from e
        info: dict = {"available_models": ids}
        for m in (self.args.model, self.args.user_model):
            if m not in ids:
                raise lp.StageFailed(f"model {m!r} is not offered; available: {ids}")

        def hello(client: OpenAICompatClient) -> float:
            t0 = time.time()
            client.complete("Answer in one word.", [Message("user", "Say OK.")], [], seed=0)
            return round(time.time() - t0, 1)

        try:
            info["latency_s"] = hello(self._user_client())
        except BadRequest as e:
            if "reasoning" not in str(e).lower():
                raise
            self.log.warning("model rejected reasoning_effort; sending none (%s)", str(e)[:200])
            self.state["no_effort_param"] = True
            info["latency_s"] = hello(self._user_client())
        info["no_effort_param"] = bool(self.state.get("no_effort_param"))
        probe = tool_call_probe(self._client(0.7, not self.args.no_thinking, self.args.max_tokens),
                                include_tau2=True)
        self.state["probes"][f"model:{self.key}:arc"] = probe
        info["tool_probe"] = probe
        self.log.info("probe: %s", {k: v for k, v in probe.items() if k != "errors"})
        if probe["valid_rate"] < self.args.min_probe_valid:
            raise lp.StageFailed(f"tool-call probe failed for {self.args.model}: {probe}")
        return info

    def stage_l1r(self) -> dict:
        cells = [(k, t, a, *lp.DEFAULT_DETECTION) for k, t in lp.L1R_CONFIGS for a in lp.CORE_ACTIONS]
        return self.run_block("l1r", "tau2", "agent", self.args.tasks, [], lp.CORE_ACTIONS, self.args.seeds,
                              rec_block="l1", cells=cells, solved_per_task=self.args.per_task)

    def stage_l1xr(self) -> dict:
        return self.run_block("l1x", "tau2", "agent", self.args.tasks, [], (), self.args.seeds, rec_block="l1",
                              cells=lp.l1xr_cells(), solved_per_task=self.args.per_task)

    def stage_fidelity(self) -> dict:
        return self._fidelity("agent")


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="ARC model id, e.g. gpt-oss-120b, DeepSeek-V4.1-Flash")
    ap.add_argument("--user-model", help="model playing the τ² customer (default: the agent's own model). The run "
                    "locks it too, so it never shares that model with another run (see --wait)")
    ap.add_argument("--wait", action="store_true",
                    help="if another run holds a model this run needs, wait for it to finish instead of refusing")
    ap.add_argument("--lock-dir", default=str(REPO / "runs" / "arc"), help=argparse.SUPPRESS)
    ap.add_argument("--base-url", default=ARC_BASE_URL)
    ap.add_argument("--key-file", default=str(REPO / ".arc_key"), help="used when ARC_API_KEY is unset")
    ap.add_argument("--run-dir", help="default: runs/arc/<model>")
    ap.add_argument("--hours", type=float, default=72.0, help="wall-clock budget; summarize always runs")
    ap.add_argument("--only", help="comma-separated stages to run, in this order")
    ap.add_argument("--workers", type=int, default=8,
                    help="concurrent episodes; each has one request in flight (ARC: 10 per model, 20 per user)")
    ap.add_argument("--max-steps", type=int, default=40, help="agent LLM calls per episode")
    ap.add_argument("--max-tokens", type=int, default=NON_STREAMING_MAX_TOKENS, help="per agent call, reasoning included")
    ap.add_argument("--user-max-tokens", type=int, default=2048, help="per user-simulator call")
    ap.add_argument("--reasoning-effort", help="agent reasoning_effort (default: the model's own default)")
    ap.add_argument("--light-effort", default="low",
                    help="reasoning_effort for the user simulator and the empty-turn fallback ('' to send none)")
    ap.add_argument("--no-thinking", action="store_true", help="give the agent the light effort too")
    ap.add_argument("--tasks", type=int, default=13, help="the 13 τ² airline tasks whose plan writes twice or more")
    ap.add_argument("--seeds", type=int, default=3, help="recordings per task (screening)")
    ap.add_argument("--per-task", type=int, default=2, help="solved recordings branched per task")
    ap.add_argument("--fidelity-tasks", type=int, default=5)
    ap.add_argument("--fidelity-steps", type=int, default=6)
    ap.add_argument("--min-probe-valid", type=float, default=0.75)
    ap.add_argument("--request-timeout", type=float, default=900.0, help="seconds, queueing included")
    ap.add_argument("--http-retries", type=int, default=8)
    ap.add_argument("--backoff", type=float, default=2.0, help="first retry delay in seconds (doubles, max 60)")
    ap.add_argument("--arm-retries", type=int, default=3)
    ap.add_argument("--max-restarts", type=int, default=50, help="failed-episode recoveries before all requests stop")
    ap.add_argument("--outage-hours", type=float, default=8.0,
                    help="total pause time during API failures before the run stops sending for good")
    ap.add_argument("--max-rpm", type=float, default=120.0, help="cap on requests started per minute (this process)")
    ap.add_argument("--trip-after", type=int, default=20, help="consecutive failed requests that pause all requests")
    ap.add_argument("--cooldown", type=float, default=600.0, help="first pause in seconds (doubles, max 1 h)")
    ap.add_argument("--outage-poll", type=float, default=60.0, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if not 1 <= args.workers < ARC_PER_MODEL_CONCURRENCY:
        ap.error(f"--workers must be 1..{ARC_PER_MODEL_CONCURRENCY - 1} (ARC allows {ARC_PER_MODEL_CONCURRENCY} "
                 "requests in flight per model; each worker has at most one)")
    args.user_model = args.user_model or args.model
    args.run_dir = args.run_dir or str(REPO / "runs" / "arc" / model_key(args.model))
    # Pilot attributes with no meaning here (no local server)
    args.port, args.hang_seconds = 30123, 1e9
    return args


def main(argv=None) -> int:
    return ArcPilot(parse_args(argv)).run()


if __name__ == "__main__":
    raise SystemExit(main())
