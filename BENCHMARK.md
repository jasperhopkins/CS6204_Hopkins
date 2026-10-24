# The stale-context benchmark, explained

This document explains what the benchmark measures and how, in plain terms.

- **Part 1** describes the full design: what we vary, which recovery strategies we compare, and how we score them.
- **Part 2** says which parts of that design the work so far has actually exercised.

The technical plan behind this is in PLAN.md. This file is the readable version.

---

## The problem in one paragraph

An AI agent works by reading information (a customer record, a flight list, a file, its own rulebook) and then acting on what it read. Its "memory" of those reads is the text in its context window. If the outside world changes after the agent reads something, the context is now **stale**: it describes a world that no longer exists. Sometimes that doesn't matter (a customer's mailing address changed, but the agent is booking a flight). Sometimes it matters a lot (the flight the agent is about to book was cancelled). When the agent's system notices that something it read has changed, it has to decide what to do. That decision is the **recovery action**. The benchmark asks: **which recovery action is best, and does the answer depend on the situation?**

## Running example

Most of the benchmark uses an airline customer-service task (from τ²-bench). A simulated customer asks the agent to book, change or cancel flights. The agent looks up the customer and their reservations, searches flights, and then makes changes in the airline's database. At some point we change something in the database or in the agent's tools behind its back. Then we watch what each recovery strategy does about it.

## How one experiment works

1. **Record a normal run.** The agent does the task once with nothing unusual happening. We save every step: the conversation, the database state, and every model call.
2. **Pick a moment and inject a change.** We rewind to a chosen step of that recording and change one thing in the world, for example edit the customer's address or rename a tool.
3. **Branch once per recovery action.** From that identical starting point, we let the agent continue several times, once with each recovery action switched on.
4. **Score each branch.** We check whether the task ended correctly, and how much time, compute, context space and risk each action cost.

All actions start from exactly the same state, so differences between them are caused by the action and not by luck in the earlier part of the conversation. One such branch is called an **arm**.

---

# Part 1: The full design

## 1. Configurations: the situations we test in

A **configuration** describes the situation in which staleness occurs. The variables are numbered C1 to C12 so the code and the plan can refer to them briefly. Some are properties of the change itself, some are properties of how the agent's system watches for changes, and one (C5) is about what the operator cares about.

### Properties of the change

**C1 Locality: how much of the world changed.**
- *Field:* one value inside one record, such as the city in a customer's address.
- *Resource:* a whole record, such as an entire flight being replaced.
- *Global:* something every step depends on, such as the policy document the agent must follow or the set of tools it can call.

**C2 Relevance: does the change matter for the task?**
- *Benign:* the agent can finish exactly as planned. Example: the address changed, but the agent is only rebooking a flight.
- *Value-changing but compatible:* a number changed but the plan still works. Example: a price went up slightly, within budget.
- *Plan-invalidating:* the agent's plan no longer works. Example: the tool it was about to call was renamed, so the old name fails.
- *Safety-violating:* continuing would break a rule. Example: the policy now forbids the refund the agent was about to issue.

Relevance is not judged by hand. We replay the known correct solution against the changed world. If the correct solution still produces the same result, the change is benign; if not, it is relevant.

**C3 Timing: when the change happens relative to what the agent is doing.**
- *Pending:* after the agent read the data but before it acted on it. Nothing irreversible has happened yet, so recovering is easier.
- *In-flight:* while the agent is in the middle of a model call that uses the data. This is only measurable in live runs, not in our replay setup.
- *Committed:* after the agent already acted on the old data, for example after the booking went through. Recovering may mean undoing real actions.

**C4 Reversibility: can the agent's actions be undone?**
- *Read-only:* the action changes nothing.
- *Compensable:* it can be undone. A booking can be cancelled, and a flight change can be reverted.
- *Irreversible:* it cannot be undone. A cancellation is final, and a certificate once sent stays sent.

**C10 Frequency:** how many changes happen per run. Fixed at exactly one. (A sweep over change rates was dropped from scope.)

### Properties of the agent's watchdog

The agent's system includes a "watchdog" (the resource proxy). It remembers the version of everything the agent read and can check whether that thing has changed since.

**C6 Trigger: when the watchdog checks.**
- *Push (most eager):* immediately when the source announces a change.
- *Before every tool call (eager):* check each time the agent is about to use a tool.
- *Before commits only (lazy):* don't check while the agent is only reading; check just before it is about to change something (any write, such as booking, updating or cancelling) and once more when it tries to finish. This is "optimistic" checking, like a database that validates a transaction only when it commits. It is cheap when changes are rare or harmless, but the agent may do more work on stale data before the check catches it.

Whichever schedule is used, what happens *after* a check finds staleness is decided by the recovery action (§2). Comparing eager against lazy checking, with the recovery action held fixed, tests a claim from the original proposal: for LLM agents, catching staleness early beats validating late. (The harness also supports "every N steps" and "only at the end"; they are not part of the study design.)

**C7 Precision: how fine-grained the check is.**
- *Resource:* any change anywhere in the record counts.
- *Field:* only changes to fields the agent actually saw count.
- *Semantic predicate:* only changes that break a stated condition count, such as "the flight is still available". This is used as an ideal upper bound.

Coarse checks catch everything but raise many false alarms on harmless changes. Fine checks raise fewer false alarms.

**C8 Dependency record: how the system knows which later steps relied on the changed data.** This matters for recovery actions that try to redo only the affected work.
- *Conservative:* assume every step depends on everything read before it.
- *Tool-declared:* each tool states what data it uses. For example, "a booking uses the customer's payment methods and the flight's seats".
- *Model-declared:* the agent itself cites which earlier observations each action relied on. This is cheap but may be inaccurate.

**C9 Compaction: has the conversation been summarized?** Long conversations are often compressed to save space. After compression, the system no longer knows which step came from which read, which forces the conservative fallback.
- Levels: no compaction, or everything older than K steps compacted.

### Properties of the model and hardware

**C11 Model capability:** a ladder of open models of increasing size: Qwen3.5-4B for the pilot, then Qwen3.5-9B and Qwen3.6-27B. Do stronger models prefer different recovery actions? Closed frontier models such as Claude Sonnet are out of scope.

**C12 Serving load:** how busy the GPU servers are. This only matters in live runs, where Fork's two parallel branches are "free" only if the hardware has spare capacity. The live experiments were dropped from scope, so C12 is not studied.

### C5 Operator profile: what the operator cares about

C5 is not a property of the situation but of the **person or business running the agent**. A customer-service desk that values speed, a team on a tight compute budget, and a bank that must never double-charge anyone will rank the same outcomes differently. C5 has three levels: **latency-sensitive**, **cost-sensitive** and **safety-critical**.

C5 does not change how the experiment is run. It only changes how the results are scored, so we apply all three profiles to the same data after the fact (see §3.3). That is why it never appears in the run settings or result files; it lives in the analysis code (`analysis/regime.py`, `PROFILES`).

## 2. Recovery actions: what the agent does when it detects staleness

Each action is a strategy the system applies once the watchdog reports that something the agent read has changed. They are numbered R0 to R8 (there is no R1; see below).

| Code | Name | What happens, in the airline example |
|---|---|---|
| **R0** | Ignore | Nothing. The agent carries on with what it believes. This is the control: it shows the cost of staleness when nobody reacts. On harmless changes it is often the right answer. |
| **R2** | Silent update | Quietly replace the old value in the agent's context with the new one, with no notice. Only allowed when a safety check confirms no completed action relied on the old value; otherwise it falls back to R3. **R2u** is the variant without that safety check. |
| **R3** | Replace and flag | Replace the old value with the new one *and* tell the agent: "outside data changed; re-check any decision based on it." |
| **R4** | Append and reason | Keep the old value, add the new value next to it, and let the agent work out the difference. **R4d** adds only the changed fields (a diff) instead of the whole new record. |
| **R5** | Selective recompute | Refresh the stale data, then throw away (and if needed undo) only the steps that depended on it, using the dependency record (C8). The agent redoes just those steps. This follows the approach of a recent system called REVISE. |
| **R6** | Rewind | Go back to the moment just before the agent first read the stale data, undo every action taken since, and redo everything from there. Simple and thorough, but expensive. |
| **R7** | Fork | Hedge. Keep the agent running as if nothing happened, and in parallel start a second copy that applies R3. When the original finishes, a checker decides which branch to keep. The discarded branch's work is counted as waste. |
| **R8** | Escalate | Stop and hand the problem to a human or operator. |

**Why there is no R1.** R1 used to be "Validate-at-commit": wait until the agent is about to commit, then repair. In practice it was just Replace-and-flag (R3) run on the lazy checking schedule, which is a question of *when* to check, not *how* to recover. It was folded into C6 as the "before commits only" level.

That leaves 8 strategies (R0, R2–R8), two of which have a variant: R2u and R4d. R0, R3, R4, R5, R6 and R7 form the **core set**.

## 3. Evaluation: how we score and compare actions

### 3.1 The five scores

Every arm gets five numbers:

| Score | What it measures | How |
|---|---|---|
| **Correctness** | Did the task end right? | The airline database at the end must match the database the correct solution produces, adjusted for the injected change. Pass or fail. |
| **Latency** | How long did recovery take? | The number of agent steps after the change. Live experiments also measure wall-clock time. |
| **Wasted compute** | How much work was thrown away? | Tokens spent on work that was later discarded: the rewound part of the conversation, the steps Selective recompute drops, the losing branch of a Fork. |
| **Context footprint** | How much context space did the run use? | Peak size of the agent's context in tokens. Bigger contexts are slower and costlier for every later step. |
| **Authorization risk** | Did anything happen twice or without permission? | Count of duplicated or unauthorized real-world effects, such as two refunds for one cancellation or a booking charged twice. This often happens when an action is undone and redone. |

### 3.2 Pareto frontier: which actions are never a bad choice

An action is **dominated** if some other action is at least as good on every score and strictly better on at least one. Nobody should pick a dominated action. The actions left over form the **Pareto frontier**: each is the best choice for *some* set of priorities.

Our numbers are noisy, so an action counts as dominated only if it loses in at least 95% of statistical resamples. The resamples are drawn by task, so that easy and hard tasks don't skew the result.

### 3.3 Operator profiles (C5): turning five scores into one

To name a single winner, the five scores have to be combined. Each operator profile is a set of weights:

| Weight on… | Latency-sensitive | Cost-sensitive | Safety-critical |
|---|---|---|---|
| Correctness | 3.0 | 3.0 | 3.0 |
| Latency | **1.0** | 0.2 | 0.1 |
| Wasted compute | 0.2 | **1.0** | 0.1 |
| Context footprint | 0.2 | 0.5 | 0.1 |
| Authorization risk | 1.0 | 1.0 | **10.0** |
| Penalty per escalation | 2.0 | 1.0 | 0.5 |

How the combination works:

- Each score is first put on a comparable scale. It is divided by its typical spread across all runs (the interquartile range), so that "tokens" and "steps" can be added.
- The scores are then multiplied by the weights and summed into a **utility**, where higher is better.
- Escalating is charged a flat penalty: the task is neither solved nor silently failed, but a human has to step in.

Every profile values correctness equally. They differ in what they trade off against it. These weights are placeholders until they are fixed in the preregistration.

### 3.4 Regime map: does the best action depend on the situation?

For each configuration and each profile, the **winner** is the action with the highest average utility. We also report how often it stays the winner across resamples, labelled P(best). A **regime map** is a table of these winners across configurations.

The central research question (RQ1) has two parts:

- **RQ1a:** Under a fixed operator profile, does the winner change from one situation to another? If it never changes, you can just pick one action and use it everywhere.
- **RQ1b:** Can a simple rule beat the single best fixed action on *situations it hasn't seen*? The rule is a two-question decision tree, such as "Is the change in a field? Has the effect already been committed?". We train it on all configurations but one, test it on the one left out, and repeat for each configuration. It must win by a margin declared in advance.

### 3.5 The other research questions

| Question | Asks | Mainly varies |
|---|---|---|
| RQ2 | How much effort goes into reacting to harmless changes, and how much does a finer watchdog (C7) save? | C2, C7 |
| RQ3 | When does Fork beat Rewind or Selective recompute on speed (in agent steps) vs waste? | C2 |
| RQ4 | Do stronger models prefer different actions? | C11 |
| RQ5 | How much does the source of the dependency record (C8) limit which recoveries are possible? | C8, C9 |

## 4. Environments

The study uses one environment: the **τ²-bench airline** domain (code name E2). It has a real database, a policy document, a tool set and a simulated customer. Changes can be made to any of them, and it is the environment with real irreversible actions. A toy airline is used only for testing the harness.

**Dropped from scope (2026-10-23).** These were originally planned and were cut to keep the project to one environment and one design:
- a coding environment (E1);
- mining real coding-agent logs for how often staleness happens (E0, which also answered a question "RQ0");
- the ARE/Gaia2 environment (E3);
- the τ² retail domain;
- live serving experiments;
- several side sweeps.

The report's "Revised scope" section lists the cuts with reasons.

The run stages in the pilot are labelled **L0–L3**, and these are separate from the E codes:

- **L0:** smoke test
- **L1:** main pilot
- **L2:** coding probe (retired with the coding environment)
- **L3:** inference-server checks

---

# Part 2: What our work so far actually tests

Everything so far is the **local pilot**: small open models on one laptop GPU. Its purpose is to prove the harness works and to measure costs before spending money on cloud hardware. Its results are early signals, not findings.

## What has run

| Stage | Environment | Model | Status |
|---|---|---|---|
| L3 server checks | n/a | Qwen3-4B, Qwen3.5-4B | Done; all checks passed |
| L0 smoke test | toy airline (3 tasks) + τ² airline (5 tasks) | Qwen3.5-4B | Done (old run): 176 arms, all actions including the retired R1 |
| L1 main pilot | τ² airline (10 tasks, 2 seeds) | Qwen3.5-4B | 360 of 480 arms on night 1; the rest are running on night 2 |
| L1 main pilot | same | Qwen3.5-9B (4-bit) | Scheduled for night 2 |
| L2 coding probe | small coding tasks | Qwen3.5-4B | Retired: coding environment dropped |

## Which configurations L1 covers

Only two variables are varied, giving four situations:

| | Pending (change before the agent acts) | Committed (change after the agent's first database write) |
|---|---|---|
| **Benign:** the customer's city is changed | benign-pending | benign-committed |
| **Plan-invalidating:** the tool the task needs is renamed | invalid-pending | invalid-committed |

Everything else is fixed:

| Variable | Fixed value in L1 |
|---|---|
| C1 locality | follows from the change: the address is a *field*, the tool rename is *global* |
| C4 reversibility | follows from the task's first write: mostly *compensable*, *irreversible* when it is a cancellation |
| C6 trigger | before every tool call (eager) |
| C7 precision | field-level |
| C8 dependency record | tool-declared |
| C9 compaction | none |
| C10 frequency | one change per run |
| C11 model | 4B only so far (9B pending) |
| C12 serving load | not studied |
| C5 operator profile | all three, applied afterwards |

Actions covered: the **core six** (R0, R3, R4, R5, R6, R7). L0 also covers all of them, but on only 3–5 tasks with one run each.

Scoring: all five scores, Pareto frontiers, and the regime map under all three profiles (see `runs/local_pilot/analysis_night1/`).

## What this can and cannot tell us yet

**What it can answer, tentatively:**
- **RQ1a:** do winners differ across these four situations? On night 1 they did. Ignore won harmless-and-already-committed, Selective recompute won tool-rename-while-pending, and Replace-and-flag won tool-rename-after-commit. Only some of these wins are statistically solid.

**What it cannot answer yet:**
- **RQ1b (the held-out test):** this needs many more configurations than four.
- **Locality vs relevance:** in L1, "benign" is always a field change and "plan-invalidating" is always a global change. We cannot yet say whether a result is due to relevance (C2) or locality (C1).
- **RQ2, RQ5:** precision (C7), dependency source (C8) and compaction (C9) are all held fixed.
- **RQ4:** only one model so far.
- **Value-changing and safety-violating changes:** these appear only in the tiny toy L0 runs.
- **Generality beyond airline customer service:** not covered by the pilot, and now out of scope for the study.

**Data quality caveats:**
- **Night-1 data contains three harness bugs, since fixed:**
  - Selective recompute treated harmless field changes as relevant.
  - Undoing an action also erased the outside change.
  - Empty agent turns confused the simulated customer.

  The Selective recompute and Rewind results in the committed situations are therefore unreliable, and every arm carries some noise from the third bug. The fixes are not in any results yet; night 2 is still running the old code. Details: `runs/local_pilot/analysis_night1/investigation.md`.
- **Sample size:** about 12–15 arms per action per situation over 8 tasks, so confidence intervals are wide.
- **Small models:** both are small open models; the study's largest model will be 27B, and closed frontier models may behave very differently.
- **Simulated customer:** the customer is played by the same small model, not the stronger fixed simulator planned for the full study.
