#!/usr/bin/env bash
# Keep resuming the local pilot until every stage is done. Each pilot run stops itself when its --hours
# budget runs out; this re-launches it (the pilot skips finished stages and arms). Plain shell, no agent.
#
#   scripts/pilot_supervisor.sh --background   # detach; prints the log path
#   touch runs/local_pilot/STOP                 # ask it to stop after the current pilot run
#
# It waits for an already-running pilot to finish first, waits (rather than starts) while on battery,
# and gives up after MAX_RUNS launches or when a launch makes no progress twice in a row.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
RUN_DIR="${RUN_DIR:-$REPO/runs/local_pilot/current}"
STOP="${STOP:-$REPO/runs/local_pilot/STOP}"
MAX_RUNS="${MAX_RUNS:-6}"
PILOT_CMD="${PILOT_CMD:-scripts/run_local_pilot.sh}"  # overridable for tests
POLL="${POLL:-60}"
ONLY="${ONLY:-}"  # optional stage list (in run order) passed to the pilot as --only

if [[ "${1:-}" == "--background" ]]; then
  shift
  LOG="$REPO/runs/local_pilot/supervisor_$(date +%Y%m%d_%H%M%S).log"
  nohup setsid "$0" "$@" > "$LOG" 2>&1 < /dev/null &
  echo "Supervisor started (PID $!). Log: $LOG"
  echo "  stop after the current run: touch $STOP"
  exit 0
fi

log() { echo "$(date '+%F %T') [supervisor] $*"; }
pilot_running() { pgrep -f "python -m experiments.local_pilot" > /dev/null; }
on_ac() { grep -qs 1 /sys/class/power_supply/A*/online; }

# Prints "<stages not done> <result lines>" for the current run directory.
progress() {
  .venv/bin/python - "$RUN_DIR" "$ONLY" <<'EOF'
import json, sys
from pathlib import Path
from experiments.local_pilot import STAGES
run = Path(sys.argv[1])
STAGES = sys.argv[2].split(",") if sys.argv[2] else STAGES
try:
    stages = json.loads((run / "pilot_state.json").read_text())["stages"]
except (OSError, ValueError, KeyError):
    stages = {}
todo = [s for s in STAGES if s != "summarize" and stages.get(s, {}).get("status") != "done"]
lines = sum(sum(1 for _ in p.open()) for p in (run / "results").glob("*.jsonl")) if (run / "results").exists() else 0
print(len(todo), lines)
EOF
}

runs=0
stalled=0
last=""
log "watching $RUN_DIR (max $MAX_RUNS launches${ONLY:+; stages $ONLY})"
while true; do
  while pilot_running; do sleep "$POLL"; done
  if [[ -e "$STOP" ]]; then
    log "STOP file found; exiting (remove $STOP before the next start)"
    exit 0
  fi
  read -r todo lines < <(progress)
  if [[ "$todo" == "0" ]]; then
    log "all stages done ($lines result lines); exiting"
    exit 0
  fi
  if [[ -n "$last" && "$last" == "$todo $lines" ]]; then
    stalled=$((stalled + 1))
    if (( stalled >= 2 )); then
      log "two launches made no progress ($todo stages left, $lines lines); giving up, check the pilot log"
      exit 1
    fi
  else
    stalled=0
  fi
  if (( runs >= MAX_RUNS )); then
    log "reached $MAX_RUNS launches with $todo stages left; exiting"
    exit 1
  fi
  if ! on_ac; then
    log "on battery; waiting for AC power"
    until on_ac || [[ -e "$STOP" ]]; do sleep 300; done
    continue
  fi
  last="$todo $lines"
  runs=$((runs + 1))
  log "launch $runs: $todo stages left, $lines result lines so far"
  if [[ -n "$ONLY" ]]; then $PILOT_CMD --only "$ONLY"; else $PILOT_CMD; fi
  log "launch $runs exited with status $?"
done
