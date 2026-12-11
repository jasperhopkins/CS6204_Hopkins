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

    def test_kb_topic_is_normalised_so_the_read_can_go_stale(self):
        env = ToyAirlineEnv()
        proxy = ResourceProxy(env)
        from envs.toy_airline.mutations import kb_update

        _, out, versions = proxy.call("lookup_kb", {"topic": "Delay compensation"})  # how real models ask
        self.assertIsNone(out.error)
        kb_update("delay_compensation", "gold", 1).apply(env)
        self.assertEqual(proxy.check(versions, "field").keys, {"kb:delay_compensation"})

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


class DependencyMatching(unittest.TestCase):
    def test_field_narrowed_dependency_ignores_unread_fields(self):
        from harness.actions import depends_on
        from harness.proxy import StaleReport

        dep = {"db:users/u1#payment_methods,reservations"}
        self.assertFalse(depends_on(dep, StaleReport(stale={"db:users/u1": {"$.address.city"}})))
        self.assertTrue(depends_on(dep, StaleReport(stale={"db:users/u1": {"$.payment_methods.gc_1.amount"}})))
        self.assertTrue(depends_on(dep, StaleReport(stale={"db:users/u1": {"$.reservations[2]"}})))
        self.assertTrue(depends_on(dep, StaleReport(stale={"db:users/u1": {"*"}})))  # resource precision
        self.assertFalse(depends_on(dep, StaleReport(stale={"db:users/u2": {"*"}})))
        self.assertTrue(depends_on({"db:users/u1"}, StaleReport(stale={"db:users/u1": {"$.address.city"}})))
        self.assertTrue(depends_on({"*"}, StaleReport(stale={"policy:main": {"*"}})))

    def test_recompute_drops_narration_built_on_a_dropped_result(self):
        import copy as _copy

        from harness.actions import Coordinator, SelectiveRecompute

        agent, rec = _record()
        st = _copy.deepcopy(rec.checkpoints[-1])  # booked, then "Done."
        flight_price("F100", 999).apply(st.env)
        report = st.proxy.check(st.all_read_sets(), "field")
        co = Coordinator.for_action(agent, DetectionConfig(precision="field", dep_source="tool"), "R5")
        SelectiveRecompute().apply(co, st, report)
        self.assertFalse(any(c.name == "book_flight" for m in st.ctx.messages for c in m.tool_calls))
        self.assertFalse(any(m.role == "assistant" and m.content.startswith("Done") for m in st.ctx.messages))
        self.assertTrue(all(e.compensated for e in st.env.ledger.effects))


class LazyTrigger(unittest.TestCase):
    def test_checkpoint_commit_checks_only_before_writes(self):
        from harness.actions import Coordinator
        from harness.context import ToolCall

        agent, rec = _record()
        co = Coordinator.for_action(agent, DetectionConfig(trigger="checkpoint_commit", precision="field"), "R3")
        state = __import__("copy").deepcopy(rec.checkpoints[2])
        flight_price("F100", 999).apply(state.env)  # a read the agent made is now stale
        read = ToolCall("c1", "get_user", {"user_id": "u1"})
        write = ToolCall("c2", "book_flight", {"user_id": "u1", "flight_id": "F100", "payment_id": "cc_1"})
        self.assertTrue(co.before_tool(state, read, writes=False))  # no check: the read proceeds
        self.assertEqual(co.detections, 0)
        self.assertFalse(co.before_tool(state, write, writes=True))  # checked, repaired, write withheld
        self.assertEqual(co.detections, 1)


    def test_call_under_a_renamed_write_tools_old_name_is_checked(self):
        """The agent's cached tool list still has the old name after a rename; calling it is an attempted write,
        so the lazy check fires (before 2026-12-04 the call counted as a read and went through unchecked)."""
        import copy

        from envs.toy_airline.mutations import tool_rename
        from harness.actions import Coordinator
        from harness.context import ToolCall
        from harness.ledger import READ_ONLY
        from harness.llm import LLMResponse, Usage

        _, rec = _record()
        state = copy.deepcopy(rec.checkpoints[2])
        tool_rename("book_flight", "create_booking").apply(state.env)
        self.assertIsNone(state.env.tool("book_flight"))
        self.assertNotEqual(state.env.former_tool("book_flight").reversibility, READ_ONLY)
        self.assertIsNone(state.env.former_tool("get_user"))  # never renamed

        class Scripted:
            def complete(self, system, messages, tools, seed):
                call = ToolCall("w1", "book_flight", {"user_id": "u1", "flight_id": "F100", "payment_id": "cc_1"})
                return LLMResponse("", [call], Usage(10, 0, 0, 5), "scripted")

        agent = Agent(Scripted(), max_steps=20)
        co = Coordinator.for_action(agent, DetectionConfig(trigger="checkpoint_commit", precision="field"), "R3")
        effects = len(state.env.ledger.effects)
        agent.step(state, co)
        self.assertEqual(co.detections, 1)  # the registry change was found before the call
        self.assertEqual(len(state.env.ledger.effects), effects)  # and the stale call was withheld
        self.assertIn("create_booking", [t["name"] for t in state.tool_schemas])  # R3 refreshed the tool list


class EmptyTurnRetry(unittest.TestCase):
    def test_empty_turn_is_retried_with_a_nudge_that_is_not_kept(self):
        from harness.agent import EMPTY_TURN_NUDGE
        from harness.llm import LLMResponse, Usage

        seen = []

        class Flaky:
            def complete(self, system, messages, tools, seed):
                seen.append([m.content for m in messages])
                text = "" if len(seen) == 1 else "How can I help?"
                return LLMResponse(text, [], Usage(10, 0, 0, 5), "flaky")

        agent = Agent(Flaky(), max_steps=1)
        state = Agent.start(ToyAirlineEnv(), "hi")
        agent.step(state)
        self.assertEqual(len(seen), 2)
        self.assertIn(EMPTY_TURN_NUDGE, seen[1])
        self.assertNotIn(EMPTY_TURN_NUDGE, [m.content for m in state.ctx.messages])
        self.assertEqual(state.ctx.messages[-1].content, "How can I help?")
        self.assertEqual(state.stats["empty_turns"], 1)
        self.assertEqual(len(state.llm_calls), 2)  # the empty attempt still counts as compute


class EmptyTurnFallback(unittest.TestCase):
    @staticmethod
    def _client(text, seen):
        from harness.llm import LLMResponse, Usage

        class C:
            def complete(self, system, messages, tools, seed):
                seen.append(text)
                return LLMResponse(text, [], Usage(10, 0, 0, 5), "c")
        return C()

    def test_fallback_gets_one_attempt_after_the_retries(self):
        seen = []
        agent = Agent(self._client("", seen), max_steps=1, fallback=self._client("Hello!", seen))
        state = Agent.start(ToyAirlineEnv(), "hi")
        agent.step(state)
        self.assertEqual(seen, ["", "", "", "Hello!"])
        self.assertEqual(state.ctx.messages[-1].content, "Hello!")
        self.assertEqual((state.stats["empty_fallbacks"], state.stats["empty_to_user"]), (1, 0))
        self.assertEqual(len(state.llm_calls), 4)

    def test_an_empty_turn_that_survives_is_counted(self):
        seen = []
        agent = Agent(self._client("", seen), max_steps=1, fallback=self._client("", seen))
        state = Agent.start(ToyAirlineEnv(), "hi")
        agent.step(state)
        self.assertEqual(state.stats["empty_to_user"], 1)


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
