# Assessment: Novelty, Revised Scope, Impact and Quality

Companion to `PLAN.md`. Papers are cited by arXiv ID; see `references/README.md`, where PDFs and text
extracts are available locally for checking every claim below.
Literature search date: 2026-09-28. This subfield publishes weekly, so re-run the search before any submission.

---

## 1. The revised proposal in one paragraph

An agent's context window is an uninstrumented cache over external state. We (i) **measure** how often it
goes stale in real coding-agent sessions (SWE-chat), using a signal different from REVISE's; (ii) build a
**mutation-injection harness** on τ²-bench, coding tasks and ARE that separates *detection* (one
version-comparison mechanism, at varying precision and schedule) from *repair* (nine strategies spanning
mechanical, model-mediated, speculative and human-escalation repairs); and (iii) produce a **regime map**
of which repair is best under declared operator cost profiles, as functions of mutation relevance,
timing, effect reversibility, dependency-record source and model capability. A config-conditioned policy
is tested against the best fixed policy on held-out configurations.

---

## 2. Novelty check

### 2.1 Papers that overlap, and what they leave open

| Paper | Overlaps with proposal claim | What it does *not* do (our remaining space) |
|---|---|---|
| **REVISE** [2609.00643], Sep 2026 | Validity-guided recovery; cost/correctness trade-off; version-tagged provenance; trace mining of SWE-chat | Only structured DAG workflows with complete provenance (LangGraph, LLMCompiler). Mined *queued user revisions*, not external mutations. All recovery is mechanical (no model judgment, no Fork, no escalation). Single timeline. No authorization-risk axis beyond effect safety. One model (Qwen3-14B). |
| **Stale Does Not Mean Unsafe** [2609.29522] | Version-based detection vs semantic guards; availability/safety trade-off; replanning and escalation after a block | Compares **guards** (detection at commit), not repair strategies. Small models (3–8B). Synthetic infrastructure tasks. Its key finding (version guards over-block 92–95% of benign races) is an **input** to our design; our RQ2 builds on it. |
| **PlanFence** [2609.03340] | Dependency-scoped validation of plans against changed records; one replan, then block | A protocol with one fixed repair (replan once). Multi-agent shared memory, not third-party sources. No comparison of repair actions. Qwen3.5-35B only. |
| **Token Coherence** [2603.15183] | **Already maps MESI onto multi-agent LLM artifact sync** | Simulation of token savings in synchronization. Does not recover already-consumed reasoning. **The proposal's "classical connection" is therefore not novel as a framing and must cite this.** |
| **Invalidation Contracts** [2609.00243] | Version stamps and cache-control semantics for agent memory | Cross-episode memory of API error fixes, not in-flight context |
| **AgentRewind** [2608.14380] | Rewind action (context + workspace) | Triggered by the agent's own errors, not external mutation. Cannot undo external effects. |
| **Recoverability as a System Primitive** [2609.13672] | Recovery as an explicit choice among permitted actions, including withholding | A contract/architecture; small deterministic challenges; no cost trade-off map |
| **Checkpoint/Fork/Restore/Merge exact checking** [2608.22928] | "Fork" as an execution edit | Safety *checker* for edits, not Fork as a hedging recovery action |
| **Masking Stale Observations** [2606.00408] | "Regime map" as the deliverable; capability-dependent reversal | Context management in search agents, not external mutation recovery |
| **Claude Code / OpenCode (practice)** | File-level version stamps checked at write time ("modified since read"); diff-carrying refusals | Only at the *write* boundary and only for files. Reasoning that already consumed the stale read is never revisited. |

### 2.2 Verdict on each novelty claim in the original proposal

| Original claim | Verdict | Revision |
|---|---|---|
| "No mechanism in current agent frameworks tracks this dependency or notices when it breaks" | **Overstated.** Production coding agents stamp file reads; PlanFence, Atomix and the guard paper track read-sets. | "No mechanism tracks the dependency of *already-generated reasoning and pending decisions* on external reads, or repairs that reasoning; existing checks fire only at write/commit time." |
| Cache-coherence framing is new | **Not novel alone** (Token Coherence, Invalidation Contracts) | Keep the analogy but make the contribution the **inverted cost model** plus the empirical recovery comparison. Cite both. |
| "No published system frames the problem as cost-aware recovery" | **Partially overtaken.** REVISE, the guard paper and Recoverability all frame costed recovery decisions. | Narrow it to: no work compares **heterogeneous repair strategies** (mechanical vs model-mediated vs speculative vs escalation) across a controlled configuration space for **uninstrumented** sources. |
| Fork is "absent from every adjacent published system" | **Holds for Fork as a recovery action** (moderate confidence). Speculative parallel branches exist for acceleration (SPORK, Speculative Actions) and for isolation (Atomix). | Define Fork precisely as *hedging under relevance uncertainty* (PLAN §5, R7). That definition does appear to be new. |
| Append-and-reason is absent from REVISE | True, but model-mediated repair exists (PlanFence replan; diff-carrying refusals in practice) | Not a novelty claim; it is a comparison arm |
| Regime map instead of a single policy | Form is not new ([2606.00408]); the application is | Fine as is |

### 2.3 What is novel after revision (ranked by confidence)

1. **Prevalence of uninstrumented staleness in real agent traces** (E0). REVISE measured queued user revisions; nobody has published the rate at which *external* changes (human edits, linters, git operations) invalidate what an agent already read. This is high-confidence novel, cheap, and valuable regardless of later results.
2. **Detection precision × repair strategy interaction** (RQ2). The guard paper studies detection only; REVISE studies repair only, under perfect detection. The joint cost is unstudied.
3. **Dependency-record source for context-mediated dependencies** (RQ5). REVISE collapses to full restart without provenance. Whether *model-declared* dependencies are faithful enough to enable selective recompute in ReAct agents is open and practically important.
4. **Head-to-head comparison of mechanical, model-mediated, speculative and escalation repairs** with an authorization-risk axis, on standard benchmarks.
5. **Fork as relevance hedging** (moderate confidence; a narrow contribution).

**Residual novelty risk: high.** Four of the closest papers appeared between 2026-08-25 and 2026-09-12. Mitigations:
- Prioritise E0 (fast, novel) and RQ2/RQ5 (least covered).
- Consider an early workshop version or preprint.
- Set a weekly arXiv alert on "stale" + "agent" + "recovery/revision".

---

## 3. How and why the scope changed (summary; details in PLAN §4–5)

**Configuration space.**
- Added **mutation relevance** (benign → safety-violating), **effect reversibility** (split from "criticality"), **dependency-record source**, and **serving load**.
- Made **timing** explicit.
- Turned "criticality" into post-hoc **operator cost profiles**.
- Added a **semantic-predicate** precision level.
- Each addition traces to a specific empirical finding: [2609.29522], [2603.20625], [2609.00643], REVISE's contention results.

**Action space.**
- Separated *disposition* (Continue / Cancel / Avoid) from *repair*.
- Added Ignore (control), Validate-at-commit (to test the eager-abort thesis instead of assuming it), Replace-and-flag (motivated by STALE and the masking paper), Selective recompute (REVISE as an in-set baseline) and Escalate.
- Sharpened Fork.

**Hypotheses.** Replaced the near-tautological Pareto-frontier hypothesis with scalarized, held-out tests (§5 below).

**Domains.**
- Kept breadth, but by coverage mapping: six sources over three environments, not six separate environments.
- Grounded mutation rates in SWE-chat.

---

## 4. Factual errors and weak spots found in the original proposal

1. **STALE is misquoted (Silent-update bullet, §3.2).** The proposal says models reach "only 32% accuracy where the right answer was present but unused 67.8% of the time".
   - What STALE's text actually says (see `references/text/2605.06527_STALE.txt`, lines ~330–455):
     - **32.0%** is the Type-I IPA score of STALE's *own proposed system* (CUPMem), not a baseline model.
     - **67.8%** is how often *updated evidence was retrieved* in IPA cases for the LightMem memory framework.
     - The statistic the argument needs is **78.6% failure despite the new evidence being retrieved** (IPA), or 56.1% / 99.0% for SR / PR.
     - The best overall model accuracy is 55.2% (Gemini-3.1-pro).
   - The finding also points the other way. STALE's failure mode is old and new values **coexisting** in context, which is exactly what Append-and-reason creates. Its remedy, CUPMem (8.7% → 68.0% for GPT-4o-mini), works by **write-side state adjudication**, i.e. replacing the stale value. That is closer to Silent-update or Replace-and-flag.
   - So STALE is evidence *for* overwrite-style repair and *against* naive appending. The proposal's use of it is inverted, and this should be corrected before anyone else reads the proposal.
2. **REVISE trace-mining is described as a template for staleness measurement,** but REVISE mined queued *user revisions* (657 sessions with queued-revision signals → 118 with observable work retained). External mutation is a different signal. Doing literally what REVISE did would measure the instrumented case again.
3. **The "classical connection" does not cite existing MESI-for-agents work** (Token Coherence) and similar framings (Invalidation Contracts).
4. **The eager-abort argument (§2) is asserted, not tested.** It rests on the idea that each LLM call is a long critical section. Validate-at-commit is now in the action set so the claim can fail.
5. **"Fork adds no wall-clock delay"** holds only with spare serving capacity. Under API pricing it doubles spend; under saturated self-hosting it delays other work (REVISE's contention results). Serving load is now a variable.
6. **Detection without relevance.** A pure version comparison cannot distinguish benign from harmful changes. [2609.29522] shows that is where most of the cost of version-based schemes goes. The original map would have folded detection over-reaction into "recovery cost".
7. Minor issues:
   - Several references lack authors.
   - The keyword "fault tolerance" is apt, but crash recovery is explicitly out of scope and should be stated.
   - [14] (Cost-Aware Speculative Execution) is cited for "checking in advance whether an action is safe". Its admissibility preconditions (side-effect-free / idempotent / stageable) do support this, but the wording should match.

---

## 5. Hypotheses and falsifiability (critique and fix)

- **Original central hypothesis: "no single action stays on the frontier across every configuration."**
  - With five axes this is almost guaranteed. Cheap actions (Silent-update, Ignore) win the cost axes and expensive ones (Rewind) win correctness, so the frontier nearly always contains ≥2 actions.
  - Its falsifier, "one action beats every other on every axis in every configuration", is practically impossible.
  - So the hypothesis cannot fail, and confirming it says little.
  - **Fix (in PLAN RQ1):** fix three declared operator cost profiles (weight vectors over the five axes). Test (a) whether the argmax action changes across configurations under *each* profile, and (b) whether a simple config-conditioned policy (e.g. a depth-2 decision tree over C1–C9) beats the best fixed policy on **held-out** configurations by a pre-registered margin.
  - This can genuinely fail: if the best fixed policy is within the margin, the regime map is not worth its complexity.
- **Fork falsifier.** "Fork does not outperform Rewind on wasted compute versus latency" compares two axes on which Fork is, by construction, worse on one and better on the other.
  - Fix: pre-register an exchange rate (e.g. $ per second of latency under the latency-sensitive profile), or test Fork's frontier membership specifically under high relevance uncertainty (C2 unknown at detection time).
- **Silent-update gating falsifier.** The comparison must name the fallback action used when the gate refuses. Otherwise the gated arm is undefined. Proposal: gated = Silent-update if valid, else R3.
- **Capability-reversal and granularity falsifiers** are well-formed as stated.

---

## 6. Expected impact

- **Practitioners (agent framework builders: Claude Code, OpenHands, LangGraph, MCP clients)**
  - Concrete guidance: which repair to apply when a stamped resource changes, conditioned on things a runtime can observe (reversibility, detection precision, whether dependencies are declared).
  - Today's practice is ad hoc: refuse at write, then re-read.
  - The E0 prevalence numbers alone tell builders whether this is worth engineering at all.
- **Researchers**
  - A reusable **mutation-injection extension of τ²-bench and coding tasks** with exact relevance labels. It fills a benchmark gap: MCPEvol mutates between versions, Gaia2's events are not labelled for relevance, and STALE is static text.
  - Benchmarks tend to be the most-cited artifact of papers like this.
- **Systems community**
  - Evidence on whether speculative parallel repair (Fork) is worth its compute under realistic serving load, which ties LLM serving (prefix sharing) to agent reliability.
- **Limits on impact**
  - Results from synthetic mutations may not transfer.
  - A regime map is less actionable than a policy (hence the held-out policy test).
  - Fast-moving competition may pre-empt parts of it.

**Plausible venues** (the proposal leaves the target open):
- Workshop tier, realistic with the core study: NeurIPS / ICLR agent workshops, MLSys / EuroMLSys workshops.
- Full paper: needs E0 to show non-trivial prevalence *and* a clear RQ2 or RQ5 insight.
  - MLSys or a systems venue if the systems family is strong.
  - COLM or ACL Findings if the behavioral findings (Replace-and-flag vs Append; model-declared dependency faithfulness) are strong.

---

## 7. Overall quality as a piece of research

| Criterion | Original proposal | After revision (this plan) | Notes |
|---|---|---|---|
| Problem significance | 4 / 5 | 4 / 5 | Real, recurring, under-measured. The practitioner evidence (constant "modified since read" churn) supports it. |
| Novelty | 2.5 / 5 | 3.5 / 5 | Framing and several actions have precedents. The prevalence measurement, detection×repair interaction and dependency-source questions are open. |
| Soundness of design | 2.5 / 5 | 3.5–4 / 5 | Hypotheses now falsifiable; relevance labels and a paired replay design remove the main confounds. Remaining threats: synthetic mutations, replay-prefix fixing, faithfulness of model-declared dependencies. |
| Clarity | 4 / 5 | — | Well-written; classical grounding is clear and useful. |
| Honesty / risk analysis | 4.5 / 5 | — | Unusually candid about REVISE and its own limits; pre-registerable predictions are a strength. |
| Feasibility for one student | 3 / 5 | 4 / 5 | Reuse of τ²-bench, MettleBench, SWE-chat and the AgentRewind recorder, plus replay, makes it tractable at $0.6–4k. |

**Bottom line.**
- As submitted, the proposal is a strong course proposal with a real problem and good systems intuition. Three things would draw reviewer pushback: a near-tautological central hypothesis, a misquoted key citation, and novelty claims that recent work has partly overtaken.
- With the revisions in `PLAN.md` it is a credible, fundable-by-a-student study. The most likely outcome is a solid workshop paper; there is a realistic path to a full paper if E0 and RQ2/RQ5 produce clear results.
- The single most valuable next step is E0: cheap, clearly novel, and it decides how strongly the rest is motivated.
