# Roadmap to the final submission

Written 2026-11-24. Builds on the midpoint report (`report/main.tex`, Section 9) and replaces its
remaining-work list. Durations are working days; the final deadline still has to be filled in here: ______.

## Where we are

- Harness, τ² airline adapter, change monitor, effect ledger and replay engine: built, 58 offline tests.
- Local runs on the laptop GPU: Qwen3.5-4B (pilot 2 + 55% of the rerun), Qwen3.5-9B (L1, the L1x
  extension, L1r). About 2,800 arms in total, no crashes, all six validity checks passing.
- L1r (2026-11-16) gave the 9B 13 solved recordings on 8 tasks (was 4 on 4) and two new changes that
  separate relevance from locality. It also exposed two harness bugs, both fixed and committed
  (`a23fc97`): the card-reissue labels authorized nothing (risk scores inflated; rescored by
  `analysis/fix_auth.py`, no rerun needed), and an added policy line was never detected at field precision
  (E/F arms rerunning now).
- Findings that hold so far: ignoring a breaking change fails; Replace and flag recovers breaking changes
  at the lowest cost; rewinding after the agent acted lowers success; lazy checking recovers worse; the
  notice matters; and, new in L1r, without a notice the agent "repairs" a failed payment by charging a
  different card.

## Phase 1: finish local validation (now, about 1 week)

Goal: enough confidence in the harness that a cloud dollar buys a result, not a bug.

1. **L1r rerun**: done 2026-11-24 (280 arms, all ok; policy rule detected in every non-Ignore arm).
2. **4B rerun** (`ONLY=l1_small,summarize`, 216 arms left): running since 2026-11-24 15:18.
3. **H rerun** (14 arms): starts by itself when the 4B run ends (`runs/local_pilot/after_4b_h_rerun.sh`,
   log next to it). The audit found that undoing a charge after a card reissue brought the old card back
   (fixed in `tau2_adapter._revert`); afterwards rerun `analysis.fix_auth` (it also rescores 3 more H arms
   whose undo-and-redo outcome is now accepted) and the L1r figures.
4. **Harness confidence gate.** Before any cloud run, all of these must hold:
   - [x] every change type is detected when it should be, at every precision, and never when the changed
     resource was unread or the predicate says irrelevant (`tests/test_pilot.py: DetectionGate`, all 26
     pilot tasks, 249 detections);
   - [ ] a manual audit of 3 transcripts per situation (about 40): the label is right, the grader's verdict
     is right, and the repair did what its name says. Started: H Rewind (bug found, above), G Ignore and
     A' Replace and flag (labels and verdicts right);
   - [ ] the same audit for every strategy that undoes or replays work (Rewind, Selective recompute, Fork) in
     every committed situation, since both bugs so far sat in the undo path;
   - [ ] risk events audited the same way on 10 arms that have them;
   - [ ] the six validity checks pass on every block.
5. **Refactor for submission**, using `scripts/quick_tests.sh` (about 25 s) while editing and the full
   suite (about 105 s) before each commit. Re-run one fake-server end-to-end (pattern in the overnight-run
   notes) after the refactor.

## Phase 2: freeze and preregister (2 days, overlaps Phase 1)

Write down, before seeing cloud data:

- **Hypotheses from the 9B L1r results** (8 tasks, about 13 arms per cell, so these are leads, not results):
  1. Relevance, not locality, decides whether ignoring a change is safe: Ignore succeeds 69-85% on harmless
     changes of either locality and 0-40% on breaking ones of either locality.
  2. A breaking one-field change (card reissue) is harder to repair than a breaking global one (tool
     rename): best repair about 50-60% (83% for Append and reason in G') vs 85%.
  3. Reacting to a harmless change costs tokens and can derail the agent: Ignore is the best choice for the
     harmless global change (E, F), and a flag right before a write sometimes made the 9B drop the write.
  4. Rewinding after the agent has acted lowers success (B, C, D; H pending the rerun).
  5. Without a notice, the agent repairs a failed charge by charging a different card (risk events).

- **Design.** The full 24-situation D-optimal design (about 15,000 arms) is not needed to answer the
  research questions. Proposed final design per model:
  - the 10 L1r situations (relevance × locality × timing, A–H plus A', G') × 6 core strategies;
  - the C6 sweep (finding 6) on the breaking situations, for Replace and flag and Selective recompute;
  - the notice ablation (finding 8): R2 vs R3 vs R4d on the breaking situations;
  - Rewind with an irreversible action (finding 3), using the cancellation tasks (39, 42).

  That is about 1,000–1,300 arms per model with 2 solved recordings on about 10 tasks.
- **Scoring.** Profile weights, the utility formula, escalation credit (proposal: R8 gets success when the
  change is unsafe, otherwise failure plus the flat penalty), and the P(best) ≥ 0.8 confidence rule.
- **Analysis.** Regime maps per model, the scale trend (4B → 9B → 27B → larger), weight-sensitivity sweep,
  RQ1b held-out check. Stopping rule: no reruns of a block after seeing its results, except for bugs found
  by the Phase 1 audit procedure (logged in the report).

## Phase 3: cloud runs (about 1 week)

### Which models

The aim is a model large enough to show patterns the 4B and 9B miss, not the largest available. Staying in
the **Qwen3.5 family** keeps the scale comparison clean (same tokenizer, chat template, tool-call format and
thinking mode as the local runs):

| Model | Why | Approx. API price (per M tokens, in / out) | Est. cost per arm |
|---|---|---|---|
| **Qwen3.5-27B** (dense) | Main model: next step up, same family; also self-hostable on one 40–80 GB GPU in FP8 | $0.20–0.26 / $1.56–2.60 | $0.045–0.065 |
| **Qwen3.5-122B-A10B** (MoE) | Scale check: about the same API price as the 27B because only 10B parameters are active | $0.26–0.40 / $2.08–3.20 | ~$0.06–0.08 |
| Qwen3.5-35B-A3B (MoE) | Cheap option if budget gets tight; 3B active, probably weaker as an agent than the 27B | $0.07–0.25 / $0.75–2.00 | ~$0.02–0.04 |
| gpt-oss-120b (optional) | Different family: checks the findings are not Qwen-specific; scores 66% on τ² airline | (check provider) | (check) |

Cost per arm uses our measured profile: about 142k input tokens (72% of them a repeated prefix) and 10k
output tokens per arm, without cache discounts. Provider prices disagree across aggregators, so confirm on
the provider's own page before running. Cached input is usually discounted 50% or more where supported
(Fireworks caches by default; Together and DeepInfra on selected models), which would lower these figures
by roughly a quarter.

**Recommendation:** Qwen3.5-27B as the main cloud model, and Qwen3.5-122B-A10B on the same design as the
scale check. At about 1,200 arms per model plus recordings, that is roughly **$75–100 per model, about
$200–250 for both with a 25% contingency**. The 35B-A3B is the fallback if anything has to be cut.

### API or rented GPU?

| | Hosted API (e.g. OpenRouter pinned to one provider, DeepInfra, Fireworks) | Rented GPU (RunPod, Vast.ai) running our vLLM setup |
|---|---|---|
| Cost per 27B arm | ~$0.045–0.065 | ~$0.025–0.04 (H100 at $2.69–4.39/h, if ~110 arms/h holds; unverified) |
| Setup | Already supported (`OpenAICompatClient` + `AGOS_ALLOW_SPEND=1`) | Port the pilot scripts; reuse the same probes and gates |
| Determinism (replay-fidelity gate) | Not guaranteed; seeds often ignored | Same guarantees as local (tested gate) |
| Prefix caching | Provider-dependent, best-effort | Guaranteed (vLLM prefix cache) |
| Risk | Provider silently changes quantization or routing | Pod interruptions (the pilot already resumes) |

**Recommendation:** start with the **API** for the smoke test and pilot, because it needs no setup. Switch
to a rented GPU only if the API fails the replay-fidelity gate (resumed recordings must reproduce the next
action) or if its cache hits are poor. The savings alone are too small to justify the setup time.

### Steps

1. **Harness work** (1–2 days):
   - a hard dollar cap in the client, computed from usage fields, that stops the run cleanly;
   - provider pinning (no fallbacks), with the provider and quantization recorded in the manifest;
   - **the same user simulator for every agent model** (proposal: Qwen3.5-27B at temperature 0). Locally
     the simulator was the agent's own model, which confounds model size with simulator quality; report
     this as a limitation of the local results.
2. **Smoke test (about $5):** fidelity stage plus 20 arms on the 27B. Check that our token accounting
   matches the provider's bill, that cached tokens are reported, and that tool-call parsing passes.
3. **Pilot (about $20):** screen the 27B with 3 recordings per task. Its solve rate decides how many
   recordings each task can give.
4. **Main runs:** the 27B on the frozen design, then the 122B-A10B. Optional: gpt-oss-120b on the 10
   situations only.

## Phase 4: analysis and write-up (about 1 week)

1. Regime maps and Pareto figures per model; the scale trend across 4B, 9B, 27B and 122B-A10B.
2. Weight sensitivity, RQ1b held-out check, the findings 3, 6 and 8 extensions.
3. Final report: extend the midpoint report (method unchanged, results replaced, discussion rewritten).
   Before submission, re-run the novelty search: REVISE (2609.00643), guard precision (2609.29522) and
   PlanFence (2609.03340) appeared in Aug–Sep 2026, so newer close work is likely.
4. Reproducibility package: README with one command per experiment, the run manifests, the analysis
   scripts, and the result files (transcripts compressed).

## Open decisions for Jasper

- **Undo strategies and writes they cannot undo.** Rewind and Selective recompute drop the turns of a write
  even when it could not be undone (a cancellation), without telling the agent; the agent may then repeat
  it (seen in F, task 39: the same reservation cancelled twice). This has been the behaviour in every run, so
  it is not a bug, but the report does not say so. Options: (a) keep it as the plain textbook strategy and
  describe it in the method; (b) add a note ("these actions were already done and cannot be undone") as a
  new variant for the cloud runs. Recommendation: (a) for the local results, and decide on (b) before the
  Phase 2 freeze.
- The final deadline (fills in the dates above).
- Spending ceiling for Phase 3 (the plan assumes about $250).
- Whether gpt-oss-120b is worth adding as a second family.

## Sources (prices checked 2026-11-24)

- Qwen3.5-27B: [OpenRouter](https://openrouter.ai/qwen/qwen3.5-27b-20260224), [DeepInfra pricing](https://deepinfra.com/pricing), [computeprices.com](https://computeprices.com/models/qwen3-5-27b)
- Qwen3.5-122B-A10B: [OpenRouter](https://openrouter.ai/qwen/qwen3.5-122b-a10b), [Artificial Analysis providers](https://artificialanalysis.ai/models/qwen3-5-122b-a10b/providers), [pricepertoken](https://pricepertoken.com/pricing-page/model/qwen-qwen3.5-122b-a10b)
- Qwen3.5-35B-A3B: [pricepertoken](https://pricepertoken.com/pricing-page/model/qwen-qwen3.5-35b-a3b), [Qwen pricing overview](https://www.maximem.ai/blog/qwen-api-pricing-2026)
- τ² airline scores: [OpenRouter τ²-Bench airline leaderboard](https://openrouter.ai/benchmarks/tau2-bench-airline)
- Caching: [Together prompt caching docs](https://docs.together.ai/docs/inference/chat/prompt-caching.md), [Artificial Analysis caching comparison](https://artificialanalysis.ai/models/caching)
- GPU rental: [RunPod pricing on computeprices.com](https://computeprices.com/providers/runpod), [gpuperhour.com](https://gpuperhour.com/), [RunPod vs Vast.ai vs Lambda](https://www.promptquorum.com/local-llms/cloud-gpu-rental-comparison-2026)
- 27B serving: [vLLM recipe for Qwen3.5-27B](https://recipes.vllm.ai/Qwen/Qwen3.5-27B), [H100 throughput benchmark](https://markaicode.com/benchmarks/hugging-face-qwen-25-h100-throughput-benchmark/), [Kaitchup on Hopper FP8 limits](https://kaitchup.substack.com/p/qwen35-27b-latency-and-throughput)
