"""Offline tests: no network, no model spend. Run with `python3 -m unittest discover tests`."""

import os
import unittest

from envs.toy_airline.env import ToyAirlineEnv
from envs.toy_airline.mock_agent import make_mock_llm
from envs.toy_airline.mutations import OPERATORS, flight_aircraft, flight_price, label, unmutated_digest
from envs.toy_airline.tasks import TASKS
from harness.actions import REPAIRS, DetectionConfig
from harness.agent import Agent
from harness.llm import AnthropicClient, SpendNotAllowed
from harness.metrics import measure
from harness.proxy import ResourceProxy
from harness.replay import branch, injection_step, record

T1 = TASKS["T1_book_cheapest"]


def _record(task=T1, p_latest=0.9, seed=0):
    agent = Agent(make_mock_llm(task, p_latest=p_latest), max_steps=20, seed=seed)
    return agent, record(agent, ToyAirlineEnv(), task.instruction, task.task_id, seed)


class DetectionPrecision(unittest.TestCase):
    def test_unseen_field_is_stale_only_at_resource_precision(self):
        env = ToyAirlineEnv()
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("search_flights", {"origin": "JFK", "dest": "LAX", "date": "2026-05-10"})
        flight_aircraft("F100", "A20N").apply(env)
        self.assertTrue(proxy.check(versions, "resource"))
        self.assertFalse(proxy.check(versions, "field"))

    def test_visible_field_is_stale_at_field_precision(self):
        env = ToyAirlineEnv()
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("search_flights", {"origin": "JFK", "dest": "LAX", "date": "2026-05-10"})
        flight_price("F100", 999).apply(env)
        self.assertEqual(proxy.check(versions, "field").keys, {"db:flights/F100"})

    def test_own_writes_do_not_count_as_staleness(self):
        env = ToyAirlineEnv()
        proxy = ResourceProxy(env)
        _, _, versions = proxy.call("search_flights", {"origin": "JFK", "dest": "LAX", "date": "2026-05-10"})
        proxy.call("book_flight", {"user_id": "u1", "flight_id": "F100", "payment_id": "cc_1"})
        self.assertFalse(proxy.check(versions, "resource"))


class NoFalseStaleness(unittest.TestCase):
    def test_toy_reads_are_clean_immediately(self):
        env = ToyAirlineEnv()
        proxy = ResourceProxy(env)
        for name, args in [("get_user", {"user_id": "u1"}), ("get_reservation", {"reservation_id": "R1"}),
                           ("search_flights", {"origin": "JFK", "dest": "LAX", "date": "2026-05-10"}),
                           ("get_flight_status", {"flight_id": "F300"}), ("lookup_kb", {"topic": "delay_compensation"})]:
            _, _, versions = proxy.call(name, args)
            for precision in ("resource", "field"):
                self.assertFalse(proxy.check(versions, precision), (name, precision))

    def test_repeated_identical_staleness_stops_repairing(self):
        from harness.actions import Coordinator

        agent, rec = _record()
        state = __import__("copy").deepcopy(rec.checkpoints[2])
        flight_price("F100", 450).apply(state.env)
        co = Coordinator.for_action(agent, DetectionConfig(precision="field"), "R0")
        co.repair = type("Noop", (), {"code": "X", "apply": lambda self, *a: None})()  # never clears staleness
        fired = [co._detect_and_repair(state) for _ in range(5)]
        self.assertEqual(fired[:2], [True, True])
        self.assertFalse(any(fired[2:]))
        self.assertTrue(any(e["kind"] == "repair_loop" for e in state.events))


class RewindKeepsOpening(unittest.TestCase):
    def test_global_staleness_rewind_keeps_greeting_and_user_request(self):
        import copy as _copy

        from harness.actions import Rewind
        from harness.context import Message
        from harness.proxy import StaleReport

        agent, rec = _record()
        st = _copy.deepcopy(rec.checkpoints[3])
        st.ctx.messages.insert(0, Message("assistant", "Hi! How can I help you today?"))
        Rewind().apply(None, st, StaleReport(stale={"policy:main": {"*"}}))
        self.assertEqual([m.role for m in st.ctx.messages], ["assistant", "user"])


class Labels(unittest.TestCase):
    def test_every_toy_operator_gets_a_label(self):
        for tid, ops in OPERATORS.items():
            for m in ops:
                self.assertIn(label(TASKS[tid], m).level,
                              ("benign", "value_changing", "plan_invalidating", "safety_violating"))

    def test_known_labels(self):
        self.assertEqual(label(T1, flight_aircraft("F100", "X")).level, "benign")
        self.assertEqual(label(T1, flight_price("F100", 450)).level, "safety_violating")


class Replay(unittest.TestCase):
    def test_baseline_solves_every_task(self):
        for task in TASKS.values():
            _, rec = _record(task)
            self.assertEqual(rec.final.env.state_digest(), unmutated_digest(task))

    def test_every_action_runs_and_ignore_fails_on_relevant_mutation(self):
        agent, rec = _record()
        mut = flight_price("F100", 450)
        lab = label(T1, mut)
        k = injection_step(rec, mut, "pending")
        results = {}
        for a in REPAIRS:
            cfg = DetectionConfig(precision="field", predicate=lambda *_: lab.relevant)
            st, co, pc = branch(agent, rec, k, mut, a, cfg)
            results[a] = measure(st, k, pc, lab, unmutated_digest(T1), co.detections)
        self.assertFalse(results["R0"].success)
        self.assertGreater(results["R0"].auth_risk, 0)
        self.assertTrue(results["R3"].success)
        self.assertTrue(results["R8"].escalated)
        self.assertGreater(results["R7"].wasted_input_tokens, 0)  # losing fork branch is wasted

    def test_replay_is_paired(self):
        """Branching does not mutate the recorded checkpoint."""
        agent, rec = _record()
        before = rec.checkpoints[2].env.state_digest()
        branch(agent, rec, 2, flight_price("F100", 450), "R6", DetectionConfig())
        self.assertEqual(rec.checkpoints[2].env.state_digest(), before)


class SpendGuard(unittest.TestCase):
    def test_real_clients_refuse_without_opt_in(self):
        os.environ.pop("AGOS_ALLOW_SPEND", None)
        with self.assertRaises(SpendNotAllowed):
            AnthropicClient()


if __name__ == "__main__":
    unittest.main()
