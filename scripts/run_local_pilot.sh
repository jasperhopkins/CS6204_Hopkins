#!/usr/bin/env bash
# Overnight local pilot (docs/PLAN.md §9A). Safe to re-run: every step is idempotent and the
# pilot resumes from its run directory.
#
#   scripts/run_local_pilot.sh                 # run in the foreground (use tmux/screen), or
#   scripts/run_local_pilot.sh --background    # detach; prints the log path
#
# Extra arguments are passed to experiments/local_pilot.py (see --help there), e.g.
#   scripts/run_local_pilot.sh --hours 9 --workers 6
#
# Costs: none beyond electricity. No paid API is configured (AGOS_ALLOW_SPEND stays unset).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
TAU2_COMMIT="96a3ef92329baf908ffe9dfe188cea34e8701d2a"   # tau2-bench v1.0.1+, 2026-10-15
RUN_DIR_DEFAULT="$REPO/runs/local_pilot/current"
LOG_DIR="$REPO/runs/local_pilot"
mkdir -p "$LOG_DIR"

if [[ "${1:-}" == "--background" ]]; then
  shift
  LOG="$LOG_DIR/pilot_$(date +%Y%m%d_%H%M%S).log"
  nohup setsid "$0" "$@" > "$LOG" 2>&1 < /dev/null &
  echo "Started in the background (PID $!)."
  echo "  follow the log:   tail -f $LOG"
  echo "  report when done: $RUN_DIR_DEFAULT/report.md"
  echo "  stop it:          pkill -f experiments.local_pilot   (re-run this script to resume)"
  exit 0
fi

retry() {  # retry <attempts> <command...>
  local n=$1; shift
  for ((i = 1; i <= n; i++)); do
    "$@" && return 0
    echo "  attempt $i/$n failed: $*" >&2
    sleep $((i * 15))
  done
  return 1
}

echo "[setup] checking tools"
command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }
command -v git >/dev/null || { echo "git is required" >&2; exit 1; }

echo "[setup] harness venv (.venv, Python 3.12)"
[[ -x .venv/bin/python ]] || retry 3 uv venv -q -p 3.12 .venv
mkdir -p .deps
if [[ ! -d .deps/tau2-bench/.git ]]; then
  retry 3 git clone -q https://github.com/sierra-research/tau2-bench .deps/tau2-bench
fi
if [[ "$(git -C .deps/tau2-bench rev-parse HEAD)" != "$TAU2_COMMIT" ]]; then
  retry 3 git -C .deps/tau2-bench fetch -q origin
  git -C .deps/tau2-bench checkout -q "$TAU2_COMMIT"
fi
# tau2 must be an editable install so it finds its data/ directory; it also imports websockets
# without declaring it.
retry 3 uv pip install -q -p .venv/bin/python -e .deps/tau2-bench websockets numpy huggingface_hub
.venv/bin/python -c "import tau2, numpy, huggingface_hub" 2>/dev/null || { echo "harness venv broken" >&2; exit 1; }

echo "[setup] offline tests"
.venv/bin/python -m unittest discover -s tests -q 2>&1 | tail -3

INHIBIT=()
if command -v systemd-inhibit >/dev/null; then
  INHIBIT=(systemd-inhibit --what=sleep:idle:handle-lid-switch --who="agos-local-pilot" --why="overnight pilot" --mode=block)
fi
echo "[run] starting pilot (keep the laptop on AC power)"
exec "${INHIBIT[@]}" .venv/bin/python -m experiments.local_pilot --run-dir "$RUN_DIR_DEFAULT" "$@"
