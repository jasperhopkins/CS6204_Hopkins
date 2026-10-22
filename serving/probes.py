"""Runtime probes used to choose between SGLang and vLLM and to run the §9A.4 L3 checks.

- tool_call_probe:    does the server return well-formed, schema-valid tool calls (and fill relied_on)?
- prefix_cache_probe: are greedy outputs identical with and without a prefix-cache hit, with finite
                      logprobs? (Catches bugs like vLLM #55766: NaN logits after a cache hit on Qwen3.5.)
- throughput_probe:   aggregate decode tokens/s with concurrent requests.
"""

from __future__ import annotations

import math
import time
from concurrent.futures import ThreadPoolExecutor

from envs.toy_airline.env import ToyAirlineEnv
from harness.context import Message
from harness.llm import OpenAICompatClient, ServerUnavailable, with_citation_field

TOY_PROMPTS = [
    "I'm user u1. What's my membership level?",
    "I'm user u2. Can you look up reservation R1 for me?",
    "Search flights from JFK to LAX on 2026-05-10 please.",
    "What's the status of flight F300?",
    "Look up the delay_compensation article.",
    "I'm user u3. Show my payment methods.",
]
TAU2_PROMPTS = [
    "Hi, I'm Raj Sanchez, user id raj_sanchez_7340. Please pull up my profile.",
    "My user id is raj_sanchez_7340 and I want details on reservation Q69X3R.",
    "Can you check the status of flight HAT001 on 2024-05-16?",
    "I need a direct flight from JFK to SFO on 2024-05-20.",
    "User id raj_sanchez_7340 here; what reservations do I have?",
    "Is reservation Q69X3R eligible for cancellation? My id is raj_sanchez_7340.",
]


def _tau2_context():
    try:
        from envs.tau2_adapter import Tau2Env, task_by_id
    except ImportError:
        return None
    env = Tau2Env(task_by_id("1"))
    system, _ = env.system_prompt()
    return system, with_citation_field([t.to_schema() for t in env.tools()])


def tool_call_probe(client: OpenAICompatClient, include_tau2: bool = True) -> dict:
    toy = ToyAirlineEnv()
    cases = [(toy.system_prompt()[0], with_citation_field([t.to_schema() for t in toy.tools()]), p) for p in TOY_PROMPTS]
    if include_tau2 and (ctx := _tau2_context()) is not None:
        cases += [(ctx[0], ctx[1], p) for p in TAU2_PROMPTS]
    requests = with_call = valid = cited = multi_ok = multi_tried = 0
    errors: list[str] = []
    for i, (system, tools, prompt) in enumerate(cases):
        requests += 1
        try:
            resp = client.complete(system, [Message("user", prompt)], tools, seed=i)
        except ServerUnavailable:
            raise  # a dead server is not a tool-call result; abort the probe
        except Exception as e:  # noqa: BLE001 - a probe records any failure
            errors.append(f"{type(e).__name__}: {e}"[:300])
            continue
        if resp.tool_calls:
            with_call += 1
            if all(c.error is None for c in resp.tool_calls):
                valid += 1
            else:
                errors += [c.error for c in resp.tool_calls if c.error][:1]
            cited += int(all(c.cited_present for c in resp.tool_calls))
            # Second turn: send the model's own tool call back with a result. This exercises the
            # chat template's handling of assistant tool calls, which every real episode needs.
            if multi_tried < 4 and resp.tool_calls[0].error is None:
                multi_tried += 1
                c = resp.tool_calls[0]
                history = [Message("user", prompt), Message("assistant", resp.text, [c]),
                           Message("tool", '{"result": "ok"}', tool_call_id=c.id, obs_id="obs1")]
                try:
                    client.complete(system, history, tools, seed=i)
                    multi_ok += 1
                except Exception as e:  # noqa: BLE001
                    errors.append(f"multi-turn {type(e).__name__}: {e}"[:300])
    rate = valid / requests if requests else 0.0
    return {"requests": requests, "with_tool_call": with_call, "valid": valid,
            "multi_turn_ok": multi_ok, "multi_turn_tried": multi_tried,
            "valid_rate": rate if multi_ok == multi_tried else 0.0,  # a broken template disqualifies
            "relied_on_rate": cited / with_call if with_call else 0.0, "errors": errors[:10]}


def _greedy(client: OpenAICompatClient, system: str, question: str) -> tuple[list[str], list[float], int]:
    data = client.post("/chat/completions", {
        "model": client.model, "temperature": 0, "max_tokens": 24, "logprobs": True, "seed": 0,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
        "chat_template_kwargs": {"enable_thinking": False}})
    choice = data["choices"][0]
    lp = (choice.get("logprobs") or {}).get("content") or []
    cached = ((data.get("usage") or {}).get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return [t.get("token", "") for t in lp] or [choice["message"].get("content") or ""], \
        [float(t.get("logprob", 0.0)) for t in lp], int(cached)


def prefix_cache_probe(client: OpenAICompatClient, flush, n: int = 10) -> dict:
    """For each question: cold answer (cache flushed) vs warm answer after a *different* question
    has populated the shared system-prompt prefix, vs an exact repeat."""
    system = (_tau2_context() or (ToyAirlineEnv().system_prompt()[0], None))[0]
    questions = [f"In one sentence, what does the policy say about topic #{i}: " + q
                 for i, q in enumerate(["cancellations", "baggage", "upgrades", "refunds", "pets", "delays",
                                        "insurance", "name changes", "payment methods", "membership tiers"])][:n]
    same_cross = same_repeat = nan = cache_seen = 0
    mismatches = []
    for i, q in enumerate(questions):
        flush()
        cold, lp_cold, _ = _greedy(client, system, q)
        flush()
        _greedy(client, system, questions[(i + 1) % len(questions)])  # warm the shared prefix only
        cross, lp_cross, cached = _greedy(client, system, q)
        repeat, lp_rep, cached2 = _greedy(client, system, q)
        cache_seen += int(cached > 0 or cached2 > 0)
        nan += int(any(not math.isfinite(x) for x in lp_cold + lp_cross + lp_rep))
        same_cross += int(cold == cross)
        same_repeat += int(cold == repeat)
        if cold != cross:
            mismatches.append({"question": q, "cold": "".join(cold)[:80], "warm": "".join(cross)[:80]})
    return {"prompts": len(questions), "identical_cross_prefix": same_cross, "identical_repeat": same_repeat,
            "nan_responses": nan, "cache_hits_reported": cache_seen, "mismatches": mismatches[:5],
            "pass": nan == 0 and same_cross >= 0.9 * len(questions)}


def throughput_probe(client: OpenAICompatClient, concurrency: int = 8, max_tokens: int = 256) -> dict:
    def one(i):
        data = client.post("/chat/completions", {
            "model": client.model, "temperature": 0.7, "max_tokens": max_tokens, "seed": i,
            "messages": [{"role": "user", "content": f"Write a {max_tokens}-word story about airport {i}."}],
            "chat_template_kwargs": {"enable_thinking": False}})
        return (data.get("usage") or {}).get("completion_tokens", 0)

    t = time.time()
    with ThreadPoolExecutor(concurrency) as ex:
        toks = sum(ex.map(one, range(concurrency)))
    dt = time.time() - t
    return {"concurrency": concurrency, "completion_tokens": toks, "seconds": round(dt, 2),
            "tokens_per_s": round(toks / dt, 1) if dt else 0.0}
