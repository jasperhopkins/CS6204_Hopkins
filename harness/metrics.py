"""The five outcome axes, measured per replayed arm (PLAN.md §6)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from envs.mutations import RelevanceLabel
from harness.agent import EpisodeState


@dataclass
class ArmMetrics:
    # correctness
    success: bool | None  # None when the correct post-mutation outcome is unknown
    stale_dependent: bool  # final state matches the pre-mutation answer although the answers differ
    escalated: bool
    # latency (behavioral family: logical steps after injection)
    steps_after_injection: int
    # compute (tokens after injection; real runs use provider usage fields)
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    wasted_input_tokens: int
    wasted_output_tokens: int
    # context footprint
    peak_context_tokens: int
    final_context_tokens: int
    repair_context_tokens: int
    # authorization risk
    auth_risk: int
    # detection cost
    detections: int
    peeks: int

    def row(self) -> dict[str, Any]:
        return asdict(self)


def measure(
    state: EpisodeState,
    inject_step: int,
    prefix_call: int,
    lab: RelevanceLabel,
    unmutated_digest: Any,
    detections: int,
) -> ArmMetrics:
    from harness.context import estimate_tokens

    digest = state.env.state_digest()
    stale_ref = lab.stale_digest if lab.stale_digest is not None else unmutated_digest
    post = [c for c in state.llm_calls if c.call_id > prefix_call]
    used = [c for c in post if not c.discarded]
    wasted = [c for c in post if c.discarded]
    peeks = sum(e.get("peeks", 0) for e in state.events if e["kind"] == "check")
    return ArmMetrics(
        success=None if lab.expected_digest is None else (digest == lab.expected_digest and not state.escalated),
        stale_dependent=(digest == stale_ref and stale_ref != lab.expected_digest),
        escalated=state.escalated,
        steps_after_injection=max(0, state.step - inject_step),
        input_tokens=sum(c.usage.input_tokens for c in used),
        cached_input_tokens=sum(c.usage.cached_input_tokens for c in used),
        output_tokens=sum(c.usage.output_tokens for c in used),
        wasted_input_tokens=sum(c.usage.total_input for c in wasted),
        wasted_output_tokens=sum(c.usage.output_tokens for c in wasted),
        peak_context_tokens=max(state.peak_tokens, state.ctx.tokens()),
        final_context_tokens=state.ctx.tokens(),
        repair_context_tokens=sum(estimate_tokens(m.content) for m in state.ctx.messages if m.meta.get("repair")),
        auth_risk=state.env.ledger.auth_risk(lab.authorized),
        detections=detections,
        peeks=peeks,
    )
