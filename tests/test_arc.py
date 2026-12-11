"""ARC runner (experiments/arc_run.py) against the fake server: auth, rate limits, outages, resume."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import urllib.request

from harness.llm import (ARC_BASE_URL, APIHalted, BadRequest, Breaker, OpenAICompatClient, SpendNotAllowed,
                         require_spend_permission)

REPO = Path(__file__).resolve().parent.parent
KEY = "sk-test-key"
os.environ.setdefault("AGOS_ALLOW_LOCAL", "1")  # the fake server is on localhost


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeServer:
    def __init__(self, **env: str) -> None:
        self.port = _free_port()
        self.proc = subprocess.Popen([sys.executable, "-m", "serving.fake_server", "--port", str(self.port)],
                                     cwd=REPO, env={**os.environ, **env},
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        self.url = f"http://127.0.0.1:{self.port}/v1"

    def stats(self) -> dict:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/stats", timeout=5) as r:
            return json.loads(r.read())

    def stop(self) -> None:
        self.proc.terminate()
        self.proc.wait()


class ArcClient(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = FakeServer(FAKE_API_KEY=KEY, FAKE_REJECT_FIELDS="chat_template_kwargs")

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()

    def test_key_is_sent_and_qwen_template_kwargs_are_not(self):
        c = OpenAICompatClient("agent", self.srv.url, api_key=KEY, template_kwargs=False, retries=0)
        self.assertEqual(c.complete("s", [], [], seed=0).raw["object"], "chat.completion")
        self.assertEqual(c.get("/models")["data"][0]["id"], "agent")

    def test_missing_key_is_a_bad_request_not_retried(self):
        c = OpenAICompatClient("agent", self.srv.url, template_kwargs=False, retries=5, backoff=5)
        t = time.time()
        with self.assertRaisesRegex(BadRequest, "401"):
            c.complete("s", [], [], seed=0)
        self.assertLess(time.time() - t, 2)


class NoFlooding(unittest.TestCase):
    """The breaker bounds what reaches the server, counted server-side."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        self.srv.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client(self, breaker, key=KEY, **kw):
        return OpenAICompatClient("agent", self.srv.url, api_key=key, template_kwargs=False, breaker=breaker,
                                  backoff=0.01, **kw)

    def test_rate_cap_spaces_requests(self):
        self.srv = FakeServer(FAKE_API_KEY=KEY)
        c = self.client(Breaker(max_rpm=600))  # one start per 0.1 s
        t = time.time()
        threads = [threading.Thread(target=c.complete, args=("s", [], []), kwargs={"seed": i}) for i in range(11)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertGreaterEqual(time.time() - t, 0.95)
        self.assertEqual(self.srv.stats()["200"], 11)

    def test_rejected_key_sends_exactly_one_request(self):
        self.srv = FakeServer(FAKE_API_KEY=KEY)
        br = Breaker()
        c = self.client(br, key="sk-wrong", retries=10)
        with self.assertRaises(BadRequest):
            c.complete("s", [], [], seed=0)
        for _ in range(50):
            with self.assertRaises(APIHalted):
                c.complete("s", [], [], seed=0)
        with self.assertRaises(APIHalted):
            c.get("/models")
        self.assertEqual(self.srv.stats()["all"], 1)

    def test_repeated_rejected_requests_stop_after_five(self):
        self.srv = FakeServer(FAKE_API_KEY=KEY, FAKE_REJECT_FIELDS="seed")
        c = self.client(Breaker(), retries=10)
        for _ in range(5):
            with self.assertRaises(BadRequest):
                c.complete("s", [], [], seed=0)
        for _ in range(50):
            with self.assertRaises(APIHalted):
                c.complete("s", [], [], seed=0)
        self.assertEqual(self.srv.stats()["all"], 5)

    def test_outage_pauses_then_stops_with_few_requests(self):
        down = self.tmp / "down"
        down.touch()
        self.srv = FakeServer(FAKE_API_KEY=KEY, FAKE_DOWN_MARKER=str(down))
        # trip after 3, pauses of 1 s then 2 s, stop once pauses would exceed 3 s
        br = Breaker(max_rpm=6000, trip_after=3, cooldown=1, max_paused=3)
        c = self.client(br, retries=1000)
        errors = []

        def worker():
            try:
                c.complete("s", [], [], seed=0)
            except Exception as e:  # noqa: BLE001
                errors.append(e)
        threads = [threading.Thread(target=worker) for _ in range(8)]
        t = time.time()
        for th in threads:
            th.start()
        for th in threads:
            th.join(30)
        self.assertTrue(all(isinstance(e, APIHalted) for e in errors) and len(errors) == 8, errors)
        self.assertGreaterEqual(time.time() - t, 3)
        # before the first pause: the 3 that trip it plus at most the 8 already in flight; then one test
        # request after each of the 2 pauses
        self.assertLessEqual(self.srv.stats()["503"], 8 + 3 + 2)

    def test_429_retry_after_is_honoured(self):
        self.srv = FakeServer(FAKE_API_KEY=KEY, FAKE_429_RATE="1")
        c = self.client(Breaker(trip_after=1000), retries=2)  # fake says retry_after_s = 1
        t = time.time()
        with self.assertRaises(Exception):
            c.complete("s", [], [], seed=0)
        self.assertGreaterEqual(time.time() - t, 2.0)
        self.assertEqual(self.srv.stats()["429"], 3)


class SpendGuard(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in ("AGOS_ALLOW_SPEND", "AGOS_ALLOW_ARC")}

    def tearDown(self):
        for k, v in self.saved.items():
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, None)

    def test_arc_needs_its_own_opt_in_and_opens_nothing_else(self):
        with self.assertRaises(SpendNotAllowed):
            OpenAICompatClient("m", ARC_BASE_URL)
        os.environ["AGOS_ALLOW_ARC"] = "1"
        OpenAICompatClient("m", ARC_BASE_URL)
        OpenAICompatClient("m", ARC_BASE_URL + "/")
        with self.assertRaises(SpendNotAllowed):
            OpenAICompatClient("m", "https://openrouter.ai/api/v1")
        with self.assertRaises(SpendNotAllowed):
            require_spend_permission("Anthropic API")


@unittest.skipUnless(shutil.which("true"), "posix only")
class ArcRunEndToEnd(unittest.TestCase):
    """Full stage list on one task with every recording branched (the fake model never solves a task)."""

    def setUp(self):
        from experiments import local_pilot as lp

        self.lp = lp
        if not lp.HAVE_TAU2:
            self.skipTest("tau2 not installed")
        self.tmp = Path(tempfile.mkdtemp())
        self.srv = FakeServer(FAKE_API_KEY=KEY, FAKE_REJECT_FIELDS="chat_template_kwargs",
                              FAKE_429_RATE="0.15", FAKE_FAIL_RATE="0.05", FAKE_DOWN_MARKER=str(self.tmp / "down"),
                              FAKE_REVOKE_MARKER=str(self.tmp / "revoked"))
        os.environ["ARC_API_KEY"] = KEY
        self.orig_select = lp.select_solved
        lp.select_solved = lambda recs, specs, n: (recs, {s["task_id"]: {"recorded": [], "solved": [], "kept": []}
                                                          for s in specs})

    def tearDown(self):
        self.lp.select_solved = self.orig_select
        os.environ.pop("ARC_API_KEY", None)
        self.srv.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def args(self, *extra: str):
        from experiments import arc_run

        return arc_run.parse_args(["--model", "agent", "--base-url", self.srv.url, "--run-dir", str(self.tmp / "run"),
                                   "--tasks", "1", "--seeds", "1", "--workers", "4", "--backoff", "0.01",
                                   "--fidelity-tasks", "1", "--fidelity-steps", "2", "--outage-poll", "0.2",
                                   "--max-rpm", "60000", "--lock-dir", str(self.tmp / "locks"),
                                   *extra])  # the rate cap has its own test

    def run_arc(self, *extra: str, code: int = 0) -> "object":
        from experiments import arc_run

        p = arc_run.ArcPilot(self.args(*extra))
        self.assertEqual(p.run(), code)
        p.release_locks()  # as process exit would
        return p

    def test_key_revoked_mid_run_stops_everything(self):
        def revoke_once_arms_run():  # revoke while arms are running, after the probe stage
            res = self.tmp / "run" / "results" / "l1r.jsonl"
            for _ in range(1200):
                if res.exists() and res.stat().st_size > 0:
                    break
                time.sleep(0.1)
            (self.tmp / "revoked").touch()
        threading.Thread(target=revoke_once_arms_run, daemon=True).start()
        p = self.run_arc("--seeds", "2", code=3)
        self.assertIn("401", p.halted())
        st = p.state["stages"]
        self.assertTrue(all(st[s]["status"] == "skipped_api_halted" for s in ("fidelity",)), st)
        self.assertLessEqual(self.srv.stats().get("401", 0), 4, "more than one 401 per worker")

    def test_second_process_on_the_same_run_dir_is_refused(self):
        from experiments import arc_run

        first = arc_run.ArcPilot(self.args())
        with self.assertRaises(SystemExit):
            arc_run.ArcPilot(self.args())
        first.release_locks()

    def test_a_model_used_as_customer_is_locked_too(self):
        """A run whose customer is model X never overlaps a run whose agent is X: it refuses, or with --wait
        starts only after that run releases X."""
        from experiments import arc_run

        agent_x = arc_run.ArcPilot(self.args("--model", "X", "--run-dir", str(self.tmp / "x")))
        with self.assertRaises(SystemExit):
            arc_run.ArcPilot(self.args("--model", "Y", "--user-model", "X", "--run-dir", str(self.tmp / "y")))
        got = []
        t = threading.Thread(target=lambda: got.append(arc_run.ArcPilot(self.args(
            "--model", "Y", "--user-model", "X", "--run-dir", str(self.tmp / "y"), "--wait"))))
        t.start()
        time.sleep(1.0)
        self.assertEqual(got, [], "started while model X was in use")
        agent_x.release_locks()
        t.join(10)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]._user_client().model, "X")
        self.assertEqual(got[0]._client(0.7, True, 100).model, "Y")
        # and now X as an agent is refused while Y's run uses it as the customer
        with self.assertRaises(SystemExit):
            arc_run.ArcPilot(self.args("--model", "X", "--run-dir", str(self.tmp / "x")))
        got[0].release_locks()

    def test_workers_capped_below_arc_limit(self):
        from experiments import arc_run

        with self.assertRaises(SystemExit):
            arc_run.parse_args(["--workers", "10"])

    def rows(self, block: str) -> list[dict]:
        out = []
        for line in (self.tmp / "run" / "results" / f"{block}.jsonl").read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

    def test_runs_resumes_after_a_torn_crash_and_waits_out_an_outage(self):
        p = self.run_arc()
        st = p.state["stages"]
        self.assertTrue(all(st[s]["status"] == "done" for s in ArcStages), st)
        l1r, l1x = self.rows("l1r"), self.rows("l1x")
        n_l1r, n_l1x = len(l1r), len(l1x)
        self.assertGreater(n_l1r, 30)
        self.assertGreater(n_l1x, 20)
        self.assertTrue(all(r["model"] == "agent" for r in l1r + l1x))
        recs = sorted((self.tmp / "run" / "recordings").glob("l1__agent__*.pkl"))
        self.assertEqual(len(recs), 1)
        mtime = recs[0].stat().st_mtime

        # Crash: drop the last third of the rows and tear the last line; mark one kept row as errored.
        lines = (self.tmp / "run" / "results" / "l1r.jsonl").read_text().splitlines()
        keep = lines[: 2 * len(lines) // 3]
        err = json.loads(keep[0])
        keep[0] = json.dumps({"key": err["key"], "status": "error", "error": "injected"})
        (self.tmp / "run" / "results" / "l1r.jsonl").write_text("\n".join(keep) + "\n" + lines[-1][:25])
        p2 = self.run_arc("--only", "probe,l1r,summarize")
        ok = [r for r in self.rows("l1r") if r.get("status") in ("ok", "infeasible_timing")]
        self.assertEqual(len({r["key"] for r in ok}), len(ok), "an arm ran twice")
        self.assertEqual(len(ok), len([r for r in l1r if r["status"] in ("ok", "infeasible_timing")]))
        self.assertEqual(recs[0].stat().st_mtime, mtime, "the recording was redone instead of reused")
        self.assertIsNone(json.loads((self.tmp / "run" / "gates.json").read_text())["prefix_cache"]["pass"])

        # Outage: recover() blocks while the API answers 503 and returns once it is back.
        (self.tmp / "down").touch()
        threading.Timer(1.0, lambda: (self.tmp / "down").unlink()).start()
        t = time.time()
        p2.recover(None)
        self.assertGreater(time.time() - t, 0.8)


ArcStages = ("probe", "l1r", "l1xr", "fidelity", "summarize")

if __name__ == "__main__":
    unittest.main()
