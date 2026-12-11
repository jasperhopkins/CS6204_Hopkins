# Local pilot report

Run directory: `/home/jasperh/Desktop/CS6204_AgOS/runs/arc/gpt-oss-120b`

Runtime selection: `{'runtime': 'arc-api', 'base_url': 'https://llm-api.arc.vt.edu/api/v1', 'model': 'gpt-oss-120b', 'user_model': 'DeepSeek-V4.1-Flash'}`
Models: `{'agent': 'gpt-oss-120b'}`

## Gates (PLAN.md §9A.4)

| Gate | Pass | Value | Rule |
|---|---|---|---|
| tool_call_parsing | PASS | 0.006 | < 2% invalid tool calls |
| relied_on_filled | PASS | 0.930 | >= 80% of tool calls fill relied_on |
| replay_fidelity | PASS | 0.933 | >= 90% next-action match at temperature 0 |
| prefix_cache | N/A | [] | identical greedy output with/without cache hit, no NaN |
| token_profiles | PASS | {"E2": {"input": 68419, "output": 3927, "cached_share": 0.949, "n_arms": 876}} | measured and fed to cost model |
| harness_integrity | PASS | {"arm_errors": 0, "arms": 876, "arms_with_repair_loops": 0, "checked": 20, "matched": 20} | < 2% arm errors; no repair loops; ledger replay reproduces the DB |

## Stages

- **probe**: done {"seconds": 45, "available_models": ["vt-arc-llm", "GLM-5.3", "GLM-5.3-thinking-high", "gpt-oss-120b", "gpt-oss-120b-thinking-high", "gpt-oss-120b-thinking-low", "claude-on-arc", "DeepSeek-V4.1-Flash", "DeepSeek-V4.1-Flash-thinking-low", "DeepSeek-V4.1-Flash-thinking-max", "Qwen3-Embedding-4B", "dec
- **l1r**: done {"seconds": 6991, "model": "gpt-oss-120b", "ok": 510, "error": 0, "infeasible": 0, "skipped": 0, "screen": {"tau2-7": [0, 1], "tau2-14": [], "tau2-17": [], "tau2-18": [2], "tau2-21": [0, 2], "tau2-22": [2], "tau2-23": [], "tau2-29": [], "tau2-32": [], "tau2-33": [0, 1], "tau2-39": [], "tau2-42": [0]
- **l1xr**: done {"seconds": 3222, "model": "gpt-oss-120b", "ok": 366, "error": 0, "infeasible": 0, "skipped": 0, "screen": {"tau2-7": [0, 1], "tau2-14": [], "tau2-17": [], "tau2-18": [2], "tau2-21": [0, 2], "tau2-22": [2], "tau2-23": [], "tau2-29": [], "tau2-32": [], "tau2-33": [0, 1], "tau2-39": [], "tau2-42": [0]
- **fidelity**: done {"seconds": 748, "model": "gpt-oss-120b", "compared": 30, "matched": 28, "rate": 0.9333333333333333, "mismatches": [{"task": "tau2-17", "step": 6, "recorded": [["search_direct_flight", "{\"date\": \"2024-05-25\", \"destination\": \"IAH\", \"origin\": \"EWR\"}"]], "resumed": "I\u2019m sorry, but the 

## Arms per block

- l0_toy: {}
- l0_tau2: {}
- l1: {}
- l1x: {'ok': 366}
- l1r: {'ok': 510}
- l2: {}

## Cost model re-run with measured E2 profile

```
Per-episode cost (USD):
  E1: sonnet-5 $0.324  opus-5.5 $0.585  27B $0.0176
  E2: sonnet-5 $0.096  opus-5.5 $0.177  27B $0.0043
  E3: sonnet-5 $0.199  opus-5.5 $0.355  27B $0.0100

Budget by block (USD):
  E0 trace mining (CPU)                                           25
  Pilot (E2: 27B + Sonnet 5, + 20 GPU-h debugging)               133
  Core-open 9B (E1+E2)                                           241
  Core-open 27B (E1+E2)                                          568
  User simulator for E2 (27B)                                    135
  Core-frontier Sonnet 5 (E1+E2)                               1,815
  OFAT sweeps (27B, E2)                                           18
  Systems family (Qwen3-14B, 120 GPU-h secure tier)              419
  CPU sandbox host                                               420
  == core subtotal                                             3,774
  Extended 122B-A10B (E1+E2)                                     962
  Spot-check Opus 5.5                                            411
  External E3 (27B + Sonnet 5)                                   418
  == full subtotal                                             5,565
  == full + 25% contingency                                    6,957
```

These numbers come from small local models and are for harness validation and budgeting only.
