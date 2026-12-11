# When an AI Agent's Information Goes Out of Date

Code and data for the CS6204 (Virginia Tech, Fall 2026) project *When an AI Agent's Information Goes Out of
Date: Which Recovery Strategy Works Best, and When?*

- **Final paper:** [`report/final_report.pdf`](report/final_report.pdf) (source: `report/final_report.tex`)
- **Midpoint report:** [`report/CS6204_midpoint_Jasper_Hopkins.pdf`](report/CS6204_midpoint_Jasper_Hopkins.pdf)
  (source: `report/main.tex`)
- **Proposal:** [`docs/proposal.pdf`](docs/proposal.pdf)

The benchmark injects one controlled change into recorded runs of the τ²-bench airline domain (a record edit, a
reissued payment card, a renamed tool, an irrelevant policy rule), continues each run once per recovery strategy
(ignore, silent update, replace and flag, append and reason, selective recompute, rewind, fork, escalate), and scores
every continuation on correctness, latency, wasted compute, context footprint and authorization risk.

## Repository layout

| Path | Contents |
|---|---|
| `harness/` | Change monitor (`versioning.py`), recovery strategies (`actions.py`), effect ledger, replay engine, agent loop, metrics, LLM clients with rate limits (`llm.py`) |
| `envs/` | τ² airline adapter with automatic relevance labels (`tau2_adapter.py`), the injected changes (`mutations.py`), a toy airline for model-free tests |
| `experiments/` | Local runner (`local_pilot.py`), hosted-model runner for VT ARC (`arc_run.py`), design and cost model |
| `analysis/` | Every table and figure in the paper: paired tests, regime maps, robustness, extension tests, figures |
| `serving/` | Local vLLM serving helpers and a fake OpenAI-compatible server used by the tests |
| `scripts/` | Entry points: `run_local_pilot.sh`, `run_arc.sh`, `pilot_supervisor.sh`, `quick_tests.sh` |
| `tests/` | 74 offline tests (no model or network needed) |
| `runs/` | Per-arm results behind every number in the paper (see below) |
| `report/` | Final paper, midpoint report, figures and tables (`report/figures/final/`), presentation |
| `docs/` | Proposal, original research plan, self-assessment, benchmark explainer, roadmap |
| `references/` | Notes on related work (`references/README.md`) |

## Data

Only the per-arm result files are committed (about 7 MB); transcripts and recordings (about 240 MB) stay local.

| Model | Results |
|---|---|
| Qwen3.5-4B, Qwen3.5-9B (local) | `runs/local_pilot/current/results/{l1,l1x}.jsonl`, `runs/local_pilot/current/annotated/l1r.jsonl` |
| gpt-oss-120b (VT ARC, DeepSeek customer) | `runs/arc/gpt-oss-120b/results/{l1r,l1x}.jsonl` |
| DeepSeek-V4.1-Flash (VT ARC) | `runs/arc/deepseek-v4.1-flash/results/{l1r,l1x}.jsonl` |

Each line is one arm: the situation's configuration (`C1_locality`, `C2_relevance`, `C3_timing`, ...), the strategy
(`action`), and its scores. `report.md` and `gates.json` in each run directory give the validity checks, and
`runs/local_pilot/current/audit/` holds the transcript audit.

## Reproducing the paper's numbers

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Every figure and table is regenerated from the committed results by the commands in
[`report/figures/final/README.md`](report/figures/final/README.md). Build the paper with
`cd report && tectonic final_report.tex`.

## Running the benchmark

Running new arms needs τ²-bench (`tau2`) and a model server:

- **Locally:** `scripts/run_local_pilot.sh` serves the Qwen models through vLLM (12 GB GPU) and resumes after crashes.
- **VT ARC LLM API:** `scripts/run_arc.sh probe|start|status|stop`. The key is read from `.arc_key` (git-ignored)
  or `ARC_API_KEY`; the client caps requests in flight and per minute and stops on a rejected key.

Tests: `.venv/bin/python -m unittest discover tests` (about 3 minutes), or `scripts/quick_tests.sh`.

## AI usage

See the AI usage addendum at the end of the final paper.
