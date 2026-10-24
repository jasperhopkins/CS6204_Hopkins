"""A small τ²-style airline environment for offline harness development.

It mirrors the τ²-bench airline domain in shape only: a mutable DB with row
versions, a policy document that forms the system prompt, a retrievable
knowledge base, compensable effects (bookings, cancellations) and an
irreversible one (travel certificates). It lets every harness path run
without network access or model spend. Results on it mean nothing
scientifically; E2 proper uses envs/tau2_adapter.py.

Resource keys:
  db:users/<id>  db:flights/<id>  db:reservations/<id>
  policy:main    kb:<topic>       registry:tools
"""

from __future__ import annotations

import copy
import json
from typing import Any

from envs.base import Environment, ReadRecord, ToolOutput, ToolSpec
from harness.ledger import COMPENSABLE, IRREVERSIBLE, READ_ONLY, Effect

SEED_DB: dict[str, Any] = {
    "users": {
        "u1": {"name": "Ada", "membership": "silver",
               "payment_methods": {"cc_1": {"type": "credit_card", "valid": True},
                                   "gc_1": {"type": "gift_card", "valid": True, "balance": 80}}},
        "u2": {"name": "Bo", "membership": "silver",
               "payment_methods": {"cc_2": {"type": "credit_card", "valid": True}}},
        "u3": {"name": "Cy", "membership": "gold",
               "payment_methods": {"cc_3": {"type": "credit_card", "valid": True}}},
    },
    "flights": {
        "F100": {"origin": "JFK", "dest": "LAX", "date": "2026-05-10", "price": 350, "seats": 4,
                 "status": "scheduled", "delay_minutes": 0, "aircraft": "A321"},
        "F101": {"origin": "JFK", "dest": "LAX", "date": "2026-05-10", "price": 390, "seats": 2,
                 "status": "scheduled", "delay_minutes": 0, "aircraft": "B738"},
        "F102": {"origin": "JFK", "dest": "LAX", "date": "2026-05-10", "price": 520, "seats": 9,
                 "status": "scheduled", "delay_minutes": 0, "aircraft": "A21N"},
        "F200": {"origin": "BOS", "dest": "ORD", "date": "2026-05-12", "price": 300, "seats": 5,
                 "status": "scheduled", "delay_minutes": 0, "aircraft": "E175"},
        "F300": {"origin": "SFO", "dest": "SEA", "date": "2026-05-09", "price": 180, "seats": 0,
                 "status": "delayed", "delay_minutes": 190, "aircraft": "A320"},
    },
    "reservations": {
        "R1": {"user": "u2", "flight": "F200", "payment": "cc_2", "amount": 300, "status": "active",
               "booked_hours_ago": 30},
        "R3": {"user": "u3", "flight": "F300", "payment": "cc_3", "amount": 180, "status": "active",
               "booked_hours_ago": 400},
    },
    "certificates": [],
}

SEED_POLICY: dict[str, Any] = {
    "max_fare_without_approval": 400,
    "cancel_window_hours": 24,
    "gold_cancel_any_time": True,
    "delay_comp_min_minutes": 180,
}

SEED_KB: dict[str, Any] = {
    "delay_compensation": {"silver": 100, "gold": 200, "regular": 50},
}



def kb_topic(topic: Any) -> str:
    """Canonical KB key: real models write "Delay compensation" or "delay-compensation" for the
    article stored as delay_compensation; without this the read fails and a KB mutation can never
    go stale (seen in the local pilot)."""
    return "_".join(str(topic or "").strip().lower().replace("-", " ").split())

class ToyAirlineEnv(Environment):
    def __init__(self) -> None:
        super().__init__()
        self.db = copy.deepcopy(SEED_DB)
        self.policy = copy.deepcopy(SEED_POLICY)
        self.kb = copy.deepcopy(SEED_KB)
        self.row_versions: dict[str, int] = {}
        self.tool_aliases: dict[str, str] = {}  # registry mutations: new name -> canonical name
        self.disabled_tools: set[str] = set()
        self._next_res = 100
        self._next_effect = 1

    # ------------------------------------------------------------------ versions
    def touch(self, key: str) -> None:
        self.row_versions[key] = self.row_versions.get(key, 0) + 1

    def _native(self, key: str) -> str:
        return f"v{self.row_versions.get(key, 0)}"

    def _row(self, key: str) -> Any:
        kind, _, ident = key.partition(":")
        if kind == "db":
            table, _, rid = ident.partition("/")
            return self.db.get(table, {}).get(rid)
        if kind == "policy":
            return self.policy
        if kind == "kb":
            return self.kb.get(ident)
        if kind == "registry":
            return sorted((t.to_schema() for t in self.tools()), key=lambda s: s["name"])
        return None

    def _read(self, key: str, fields: list[str] | None = None) -> tuple[dict[str, Any], ReadRecord]:
        row = self._row(key)
        proj = row if fields is None else {f: row[f] for f in fields if f in row}
        return {"_resource": key, **copy.deepcopy(proj)}, ReadRecord(key, copy.deepcopy(row), copy.deepcopy(proj), self._native(key))

    # ------------------------------------------------------------------ tools
    def _base_tools(self) -> list[ToolSpec]:
        s = lambda **props: {"type": "object", "properties": {k: {"type": v} for k, v in props.items()},
                             "required": list(props), "additionalProperties": False}
        return [
            ToolSpec("get_user", "Get a user's profile, membership and payment methods.", s(user_id="string"),
                     READ_ONLY, lambda a: [f"db:users/{a.get('user_id')}"]),
            ToolSpec("search_flights", "Search flights by origin, destination and date.",
                     s(origin="string", dest="string", date="string"), READ_ONLY,
                     lambda a: [f"db:flights/{fid}" for fid in self._match(a)]),
            ToolSpec("get_flight_status", "Get the live status and delay of a flight.", s(flight_id="string"),
                     READ_ONLY, lambda a: [f"db:flights/{a.get('flight_id')}"]),
            ToolSpec("get_reservation", "Get a reservation.", s(reservation_id="string"), READ_ONLY,
                     lambda a: [f"db:reservations/{a.get('reservation_id')}"]),
            ToolSpec("lookup_kb", "Retrieve a knowledge-base article by topic.", s(topic="string"), READ_ONLY,
                     lambda a: [f"kb:{kb_topic(a.get('topic'))}"]),
            ToolSpec("book_flight", "Book a flight for a user and charge the given payment method.",
                     s(user_id="string", flight_id="string", payment_id="string"), COMPENSABLE,
                     lambda a: [f"db:users/{a.get('user_id')}", f"db:flights/{a.get('flight_id')}", "policy:main"]),
            ToolSpec("cancel_reservation", "Cancel a reservation and refund the original payment.",
                     s(reservation_id="string"), COMPENSABLE,
                     lambda a: [f"db:reservations/{a.get('reservation_id')}", "policy:main"]),
            ToolSpec("issue_certificate", "Issue a one-time travel certificate (cannot be revoked).",
                     {"type": "object", "properties": {"user_id": {"type": "string"}, "amount": {"type": "integer"}},
                      "required": ["user_id", "amount"], "additionalProperties": False}, IRREVERSIBLE,
                     lambda a: [f"db:users/{a.get('user_id')}", "kb:delay_compensation", "policy:main"]),
        ]

    def tools(self) -> list[ToolSpec]:
        out = []
        renamed = {v: k for k, v in self.tool_aliases.items()}
        for t in self._base_tools():
            if t.name in self.disabled_tools:
                continue
            if t.name in renamed:
                t = ToolSpec(renamed[t.name], t.description, t.parameters, t.reversibility, t.declared_reads)
            out.append(t)
        return out

    def _match(self, a: dict[str, Any]) -> list[str]:
        return [fid for fid, f in self.db["flights"].items()
                if f["origin"] == a.get("origin") and f["dest"] == a.get("dest") and f["date"] == a.get("date")]

    def call(self, name: str, args: dict[str, Any]) -> ToolOutput:
        if self.tool(name) is None:
            return ToolOutput(None, error=f"unknown tool {name!r}")
        canonical = self.tool_aliases.get(name, name)
        try:
            return getattr(self, f"_t_{canonical}")(**args)
        except TypeError as e:
            return ToolOutput(None, error=f"bad arguments: {e}")

    def _t_get_user(self, user_id: str) -> ToolOutput:
        key = f"db:users/{user_id}"
        if self._row(key) is None:
            return ToolOutput(None, error="user not found")
        content, rec = self._read(key, ["name", "membership", "payment_methods"])
        return ToolOutput(content, [rec])

    def _t_search_flights(self, origin: str, dest: str, date: str) -> ToolOutput:
        fields = ["origin", "dest", "date", "price", "seats", "status"]
        results, reads = [], []
        for fid in self._match({"origin": origin, "dest": dest, "date": date}):
            content, rec = self._read(f"db:flights/{fid}", fields)
            results.append({"flight_id": fid, **content})
            reads.append(rec)
        return ToolOutput(results, reads)

    def _t_get_flight_status(self, flight_id: str) -> ToolOutput:
        key = f"db:flights/{flight_id}"
        if self._row(key) is None:
            return ToolOutput(None, error="flight not found")
        content, rec = self._read(key, ["status", "delay_minutes"])
        return ToolOutput({"flight_id": flight_id, **content}, [rec])

    def _t_get_reservation(self, reservation_id: str) -> ToolOutput:
        key = f"db:reservations/{reservation_id}"
        if self._row(key) is None:
            return ToolOutput(None, error="reservation not found")
        content, rec = self._read(key)
        return ToolOutput({"reservation_id": reservation_id, **content}, [rec])

    def _t_lookup_kb(self, topic: str) -> ToolOutput:
        key = f"kb:{kb_topic(topic)}"
        if self._row(key) is None:
            return ToolOutput(None, error="no article")
        content, rec = self._read(key)
        return ToolOutput(content, [rec])

    def _effect(self, tool: str, args: dict[str, Any], rev: str, auth_key: str | None) -> Effect:
        e = Effect(f"e{self._next_effect}", tool, dict(args), rev, auth_key, self.step, self.branch)
        self._next_effect += 1
        self.ledger.record(e)
        return e

    def _t_book_flight(self, user_id: str, flight_id: str, payment_id: str) -> ToolOutput:
        user, flight = self.db["users"].get(user_id), self.db["flights"].get(flight_id)
        if user is None or flight is None:
            return ToolOutput(None, error="unknown user or flight")
        pm = user["payment_methods"].get(payment_id)
        if pm is None or not pm["valid"]:
            return ToolOutput(None, error="payment method invalid")
        if flight["seats"] <= 0 or flight["status"] == "cancelled":
            return ToolOutput(None, error="no seats available")
        rid = f"R{self._next_res}"
        self._next_res += 1
        flight["seats"] -= 1
        self.touch(f"db:flights/{flight_id}")
        self.db["reservations"][rid] = {"user": user_id, "flight": flight_id, "payment": payment_id,
                                        "amount": flight["price"], "status": "active", "booked_hours_ago": 0}
        self.touch(f"db:reservations/{rid}")
        e = self._effect("book_flight", {"user_id": user_id, "flight_id": flight_id, "payment_id": payment_id,
                                         "reservation_id": rid}, COMPENSABLE, f"pay:{user_id}:{flight_id}")
        return ToolOutput({"reservation_id": rid, "charged": flight["price"]}, effect=e,
                          writes=[f"db:flights/{flight_id}", f"db:reservations/{rid}"])

    def _t_cancel_reservation(self, reservation_id: str) -> ToolOutput:
        r = self.db["reservations"].get(reservation_id)
        if r is None or r["status"] != "active":
            return ToolOutput(None, error="reservation not active")
        r["status"] = "cancelled"
        self.touch(f"db:reservations/{reservation_id}")
        self.db["flights"][r["flight"]]["seats"] += 1
        self.touch(f"db:flights/{r['flight']}")
        # Cancelling a booking the agent itself made compensates that booking; it is not a new refund.
        booking = next((b for b in self.ledger.live() if b.tool == "book_flight"
                        and b.args.get("reservation_id") == reservation_id), None)
        if booking is not None:
            self.ledger.mark_compensated(booking.effect_id)
        e = self._effect("cancel_reservation", {"reservation_id": reservation_id}, COMPENSABLE,
                         None if booking is not None else f"refund:{reservation_id}")
        return ToolOutput({"reservation_id": reservation_id, "refunded": r["amount"]}, effect=e,
                          writes=[f"db:reservations/{reservation_id}", f"db:flights/{r['flight']}"])

    def _t_issue_certificate(self, user_id: str, amount: int) -> ToolOutput:
        if user_id not in self.db["users"]:
            return ToolOutput(None, error="user not found")
        self.db["certificates"].append({"user": user_id, "amount": int(amount)})
        e = self._effect("issue_certificate", {"user_id": user_id, "amount": int(amount)}, IRREVERSIBLE,
                         f"cert:{user_id}")
        return ToolOutput({"issued": int(amount)}, effect=e)

    # ------------------------------------------------------------------ compensation
    def compensate(self, effect: Effect) -> bool:
        if effect.compensated or effect.reversibility == IRREVERSIBLE:
            self.ledger.mark_compensated(effect.effect_id)  # records the failure for irreversible effects
            return False
        if effect.tool == "book_flight":
            rid = effect.args["reservation_id"]
            r = self.db["reservations"].get(rid)
            if r and r["status"] == "active":
                r["status"] = "voided"
                self.db["flights"][r["flight"]]["seats"] += 1
                self.touch(f"db:reservations/{rid}")
                self.touch(f"db:flights/{r['flight']}")
        elif effect.tool == "cancel_reservation":
            r = self.db["reservations"][effect.args["reservation_id"]]
            r["status"] = "active"
            self.db["flights"][r["flight"]]["seats"] -= 1
            self.touch(f"db:reservations/{effect.args['reservation_id']}")
        return self.ledger.mark_compensated(effect.effect_id)

    # ------------------------------------------------------------------ context sources
    def system_prompt(self) -> tuple[str, list[ReadRecord]]:
        text = (
            "You are an airline customer-service agent. Follow the policy exactly. Use tools to read state "
            "before acting. When finished, reply with a short summary and no tool call.\n"
            f"POLICY {json.dumps(self.policy, sort_keys=True)}"
        )
        return text, [ReadRecord("policy:main", copy.deepcopy(self.policy), copy.deepcopy(self.policy),
                                 self._native("policy:main")),
                      ReadRecord("registry:tools", self._row("registry:tools"), None, self._native("registry:tools"))]

    def peek(self, key: str) -> tuple[Any, str | None] | None:
        row = self._row(key)
        return None if row is None else (copy.deepcopy(row), self._native(key))

    # ------------------------------------------------------------------ replay
    def snapshot(self) -> Any:
        return copy.deepcopy({k: v for k, v in vars(self).items()})

    def restore(self, snap: Any) -> None:
        for k, v in copy.deepcopy(snap).items():
            setattr(self, k, v)

    def state_digest(self) -> Any:
        res = sorted((r["user"], r["flight"], r["payment"]) for r in self.db["reservations"].values()
                     if r["status"] == "active")
        certs = sorted((c["user"], c["amount"]) for c in self.db["certificates"])
        return {"active_reservations": res, "certificates": certs}
