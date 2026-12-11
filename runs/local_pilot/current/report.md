# Local pilot report

Run directory: `/home/jasperh/Desktop/CS6204_AgOS/runs/local_pilot/current`

Runtime selection: `{'runtime': 'vllm', 'parser': 'qwen3_coder', 'family': 'qwen3.5', 'reason': 'prefix-cache pass, then tool validity, then throughput'}`
Models: `{'agent-large': 'qwen3.5-9b-gptq4', 'agent-small': 'qwen3.5-4b'}`

## Gates (PLAN.md §9A.4)

| Gate | Pass | Value | Rule |
|---|---|---|---|
| tool_call_parsing | PASS | 0.010 | < 2% invalid tool calls |
| relied_on_filled | PASS | 0.995 | >= 80% of tool calls fill relied_on |
| replay_fidelity | PASS | 0.967 | >= 90% next-action match at temperature 0 |
| prefix_cache | PASS | [true] | identical greedy output with/without cache hit, no NaN |
| token_profiles | PASS | {"E2": {"input": 139782, "output": 10305, "cached_share": 0.684, "n_arms": 2085}} | measured and fed to cost model |
| harness_integrity | PASS | {"arm_errors": 0, "arms": 2124, "arms_with_repair_loops": 0, "checked": 20, "matched": 20} | < 2% arm errors; no repair loops; ledger replay reproduces the DB |

## Stages

- **preflight**: done {"seconds": 3, "python": "3.12.15", "tau2": true, "gpu": "NVIDIA GeForce RTX 5070 Ti Laptop GPU, 12227 MiB, 2 MiB, 595.58.03", "sleep_inhibitor": true, "on_ac_power": true, "disk_free_gb:/home/jasperh/Desktop/CS6204_AgOS": 497.1, "disk_free_gb:/home/jasperh": 497.1}
- **setup**: done {"seconds": 13, "vllm": true, "sglang": true}
- **download**: done {"seconds": 0, "agent-small": ["qwen3.5-4b"], "runtime-check": ["qwen3-4b"], "agent-large": ["qwen3.5-9b-gptq4", "qwen3.5-9b-autoround4"]}
- **select**: done {"seconds": 173, "selection": {"runtime": "vllm", "parser": "qwen3_coder", "family": "qwen3.5", "reason": "prefix-cache pass, then tool validity, then throughput"}, "candidates": [{"runtime": "vllm", "parser": "qwen3_coder", "started": true, "settings": {"max_len": 32768, "mem_util": 0.9, "max_seqs"
- **l1_large**: done {"seconds": 17044, "model": "qwen3.5-9b-gptq4", "ok": 228, "error": 0, "infeasible": 12, "skipped": 0}
- **fidelity_small**: done {"seconds": 4451, "model": "qwen3.5-4b", "compared": 30, "matched": 29, "rate": 0.9666666666666667, "mismatches": [{"task": "tau2-17", "step": 6, "recorded": [["search_direct_flight", "{\"date\": \"2024-05-25\", \"destination\": \"IAH\", \"origin\": \"EWR\"}"]], "resumed": ""}]}
- **l1_small**: done {"seconds": 21276, "model": "qwen3.5-4b", "ok": 169, "error": 0, "infeasible": 0, "skipped": 311}
- **summarize**: done {"seconds": 7, "gates_passed": 6, "gates": 6}
- **l1r_large**: done {"seconds": 1150, "model": "qwen3.5-9b-gptq4", "ok": 14, "error": 0, "infeasible": 0, "skipped": 880, "screen": {"tau2-7": [1, 2], "tau2-14": [0, 2], "tau2-17": [0, 1], "tau2-18": [0, 2], "tau2-21": [], "tau2-22": [0, 1], "tau2-23": [2], "tau2-29": [], "tau2-32": [2], "tau2-33": [], "tau2-39": [0], 
- **l1x_large**: done {"seconds": 2139, "model": "qwen3.5-9b-gptq4", "ok": 38, "error": 0, "infeasible": 0, "skipped": 676}
- **l1xr_large**: done {"seconds": 2141, "model": "qwen3.5-9b-gptq4", "ok": 36, "error": 0, "infeasible": 0, "skipped": 714, "screen": {"tau2-7": [1, 2], "tau2-14": [0, 2], "tau2-17": [0, 1], "tau2-18": [0, 2], "tau2-21": [], "tau2-22": [0, 1], "tau2-23": [2], "tau2-29": [], "tau2-32": [2], "tau2-33": [], "tau2-39": [0], 

## Arms per block

- l0_toy: {}
- l0_tau2: {}
- l1: {'ok': 696, 'infeasible_timing': 24}
- l1x: {'ok': 736, 'infeasible_timing': 14}
- l1r: {'ok': 653, 'context_overflow': 1}
- l2: {}

## Cost model re-run with measured E2 profile

```
Per-episode cost (USD):
  E1: sonnet-5 $0.324  opus-5.5 $0.585  27B $0.0176
  E2: sonnet-5 $0.224  opus-5.5 $0.418  27B $0.0087
  E3: sonnet-5 $0.199  opus-5.5 $0.355  27B $0.0100

Budget by block (USD):
  E0 trace mining (CPU)                                           25
  Pilot (E2: 27B + Sonnet 5, + 20 GPU-h debugging)               226
  Core-open 9B (E1+E2)                                           289
  Core-open 27B (E1+E2)                                          684
  User simulator for E2 (27B)                                    135
  Core-frontier Sonnet 5 (E1+E2)                               2,369
  OFAT sweeps (27B, E2)                                           38
  Systems family (Qwen3-14B, 120 GPU-h secure tier)              419
  CPU sandbox host                                               420
  == core subtotal                                             4,604
  Extended 122B-A10B (E1+E2)                                   1,155
  Spot-check Opus 5.5                                            542
  External E3 (27B + Sonnet 5)                                   418
  == full subtotal                                             6,718
  == full + 25% contingency                                    8,398
```

These numbers come from small local models and are for harness validation and budgeting only.
