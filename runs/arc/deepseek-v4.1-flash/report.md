# Local pilot report

Run directory: `/home/jasperh/Desktop/CS6204_AgOS/runs/arc/deepseek-v4.1-flash`

Runtime selection: `{'runtime': 'arc-api', 'base_url': 'https://llm-api.arc.vt.edu/api/v1', 'model': 'DeepSeek-V4.1-Flash', 'user_model': 'DeepSeek-V4.1-Flash'}`
Models: `{'agent': 'deepseek-v4.1-flash'}`

## Gates (PLAN.md §9A.4)

| Gate | Pass | Value | Rule |
|---|---|---|---|
| tool_call_parsing | PASS | 0.001 | < 2% invalid tool calls |
| relied_on_filled | PASS | 1.000 | >= 80% of tool calls fill relied_on |
| replay_fidelity | FAIL | 0.767 | >= 90% next-action match at temperature 0 |
| prefix_cache | N/A | [] | identical greedy output with/without cache hit, no NaN |
| token_profiles | PASS | {"E2": {"input": 75189, "output": 3155, "cached_share": 0.937, "n_arms": 1566}} | measured and fed to cost model |
| harness_integrity | PASS | {"arm_errors": 0, "arms": 1566, "arms_with_repair_loops": 0, "checked": 20, "matched": 20} | < 2% arm errors; no repair loops; ledger replay reproduces the DB |

## Stages

- **probe**: done {"seconds": 37, "available_models": ["vt-arc-llm", "GLM-5.3", "GLM-5.3-thinking-high", "gpt-oss-120b", "gpt-oss-120b-thinking-high", "gpt-oss-120b-thinking-low", "claude-on-arc", "DeepSeek-V4.1-Flash", "DeepSeek-V4.1-Flash-thinking-low", "DeepSeek-V4.1-Flash-thinking-max", "Qwen3-Embedding-4B", "dec
- **l1r**: done {"seconds": 12209, "model": "deepseek-v4.1-flash", "ok": 912, "error": 0, "infeasible": 0, "skipped": 0, "screen": {"tau2-7": [1, 2], "tau2-14": [0, 1], "tau2-17": [0, 1], "tau2-18": [], "tau2-21": [0, 1], "tau2-22": [0, 1], "tau2-23": [0, 1], "tau2-29": [], "tau2-32": [], "tau2-33": [1, 2], "tau2-3
- **l1xr**: done {"seconds": 5103, "model": "deepseek-v4.1-flash", "ok": 654, "error": 0, "infeasible": 0, "skipped": 0, "screen": {"tau2-7": [1, 2], "tau2-14": [0, 1], "tau2-17": [0, 1], "tau2-18": [], "tau2-21": [0, 1], "tau2-22": [0, 1], "tau2-23": [0, 1], "tau2-29": [], "tau2-32": [], "tau2-33": [1, 2], "tau2-39
- **fidelity**: done {"seconds": 1109, "model": "deepseek-v4.1-flash", "compared": 30, "matched": 23, "rate": 0.7666666666666667, "mismatches": [{"task": "tau2-7", "step": 1, "recorded": [["get_user_details", "{\"user_id\": \"daiki_muller_1116\"}"], ["get_reservation_details", "{\"reservation_id\": \"XEHM4B\"}"], ["get_

## Arms per block

- l0_toy: {}
- l0_tau2: {}
- l1: {}
- l1x: {'ok': 654}
- l1r: {'ok': 912}
- l2: {}

## Cost model re-run with measured E2 profile

```
Per-episode cost (USD):
  E1: sonnet-5 $0.324  opus-5.5 $0.585  27B $0.0176
  E2: sonnet-5 $0.091  opus-5.5 $0.165  27B $0.0047
  E3: sonnet-5 $0.199  opus-5.5 $0.355  27B $0.0100

Budget by block (USD):
  E0 trace mining (CPU)                                           25
  Pilot (E2: 27B + Sonnet 5, + 20 GPU-h debugging)               130
  Core-open 9B (E1+E2)                                           245
  Core-open 27B (E1+E2)                                          579
  User simulator for E2 (27B)                                    135
  Core-frontier Sonnet 5 (E1+E2)                               1,793
  OFAT sweeps (27B, E2)                                           20
  Systems family (Qwen3-14B, 120 GPU-h secure tier)              419
  CPU sandbox host                                               420
  == core subtotal                                             3,766
  Extended 122B-A10B (E1+E2)                                     981
  Spot-check Opus 5.5                                            405
  External E3 (27B + Sonnet 5)                                   418
  == full subtotal                                             5,569
  == full + 25% contingency                                    6,962
```

These numbers come from small local models and are for harness validation and budgeting only.
