# Reference Library

Downloaded 2026-09-28. The PDFs (`papers/`) and their `pdftotext -layout` versions (`text/`) are kept only
locally and are not in this repository, since the papers are not ours to redistribute. Every paper is on arXiv
under the id in the table below (`https://arxiv.org/abs/<id>`).

Legend for "Role":
**B** = baseline to compare against, **R** = resource to reuse (code, data, traces, env),
**N** = novelty threat (must be discussed), **M** = supports a methodological choice,
**C** = cited in the original proposal.

| arXiv | Short name | Role | What we take from it | Public artifact (verified in paper text or web) |
|---|---|---|---|---|
| 2609.00643 | REVISE (Qi et al.) | B, N, M, C | Closest system; lifecycle actions (Cancel/Avoid/Recompute/Continue/Reuse); SWE-chat trace-mining funnel (5,825 → 657 → 118 sessions); provenance-coverage ablation (50.0 / 81.7 / 100% recompute at complete / half / unknown provenance); SGLang 0.5.13 + Qwen3-14B on 4×H100 | "Anonymized artifact package" mentioned (preregistrations, runners); **no public URL found**. Email the authors. |
| 2609.29522 | Stale Does Not Mean Unsafe (Zheng et al.) | **N**, M | Compares global-epoch, read-set-version and semantic-predicate commit guards. Version (freshness) guards block 92–95% of benign races and forfeit up to 43% of safe completions. Directly challenges a version-only detection design. | Authors say they will release code, manifests and JSONL trajectories; no URL yet |
| 2609.03340 | PlanFence (Chen, Wang, Brinton) | **N**, M | Dependency-scoped validation of *plans*, not just state; allows one replan, then blocks. Freshness-only execution acted on obsolete plans in 330/330 cases. | No URL found |
| 2608.14380 | AgentRewind (Zhuang et al.) | N, R, B | Coordinated context + workspace rewind with "rewind memory"; MettleBench (82 tasks, deterministic evaluators). Explicitly cannot undo external effects. | github.com/Futuresis/replay-agent-recorder, github.com/Kelvin-Coffee/MettleBench |
| 2609.13672 | Recoverability as a System Primitive | N, M | Recovery as an explicit decision, including "withhold continuation" (our Escalate action) | None found |
| 2608.22928 | Checkpoint/Fork/Restore/Merge exact checking | R, M | Safety checker for fork/restore edits (Lean-verified) | github.com/eunomia-bpf/agent-check-restore-safety |
| 2603.15183 | Token Coherence (MESI for multi-agent LLMs) | **N** (framing) | Already adapts MESI invalidation to multi-agent artifact synchronization, so the "cache coherence" analogy by itself is **not** novel. It is a simulation paper about token savings and does not recover already-consumed reasoning. | github.com/hipvlady/agent-coherence |
| 2609.00243 | Invalidation Contracts | N (framing) | Version stamps + cacheability hints for **cross-episode** memory | None found |
| 2605.06527 | STALE | M, R, C | Implicit-staleness benchmark; the models tested mostly fail. **The proposal's citation of it is incorrect** (see docs/ASSESSMENT.md §4). | github.com/icedreamc/STALE, HF `STALEproj/STALE` |
| 2608.25553 | Stale Constraints Unchecked | M | 16 models rarely re-verify inherited constraints (stale-consistent decisions in about 75% of episodes); supports pull-based Refresh being unreliable | None found |
| 2606.00408 | Masking Stale Observations (regime map) | M, C | Capability-dependent inverted-U; a precedent for "regime map" as a deliverable; motivates the Replace-and-flag action | Framework and trajectories "released" per abstract; no URL in text |
| 2604.20779 | SWE-chat (Baumann et al.) | **R** | About 6k real coding-agent sessions (Claude Code, Codex, Gemini CLI, Cursor, …) with per-event timestamps, tool inputs and tool results (≤10 KB), commits with human/agent attribution | HF `SALT-NLP/SWE-chat` (ODC-BY, **gated: accept terms while logged in**) |
| 2506.07982 | τ²-bench | **R** | Dual-control env with a mutable DB, policy doc, user simulator, deterministic DB-state grading | github.com/sierra-research/tau2-bench (use ≥ v1.0.1: grading changed in July 2026) |
| 2509.17158 | ARE / Gaia2 | **R** | Asynchronous, event-driven environments that mutate independently of the agent ("Adaptability" split) | github.com/facebookresearch/meta-agents-research-environments, HF `meta-agents-research-environments/gaia2` |
| 2607.14642 | MCPEvol-Bench | R, M | 11 tool-evolution mutation operators over 123 MCP servers. Mutations happen **between versions, not mid-episode**, so we reuse the operators, not the protocol. | Code URL not found in text; check |
| 2511.02734 | Cost-Bench | M | Replanning under dynamic blocking events | check |
| 2602.14849 | Atomix | B, R, C | Effect buffering, per-resource frontiers, compensation | github.com/mpi-dsg/atomix |
| 2503.11951 | SagaLLM | R, C | Saga-style compensation, reused for Rewind's undo of external effects | check |
| 2603.20625 | ACRFence | M, C | Semantic rollback attacks: re-synthesized requests after restore duplicate effects. Defines our authorization-risk axis. | — |
| 2608.01710 | CapLease / Durable Authorization | M, C | Counting materializations of one authorization; used as the auth-risk oracle | — |
| 2606.07846 | Cost-Aware Speculative Execution | M, C | Dollar-denominated speculation cost model; related to Fork | — |
| 2607.03333 | SPORK | M | Survey of action-level speculation (Speculative Actions, PASTE, …); not a recovery action | github.com/baihuajun24/spork |
| 2605.17076 | S-Bus | C | Observable-read isolation (write-conflict class) | github.com/sajjadanwar0/abus |
| 2606.15376 | CoAgent | C | Concurrent multi-agent protocol optimization | — |
| 2605.26252 | Is Agent Memory a Database? (GEM/MemState) | C | Memory-as-DB benchmark | github.com/CoDS-GCS/MemState |
| 2411.19379 | Marconi | M | Prefix caching is harder for hybrid linear-attention models. Justifies the serving-model choice (docs/PLAN.md §3.3). | github.com/ruipeterpan/marconi |
| 2608.30310 | Tail-Replay | M | Same issue for Qwen3.5/3.6-style Gated-DeltaNet hybrids | — |

## Datasets and code to fetch before implementation (not downloaded: large, gated, or need licence acceptance)

- SWE-chat: `huggingface-cli download SALT-NLP/SWE-chat --repo-type dataset`. Accept the terms on the HF page first.
- STALE: HF `STALEproj/STALE`
- τ²-bench: `git clone https://github.com/sierra-research/tau2-bench`
- ARE / Gaia2: `pip install meta-agents-research-environments`, plus the HF dataset
- MettleBench and the AgentRewind recorder (GitHub links above)
- mini-SWE-agent (SWE-agent team), used as the coding-agent scaffold
- Atomix, agent-coherence and agent-check-restore-safety (GitHub links above)

## Non-paper practitioner evidence (web, cited in docs/PLAN.md)

- Claude Code Edit-tool "File has been modified since read, either by the user or by a linter"
  (anthropics/claude-code issues #3513, #48390). This is file-level optimistic concurrency at the
  **write** boundary in a production agent. It is a trace signal we can mine, and prior art for
  version-tagged detection.
- The phaseone issue #74 fix, "refusals should carry the changed hunk", is Append-and-reason
  (diff variant) already shipping in practice.
