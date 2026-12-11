# Final-report figures and tables (data frozen 2026-12-04)

Built from runs/local_pilot/current (gates 6/6 PASS, 0 arm errors). Midpoint versions remain in report/figures/.
Only arms from recordings that solved their task unperturbed are used; intervals are task-clustered bootstrap.

| file | what | command |
|---|---|---|
| 9b/pareto_l1.pdf, 9b/regime.tex, 9b/numbers.md | success vs tokens, regime map, quoted numbers; 9B, situations A-H, A', G' | `python -m analysis.report_figures --frontier point --situations l1r --out report/figures/final/9b --input R/results/l1.jsonl,R/annotated/l1r.jsonl qwen3.5-9b-gptq4 "Qwen3.5-9B"` |
| 4b/... | same, 4B, situations A-D | `python -m analysis.report_figures --frontier point --out report/figures/final/4b --input R/results/l1.jsonl qwen3.5-4b "Qwen3.5-4B"` |
| extension.md | detection timing (C6), check precision (C7), notice, escalation | `python -m analysis.extension_numbers R --out report/figures/final/extension.md` |
| pooled_tests.md | paired pooled tests, Holm-corrected | `python -m analysis.pooled_tests --out ... --input R/results/l1.jsonl,R/annotated/l1r.jsonl qwen3.5-9b-gptq4 "Qwen3.5-9B" --input R/results/l1.jsonl qwen3.5-4b "Qwen3.5-4B"` |
| pooled_tests_without_tau2-18.md | same, without tau2-18 | add `--exclude-task tau2-18` |
| robustness_9b.md | weight sensitivity, RQ1b, escalation credit | `python -m analysis.regime_robustness --escalation R/results/l1x.jsonl --out ... R/results/l1.jsonl,R/annotated/l1r.jsonl qwen3.5-9b-gptq4` |
| robustness_4b.md | weight sensitivity, RQ1b (uninformative: 4 situations) | `python -m analysis.regime_robustness --out ... R/results/l1.jsonl qwen3.5-4b` |
| audit.md | transcript audit, lazy-check bug and rerun | copy of R/audit/AUDIT_2026-12-04.md |
| base_rate.md | success vs a leave-one-out restart baseline; tokens, steps, wasted tokens, risky writes per strategy | `python -m analysis.base_rate_check > report/figures/final/base_rate.md` |

R = runs/local_pilot/current; run from the repo root with .venv/bin/python.

## Larger models on VT ARC (data frozen 2026-12-08)

Runs: G = runs/arc/gpt-oss-120b (finished 2026-12-08 04:20), D = runs/arc/deepseek-v4.1-flash (finished 01:16). Both have 0 arm errors and no API pauses.
Customer (τ² user simulator): DeepSeek-V4.1-Flash for **both** ARC models. gpt-oss-120b cannot be its own customer: it appends ###STOP### to ordinary replies, which ends episodes early. Its two earlier runs with itself as customer are confounded, are kept in runs/arc/archive/ and are not used here.
The 4B and 9B played their own customer, so comparisons across models mix agent and customer effects. Report this as a limitation.

| | solved recordings (branched) | main-design arms | extension arms |
|---|---|---|---|
| gpt-oss-120b | 9 on 6 of 13 tasks | 510 | 366 |
| DeepSeek-V4.1-Flash | 16 on 8 of 13 tasks | 911 of 912 (1 dropped: an empty agent turn reached the customer) | 654 |

| file | what | command |
|---|---|---|
| gpt-oss-120b/{pareto_l1.pdf, regime.tex, numbers.md} | same as 9b/, all ten situations | `python -m analysis.report_figures --frontier point --situations l1r --out report/figures/final/gpt-oss-120b --input G/results/l1r.jsonl gpt-oss-120b "gpt-oss-120b"` |
| deepseek/... | same, DeepSeek | same with D, `deepseek-v4.1-flash "DeepSeek-V4.1-Flash"`, `--out .../deepseek` |
| combined/{pareto_l1.pdf, regime.tex, numbers.md} | 9B, gpt-oss and DeepSeek in one figure and table (all three have ten situations; 4B omitted) | report_figures with three `--input` (9B as in its row above, then G, then D) |
| gpt-oss-120b/extension.md, deepseek/extension.md | detection timing, check precision, notice, escalation | `python -m analysis.extension_numbers G --model gpt-oss-120b --out ...` (D: `--model deepseek-v4.1-flash`) |
| robustness_gpt-oss-120b.md, robustness_deepseek.md | weight sensitivity, RQ1b, escalation credit | `python -m analysis.regime_robustness --escalation G/results/l1x.jsonl --out ... G/results/l1r.jsonl gpt-oss-120b` |
| pooled_tests_arc.md | paired pooled tests, both ARC models | `python -m analysis.pooled_tests --out ... --input G/results/l1r.jsonl gpt-oss-120b "gpt-oss-120b" --input D/results/l1r.jsonl deepseek-v4.1-flash "DeepSeek-V4.1-Flash"` |
| pooled_tests_all.md | same, all four models | the 9B and 4B `--input`s above, then G and D |
| base_rate_gpt-oss-120b.md, base_rate_deepseek.md | success vs leave-one-out restart baseline | `python -m analysis.base_rate_check G/ results/l1r.jsonl gpt-oss-120b` |

## Final report additions (2026-12-09)

| file | what | command |
|---|---|---|
| model_comparison.pdf | Fig. 1: success by strategy, harmless vs breaking, all four models | `python -m analysis.model_comparison --out ... --input L/results/l1.jsonl qwen3.5-4b "Qwen3.5-4B" --input L/results/l1.jsonl,L/annotated/l1r.jsonl qwen3.5-9b-gptq4 "Qwen3.5-9B" --input G/results/l1r.jsonl gpt-oss-120b "gpt-oss-120b" --input D/results/l1r.jsonl deepseek-v4.1-flash "DeepSeek-V4.1-Flash"` |
| extension_tests.md | paired extension tests (notice, C6, C7, R4d), 9B / gpt-oss / DeepSeek | `python -m analysis.extension_tests --out ... --run L qwen3.5-9b-gptq4 "Qwen3.5-9B" --run G gpt-oss-120b "gpt-oss-120b" --run D deepseek-v4.1-flash "DeepSeek-V4.1-Flash"` |
| regime_reordered.tex | Table 8: combined/regime.tex with columns in A B E F C D G H A' G' order, short labels | one-off reformat of combined/regime.tex |

L = runs/local_pilot/current. The report is report/final_report.tex (build: `tectonic final_report.tex`).
