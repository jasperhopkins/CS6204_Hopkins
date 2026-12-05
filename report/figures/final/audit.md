# Transcript audit (2026-12-04)

Scope: the arms the analysis uses (solved recordings only): 1,475 arms (9B: L1, L1r, L1x; 4B: L1).
Scripts in this folder; run from the repo root with `.venv/bin/python runs/local_pilot/current/audit/<script>`.

## 1. Automated checks over all 1,475 arms (audit_invariants.py)

Clean:
- exactly one change event per arm; no missing transcripts;
- every strategy that detected a stale read left its expected trace (rewind / recompute / fork / repair);
- no Ignore arm repaired anything; every fork resolved;
- escalation happens exactly in the R8 arms that detected the change; no arm is scored a success while escalated;
- current code reproduces every stored relevance label and success value (label audit, 2026-12-03),
  except the 6 card-reissue rows rescored by analysis.fix_auth.

Explained, not bugs:
- 26 failed compensations: all are `cancel_reservation` (irreversible) undone by Rewind or Selective
  recompute. 7 of 26 arms still succeed. The undo strategies drop the turns of an irreversible write without
  telling the agent (open decision, option (a): describe in the method). Seen in transcripts: the agent then
  tells the customer the reservation "cannot be cancelled" when it already is.
- 13 arms with the same write live twice: all are the same reservation cancelled twice; every one is scored a
  failure with authorization-risk events, so scoring is correct.
- 40-step cap: 65 of the 9B's 70 cap hits are on tau2-18, whose unperturbed recording takes 29-36 of the 40
  steps; strategies that add steps (Rewind restarts) are cut off there. Sensitivity check: pooled tests
  without tau2-18 (analysis.pooled_tests --exclude-task tau2-18): all directions unchanged; Rewind's deficit
  shrinks from about 27 to 20 points.
- Card reissue (G/H): the simulated customer's script names the old card id. In 22 of 248 arms the customer
  names it after the change; in 6 (2.4%) the new card is never charged (a cautious agent refuses the missing
  card and fails). No arm ever charged the old id. Minor threat to validity.

## 2. Manual reading: 28 transcripts (render.py, fixed seed 20261204)

Rewind and Selective recompute, one success and one failure each in B, D, F, H (16); Fork in D, H; Escalate in
C, G; silent update in D; lazy Replace and flag in C; Ignore in E, G; Replace and flag in G'; 3 random arms with
authorization-risk events. Each failure was compared write by write with the solved unperturbed recording.

- Label right: 28/28. Grader verdict right: 28/28. The repair did what its name says: 28/28.
- Failures were the agent's own choices (wrong payment split, a third certificate against policy, a pricier
  itinerary, a derailed conversation), the restart running out of steps (tau2-18), or the simulated customer
  diverging after a restart.

Findings for the method section:
1. **Lazy checking misses calls to a renamed write tool.** Whether a call is a write is looked up in the tool
   registry after the change (harness/agent.py: `state.env.tool(call.name)`), so a call under the old name is
   treated as a read and the lazy (checkpoint_commit) check does not fire; the agent got "tool not found" 10
   times before the check fired in one transcript. Only C and D (tool rename) are affected, and they carry most
   of finding 6: lazy vs every-call is +27 / +42 points (R3 / R5) on C, D but +16 / -4 on A, B.
2. Selective recompute drops agent turns but keeps the customer's replies to them, so the customer can refer to
   a message the agent no longer sees.
3. A global (policy) change makes every turn depend on the policy, so Selective recompute and Rewind become
   near-restarts for the harmless pet rule (F), and Append and reason re-appends the whole policy.
4. Fork's survivor is chosen by the true relevance label (an oracle), as stated in the midpoint report.

## 3. Fix for finding 1 (decided 2026-12-04: fix and rerun)

`Environment.former_tool` (envs/base.py) returns a renamed tool's spec under its old name, and the agent uses
it when the current registry has no tool by that name (harness/agent.py), so a call under the old name counts
as a write. Only the lazy trigger (checkpoint_commit) reads that flag. Tests: tests/test_harness.py
LazyTrigger (end to end; fails without the fix) and tests/test_pilot.py Tau2FormerTool.
Rerun: the 74 completed lazy-check arms with a tool rename (C, D; R3, R5; 52 on solved recordings), via
runs/local_pilot/rerun_lazy_rename.sh; old rows in results/archive/l1x_lazy_rename_rows.jsonl.

### Rerun result (finished 20:31, 2026-12-04)

74 lazy-check tool-rename arms rerun plus 36 l1xr arms: 0 errors, l1x.jsonl 736 ok + 14 infeasible_timing, no duplicate keys, gates 6/6 PASS. The invariant "breaking change never detected (checkpoint_commit)" no longer fires.

Finding 6 on corrected data (9B, A-D, every tool call minus checkpoint_commit):
- R3: +12 pts overall (A/B +16, C/D +8), task permutation p=0.36, McNemar p=0.18
- R5: -4 pts overall (A/B -4, C/D -4), p=0.50
The earlier ~20-pt lazy-checking penalty was mostly the bug; lazy checking now shows no significant cost.
