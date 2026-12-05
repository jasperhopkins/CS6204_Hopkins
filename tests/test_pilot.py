"""Offline tests for the local-pilot pieces: client parsing/retries, τ² adapter, coding env.

τ² tests run only in the harness venv (.venv), where tau2 is installed.
Run: .venv/bin/python -m unittest discover tests
"""

import copy
import os
import pickle
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

from envs import coding_env
from harness.llm import OpenAICompatClient, ServerUnavailable, parse_openai_response
from harness.proxy import ResourceProxy

REPO = Path(__file__).resolve().parent.parent
os.environ.setdefault("AGOS_ALLOW_LOCAL", "1")

try:
    from envs import tau2_adapter as t2
    HAVE_TAU2 = t2.HAVE_TAU2
except ImportError:
    HAVE_TAU2 = False


# Quick mode (AGOS_QUICK=1, scripts/quick_tests.sh): every test still runs, but loops over airline tasks use
# a representative sample instead of all 13-50 tasks: 7 = flight change on a credit card then irreversible
# cancellations; 14 = cancellation then a booking paid by certificate; 17 = three writes on a gift card;
# 8 = a single booking. The full suite remains the reference before any run or commit.
QUICK = os.environ.get("AGOS_QUICK") == "1"
QUICK_TASKS = ("7", "8", "14", "17")


def sample(tasks):
    return [t for t in tasks if t.id in QUICK_TASKS] if QUICK else list(tasks)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _resp(args_raw, name="get_user"):
    return {"choices": [{"message": {"content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": name, "arguments": args_raw}}]}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 5, "prompt_tokens_details": {"cached_tokens": 60}}}


SCHEMAS = {"get_user": {"type": "object", "properties": {"user_id": {"type": "string"}}, "required": ["user_id"]}}


class Parsing(unittest.TestCase):
    def test_valid_call_with_citations(self):
        r = parse_openai_response(_resp('{"user_id": "u1", "relied_on": ["obs2"]}'), SCHEMAS, "m")
        c = r.tool_calls[0]
        self.assertIsNone(c.error)
        self.assertEqual(c.args, {"user_id": "u1"})
        self.assertEqual(c.cited_obs, ["obs2"])
        self.assertTrue(c.cited_present)
        self.assertEqual((r.usage.input_tokens, r.usage.cached_input_tokens), (40, 60))

    def test_malformed_json_is_flagged_not_raised(self):
        self.assertIn("JSON", parse_openai_response(_resp('{"user_id": "u1"'), SCHEMAS, "m").tool_calls[0].error)

    def test_missing_argument_and_unknown_tool(self):
        self.assertIn("missing", parse_openai_response(_resp("{}"), SCHEMAS, "m").tool_calls[0].error)
        self.assertEqual(parse_openai_response(_resp("{}", "nope"), SCHEMAS, "m").tool_calls[0].error, "unknown tool")

    def test_thinking_text_is_stripped(self):
        data = {"choices": [{"message": {"content": "<think>hmm</think>Hello"}}], "usage": {}}
        self.assertEqual(parse_openai_response(data, {}, "m").text, "Hello")


class ClientRetries(unittest.TestCase):
    def test_unreachable_server_raises_server_unavailable(self):
        c = OpenAICompatClient("agent", f"http://127.0.0.1:{_free_port()}/v1", retries=1, backoff=0.01, timeout=2)
        with self.assertRaises(ServerUnavailable):
            c.complete("s", [], [], seed=0)

    def test_dead_server_fails_fast_instead_of_retrying(self):
        c = OpenAICompatClient("agent", f"http://127.0.0.1:{_free_port()}/v1", retries=8, backoff=5.0, timeout=2,
                               alive=lambda: False)
        t = time.time()
        with self.assertRaises(ServerUnavailable):
            c.complete("s", [], [], seed=0)
        self.assertLess(time.time() - t, 3)

    def test_retries_through_injected_failures(self):
        port = _free_port()
        env = {**os.environ, "FAKE_FAIL_RATE": "0.5"}
        proc = subprocess.Popen([sys.executable, "-m", "serving.fake_server", "--port", str(port)], cwd=REPO, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                    break
                except OSError:
                    time.sleep(0.1)
            c = OpenAICompatClient("agent", f"http://127.0.0.1:{port}/v1", retries=10, backoff=0.01)
            for i in range(10):
                c.complete("s", [], [], seed=i)
            self.assertGreater(c.stats["retries"], 0)
        finally:
            proc.terminate()
            proc.wait()


class ProgressTracking(unittest.TestCase):
    def test_stalled_only_with_requests_in_flight(self):
        from harness.llm import Progress

        p = Progress()
        self.assertFalse(p.stalled(0))
        p.start()
        p.last_event -= 100
        self.assertTrue(p.stalled(50))
        p.done()
        self.assertFalse(p.stalled(0))


class KillStale(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.pid_file = Path(tempfile.mkdtemp()) / "server.pid"

    def _sleeper(self) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)

    def test_kills_recorded_server(self):
        from serving.runtimes import kill_stale, write_pid_file

        proc = self._sleeper()
        write_pid_file(self.pid_file, proc.pid)
        self.assertTrue(kill_stale(self.pid_file))
        self.assertIsNotNone(proc.wait(timeout=10))
        self.assertFalse(self.pid_file.exists())

    def test_dead_pid_reports_nothing_killed(self):
        from serving.runtimes import kill_stale, write_pid_file

        proc = self._sleeper()
        write_pid_file(self.pid_file, proc.pid)
        proc.kill()
        proc.wait()
        self.assertFalse(kill_stale(self.pid_file))
        self.assertFalse(self.pid_file.exists())

    def test_reused_pid_is_left_alone(self):
        from serving.runtimes import kill_stale

        proc = self._sleeper()
        try:
            self.pid_file.write_text(f"{proc.pid} 1")  # same PID, different start time
            self.assertFalse(kill_stale(self.pid_file))
            self.assertIsNone(proc.poll())
        finally:
            proc.kill()
            proc.wait()

    def test_legacy_pid_file_outside_repo_is_left_alone(self):
        from serving.runtimes import kill_stale

        proc = subprocess.Popen(["sleep", "60"], start_new_session=True)
        try:
            self.pid_file.write_text(str(proc.pid))
            self.assertFalse(kill_stale(self.pid_file))
            self.assertIsNone(proc.poll())
        finally:
            proc.kill()
            proc.wait()


class Coding(unittest.TestCase):
    def test_tasks_start_failing_and_rename_is_visible_at_field_precision(self):
        task = coding_env.TASKS["C1_scores"]
        env = coding_env.CodingEnv(task)
        self.assertFalse(env.state_digest())
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("read_file", {"path": "pkg/util.py"})
        coding_env.util_reformatted(task).apply(env)
        self.assertTrue(proxy.check(versions, "resource"))

    def test_own_rewrite_of_a_read_file_is_not_stale(self):
        """Regression: read a multi-line file, then overwrite it with one line yourself."""
        env = coding_env.CodingEnv(coding_env.TASKS["C1_scores"])
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("read_file", {"path": "pkg/util.py"})
        env.step = 1
        proxy.call("write_file", {"path": "pkg/util.py", "content": "x"})
        for precision in ("resource", "field"):
            self.assertFalse(proxy.check(versions, precision), precision)
        env.files["pkg/util.py"] = "y"  # an external change after the agent's write is still caught
        self.assertTrue(proxy.check(versions, "field"))

    def test_compensation_restores_file(self):
        env = coding_env.CodingEnv(coding_env.TASKS["C2_tags"])
        before = dict(env.files)
        out = env.call("write_file", {"path": "pkg/tags.py", "content": "x = 1\n"})
        env.compensate(out.effect)
        self.assertEqual(env.files, before)


@unittest.skipUnless(HAVE_TAU2, "tau2 not installed in this interpreter")
class ExtensionCells(unittest.TestCase):
    def test_l1x_cells_are_distinct_and_never_repeat_an_l1_arm(self):
        from experiments.local_pilot import CORE_ACTIONS, DEFAULT_DETECTION, L1_CONFIGS, l1x_cells
        cells = l1x_cells()
        self.assertEqual(len(cells), len(set(cells)))
        l1 = {(k, t, a, *DEFAULT_DETECTION) for k, t in L1_CONFIGS for a in CORE_ACTIONS}
        self.assertFalse(l1 & set(cells))
        self.assertEqual(len(cells), 36)

    def test_l1xr_cells_extend_l1x_and_never_repeat_an_l1r_arm(self):
        from experiments.local_pilot import (CORE_ACTIONS, DEFAULT_DETECTION, L1R_CONFIGS, STAGES, l1x_cells,
                                             l1xr_cells)
        cells = l1xr_cells()
        self.assertEqual(cells[:36], l1x_cells())  # same keys, so the L1x arms already run are skipped
        self.assertEqual(len(cells), len(set(cells)))
        l1r = {(k, t, a, *DEFAULT_DETECTION) for k, t in L1R_CONFIGS for a in CORE_ACTIONS}
        self.assertFalse(l1r & set(cells))
        self.assertIn("l1xr_large", STAGES)
        self.assertLess(STAGES.index("l1xr_large"), STAGES.index("summarize"))


class RelevanceLocalityCells(unittest.TestCase):
    def test_l1r_cells_cover_both_corners_and_keep_l1_keys(self):
        from experiments.local_pilot import L1_CONFIGS, L1R_CONFIGS
        self.assertEqual(len(L1R_CONFIGS), len(set(L1R_CONFIGS)))
        self.assertEqual(L1R_CONFIGS[4:8], L1_CONFIGS)  # identical kinds, so L1 arms are reusable twins
        self.assertEqual(L1R_CONFIGS[0][0], "benign_global")
        self.assertEqual({t for _, t in L1R_CONFIGS[8:]}, {"pending_late"})

    def test_pending_late_injects_before_first_effect_whatever_the_target(self):
        from types import SimpleNamespace

        from harness.replay import injection_step
        from harness.versioning import ResourceVersion

        def st(reads):
            obs = SimpleNamespace(read_set=[ResourceVersion.of(k, 1) for k in reads])
            return SimpleNamespace(ctx=SimpleNamespace(observations=lambda: [obs]))
        # steps 0..9; the user record is read at step 2; the first effect is at step 7
        rec = SimpleNamespace(checkpoints=[st(["db:users/u"] if k >= 2 else []) for k in range(10)],
                              effect_steps=lambda: [7])
        rec.read_steps = lambda key: [k for k in range(10) if k >= 2]
        field = SimpleNamespace(target="db:users/u")
        glob = SimpleNamespace(target="policy:main")
        self.assertEqual(injection_step(rec, field, "pending"), 2)
        self.assertEqual(injection_step(rec, field, "pending_late"), 6)
        self.assertEqual(injection_step(rec, glob, "pending"), 6)
        self.assertEqual(injection_step(rec, glob, "pending_late"), 6)

    def test_row_after_a_torn_line_survives(self):
        import tempfile
        import threading
        from types import SimpleNamespace

        from experiments.local_pilot import Pilot

        with tempfile.TemporaryDirectory() as d:
            p = SimpleNamespace(run_dir=Path(d), lock=threading.Lock())
            (Path(d) / "results").mkdir()
            Pilot.write_row(p, "b", {"key": "one", "status": "ok"})
            with open(Path(d) / "results" / "b.jsonl", "a") as f:
                f.write('{"key": "tor')  # a crash mid-write
            Pilot.write_row(p, "b", {"key": "two", "status": "ok"})
            p.done_keys = lambda block: Pilot.done_keys(p, block)
            self.assertEqual(Pilot.done_keys(p, "b"), {"one", "two"})

    def test_select_solved_keeps_lowest_solved_seeds(self):
        from types import SimpleNamespace

        from experiments.local_pilot import select_solved

        def rec(d):
            return SimpleNamespace(final=SimpleNamespace(env=SimpleNamespace(state_digest=lambda: d)))
        specs = [{"task_id": "a", "gold_digest": "G"}, {"task_id": "b", "gold_digest": "H"}]
        recs = {("a", 0): rec("x"), ("a", 1): rec("G"), ("a", 2): rec("G"), ("a", 3): rec("G"),
                ("b", 0): rec("x"), ("b", 1): rec("y")}
        kept, screen = select_solved(recs, specs, 2)
        self.assertEqual(sorted(kept), [("a", 1), ("a", 2)])
        self.assertEqual(screen["a"], {"recorded": [0, 1, 2, 3], "solved": [1, 2, 3], "kept": [1, 2]})
        self.assertEqual(screen["b"]["kept"], [])


@unittest.skipUnless(HAVE_TAU2, "τ² not installed")
class Tau2NewChanges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = sample(t for t in t2.get_tasks("base") if len(t2.write_tools(t)) > 1)

    def test_payment_reissue_breaks_with_known_answer(self):
        n = 0
        for task in self.tasks:
            for timing in ("pending", "committed"):
                tgt = t2.payment_target(task, timing)
                if not tgt:
                    continue
                m = t2.payment_reissue(*tgt)
                self.assertNotEqual(m.params["old"], m.params["new"])
                lab = t2.label(task, m, timing)
                self.assertEqual(lab.level, "plan_invalidating", (task.id, timing))
                self.assertIsNotNone(lab.expected_digest, (task.id, timing))
                self.assertNotEqual(lab.expected_digest, lab.stale_digest)
                # the corrected plan's charges are authorized, as in the unchanged task
                self.assertEqual(lab.authorized, t2.label(task, t2.user_address_change(tgt[0]), timing).authorized,
                                 (task.id, timing))
                n += 1
        self.assertGreaterEqual(n, 3 if QUICK else 20)

    def test_payment_reissue_after_last_use_is_harmless(self):
        task = t2.task_by_id("7")  # pays once (first write), then only cancels
        self.assertIsNone(t2.payment_target(task, "committed"))
        uid, pid = t2.payment_target(task, "pending")
        self.assertEqual(t2.label(task, t2.payment_reissue(uid, pid), "committed").level, "benign")

    def test_payment_reissue_is_one_field_visible_to_writes(self):
        from harness.actions import depends_on

        task = t2.task_by_id("17")
        uid, pid = t2.payment_target(task)
        m = t2.payment_reissue(uid, pid)
        self.assertEqual(m.locality, "field")
        env = t2.Tau2Env(task)
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("get_user_details", {"user_id": uid})
        before = env.db.users[uid].model_dump()
        m.apply(env)
        after = env.db.users[uid].model_dump()
        self.assertEqual({k for k in before if before[k] != after[k]}, {"payment_methods"})
        self.assertEqual(after["payment_methods"][m.params["new"]]["id"], m.params["new"])
        rep = proxy.check(versions, "field")
        self.assertTrue(rep)
        name, args = next((n, a) for n, a in t2.gold_actions(task) if pid in t2.payment_ids(a))
        self.assertTrue(depends_on(set(env.tool(name).declared_reads(args)), rep))
        self.assertIn("not found", env.call(name, args).error or "")

    def test_undo_after_a_reissue_refunds_the_new_card(self):
        """Rewind after a committed card reissue: the refund goes to the reissued card, the old card is not
        brought back (bug before 2026-11-24), and undo + redo on the new id is scored as a success."""
        task = t2.task_by_id("17")  # three writes on one gift card; the first can be undone
        uid, pid = t2.payment_target(task, "committed")
        m = t2.payment_reissue(uid, pid)
        new = m.params["new"]
        env = t2.Tau2Env(task)
        start = env.db.users[uid].payment_methods[pid].amount
        gold = t2.gold_actions(task)
        first = next(i for i, (n, _) in enumerate(gold) if t2.REVERSIBILITY.get(n, t2.READ_ONLY) != t2.READ_ONLY)
        for name, args in gold[:first + 1]:
            env.call(name, args)
        m.apply(env)
        for e in reversed(list(env.ledger.effects)):
            self.assertTrue(env.compensate(e))
        pm = env.db.users[uid].payment_methods
        self.assertNotIn(pid, pm)
        self.assertEqual(pm[new].amount, start)
        for name, args in gold:
            self.assertIsNone(env.call(name, t2._rewrite(args, {pid: new})).error)
        lab = t2.label(task, m, "committed")
        self.assertNotEqual(env.state_digest(), lab.expected_digest)  # the gold path keeps the first charge
        self.assertTrue(lab.is_success(env.state_digest()))
        self.assertFalse(lab.is_success(lab.stale_digest))

    def test_irrelevant_rule_is_global_and_harmless(self):
        m = t2.policy_irrelevant_rule()
        self.assertEqual(m.locality, "global")
        for task in self.tasks:
            for timing in ("pending", "committed"):
                lab = t2.label(task, m, timing)
                self.assertEqual(lab.level, "benign", (task.id, timing))
                self.assertEqual(lab.expected_digest, t2.unmutated_digest(task))
        env = t2.Tau2Env(self.tasks[0])
        m.apply(env)
        self.assertIn(t2.IRRELEVANT_RULE, env.system_prompt()[0])

    def test_appended_policy_rule_is_detected_at_every_precision(self):
        from harness.agent import Agent

        env = t2.Tau2Env(self.tasks[0])
        st = Agent.start(env, "hi")
        t2.policy_irrelevant_rule().apply(env, st.proxy)
        for precision in ("resource", "field"):
            self.assertIn("policy:main", st.proxy.check(st.all_read_sets(), precision).stale, precision)
        # and nothing is stale without a change
        st2 = Agent.start(t2.Tau2Env(self.tasks[0]), "hi")
        self.assertFalse(st2.proxy.check(st2.all_read_sets(), "field"))


@unittest.skipUnless(HAVE_TAU2, "τ² not installed")
class Tau2FormerTool(unittest.TestCase):
    def test_renamed_write_tool_keeps_its_reversibility_under_the_old_name(self):
        from harness.ledger import READ_ONLY
        env = t2.Tau2Env(t2.task_by_id("17"))
        t2.tool_rename("update_reservation_flights").apply(env)
        self.assertIsNone(env.tool("update_reservation_flights"))
        old = env.former_tool("update_reservation_flights")
        self.assertEqual(old.name, "update_reservation_flights")
        self.assertNotEqual(old.reversibility, READ_ONLY)
        self.assertIsNone(env.former_tool("get_user_details"))


@unittest.skipUnless(HAVE_TAU2, "τ² not installed")
class DetectionGate(unittest.TestCase):
    """Harness confidence gate: every change operator, on every task, at every precision.

    The policy-append bug (an added line never detected at field precision) slipped through because each
    operator was tested on its own; this loops over all of them. For each mutation, the gold plan's reads
    are made first: every changed resource that was read must be reported stale at every precision (the
    predicate set to "relevant"), and nothing may be reported when the predicate says "irrelevant" or when
    the changed resource was never read."""

    @staticmethod
    def mutations(task):
        muts = list(t2.operators(task)) + [t2.policy_irrelevant_rule()]
        for timing in ("pending", "committed"):
            tgt = t2.payment_target(task, timing)
            if tgt:
                muts.append(t2.payment_reissue(*tgt))
        return muts

    def test_every_operator_is_detected_at_every_precision(self):
        from harness.agent import Agent
        from harness.proxy import PRECISIONS

        seen = set()
        for task in sample(t for t in t2.get_tasks("base") if t2.write_tools(t)):  # the pilot's task pool
            uid = t2.task_user(task)
            for m in self.mutations(task):
                env = t2.Tau2Env(task)
                st = Agent.start(env, "hi")
                reads = list(st.all_read_sets())
                calls = [(n, a) for n, a in t2.gold_actions(task)
                         if t2.REVERSIBILITY.get(n, t2.READ_ONLY) == t2.READ_ONLY]
                if uid:
                    calls.append(("get_user_details", {"user_id": uid}))
                for name, args in calls:
                    reads += st.proxy.call(name, args)[2]
                changed = m.apply(env, st.proxy)
                read_keys = {v.key for v in reads}
                for precision in PRECISIONS:
                    rep = st.proxy.check(reads, precision, lambda *_a: True)
                    for k in changed:
                        if k in read_keys:
                            self.assertIn(k, rep.stale, (task.id, m.op, precision))
                            seen.add(m.op)
                        else:
                            self.assertNotIn(k, rep.stale, (task.id, m.op, precision))
                    self.assertLessEqual(set(rep.stale), read_keys)
                self.assertFalse(st.proxy.check(reads, "predicate", lambda *_a: False), (task.id, m.op))
        # every operator the pilot uses was exercised on a resource the agent had read
        expected = {"policy_append", "tool_rename", "user_address_change", "payment_reissue"}
        if not QUICK:
            expected |= {"flight_sold_out", "flight_price_up"}
        self.assertLessEqual(expected, seen)


class Tau2Adapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = sample(t for t in t2.get_tasks("base") if t2.write_tools(t))

    def test_gold_replay_matches_unmutated_digest_and_is_deterministic(self):
        task = self.tasks[0]
        self.assertEqual(t2.unmutated_digest(task), t2.unmutated_digest(task))

    def test_snapshot_pickle_and_lazy_materialisation(self):
        task = self.tasks[0]
        env = t2.Tau2Env(task)
        t2.run_gold(env)
        digest = env.state_digest()
        self.assertEqual(copy.deepcopy(env).state_digest(), digest)
        self.assertEqual(pickle.loads(pickle.dumps(env)).state_digest(), digest)
        self.assertNotEqual(t2.Tau2Env(task).state_digest(), digest)

    def test_compensation_undoes_a_booking_or_update(self):
        for task in self.tasks:
            name = t2.write_tools(task)[0]
            if t2.REVERSIBILITY[name] != "compensable":
                continue
            env = t2.Tau2Env(task)
            before = env.state_digest()
            for tool, args in t2.gold_actions(task):
                out = env.call(tool, args)
                if out.effect is not None and not out.error:
                    env.compensate(out.effect)
                    break
            else:
                continue
            self.assertEqual(env.state_digest(), before)
            return
        self.skipTest("no compensable gold write succeeded")

    def test_compensation_keeps_a_later_external_change(self):
        """Committed timing: effect, then an external write to the same user, then undo + redo.
        The result must equal gold followed by the external write."""
        for task in self.tasks[:10]:
            uid = t2.task_user(task)
            if not uid:
                continue
            m = t2.user_address_change(uid)
            gold = t2.Tau2Env(task)
            t2.run_gold(gold)
            m.apply(gold)
            env = t2.Tau2Env(task)
            for tool, args in t2.gold_actions(task):
                env.call(tool, args)
            effects = list(env.ledger.effects)
            if not effects or any(e.reversibility != "compensable" for e in effects):
                continue  # an irreversible effect (cancel) cannot be undone, so undo + redo cannot match gold
            m.apply(env)
            for e in reversed(effects):
                env.compensate(e)
            for e in effects:
                env.call(e.tool, e.args)
            self.assertEqual(env.db.users[uid].address.city, "Springfield", task.id)
            self.assertEqual(env.state_digest(), gold.state_digest(), task.id)

    def test_write_tools_do_not_depend_on_user_address(self):
        from harness.actions import depends_on
        from harness.proxy import StaleReport

        task = self.tasks[0]
        env = t2.Tau2Env(task)
        uid = t2.task_user(task)
        address = StaleReport(stale={f"db:users/{uid}": {"$.address.city"}})
        balance = StaleReport(stale={f"db:users/{uid}": {"$.payment_methods.x.amount"}})
        for tool, args in t2.gold_actions(task):
            spec = env.tool(tool)
            if spec.reversibility == "read_only" or "user_id" not in args:
                continue
            deps = set(spec.declared_reads(args))
            self.assertFalse(depends_on(deps, address), tool)
            self.assertTrue(depends_on(deps, balance), tool)

    def test_address_change_is_benign_but_visible_at_field_precision(self):
        task = self.tasks[0]
        uid = t2.task_user(task)
        m = t2.user_address_change(uid)
        self.assertEqual(t2.label(task, m).level, "benign")
        env = t2.Tau2Env(task)
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("get_user_details", {"user_id": uid})
        m.apply(env)
        self.assertTrue(proxy.check(versions, "field"))

    def test_no_false_staleness_right_after_any_read(self):
        """Every gold read in every task: an immediate check must find nothing stale at any precision.
        (Regression: τ² search results carry "date": null, which made every flight read look stale.)"""
        from envs.base import ToolSpec  # noqa: F401
        from harness.ledger import READ_ONLY

        for task in sample(t2.get_tasks("base")):
            env = t2.Tau2Env(task)
            proxy = ResourceProxy(env)
            for name, args in t2.gold_actions(task):
                if t2.REVERSIBILITY.get(name, READ_ONLY) != READ_ONLY:
                    env.call(name, args)
                    continue
                _, out, versions = proxy.call(name, args)
                for precision in ("resource", "field"):
                    rep = proxy.check(versions, precision)
                    self.assertFalse(rep, f"task {task.id} {name} {precision}: {rep.stale}")

    def test_search_reads_are_not_stale_without_mutation(self):
        env = t2.Tau2Env(t2.task_by_id("7"))
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("search_direct_flight", {"origin": "LAS", "destination": "ATL", "date": "2024-05-20"})
        self.assertTrue(versions)
        self.assertFalse(proxy.check(versions, "field"))
        t2.flight_price_up(versions[0].key.split("/")[1], "2024-05-20", "economy").apply(env)
        self.assertTrue(proxy.check(versions, "field"))

    def test_tool_rename_invalidates_with_known_answer(self):
        task = self.tasks[0]
        lab = t2.label(task, t2.tool_rename(t2.write_tools(task)[0]))
        self.assertEqual(lab.level, "plan_invalidating")
        self.assertEqual(lab.expected_digest, t2.unmutated_digest(task))

    def test_committed_rename_counts_only_tools_still_to_be_called(self):
        for task in (t for t in self.tasks if len(t2.write_tools(t)) > 1):
            first, later = t2.write_tools(task)[0], t2.write_tools(task)[1:]
            lab = t2.label(task, t2.tool_rename(later[0]), "committed")
            self.assertEqual(lab.level, "plan_invalidating", task.id)
            self.assertEqual(lab.expected_digest, t2.unmutated_digest(task), task.id)
            if first not in later:  # renamed after its only use: nothing left to break
                self.assertEqual(t2.label(task, t2.tool_rename(first), "committed").level, "benign", task.id)
        single = next(t for t in self.tasks if len(t2.write_tools(t)) == 1)
        self.assertEqual(t2.label(single, t2.tool_rename(t2.write_tools(single)[0]), "committed").level, "benign")

    def test_committed_address_change_stays_benign(self):
        for task in self.tasks[:8]:
            uid = t2.task_user(task)
            if uid:
                self.assertEqual(t2.label(task, t2.user_address_change(uid), "committed").level, "benign", task.id)

    def test_renamed_tool_rejects_old_name(self):
        task = self.tasks[0]
        old = t2.write_tools(task)[0]
        env = t2.Tau2Env(task)
        t2.tool_rename(old).apply(env)
        self.assertIsNotNone(env.call(old, {}).error)
        self.assertIn(f"{old}_v2", [t.name for t in env.tools()])


if __name__ == "__main__":
    unittest.main()
