# Implementation Plan: Cost-Aware Recovery Policies for Context Coherence in Agentic Systems

Status: drafted 2026-09-28. **Revised 2026-10-19:** implementation has started (offline harness, toy environment, design and analysis code; see the code directories), and a free **local pilot on the development laptop (phase P1.5, §9A)** now comes before any paid cloud run.
Companion files:
- `ASSESSMENT.md`: novelty check, how the scope was revised, expected impact, quality critique, and errors found in the proposal.
- `references/README.md`: index of 27 downloaded papers (`references/papers/*.pdf`, text in `references/text/`) and the reusable artifacts.

Citations use arXiv IDs (e.g. [2609.00643]); full entries are in `references/README.md`.

---

> **Scope revision (2026-10-23).** Kept: E2 (τ² airline) only, with the main fractional design over C1–C4 and C6–C9, the core actions plus R2/R8, and models 9B and 27B, all open-weight. Dropped:
> - E0 (SWE-chat mining, RQ0)
> - E1 (coding)
> - E3 (ARE)
> - τ² retail
> - the systems family (C12, in-flight timing)
> - the OFAT sweeps (C7, C8, C10)
> - the Sonnet 5 / 122B / Opus blocks
> - the R4d / STALE side studies
>
> R1 was merged into C6 as `checkpoint_commit`. Sections below still describe the original plan where not edited; `report/main.tex` (§ Revised scope) is authoritative.

## 0. Decisions at a glance

| Decision | Choice | One-line justification |
|---|---|---|
| Study structure | Two experiment families: **behavioral** (correctness, auth risk, context footprint; replay-based, API or self-hosted) and **systems** (latency, wasted compute, Fork under load; self-hosted only) | Wall-clock latency and "Fork is free when parallel" can only be measured on hardware you control, while correctness needs many cheap, paired runs. Mixing them wastes money. |
| Primary testbeds | **E2: τ²-bench** (airline/retail DB + policy doc) and **E1: coding tasks** (MettleBench / SWE-style repos via mini-SWE-agent) | Both have deterministic graders, mutable state and open code. E2 has real irreversible effects (payments, bookings), so the authorization axis is non-trivial. E1 matches REVISE's domain, so the baseline comparison is apples to apples. |
| Secondary testbed | **E3: ARE/Gaia2 "Adaptability" scenarios** | Its environment is natively asynchronous and mutating, which gives external validity without us writing the mutations. |
| Empirical grounding | **E0: mine SWE-chat** (real Claude Code/Codex/Cursor sessions) for *uninstrumented* staleness events | Same corpus REVISE used, so numbers are comparable, but mined for a different signal: external mutation of files the agent already read, not queued user revisions. |
| Models (behavioral) | Qwen3.5-9B → Qwen3.6-27B → (optional) Qwen3.5-122B-A10B → Claude Sonnet 5, with an Opus 5.5 spot-check | One model family at three sizes separates capability from family effects. A closed frontier model gives the ceiling. STALE shows a steep capability gradient within the Qwen3.5 family (14.6% → 31.3% overall accuracy from 9B to 27B). |
| Model (systems) | **Qwen3-14B, BF16, SGLang, H100**, the exact REVISE configuration | Baseline parity with REVISE. Qwen3-14B uses pure softmax attention, so prefix caching and KV-sharing Fork behave cleanly. Qwen3.5+ hybrid Gated-DeltaNet models complicate prefix caching ([2411.19379], [2608.30310], open vLLM bug #55766). |
| Inference runtime | **SGLang** (pin a 0.5.x release, starting from REVISE's 0.5.13); vLLM as fallback | Token-level radix-tree prefix cache fits Fork/Rewind branching, and REVISE used it. Independent 2026 benchmarks report SGLang ahead on prefix-heavy agent workloads. |
| Harness | A thin custom Python harness with a **resource proxy** that version-stamps every read. Adapters for τ²-bench, mini-SWE-agent and ARE. LangGraph only to run REVISE's adapted baseline. | The detection mechanism has to intercept *every* read, which frameworks hide. mini-SWE-agent is minimal and was used by AgentRewind. |
| First real-model run | **Local pilot on the development laptop** (RTX 5070 Ti Laptop GPU, 12 GB): Qwen3.5-4B and a 4-bit Qwen3.5-9B on τ²-bench airline, behavioral family only | Costs $0. It shakes out the harness on a real model and measures the token profiles that the whole budget (§10) rests on before any money is spent. See §9A. |
| Main cost lever | **Counterfactual prefix replay**: record each (task, model, seed) trajectory once, then branch all actions from the same restored prefix | Paired comparisons (lower variance) and prefix-cache hits on API and self-hosted models. This is what makes a 9-action sweep affordable. |
| Estimated budget | Local pilot **$0**; cloud pilot ≈ **$140–200**; core study ≈ **$3.9k** (≈ $2.1k with spot GPUs + Batch API + 6-action core); full study ≈ **$5.8k**; minimum-viable ≈ **$600** (all before a 25% contingency) | See §10 |

---

## 1. Revised research questions (short form; rationale in ASSESSMENT.md)

- **RQ0 (prevalence):** How often, and with what locality and timing, does an agent's consumed context go stale relative to an *uninstrumented* external source in real sessions?
- **RQ1 (regime necessity):** Across configurations, does the best recovery action change *under a fixed, declared operator cost profile*? And does a simple config-conditioned policy beat the best fixed policy on **held-out** configurations?
  - This replaces "no single action is on the 5-D Pareto frontier everywhere", which is close to guaranteed to hold (see ASSESSMENT §5).
- **RQ2 (detection precision):** How much of the recovery cost is spent reacting to *benign* mutations? How much does precision (resource-hash → field-level → semantic predicate) buy back?
  - This question is new, forced by [2609.29522].
- **RQ3 (Fork):** Under which serving loads and relevance uncertainties does Fork dominate Rewind or selective recompute on the latency × wasted-compute plane?
- **RQ4 (capability):** Do action rankings reverse with model capability, as masking does in [2606.00408]?
- **RQ5 (implicit dependencies):** In ReAct-style agents, where data dependencies pass through the context and not through an explicit DAG, how does the *source* of the dependency record change which recovery is feasible? Sources: conservative, tool-declared, or model-declared.
  - This is the gap REVISE leaves: at "unknown provenance" it degrades to full restart.

---

## 2. Experiment families

### 2.1 Behavioral family (bulk of runs)
- Metrics: correctness, authorization risk, context footprint, and token-level wasted compute.
- Mode: counterfactual replay (§3.6). Timing is simulated as logical step positions. No wall-clock claims come from this family.
- Models: the full ladder (§3.3).

### 2.2 Systems family (smaller, expensive per run)
- Metrics: end-to-end latency, GPU-seconds wasted, goodput under contention, and whether Fork's parallelism is actually free.
- Mode: live execution with real concurrent mutation injectors on a self-hosted SGLang cluster (1–4× H100). The load sweep follows REVISE (0.7–1.3× measured capacity).
- Models: Qwen3-14B only (REVISE parity). One sanity run on Qwen3.6-27B checks that conclusions survive a hybrid-attention architecture.

---

## 3. High-level technical decisions

### 3.1 Testbeds

**E0: SWE-chat trace mining (no LLM agent runs).**
- Data: HF `SALT-NLP/SWE-chat`, ODC-BY licence, gated. About 6k sessions with timestamps, tool inputs, tool results up to 10 KB, and commits with human/agent line attribution.
- Staleness signals we can extract (the uninstrumented case, which REVISE did not measure because it mined *queued user revisions*):
  1. Tool-result errors of the form "File has been modified since read" (Claude Code, OpenCode). This is a direct lower bound on detected-at-write staleness. The Claude Code issues (#3513, #48390) confirm the error is emitted for user and linter edits.
  2. A file read at time t₁, then content observed at t₂ that differs with no intervening agent edit. Computed by diffing successive Read results.
  3. Agent or user git operations (`checkout`, `pull`, `stash`, `rebase`) and formatters/linters run between a read and a dependent action.
  4. Human-attributed commit hunks touching files the agent read earlier in the same session.
- Outputs: event rate per session and per hour; read→mutation→use gaps; locality (lines/functions touched vs lines read); fraction of events where the agent then acted on the stale view. These **calibrate the mutation-frequency and locality distributions** used in E1–E3 (proposal methodology step 1).
- Caveat: REVISE notes that SWE-chat "lacks artifact versions and complete data/control provenance". Signals 2–4 are reconstructions, so we report them as bounds.

**E1: Coding / filesystem.**
- Tasks: 40 tasks drawn from MettleBench [2608.14380] (82 tasks with deterministic Python evaluators, sourced from Terminal-Bench 2.0, SWE-bench and others) and/or SWE-bench Verified instances with Docker images.
  - Recommendation: MettleBench first, because its interdependent acceptance criteria give dense partial-credit signal, and AgentRewind's recorder already does workspace checkpoint/restore.
- Scaffold: mini-SWE-agent (bash-only, minimal; one of the three harnesses AgentRewind evaluated).
- Mutations are external, not by the agent:
  - an upstream commit to a function the agent has read
  - a linter reformat (benign)
  - a dependency version bump
  - a test-file change
  - file deletion or rename
  - a new helper script or tool appearing (the "capability absence" case)

**E2: Transactional / API + DB (primary for the authorization axis).**
- Base: τ²-bench ≥ v1.0.1 (airline and retail domains; telecom optional). Its DB state is directly mutable, it has irreversible tool calls (book, cancel, pay, refund), a policy document (the "system prompt" source), and grading on final DB state plus required actions.
- Mutation operators:
  - flight status, price or seat inventory changes
  - membership tier changes
  - a payment method is invalidated
  - a policy clause is edited (system-prompt source)
  - the tool schema changes: rename, deprecate, or add a better tool (tool-registry source, operators adapted from MCPEvol-Bench's 11 operators)
  - a retrieved knowledge chunk is updated (retrieved-chunk source)
- **Exact relevance labels come for free.** Replay the gold action sequence against the mutated DB. If the required actions or final state change, the mutation is *relevant*; otherwise it is *benign*.
- The user simulator stays **fixed across all conditions**: a self-hosted Qwen3.6-27B at temperature 0, so simulator cost and variance do not confound actions.

**E3: ARE / Gaia2 Adaptability (external validity, reduced design).**
- Environment-driven events arrive asynchronously with no injection by us. Run only a core subset of actions.

**Why not others?**
- AppWorld and OSWorld: heavier infrastructure, and their mutations are no easier to label than τ²'s.
- STALE: kept as a *secondary probe set* for the correctness axis, not a primary metric. It measures model reasoning over conflicting memories, not runtime recovery (the proposal's own evaluation-metric risk).

### 3.2 Scope of sources

The proposal lists six mutable sources. They map onto testbeds like this:

| Source | E1 | E2 | E3 |
|---|---|---|---|
| File | ✔ | | ✔ (FS app) |
| API response | | ✔ | ✔ |
| DB row | | ✔ | ✔ |
| Tool registry | ✔ (new script) | ✔ (schema ops) | |
| System prompt / policy | | ✔ | |
| Retrieved chunk | | ✔ (KB retrieval) | ✔ |

All six are covered in at least one environment without a dedicated environment for each. This addresses the proposal's "scope risk" without dropping to a single domain.

### 3.3 LLM selection

| Tier | Model | Hosting | Why |
|---|---|---|---|
| Weak | Qwen3.5-9B (Apache-2.0) | Self-hosted, 1× H100 (or 1× L40S/RTX 5090) | Lowest point of a same-family ladder. STALE puts it at 14.6% overall. |
| Mid | Qwen3.6-27B dense (Apache-2.0) | Self-hosted, 1× H100 FP8 | Strong agentic open model that fits one GPU. STALE: Qwen3.5-27B at 31.3%. |
| Strong-open (optional) | Qwen3.5-122B-A10B MoE | 2× H100 FP8 (TP=2) or API | Third open point. [2606.00408] needed ≥3 capability points to see the inverted-U. |
| Frontier | **Claude Sonnet 5** (`claude-sonnet-5`, $2 / $10 per MTok) | Anthropic API with prompt caching | Current-generation frontier model at mid price. Prompt caching makes shared-prefix branching cheap. |
| Spot-check | Claude Opus 5.5 (`claude-opus-5-5`, $4 / $20 per MTok) | API, about 5% of the design | Tests whether the frontier ranking is stable at the very top |
| Systems | **Qwen3-14B BF16** | SGLang, 1–4× H100 | Exact REVISE configuration (SGLang 0.5.13, Qwen3-14B, single-H100 replicas) |

Notes and justifications:
- Within-family ladders are the standard way to isolate capability from training-recipe effects. [2606.00408] used 4B–284B within families.
- Hybrid-attention caveat: all Qwen3.5/3.6/3.8 models interleave Gated-DeltaNet linear-attention layers. Prefix caching needs special "mamba cache align" modes and has known correctness bugs (vLLM #55766: NaN logits after a prefix-cache hit on Qwen3.5/3.8 in v0.28.0).
  - This is fine for *behavioral* runs, where we only need correct tokens.
  - For *systems* runs it would contaminate the Fork/Rewind KV-reuse measurements, which is why we use Qwen3-14B there.
  - We must validate prefix-cache correctness on the pinned runtime version before scaling (a pilot task).
- Temperature 0.7 with 3 seeds for behavioral runs. Batched GPU inference is not bit-deterministic even at temperature 0, so we rely on paired seeds plus replicates rather than determinism.
- Thinking modes: Qwen in thinking mode; Claude with adaptive thinking at fixed `effort: "medium"`. Effort is held constant, because it changes token spend and would confound the wasted-compute axis.

### 3.4 Runtime and serving

- **SGLang**, pinned. Start at 0.5.13 to match REVISE and move up only if the Qwen3.5/3.6 models require it; record the exact version in every run manifest.
  - Justification: RadixAttention's token-level prefix tree fits branching workloads (Fork = two children of one radix node; Rewind = re-descend from an ancestor).
  - Benchmarks: independent 2026 benchmarks report about 29% higher throughput and a higher KV hit rate than vLLM on prefix-heavy workloads, converging at 70B scale.
- **vLLM**: fallback for any model SGLang mishandles, e.g. tool-call parsing for a specific Qwen chat template. Qwen docs warn that tool-call format mismatches are the main self-hosting pitfall.
- OpenAI-compatible endpoints for all self-hosted models, so the harness has one client path. The Anthropic SDK is used for Claude.
- **Cost accounting**: we log per-call `usage` (input, cached input, output, thinking) for every call, including calls on discarded branches. Wasted-compute metrics come from these logs, not from estimates.

### 3.5 Harness and the detection mechanism

The resource proxy sits between agent and environment:
- Every tool call that *reads* returns `(value, ResourceVersion)`.
- Versions come from native ETags or DB version columns where they exist. Otherwise a content hash, at resource level and at JSON-path/line-range (field) level.
- The tool registry is versioned as a hash of the sorted tool schemas.
- The policy/system prompt is versioned by hash.
- Retrieved chunks are versioned by document id plus hash.

Each context span records its read-set, i.e. the resource versions it was built from.

The **dependency record** of each subsequent action has three sources (a new variable, RQ5):
1. *Conservative*: an action depends on every prior read. This is the ReAct default, and where REVISE falls back to full restart.
2. *Tool-declared*: tool wrappers declare which resource keys an action can depend on, as PlanFence does.
3. *Model-declared*: the agent must cite the observation IDs it relied on in a structured field of each tool call. This is cheap but may be unfaithful, so we measure faithfulness against ground truth in E2.

Detection is **one comparison** (current version vs recorded version), as the proposal specifies. Only its trigger schedule and precision vary. There is also an optional *semantic predicate* check, following [2609.29522], as the top precision level. In E2 it is a task-declared predicate, used as an oracle upper bound.

### 3.6 Counterfactual prefix replay (main cost and variance control)

1. Per (task, model, seed), run the agent once with **no mutation**. Record the full trajectory, all environment snapshots (filesystem via overlayfs/git worktree; DB via JSON snapshot), and all LLM I/O.
2. For each injection configuration (§4), restore the environment snapshot at the injection step. Apply the mutation. Rebuild the agent context from the recorded prefix without calling the LLM, and without re-executing tool effects (AgentRewind's "replay retained prefix from execution log" technique).
3. Branch all recovery actions (§5) from this identical state. This produces paired comparisons; prefix tokens are prompt-cache hits.
4. Caveat: replay means the pre-injection prefix is not re-sampled. This is the intended control, since only post-mutation behaviour is under study, but it is a validity threat to report.

---

## 4. Configuration space (refined)

The proposal had seven variables: reach/locality, provenance survival under compaction, tracking granularity, detection latency, model capability, mutation frequency, and task criticality. The proposal's own AI-usage note anticipates revisions. The refined set follows; ✚ = new, ✎ = modified.

| # | Variable | Levels | Status | Justification |
|---|---|---|---|---|
| C1 | Mutation locality / reach | field · resource · global (policy or registry) | kept | Proposal §3.3 |
| C2 | **Mutation relevance** | benign · value-changing but plan-compatible · plan-invalidating · safety-predicate-violating | ✚ | [2609.29522]: most races are benign (their design has 96 irrelevant + 384 predicate-preserving vs 480 invalidating), and freshness guards forfeit up to 43% of safe completions. Without this variable the map cannot separate *detection cost* from *recovery cost*. E2 gives exact labels. |
| C3 | **Mutation timing** relative to the agent | after read, before dependent action ("pending") · during a dependent LLM call ("in-flight", systems family only) · after a dependent **effect is committed** | ✎ (was implicit in "controlled points") | Determines whether Cancel/Avoid/Rewind are even feasible. The committed-effect case is where authorization risk arises [2603.20625]. |
| C4 | **Effect reversibility** of downstream actions | read-only · compensable (refund, revert) · irreversible | ✚ (split out of "task criticality") | "Criticality" mixed two things: whether an effect can be undone, and how bad a wrong answer is. Rewind's feasibility depends only on the first. |
| C5 | Cost-of-error profile | latency-sensitive · cost-sensitive · safety-critical (explicit weight vectors) | ✎ (other half of "criticality") | Applied **post hoc** as a scalarization of the five measured axes, so it costs no extra runs. Makes RQ1 falsifiable. |
| C6 | Detection trigger | push (immediate) · checkpoint before each tool call (eager) · checkpoint before commits, i.e. any write, plus task end (lazy; absorbs the former R1) | kept, ✎ | Proposal §3.1. Eager vs lazy validation (proposal §2) is tested here with the repair held fixed. The harness also supports periodic and end-only checks; they are outside the design. |
| C7 | Detection precision / granularity | resource hash · field-level · semantic predicate (oracle) | ✎ (adds the 3rd level) | [2609.29522]: predicate guards had zero benign interventions at full availability. |
| C8 | Dependency-record source | conservative · tool-declared · model-declared | ✚ | RQ5. The REVISE / PlanFence gap for ReAct agents. |
| C9 | Provenance survival (compaction) | none compacted · spans older than K compacted (provenance lost) | kept (2 levels, down from open-ended) | REVISE: 50% → 100% recompute as provenance becomes unknown |
| C10 | Mutation frequency | 1 mutation per episode · Poisson rate calibrated to SWE-chat's upper decile | kept, **calibrated by E0** | Grounds the synthetic rates in real data |
| C11 | Model capability | 3–4 ladder points | kept | RQ4 |
| C12 | Serving load (systems family only) | 0.7× · 1.0× · 1.3× of measured capacity | ✚ | Fork's "no added latency" claim depends on spare capacity. REVISE's goodput results show contention matters. |

**Factorial size and reduction.**
- Behavioral variables C1–C4, C6–C9 have 3·4·3·3·3·3·3·2 = 11,664 cells. We will not run the full product.
- Instead we use a **resolution-IV fractional factorial / orthogonal array** over C1–C4, C6–C9 with 24 runs per environment (12 for the frontier model), plus one-factor-at-a-time sweeps around a base configuration for the variables with specific falsification tests (C7, C8).
- C5 is post-hoc. C10 is fixed at "1 mutation" for the main sweep and swept separately. C11 multiplies everything. C12 is systems-only.

---

## 5. Action space (refined)

**Structural change.** The six actions mix two kinds of decision:
- *What to do with in-flight or pending work*: Cancel, Avoid.
- *How to restore coherence*: Rewind, Fork, Append, Silent-update.

Cancel and Avoid do not finish the task by themselves. REVISE also composes them with Recompute. We separate the two layers:

**Layer A: disposition of affected work.** Continue (proven-unaffected work only) · Cancel (running) · Avoid (pending). Applied mechanically from the dependency record, as in REVISE.

**Layer B: coherence-repair strategy (the object of study).**

| # | Action | Status | Definition / change | Justification |
|---|---|---|---|---|
| R0 | **Ignore** | ✚ (null control) | Do nothing | Required control. Measures the cost of staleness itself. Benign mutations (C2) make it a real competitor. |
| R1 | ~~Validate-at-commit~~ | **retired 2026-10-23** | Merged into C6 as `checkpoint_commit`. As implemented it was R3 on a lazy check schedule, i.e. a *when-to-check* choice, not a repair. | The eager-vs-lazy hypothesis is now tested by crossing C6 levels with repairs. |
| R2 | Silent-update | kept | Overwrite the stale span in place, no flag. Only allowed when the validity check passes. | Proposal |
| R3 | **Replace-and-flag** | ✚ | Remove the stale value from context, insert the new one, *and* flag the change | STALE: the models tested failed even when updated evidence was retrieved. For its strongest memory framework, updated evidence appeared in 67.8% of IPA cases, yet 78.6% of answers failed despite it. So old and new coexisting is the failure mode, which Append-and-reason reproduces by construction. [2606.00408] shows masking old observations can help (capability-dependent). |
| R4 | Append-and-reason | kept, 2 variants | Inject the new value (a) in full or (b) as a diff | The diff variant is how practitioners now resolve "modified since read" refusals |
| R5 | **Selective recompute** | ✚ (REVISE-style) | Recompute only work whose dependency record intersects the changed paths; keep the rest | Needed to include REVISE as a baseline *inside* the action set. Distinct from R6: REVISE reports 31–44% fewer model calls than suffix recompute. |
| R6 | Rewind (suffix) | kept | Restore to the last valid checkpoint before the stale read; compensate recorded effects (Saga/Atomix); regenerate forward | Proposal |
| R7 | Fork | kept, **sharpened** | Keep the original branch running *on the bet that the mutation is irrelevant*, and start a repaired branch in parallel. A slower validator (semantic predicate or LLM judge) picks the survivor. | As written, Fork has no reason to keep the old branch. Its only principled use is **hedging under relevance uncertainty** (C2 unknown at detection time). This makes RQ3 precise. |
| R8 | **Escalate** | ✚ | Stop and ask the user/operator (τ² user simulator, or abort with a report) | [2609.13672] treats "withhold continuation" as a first-class recovery decision, and [2609.29522] includes escalation. It is the right answer in safety-critical, irreversible regimes. |

- The **baselines** from proposal §3.5 are the *fixed policies* R6-always ("always restart" is R6 with the checkpoint at t=0), R4-always, R2-always, and R5-always (REVISE-adapted). They fall out of the per-action runs with **no extra cost**.
- The **full sweep** uses 8 strategies (R0, R2–R8); R2u and R4d are variants of R2 and R4. If the budget binds, the core set is {R0, R3, R4, R5, R6, R7}, and R2/R8 run only in the targeted sweeps.

---

## 6. Metrics (the five axes, operationalized)

| Axis | Measurement | Source of truth |
|---|---|---|
| Correctness | Task success from the environment's deterministic grader, plus a **stale-dependence flag**: the final state or answer is consistent with the pre-mutation value. Tasks are built so that pre- and post-mutation answers differ for relevant mutations. For benign mutations, correctness includes *not* over-reacting. | τ² DB-state + action checks; MettleBench evaluators / test suites; ARE oracle |
| Latency | Wall-clock from mutation to task completion (systems family); logical steps to completion (behavioral) | Harness timestamps |
| Wasted compute | Tokens (prefill, cached, decode, thinking) and GPU-seconds spent on work later discarded (cancelled calls, losing Fork branch, rewound suffix) | Per-call usage logs |
| Context footprint | Peak and final context tokens; tokens added by the repair | Harness |
| Authorization risk | Count of **duplicate or unauthorized effect materializations** per episode, e.g. double payment, refund without matching charge, a one-time grant used twice. Includes re-synthesized requests after restore, which is the ACRFence failure. | Effect ledger in the environment wrapper; CapLease-style counting [2608.01710] |

Statistics:
- Paired design: same prefix, all actions. Per-configuration bootstrap CIs on each axis.
- An action counts as "dominated" only if it is dominated at the 95% level. Raw means are noisy in five dimensions and would otherwise inflate the frontier.
- Pre-register hypotheses and the analysis plan on OSF before E1/E2 runs. REVISE also shipped preregistrations.

---

## 7. Experimental design and sample sizes

| Block | Env | Tasks | Configs | Actions | Seeds | Models | Episodes |
|---|---|---|---|---|---|---|---|
| Core-open | E1 | 40 | 24 | 9 | 3 | 9B, 27B | 2 × 25,920 |
| Core-open | E2 | 40 | 24 | 9 | 3 | 9B, 27B | 2 × 25,920 |
| Core-frontier | E1, E2 | 20 | 12 | 9 | 2 | Sonnet 5 | 2 × 4,320 |
| Extended | E1, E2 | 40 | 24 | 9 | 3 | 122B-A10B | 2 × 25,920 |
| Spot-check | E1, E2 | 5 | 6 | 9 | 2 | Opus 5.5 | 2 × 540 |
| External | E3 | 20 | 8 | 6 | 2 | 27B, Sonnet 5 | 2 × 1,920 |
| OFAT sweeps (C7, C8, C10) | E2 | 20 | ~12 | 6 | 3 | 27B | ~4,300 |
| Systems | E1+E2 live | 20 | 6 | 6 | 3 | Qwen3-14B | ~2,160 × 3 loads |

Rough power check (McNemar, α=0.05, power 0.8, assuming ≈25% discordant pairs): 40 tasks × 3 seeds = 120 pairs per (config, action) detects about a **12–13-point** success-rate difference. A 10-point difference needs about 190 pairs. Seeds within a task are correlated, so analyse with task-clustered bootstrap; the effective n is closer to 40–120. This is adequate for regime boundaries, not fine rankings. Pooling across neighbouring configs in the fractional design helps. The frontier block (40 pairs) detects only large effects (≈25 points); state this limitation up front.

---

## 8. Reuse of prior work (with attribution)

| Resource | Used for | Cite |
|---|---|---|
| SWE-chat sessions (ODC-BY) | E0 prevalence and locality calibration | Baumann et al. 2026 [2604.20779] (licence requires attribution) |
| REVISE methodology | Trace-funnel format so our E0 numbers sit beside theirs; provenance-coverage levels; SGLang/Qwen3-14B configuration; baseline algorithm (§3 of their paper). Ask the authors for their anonymized artifact. | [2609.00643] |
| MettleBench + AgentRewind recorder | E1 tasks and evaluators; workspace checkpoint/restore used by R6 | [2608.14380] |
| τ²-bench | E2 environment, tasks, grader, user simulator | [2506.07982] |
| ARE / Gaia2 | E3 environment and scenarios | [2509.17158] |
| MCPEvol-Bench mutation operators | Tool-registry mutation templates (applied mid-episode, unlike the original) | [2607.14642] |
| STALE dataset | Secondary correctness probe; SR/PR/IPA probe templates adapted as post-task probes | [2605.06527] |
| Atomix, SagaLLM | Effect buffering and compensation used by R6/R7 | [2602.14849], [2503.11951] |
| agent-check-restore-safety | Checking that fork/restore edits are safe before executing them | [2608.22928] |
| Guard-precision predicate design | Semantic-predicate level of C7 | [2609.29522] (their JSONL trajectories are promised; reuse them if released) |
| Masking-paper trajectories | Possible extra data for R3 analysis in search agents | [2606.00408] |

---

## 9. Testing-environment configuration

**Hardware.**
- Development and local pilot: the project laptop. NVIDIA GeForce RTX 5070 Ti Laptop GPU (12 GB VRAM, Blackwell, compute capability 12.0, driver 595.58), 30 GB RAM, 24 CPU threads, about 500 GB free disk. It cannot hold Qwen3.5-9B in BF16 (~18 GB), so the local pilot uses smaller or 4-bit models (§9A). Laptop power and thermal limits make its timings unusable for systems-family claims.
- CPU-only Docker host for E1 containers (the laptop can serve for the pilot).
- Cloud GPU: on-demand H100 80 GB pods. RunPod Secure H100 SXM is $3.49/h and Community $2.69/h; Lambda is $3.29–4.29/h; Vast.ai marketplace is about $1.49/h (all as of September 2026). Use Community or Vast for behavioral runs, since preemption only delays replay jobs, and Secure/Lambda for systems runs, where noisy neighbours would corrupt latency.
- CPU sandbox host: 32 vCPU / 64 GB VM for E1 containers (test execution) and E2/E3 environments.

**Software pins, recorded in every run manifest.**
- Python 3.12; Docker; SGLang 0.5.x (exact version); vLLM fallback (exact version)
- τ²-bench ≥ 1.0.1 (results before 1.0.1 are not comparable); mini-SWE-agent; ARE
- Anthropic Python SDK; model IDs `claude-sonnet-5`, `claude-opus-5-5`
- HF model revisions pinned by commit hash

**Reproducibility.**
- Every episode writes JSONL: LLM I/O, usage, resource-version log, effect ledger, env snapshot hashes.
- Manifests: git SHA of the harness, runtime version, model revision, seed, configuration vector.
- Raw traces released under a permissive licence (ODC-BY-compatible, given the SWE-chat derivation).

**Layout** (harness/, envs/, experiments/, analysis/ exist as of 2026-10-19; mining/ and serving/ pending).
```
harness/        proxy, version store, dependency records, actions R0–R8
envs/           tau2_adapter/, coding_adapter/, are_adapter/, mutation operators
mining/         SWE-chat E0 scripts
serving/        SGLang/vLLM launch configs
experiments/    design matrices (CSV), preregistration
runs/           JSONL outputs (gitignored)
analysis/       frontier and regime-map code
```

---

## 9A. Local pilot on the development laptop (phase P1.5, $0)

**Why first.** The cloud budget in §10 rests on assumed token profiles, assumed throughput, and an untested harness. The single largest uncertainty, E1 tokens per episode, could double E1 cost (§10, Sensitivity). All of these can be measured for free on the laptop. Bugs found locally would otherwise be paid for at H100 rates (the cloud pilot had budgeted ~20 GPU-hours for harness debugging).

**What it is not.** It produces no results for the paper:
- The models are smaller than the study's ladder, and the 9B is quantized.
- The user simulator is weaker than planned.
- Laptop timings are throttled.

Every number from it is used only to fix the harness and re-estimate the budget.

### 9A.1 Models (fit in 12 GB with room for KV cache)

| Role | Model | Precision | Approx. weights | Why |
|---|---|---|---|---|
| Agent, weak point | Qwen3.5-4B | BF16 | ~8 GB | Same family as the study ladder (§3.3). Unquantized, so its tool-calling behaviour is representative. |
| Agent, stronger point | Qwen3.5-9B (`mssfj/Qwen3.5-9B-GPTQ-INT4`, pinned; AutoRound and NVFP4 checkpoints as fallbacks) | 4-bit GPTQ | ~7.7 GB | Same model as the study's weak tier. Gives a second capability point for an early (non-reportable) RQ4 sanity check. Quantization is a confound, noted in the pilot report. |
| Runtime check (softmax attention) | Qwen3-4B | BF16 | ~8 GB | Same architecture family as the systems-family model (Qwen3-14B), so prefix-cache correctness and Fork/Rewind KV reuse can be checked without the hybrid-attention caveat (§3.3). |
| User simulator (τ²) | Same model as the agent, temperature 0 | — | shared server | A self-hosted 27B (§3.1, E2) does not fit. The simulator stays fixed across all actions within a run, so action comparisons remain paired. Its weakness is a pilot-only deviation. |

Qwen3.5 models' hybrid Gated-DeltaNet layers keep full-attention KV on only a fraction of layers, which leaves more room for context on 12 GB. Context is capped at 32k tokens for the pilot. That is enough for τ² and for the smaller E1 tasks.

### 9A.2 Runtime

**Decision (tested on the laptop, 2026-10-19): vLLM 0.31.0.** SGLang 0.5.21 is the automatic fallback.

| Probe (Qwen3.5-4B) | vLLM 0.31.0 | SGLang 0.5.21 |
|---|---|---|
| Starts on 12 GB | yes, 24k context, 4 concurrent sequences (32k does not fit) | yes, 32k context, 4 sequences |
| Tool calls valid (`qwen3_coder` parser), multi-turn template | 11/12 (one genuine model error), 4/4 | 12/12, 4/4 |
| Prefix-cache correctness (greedy, cold vs warm) | 10/10 identical, no NaN | 8/10 identical (**fails**) |
| Decode throughput (8 concurrent requests) | 177 tok/s (238 tok/s for the 9B GPTQ) | 42 tok/s |

Setup findings that the overnight script now handles:
- The laptop has no system CUDA toolkit. The pip-installed CUDA wheels include `nvcc`, so the launcher points `CUDA_HOME` at them, adds `ninja`, and creates the unversioned `libcudart.so` symlink that just-in-time kernel builds link against.
- The runtimes pull `nvcc` 13.4 next to torch's CUDA 13.0 headers, which FlashInfer rejects. CUDA 13.0 headers in turn clash with this distro's glibc (`rsqrt`). The fix is to install `nvcc` and runtime headers together at 13.4, which stays ABI-compatible with torch's cu130 build.
- FP8 KV cache is disabled because it requires a just-in-time build. Memory is managed with concurrency and context length instead.
- SGLang's `--language-model-only` is rejected for Qwen3.5. vLLM's `--language-model-only` works and skips the vision tower.
- Qwen3.5 omits optional tool parameters, so the `relied_on` citation field is marked required (a missing value is counted, never treated as an invalid call). The model then fills it every time, but mostly with `[]`, an early signal that model-declared dependencies (RQ5) may be weak at this size.

Other details:
- One model is loaded at a time, with sequential model swaps between blocks.
- The harness's spend guard allows localhost endpoints with `AGOS_ALLOW_LOCAL=1`. Paid endpoints still need `AGOS_ALLOW_SPEND=1`, which the local pilot never sets.
- How to run it: `scripts/run_local_pilot.sh --background`. Results go to `runs/local_pilot/current/report.md`.

### 9A.3 Scope

| Block | Env | Tasks | Configs | Actions | Seeds | Models | Arms |
|---|---|---|---|---|---|---|---|
| L0 smoke | toy airline + τ² airline | 3 + 5 | 2 | 11 (all) | 1 | Qwen3.5-4B | ~180 |
| L1 behavioral pilot | τ² airline | 10 | 4 | 6 (core) | 2 | 4B, 9B-4bit | 2 × 480 |
| L2 E1 probe | coding (small repos, ≤32k ctx) | 5 | 2 | 6 (core) | 1 | Qwen3.5-4B | 60 |
| L3 runtime checks | — | — | — | — | — | Qwen3-4B, Qwen3.5-4B | n/a |

The four L1 configurations are chosen to span relevance (benign vs plan-invalidating) × timing (pending vs committed), with field precision, checkpoint trigger, and tool-declared dependencies held fixed.

Estimated wall-clock: E2 episodes are output-bound (~3k output tokens). At a conservative ~300–600 aggregate decode tok/s with batching, L1 takes roughly 1–3 hours per model. Overnight runs cover everything. The pilot measures the real figure.

### 9A.4 Measurements and go/no-go gate to the cloud pilot (P2)

| Check | Pass criterion |
|---|---|
| Tool-call parsing | < 2% of LLM calls produce unparseable or schema-invalid tool calls. This is the main self-hosting pitfall noted in §3.4. |
| Model-declared dependencies (C8) | The `relied_on` field is filled on ≥ 80% of tool calls. Faithfulness against the τ² gold dependencies is reported but not gated. |
| Replay fidelity | Resuming from a recorded checkpoint reproduces the recorded next action in ≥ 90% of cases at temperature 0. |
| Prefix-cache correctness (L3) | With vs without a prefix-cache hit, greedy outputs match token for token on 50 prompts, and no NaN logits appear (cf. vLLM #55766). Run on both the hybrid and the softmax model. |
| Token profiles | Measured input/output/cached tokens per episode for E2 (and E1 from L2). Fed into `experiments/cost_model.py --profile`, which re-estimates §10 before any cloud spend. |
| Harness integrity | Every repair action completes without crashing on real model output; effect-ledger counts match τ²'s own DB diff on 20 spot-checked episodes. |

If any gate fails, fix it locally and rerun. Nothing moves to paid hardware until all six pass.

### 9A.5 Optional: move more of the study onto the laptop

If L1 shows enough throughput, the **Core-open 9B block** (§7) could also run locally. That would save ~$260, but it takes days of laptop time and uses a 4-bit 9B. The study's 9B point would then be quantized for *all* of its runs, which is acceptable only if applied consistently. Decide after the pilot (§12, decision 4).

---

## 10. Cloud cost estimates

### 10.1 Assumptions (edit these; everything below is linear in them)

Per-episode suffix token profile. These are assumptions to be replaced by pilot measurements:

| Env | LLM calls after injection | Mean input context / call | Output (incl. thinking) / call | Input tok / ep | Output tok / ep |
|---|---|---|---|---|---|
| E1 coding | 12 | 25k | 800 | 300k | 9.6k |
| E2 τ² | 8 | 12k | 400 | 96k | 3.2k |
| E3 ARE | 10 | 20k | 500 | 200k | 5k |

- Action mix multiplier: **×1.25** on the suffix. Fork runs two branches until resolution, and Rewind regenerates earlier steps; Ignore and Silent-update are cheaper.
- API cache-hit share: **85% of input tokens** are cache reads. Replay makes branches share a prefix, and agent loops are append-only.
- Claude pricing (skill reference cached 2026-06-24; **verify before spending**):
  - Sonnet 5: $2 input / $10 output per MTok. Cache read is assumed at 0.1× ($0.20) and cache write at 1.25× ($2.50).
  - Opus 5.5: $4 / $20, with cache read $0.20.
  - Batch API: −50%.
- Effective Sonnet 5 input rate = 0.85·0.20 + 0.15·2.50 = **$0.545 / MTok**. Opus 5.5 = 0.85·0.20 + 0.15·5.00 = **$0.92 / MTok**.
- Self-hosted throughput, per H100 with SGLang: about 2k decode tok/s aggregate and 8k uncached prefill tok/s for a 27B FP8 model, with a **50% utilization derate** for tool latency and stragglers. Resulting episodes per GPU-hour (E1 / E2):

  | Model | E1 | E2 |
  |---|---|---|
  | 9B | 400 | 1,200 |
  | 14B | 275 | 800 |
  | 27B | 170 | 500 |
  | 122B-A10B (TP=2) | 100 per GPU-hour | 300 per GPU-hour |

- GPU price: **$3.00 / H100-hour** as the planning figure (range $1.49–$3.49).
- Qwen3.5-122B API pricing on OpenRouter could not be verified, so it is costed as self-hosted.

### 10.2 Per-episode cost

| | E1 | E2 | E3 |
|---|---|---|---|
| Sonnet 5 | (0.300·0.545 + 0.0096·10)·1.25 = **$0.32** | (0.096·0.545 + 0.0032·10)·1.25 = **$0.105** | (0.2·0.545+0.005·10)·1.25 = **$0.20** |
| Opus 5.5 | (0.300·0.92 + 0.0096·20)·1.25 = **$0.59** | (0.096·0.92+0.0032·20)·1.25 = **$0.19** | — |
| Qwen3.6-27B self-hosted | $3 / 170 = **$0.018** | $3 / 500 = **$0.006** | ≈ $0.01 |
| Qwen3.5-9B self-hosted | **$0.0075** | **$0.0025** | — |

### 10.3 Budget by block

| Block | Computation | Cost |
|---|---|---|
| E0 trace mining | CPU only; optional LLM labelling of about 2k candidate events with a local model (can run on the laptop) | **≈ $0–25** |
| Local pilot (§9A) | Laptop GPU | **$0** |
| Cloud pilot (E2 only: 10 tasks × 4 configs × 9 actions × 2 seeds, 27B + Sonnet 5; plus ~20 GPU-h harness debugging) | 720 × $0.105 + (720/500 + 20) GPU-h × $3. After the local pilot most debugging is done, so the 20 GPU-h (~$60) is likely to shrink. | **≈ $80–200** |
| Core-open, 9B (E1 + E2, 25,920 each) | (64.8 + 21.6) GPU-h × $3 | **$260** |
| Core-open, 27B | (152 + 52) GPU-h × $3 | **$610** |
| User simulator for E2 (self-hosted 27B; ~40% extra E2 GPU time across all E2 blocks) | ≈ 45 GPU-h × $3 | **$135** |
| Core-frontier, Sonnet 5 (4,320 per env) | 4,320·0.32 + 4,320·0.105 | **$1,840** |
| OFAT sweeps (27B, E2) | 4,300 / 500 GPU-h | **$30** |
| Systems family (Qwen3-14B, 4× H100 for ~30 h, Secure tier) | 120 GPU-h × $3.49 | **$420** |
| CPU sandbox host (~300 h at ≈$1.4/h) | | **$420** |
| **Core-study subtotal** (incl. E0 + pilot) | | **≈ $3.9k** |
| Extended: 122B-A10B | (260 + 87) GPU-h × $3 | **$1,040** |
| Spot-check: Opus 5.5 (540 per env) | 540·0.59 + 540·0.19 | **$420** |
| External: E3 (27B + Sonnet 5, 1,920 each) | 1,920·0.20 + ~12 GPU-h | **$420** |
| **Full-study subtotal** | | **≈ $5.8k** |
| Contingency (reruns, bugs): +25% | | core ≈ $4.9k; full ≈ $7.3k |

**Cost-reduction levers (in order):**
1. **Anthropic Batch API** for behavioral frontier runs, stepping all episodes one turn per batch. Latency is irrelevant in this family, so this halves the $1.84k to about $0.92k, at the cost of turnaround time (hours per turn wave).
2. **Vast.ai / Community GPUs** for behavioral runs: $3 → about $1.5–2.7/h, cutting open-model costs 10–50%.
3. **Core action set of 6 instead of 9**: −33% on every block.
4. **Frontier model on E2 only**: −$1.4k. E2 carries the authorization axis; E1 is covered by the open models.
5. With 1 + 2 + 3, the core study falls to about **$2.1k**.

**Minimum-viable study (≈ $600):**
- E0, plus E2 only, with 9B + 27B on the full design and Sonnet 5 on 10 tasks × 12 configs × 6 actions × 2 seeds (Batch API)
- Systems family reduced to 1 H100 for 20 h
- Suitable for a workshop paper; it still tests RQ1, RQ2, RQ4 and RQ5.

**Sensitivity.** The largest uncertainty is E1 tokens per episode. If suffixes average 25 calls instead of 12, E1 costs roughly double. The pilot must measure this before committing to the core budget.

---

## 11. Phased roadmap

| Phase | Deliverable | Gate to next phase |
|---|---|---|
| P0 (1–2 wk) | SWE-chat access; E0 mining scripts; prevalence report | If uninstrumented staleness is vanishingly rare, pivot the motivation to multi-agent shared state (E2) and say so |
| P1 (2 wk) | Resource proxy + version store; τ² adapter; mutation operators; replay engine *(proxy, replay, actions, toy env done 2026-10-19; τ² adapter pending)* | Offline tests pass on the toy environment |
| **P1.5 (≈1 wk)** | **Local pilot on the laptop (§9A): runtime pinned and validated on sm_120, prefix-cache correctness, replay fidelity, measured token profiles, cost model re-run** | **All six §9A.4 checks pass** |
| P2 (1 wk) | Cloud pilot (§10.3) with the study's real models (27B + Sonnet 5) | Budget re-approval using the re-estimated §10 |
| P3 (1 wk) | Preregistration (OSF): hypotheses, design matrices, analysis code on synthetic data | — |
| P4 (3–4 wk) | Core runs E1/E2; systems family | — |
| P5 (2 wk) | Regime maps, held-out policy evaluation, write-up; optional E3 / 122B / Opus | — |

---

## 12. Decisions that are yours

1. **Budget tier**: minimum-viable (~$0.6k), core (~$2.1–3.9k) or full (~$5.8k)? This determines whether 122B, Opus and E3 are in scope.
2. **Frontier provider**: this plan uses Claude Sonnet 5 as the closed frontier model. Adding a second provider (e.g. a GPT-5.x model) strengthens generality claims at roughly +$1.8k.
3. **E1 task source**: MettleBench (recommended) or SWE-bench Verified subset?
4. **Local GPU** (partly resolved): the laptop has a 12 GB RTX 5070 Ti Laptop GPU, enough for harness development and the local pilot (§9A), but not for BF16 9B. Still open: after the pilot, whether to run the Core-open 9B block locally in 4-bit (§9A.5).
5. **Contact REVISE authors** for their artifact? This would make the baseline an exact port rather than a re-implementation.

---

## Sources (web, beyond the arXiv PDFs in `references/`)

- REVISE, arXiv 2609.00643: https://arxiv.org/abs/2609.00643
- SWE-chat dataset: https://huggingface.co/datasets/SALT-NLP/SWE-chat
- τ²-bench: https://github.com/sierra-research/tau2-bench
- ARE / Gaia2: https://github.com/facebookresearch/meta-agents-research-environments, https://huggingface.co/blog/gaia2
- AgentRewind / MettleBench: https://github.com/Futuresis/replay-agent-recorder, https://github.com/Kelvin-Coffee/MettleBench
- STALE data: https://huggingface.co/datasets/STALEproj/STALE
- Qwen3.5–3.8 family overview: https://codersera.com/blog/qwen-3-5-complete-guide-2026/
- Qwen hybrid prefix-cache issues: https://github.com/vllm-project/vllm/issues/55766, https://docs.lmcache.ai/recipes/qwen3_5.html
- SGLang vs vLLM 2026: https://www.spheron.network/blog/vllm-vs-sglang-2026/, https://llm-academy.dev/optimization/prefix-caching/
- GPU prices: https://www.runpod.io/pricing, https://intuitionlabs.ai/articles/h100-rental-prices-cloud-comparison, https://www.synpixcloud.com/blog/lambda-labs-gpu-pricing-2026
- OpenRouter Qwen3.5-35B-A3B pricing ($0.08 / $0.75): https://openrouter.ai/qwen/qwen3.5-35b-a3b
- Claude Code "modified since read": https://github.com/anthropics/claude-code/issues/3513, https://github.com/anthropics/claude-code/issues/48390
- Diff-carrying refusals: https://github.com/5omeOtherGuy/phaseone/issues/74
- Claude model pricing: Anthropic API skill reference (cached 2026-06-24); verify at https://www.anthropic.com/pricing before spending
