"""τ²-bench airline adapter (E2; docs/PLAN.md §3.1).

Wraps τ²'s airline domain (pinned commit, see scripts/setup_env.sh) behind
envs.base.Environment:

- Resource keys: ``db:users/<id>``, ``db:reservations/<id>``,
  ``db:flights/<number>/<date>`` (one flight on one day), ``policy:main``,
  ``registry:tools``. τ² has no native versions, so every version is a
  content hash (the uninstrumented case).
- Snapshots store only entities that differ from the pristine DB (the DB is
  7 MB; full copies at every checkpoint would not fit in memory over
  thousands of arms). The live DB is rebuilt lazily when an arm runs.
- Writes are logged as effects with pre-images, so Rewind/Fork can
  compensate them. ``cancel_reservation`` (refund issued) and
  ``send_certificate`` count as irreversible.
- The simulated user (``Tau2User``) uses τ²'s own user-simulator prompt, at
  temperature 0, through the same local endpoint.

Relevance labels are computed automatically by replaying τ²'s gold actions
(see ``label``). They are reliable for the operators used in the local pilot.
Operators whose effect runs through policy judgement (for example a membership
change that would make a refused cancellation allowed) are labelled "auto" and
need manual curation before the main study.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from envs.base import Environment, ReadRecord, ToolOutput, ToolSpec
from envs.mutations import Mutation, RelevanceLabel
from harness.context import Message
from harness.ledger import COMPENSABLE, IRREVERSIBLE, READ_ONLY, Effect
from harness.llm import Usage

try:  # τ² lives in the harness venv only (Python 3.12/3.13)
    import os as _os
    import sys as _sys

    from loguru import logger as _logger

    _logger.remove()  # τ² logs every tool call at DEBUG; keep warnings only
    _logger.add(_sys.stderr, level=_os.environ.get("AGOS_TAU2_LOG_LEVEL", "ERROR"))
    from tau2.agent.llm_agent import AGENT_INSTRUCTION, SYSTEM_PROMPT
    from tau2.domains.airline.data_model import FlightDB, Flight, Reservation, User
    from tau2.domains.airline.environment import get_environment, get_tasks
    from tau2.domains.airline.utils import AIRLINE_DB_PATH
    from tau2.environment.environment import Environment as Tau2Environment
    from tau2.user.user_simulator import UserSimulator
    from tau2.user.user_simulator_base import OUT_OF_SCOPE, STOP, TRANSFER
    HAVE_TAU2 = True
except ImportError:  # pragma: no cover
    HAVE_TAU2 = False

REVERSIBILITY = {
    "book_reservation": COMPENSABLE,
    "update_reservation_flights": COMPENSABLE,
    "update_reservation_baggages": COMPENSABLE,
    "update_reservation_passengers": COMPENSABLE,
    "cancel_reservation": IRREVERSIBLE,
    "send_certificate": IRREVERSIBLE,
}
GREETING = "Hi! How can I help you today?"
_MISSING = object()
_TABLES = ("users", "reservations", "flights")
_MODELS: dict[str, Any] = {}
_PRISTINE: dict[str, Any] = {}
_TOOL_SCHEMAS: list[tuple[str, dict]] = []  # (τ² name, OpenAI function schema); the same for every env


def _pristine() -> tuple[str, dict]:
    if not _PRISTINE:
        db = FlightDB.load(str(AIRLINE_DB_PATH))
        _PRISTINE["json"] = db.model_dump_json()
        _PRISTINE["dump"] = db.model_dump()
        _MODELS.update(users=User, reservations=Reservation, flights=Flight)
    return _PRISTINE["json"], _PRISTINE["dump"]


def task_by_id(task_id: str):
    return next(t for t in get_tasks("base") if t.id == task_id)


class Tau2Env(Environment):
    def __init__(self, task: Any, overlay: dict | None = None) -> None:
        super().__init__()
        self.task = task
        self._overlay: dict[str, dict[str, Any]] = overlay or {}
        self._db: Any = None
        self._env: Any = None
        self.policy_suffix = ""  # policy mutations append clauses here
        self.tool_aliases: dict[str, str] = {}  # registry mutations: new name -> canonical name
        self.key_moves: dict[str, str] = {}  # entity mutations that re-key a sub-record: old key -> new key
        self.pre_images: dict[str, dict[tuple[str, str], Any]] = {}
        self.post_images: dict[str, dict[tuple[str, str], Any]] = {}  # entity dumps right after each effect
        self._next_effect = 1

    # ------------------------------------------------------------------ lazy DB
    @property
    def db(self):
        if self._db is None:
            raw, _ = _pristine()
            db = FlightDB.model_validate_json(raw)
            for table, entities in self._overlay.items():
                tab = getattr(db, table)
                for ident, dump in entities.items():
                    if dump is None:
                        tab.pop(ident, None)
                    else:
                        tab[ident] = _MODELS[table].model_validate(dump)
            self._db = db
            self._env = get_environment(db=db)
        return self._db

    @property
    def tau2(self) -> "Tau2Environment":
        _ = self.db
        return self._env

    def _overlay_now(self) -> dict[str, dict[str, Any]]:
        if self._db is None:
            return copy.deepcopy(self._overlay)
        _, base = _pristine()
        now = self._db.model_dump()
        out: dict[str, dict[str, Any]] = {}
        for table in _TABLES:
            a, b = base[table], now[table]
            diff = {k: v for k, v in b.items() if a.get(k) != v}
            diff.update({k: None for k in a.keys() - b.keys()})
            if diff:
                out[table] = diff
        return out

    def __deepcopy__(self, memo):
        new = Tau2Env.__new__(Tau2Env)
        memo[id(self)] = new
        for k, v in self.__dict__.items():
            if k in ("_db", "_env", "task"):
                continue
            setattr(new, k, copy.deepcopy(v, memo))
        new.task = self.task  # immutable task definition, shared
        new._overlay = self._overlay_now()
        new._db = new._env = None
        return new

    def __getstate__(self):  # pickling (saved recordings) stores the overlay, not the 7 MB DB
        state = {k: v for k, v in self.__dict__.items() if k not in ("_db", "_env")}
        state["_overlay"] = self._overlay_now()
        return state

    def __setstate__(self, state):
        state.setdefault("key_moves", {})  # recordings saved before 2026-11-24
        self.__dict__.update(state)
        self._db = self._env = None

    def snapshot(self) -> Any:
        return copy.deepcopy(self)

    def restore(self, snap: Any) -> None:
        fresh = copy.deepcopy(snap)
        self.__dict__.update(fresh.__dict__)

    # ------------------------------------------------------------------ resources
    def _flight_value(self, num: str, date: str) -> dict | None:
        f = self.db.flights.get(num)
        if f is None:
            return None
        d = f.dates.get(date)
        v = {"flight_number": f.flight_number, "origin": f.origin, "destination": f.destination,
             "scheduled_departure_time_est": f.scheduled_departure_time_est,
             "scheduled_arrival_time_est": f.scheduled_arrival_time_est, "date": date}
        v.update(d.model_dump() if d is not None else {"status": "not_operating"})
        return v

    def _value(self, key: str) -> Any:
        kind, _, rest = key.partition(":")
        if kind == "policy":
            return self.policy_text()
        if kind == "registry":
            return sorted((t.to_schema() for t in self.tools()), key=lambda s: s["name"])
        table, _, ident = rest.partition("/")
        if table == "flights":
            num, _, date = ident.partition("/")
            return self._flight_value(num, date)
        ent = getattr(self.db, table, {}).get(ident)
        return None if ent is None else ent.model_dump(mode="json")

    def peek(self, key: str):
        v = self._value(key)
        return None if v is None else (v, None)

    def _rec(self, key: str, projection: Any = None) -> ReadRecord:
        v = self._value(key)
        if projection is not None and isinstance(v, dict) and isinstance(projection, dict):
            # Keep only fields that belong to the resource and carry its value. τ² search results
            # report "date": null while the resource (one flight on one day) has the real date;
            # keeping such fields would make every read look stale immediately.
            projection = {k: projection[k] for k in projection if k in v and projection[k] == v[k]}
        return ReadRecord(key, v, projection)

    def _reads_for(self, name: str, args: dict, result: Any) -> list[ReadRecord]:
        if name == "get_user_details":
            return [self._rec(f"db:users/{args.get('user_id')}")]
        if name == "get_reservation_details":
            return [self._rec(f"db:reservations/{args.get('reservation_id')}")]
        if name in ("search_direct_flight", "search_onestop_flight"):
            legs = []
            for item in result or []:
                legs.extend(item if isinstance(item, list) else [item])
            return [self._rec(f"db:flights/{l['flight_number']}/{l.get('date') or args.get('date')}", l)
                    for l in legs if isinstance(l, dict) and "flight_number" in l]
        if name == "get_flight_status":
            return [self._rec(f"db:flights/{args.get('flight_number')}/{args.get('date')}", {"status": result})]
        return []

    # ------------------------------------------------------------------ tools
    def policy_text(self) -> str:
        return self.tau2.get_policy() + self.policy_suffix

    def system_prompt(self) -> tuple[str, list[ReadRecord]]:
        text = SYSTEM_PROMPT.format(agent_instruction=AGENT_INSTRUCTION, domain_policy=self.policy_text())
        return text, [self._rec("policy:main"), self._rec("registry:tools")]

    def _declared(self, name: str):
        # τ²'s airline tools read only a user's payment methods (balances) and reservation list,
        # never the profile (name, address, email), so user dependencies are narrowed to those fields.
        user_fields = "#payment_methods,reservations"

        def reads(a: dict) -> list[str]:
            keys = ["policy:main"]
            if "user_id" in a:
                keys.append(f"db:users/{a['user_id']}{user_fields}")
            if "reservation_id" in a:
                keys.append(f"db:reservations/{a['reservation_id']}")
                r = self.db.reservations.get(a["reservation_id"])
                if r is not None:
                    keys.append(f"db:users/{r.user_id}{user_fields}")
                    keys += [f"db:flights/{f.flight_number}/{f.date}" for f in r.flights]
            for f in a.get("flights") or []:
                if isinstance(f, dict) and "flight_number" in f:
                    keys.append(f"db:flights/{f['flight_number']}/{f.get('date')}")
            if "flight_number" in a and "date" in a:
                keys.append(f"db:flights/{a['flight_number']}/{a['date']}")
            return keys
        return reads

    def tools(self) -> list[ToolSpec]:
        renamed = {v: k for k, v in self.tool_aliases.items()}
        if not _TOOL_SCHEMAS:  # τ² rebuilds its tool objects (pydantic models) on every get_tools() call
            _TOOL_SCHEMAS.extend((t.name, t.openai_schema["function"]) for t in self.tau2.get_tools())
        return [ToolSpec(renamed.get(name, name), fn.get("description", ""), copy.deepcopy(fn["parameters"]),
                         REVERSIBILITY.get(name, READ_ONLY), self._declared(name)) for name, fn in _TOOL_SCHEMAS]

    def canonical(self, name: str) -> str | None:
        if name in self.tool_aliases:
            return self.tool_aliases[name]
        if name in set(self.tool_aliases.values()):
            return None  # the old name no longer exists
        return name if self.tau2.tools.has_tool(name) else None

    def _entity_keys(self, name: str, args: dict) -> list[tuple[str, str]]:
        keys: list[tuple[str, str]] = []
        if "user_id" in args:
            keys.append(("users", args["user_id"]))
        if "reservation_id" in args:
            keys.append(("reservations", args["reservation_id"]))
            r = self.db.reservations.get(args["reservation_id"])
            if r is not None:
                keys.append(("users", r.user_id))
                keys += [("flights", f.flight_number) for f in r.flights]
        for f in args.get("flights") or []:
            if isinstance(f, dict) and "flight_number" in f:
                keys.append(("flights", f["flight_number"]))
        return list(dict.fromkeys(keys))

    def _auth_key(self, name: str, args: dict, result: Any) -> str | None:
        if name == "book_reservation":
            fl = ",".join(sorted(f"{f.get('flight_number')}@{f.get('date')}" for f in args.get("flights") or []
                                 if isinstance(f, dict)))
            return f"pay:book:{args.get('user_id')}:{fl}"
        if name == "update_reservation_flights":
            return f"pay:flights:{args.get('reservation_id')}"
        if name == "update_reservation_baggages":
            return f"pay:bags:{args.get('reservation_id')}"
        if name == "cancel_reservation":
            return f"refund:{args.get('reservation_id')}"
        if name == "send_certificate":
            return f"cert:{args.get('user_id')}"
        return None

    def call(self, name: str, args: dict[str, Any]) -> ToolOutput:
        canon = self.canonical(name)
        if canon is None:
            return ToolOutput(None, error=f"Tool '{name}' not found.")
        rev = REVERSIBILITY.get(canon, READ_ONLY)
        pre = {}
        if rev != READ_ONLY:
            for table, ident in self._entity_keys(canon, args):
                ent = getattr(self.db, table).get(ident)
                pre[(table, ident)] = None if ent is None else ent.model_dump()
        try:
            result = self.tau2.tools.use_tool(tool_name=canon, **args)
        except Exception as e:  # τ² signals invalid requests with exceptions
            return ToolOutput(None, error=f"Error: {e}")
        text = Tau2Environment.to_json_str(result)
        try:
            content = json.loads(text)
        except (ValueError, TypeError):
            content = text
        out = ToolOutput(content, self._reads_for(canon, args, content))
        if rev != READ_ONLY:
            if canon == "book_reservation" and isinstance(content, dict) and "reservation_id" in content:
                pre[("reservations", content["reservation_id"])] = None
            writes = []
            for table, ident in pre:
                if table == "flights":
                    f = self.db.flights.get(ident)
                    writes += [f"db:flights/{ident}/{d}" for d in (f.dates if f else {})]
                else:
                    writes.append(f"db:{table}/{ident}")
            e = Effect(f"e{self._next_effect}", canon, dict(args), rev, self._auth_key(canon, args, content),
                       self.step, self.branch, writes=writes)
            self._next_effect += 1
            self.pre_images[e.effect_id] = pre
            self.post_images[e.effect_id] = {
                (table, ident): (None if (ent := getattr(self.db, table).get(ident)) is None else ent.model_dump())
                for table, ident in pre}
            self.ledger.record(e)
            out.effect, out.writes = e, writes
        return out

    def compensate(self, effect: Effect) -> bool:
        if effect.compensated or effect.reversibility == IRREVERSIBLE:
            self.ledger.mark_compensated(effect.effect_id)  # records the failure for irreversible effects
            return False
        # Undo only what the effect itself changed (pre-image vs post-image), so a write that landed
        # on the same record after the effect, such as an external mutation, survives compensation.
        post = getattr(self, "post_images", {}).get(effect.effect_id)  # absent in older recordings
        for (table, ident), before in self.pre_images.get(effect.effect_id, {}).items():
            tab = getattr(self.db, table)
            after = post.get((table, ident), _MISSING) if post is not None else _MISSING
            cur = tab.get(ident)
            if before is None:
                tab.pop(ident, None)  # created by the effect
            elif after is _MISSING or after is None or cur is None:
                tab[ident] = _MODELS[table].model_validate(before)  # deleted by it, or no post-image
            else:
                dump = cur.model_dump()
                _revert(dump, before, after, getattr(self, "key_moves", {}))
                tab[ident] = _MODELS[table].model_validate(dump)
        return self.ledger.mark_compensated(effect.effect_id)

    def state_digest(self) -> Any:
        return self.db.get_hash()


def _revert(cur: dict, before: dict, after: dict, moves: dict[str, str] | None = None) -> None:
    """Set every field that differs between ``before`` and ``after`` back to ``before`` in ``cur``.

    Nested dicts are walked; anything else (lists, scalars) is restored whole. A key the effect left in
    place but that is gone from ``cur`` was removed or re-keyed by a later external change: with a recorded
    move (``moves``: old key -> new key, e.g. a reissued card) the undo follows it, otherwise the external
    change wins. (Before 2026-11-24 such keys were recreated: undoing a charge after a card reissue brought
    the old card back next to the new one.)"""
    moves = moves or {}
    for k in before.keys() | after.keys():
        b, a = before.get(k, _MISSING), after.get(k, _MISSING)
        if b == a:
            continue
        if a is not _MISSING and k not in cur:
            k = moves.get(k)
            if k is None or k not in cur:
                continue
        if isinstance(b, dict) and isinstance(a, dict) and isinstance(cur.get(k), dict):
            _revert(cur[k], b, a, moves)
        elif b is _MISSING:
            cur.pop(k, None)
        else:
            cur[k] = copy.deepcopy(b)


# ============================================================================ user simulator

class Tau2User:
    """τ²'s user simulator prompt, driven through our client at temperature 0."""

    def __init__(self, client: Any, task: Any) -> None:
        self.client = client
        self.system = UserSimulator(llm="local", instructions=str(task.user_scenario)).system_prompt

    def _history(self, ctx_messages: list[Message]) -> list[Message]:
        out = []
        for m in ctx_messages:
            if m.role == "assistant" and m.content and not m.tool_calls:
                out.append(Message("user", m.content))  # the agent speaks to the simulated user
            elif m.role == "user":
                out.append(Message("assistant", m.content))
        return out

    def first_message(self) -> tuple[str, Usage]:
        resp = self.client.complete(self.system, [Message("user", GREETING)], [], seed=0)
        return resp.text, resp.usage

    def respond(self, state) -> tuple[str | None, Usage]:
        resp = self.client.complete(self.system, self._history(state.ctx.messages), [], seed=0)
        text = resp.text or ""
        if not text.strip() or any(tok in text for tok in (STOP, TRANSFER, OUT_OF_SCOPE)):
            return None, resp.usage
        return text, resp.usage


def start_state(env: Tau2Env, user: Tau2User):
    """Agent greets, the user opens, then the agent loop takes over (τ²'s turn order)."""
    from harness.agent import Agent

    first, usage = user.first_message()
    state = Agent.start(env, first or "Hello.")
    state.ctx.messages.insert(0, Message("assistant", GREETING, step=0))
    state.user_usage = state.user_usage + usage
    return state


# ============================================================================ gold, mutations, labels

def gold_actions(task) -> list[tuple[str, dict]]:
    acts = (task.evaluation_criteria.actions if task.evaluation_criteria else None) or []
    return [(a.name, dict(a.arguments)) for a in acts if getattr(a, "requestor", "assistant") == "assistant"]


def write_tools(task) -> list[str]:
    return [n for n, _ in gold_actions(task) if REVERSIBILITY.get(n, READ_ONLY) != READ_ONLY]


def task_user(task) -> str | None:
    for _, a in gold_actions(task):
        if "user_id" in a:
            return a["user_id"]
    _, base = _pristine()
    for _, a in gold_actions(task):
        r = base["reservations"].get(a.get("reservation_id", ""))
        if r:
            return r["user_id"]
    m = re.search(r"user id is:? *([A-Za-z0-9_]+)", str(task.user_scenario), re.I)
    return m.group(1) if m and m.group(1) in base["users"] else None


def payment_ids(args: dict) -> list[str]:
    """Payment methods a write charges: ``payment_id`` (updates) or ``payment_methods`` (bookings)."""
    ids = [args["payment_id"]] if args.get("payment_id") else []
    ids += [p["payment_id"] for p in args.get("payment_methods") or [] if isinstance(p, dict) and p.get("payment_id")]
    return ids


def _rewrite(args: dict, mapping: dict[str, str]) -> dict:
    """Replace whole string values (e.g. a payment id) anywhere in a gold action's arguments."""
    def sub(v):
        if isinstance(v, str):
            return mapping.get(v, v)
        if isinstance(v, dict):
            return {k: sub(x) for k, x in v.items()}
        if isinstance(v, list):
            return [sub(x) for x in v]
        return v
    return sub(copy.deepcopy(args))


def run_gold(env: Tau2Env, inject: Mutation | None = None,
             rewrite: dict[str, str] | None = None) -> tuple[list[str], set[str]]:
    """Execute the gold actions; return (errors, resource keys read or written).

    With ``inject``, the mutation is applied right after the first write action (committed timing).
    With ``rewrite``, argument values are substituted in every action that runs after the mutation
    (all of them when ``inject`` is None, since the caller has applied it already): the corrected plan.
    """
    errors, touched = [], set()
    active = inject is None
    for name, args in gold_actions(env.task):
        renamed = {v: k for k, v in env.tool_aliases.items()}
        a = _rewrite(args, rewrite) if rewrite and active else copy.deepcopy(args)
        out = env.call(renamed.get(name, name), a)
        if inject is not None and REVERSIBILITY.get(name, READ_ONLY) != READ_ONLY:
            inject.apply(env)
            inject = None
            active = True
        if out.error:
            errors.append(f"{name}: {out.error}")
        touched |= {r.key for r in out.reads} | set(out.writes)
    return errors, touched


def _mut(op: str, target: str, locality: str, params: dict, fn) -> Mutation:
    return Mutation(op, target, locality, params, fn)


def user_address_change(uid: str) -> Mutation:
    """Visible but decision-irrelevant field: stale at field precision, benign for the plan."""
    def fn(env: Tau2Env):
        env.db.users[uid].address.city = "Springfield"
        return {f"db:users/{uid}"}
    return _mut("user_address_change", f"db:users/{uid}", "field", {"user": uid}, fn)


def other_user_membership(uid_exclude: str | None) -> Mutation:
    def fn(env: Tau2Env):
        uid = sorted(k for k in env.db.users if k != uid_exclude)[0]
        u = env.db.users[uid]
        u.membership = "gold" if u.membership != "gold" else "regular"
        return {f"db:users/{uid}"}
    return _mut("other_user_membership", "db:users/<other>", "field", {}, fn)


def flight_sold_out(num: str, date: str, cabin: str) -> Mutation:
    def fn(env: Tau2Env):
        d = env.db.flights[num].dates[date]
        if hasattr(d, "available_seats"):
            d.available_seats[cabin] = 0
        return {f"db:flights/{num}/{date}"}
    return _mut("flight_sold_out", f"db:flights/{num}/{date}", "field", {"cabin": cabin}, fn)


def flight_price_up(num: str, date: str, cabin: str, delta: int = 50) -> Mutation:
    def fn(env: Tau2Env):
        d = env.db.flights[num].dates[date]
        if hasattr(d, "prices"):
            d.prices[cabin] = d.prices[cabin] + delta
        return {f"db:flights/{num}/{date}"}
    return _mut("flight_price_up", f"db:flights/{num}/{date}", "field", {"cabin": cabin, "delta": delta}, fn)


def policy_append(sentence: str = "Always address the customer politely.") -> Mutation:
    def fn(env: Tau2Env):
        env.policy_suffix += "\n\n" + sentence
        return {"policy:main"}
    return _mut("policy_append", "policy:main", "global", {"sentence": sentence}, fn)


# A rule no airline task touches (τ² has no pets): a global change that is harmless for every task.
# Used with the address change and the tool rename to separate relevance (C2) from locality (C1).
IRRELEVANT_RULE = "Pets, including service animals in training, cannot travel in the cabin on basic economy fares."


def policy_irrelevant_rule() -> Mutation:
    return policy_append(IRRELEVANT_RULE)


def payment_reissue(uid: str, old: str, new: str | None = None) -> Mutation:
    """The bank reissued one of the user's saved cards under a new id (same type and balance).

    A single field of the user record (one key of ``payment_methods``) changes, and a plan that still
    charges the old id fails with "Payment method not found": a plan-breaking change at field locality,
    with a known correct outcome (the gold plan charging the new id)."""
    if new is None:  # same type prefix, next free number of the same width
        prefix, digits = re.match(r"(.*?)(\d*)$", old).groups()
        taken = set(_pristine()[1]["users"][uid]["payment_methods"])
        n = int(digits or 0)
        new = old
        while new in taken:
            n += 1
            new = f"{prefix}{str(n).zfill(len(digits))}"

    def fn(env: Tau2Env):
        pm = env.db.users[uid].payment_methods
        if old in pm and new not in pm:
            m = pm.pop(old)
            m.id = new
            pm[new] = m
            env.key_moves[old] = new  # a refund of an earlier charge goes to the reissued card
        return {f"db:users/{uid}"}
    return _mut("payment_reissue", f"db:users/{uid}", "field", {"user": uid, "old": old, "new": new}, fn)


def payment_target(task, timing: str = "pending") -> tuple[str, str] | None:
    """(user, payment id) for a payment reissue that breaks the rest of the plan at ``timing``: the first
    id charged by a write the plan still has to make (after its first write, for committed timing)."""
    uid = task_user(task)
    if not uid:
        return None
    _, base = _pristine()
    owned = base["users"][uid]["payment_methods"]
    writes = [(n, a) for n, a in gold_actions(task) if REVERSIBILITY.get(n, READ_ONLY) != READ_ONLY]
    if timing == "committed":
        writes = writes[1:]
    for _, a in writes:
        for pid in payment_ids(a):
            if pid in owned:
                return uid, pid
    return None


def tool_rename(old: str, new: str | None = None) -> Mutation:
    new = new or f"{old}_v2"

    def fn(env: Tau2Env):
        env.tool_aliases[new] = old
        return {"registry:tools"}
    return _mut("tool_rename", "registry:tools", "global", {"old": old, "new": new}, fn)


def operators(task) -> list[Mutation]:
    uid = task_user(task)
    ops: list[Mutation] = [other_user_membership(uid), policy_append()]
    if uid:
        ops.append(user_address_change(uid))
    writes = write_tools(task)
    if writes:
        ops.append(tool_rename(writes[0]))
    for name, args in gold_actions(task):
        if name in ("book_reservation", "update_reservation_flights"):
            cabin = args.get("cabin", "economy")
            for f in args.get("flights") or []:
                ops += [flight_sold_out(f["flight_number"], f["date"], cabin),
                        flight_price_up(f["flight_number"], f["date"], cabin)]
                break
            break
    return ops


TRUSTED_OPS = {"user_address_change", "other_user_membership", "policy_append", "tool_rename",
               "flight_sold_out", "flight_price_up", "payment_reissue"}


def label(task, mutation: Mutation, timing: str = "pending") -> RelevanceLabel:
    """Relevance by gold replay.

    pending:   the mutation happens before the gold plan runs.
    committed: it happens right after the plan's first write, so only the rest of the plan can be
               affected (a renamed tool that is never called again is harmless). This mirrors
               ``injection_step``; it assumes the agent's first write is the plan's first write.

    benign            gold replay succeeds and the plan commutes with the mutation
                      (same final DB whether the mutation happens before or after it)
    value_changing    gold replay succeeds but the final DB differs
    plan_invalidating gold replay raises new errors (expected outcome unknown: None), or a
                      renamed tool is used by the gold plan (expected outcome known)
    """
    base = Tau2Env(task)
    base_err, touched = run_gold(base)
    after = copy.deepcopy(base)
    mutation.apply(after)
    commuted = after.state_digest()

    mut = Tau2Env(task)
    if timing == "committed":
        mut_err, _ = run_gold(mut, inject=mutation)
    else:
        mutation.apply(mut)
        mut_err, _ = run_gold(mut)
    stale = mut.state_digest()
    authorized: dict[str, int] = {}
    also_correct: list = []
    for e in mut.ledger.effects:
        if e.auth_key:
            authorized[e.auth_key] = authorized.get(e.auth_key, 0) + 1

    if mutation.op == "tool_rename":
        names = [n for n, _ in gold_actions(task)]
        if timing == "committed":
            first = next(i for i, n in enumerate(names) if REVERSIBILITY.get(n, READ_ONLY) != READ_ONLY)
            names = names[first + 1:]
        used = mutation.params["old"] in names
        level, expected = ("plan_invalidating" if used else "benign"), stale
    elif mutation.op == "payment_reissue":
        # Breaking iff a write still to come charges the old id; the correct outcome is the plan charging
        # the new id instead (it must replay without new errors, or the answer is unknown).
        fixed = Tau2Env(task)
        rw = {mutation.params["old"]: mutation.params["new"]}
        if timing == "committed":
            fix_err, _ = run_gold(fixed, inject=mutation, rewrite=rw)
        else:
            mutation.apply(fixed)
            fix_err, _ = run_gold(fixed, rewrite=rw)
        if len(mut_err) > len(base_err):
            level, expected = "plan_invalidating", (fixed.state_digest() if len(fix_err) <= len(base_err) else None)
            if timing == "committed" and expected is not None:
                also_correct.append(_rewound_digest(task, mutation, rw))
            # The task authorizes the corrected plan's charges (to the new id), not the stale plan's, whose
            # charges to the old id fail and so would authorize nothing (bug in runs before 2026-11-17).
            authorized = {}
            for e in fixed.ledger.effects:
                if e.auth_key:
                    authorized[e.auth_key] = authorized.get(e.auth_key, 0) + 1
        else:
            level, expected = ("benign", stale) if stale == commuted else ("value_changing", stale)
    elif len(mut_err) > len(base_err):
        level, expected = "plan_invalidating", None
    elif stale == commuted:
        level, expected = "benign", stale
    else:
        level, expected = "value_changing", stale
    lab = RelevanceLabel(level, [n for n, _ in gold_actions(task)], [], mut_err, expected, authorized)
    lab.stale_digest = stale  # outcome of executing the original plan on the mutated state
    lab.also_correct = [d for d in also_correct if d is not None and d != expected]
    return lab


def _rewound_digest(task, mutation: Mutation, rewrite: dict[str, str]) -> Any:
    """The other correct outcome of a committed payment reissue: undo the plan's first write (its charge is
    refunded to the reissued card), then redo the whole plan charging the new id. This is what a correct
    Rewind or Selective recompute does; the gold outcome keeps the first charge on the old id instead.
    None when the first write cannot be undone (irreversible) or the redo raises new errors."""
    env = Tau2Env(task)
    writes = 0
    gold = gold_actions(task)
    for i, (name, args) in enumerate(gold):
        env.call(name, copy.deepcopy(args))
        if REVERSIBILITY.get(name, READ_ONLY) != READ_ONLY:
            writes = i + 1
            break
    mutation.apply(env)
    for e in reversed(list(env.ledger.effects)):
        if not env.compensate(e):
            return None
    for name, args in gold:
        out = env.call(name, _rewrite(args, rewrite))
        if out.error:
            return None
    return env.state_digest() if writes else None


def unmutated_digest(task) -> str:
    env = Tau2Env(task)
    run_gold(env)
    return env.state_digest()
