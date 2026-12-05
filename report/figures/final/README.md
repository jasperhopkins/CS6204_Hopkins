# Final-report figures and tables (data frozen 2026-12-04)

Built from runs/local_pilot/current (gates 6/6 PASS, 0 arm errors). Midpoint versions remain in report/figures/.
Only arms from recordings that solved their task unperturbed are used; intervals are task-clustered bootstrap.

| file | what | command |
|---|---|---|
| 9b/pareto_l1.pdf, 9b/regime.tex, 9b/numbers.md | success vs tokens, regime map, quoted numbers; 9B, situations A-H, A', G' | `python -m analysis.report_figures --situations l1r --out report/figures/final/9b --input R/results/l1.jsonl,R/annotated/l1r.jsonl qwen3.5-9b-gptq4 "Qwen3.5-9B"` |
| 4b/... | same, 4B, situations A-D | `python -m analysis.report_figures --out report/figures/final/4b --input R/results/l1.jsonl qwen3.5-4b "Qwen3.5-4B"` |
| extension.md | detection timing (C6), check precision (C7), notice, escalation | `python -m analysis.extension_numbers R --out report/figures/final/extension.md` |
| pooled_tests.md | paired pooled tests, Holm-corrected | `python -m analysis.pooled_tests --out ... --input R/results/l1.jsonl,R/annotated/l1r.jsonl qwen3.5-9b-gptq4 "Qwen3.5-9B" --input R/results/l1.jsonl qwen3.5-4b "Qwen3.5-4B"` |
| pooled_tests_without_tau2-18.md | same, without tau2-18 | add `--exclude-task tau2-18` |
| robustness_9b.md | weight sensitivity, RQ1b, escalation credit | `python -m analysis.regime_robustness --escalation R/results/l1x.jsonl --out ... R/results/l1.jsonl,R/annotated/l1r.jsonl qwen3.5-9b-gptq4` |
| robustness_4b.md | weight sensitivity, RQ1b (uninformative: 4 situations) | `python -m analysis.regime_robustness --out ... R/results/l1.jsonl qwen3.5-4b` |
| audit.md | transcript audit, lazy-check bug and rerun | copy of R/audit/AUDIT_2026-12-04.md |

R = runs/local_pilot/current; run from the repo root with .venv/bin/python.
