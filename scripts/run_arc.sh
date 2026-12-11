#!/usr/bin/env bash
# Run the τ² study on larger models through VT's free ARC LLM API (experiments/arc_run.py).
#
#   scripts/run_arc.sh probe      # ~1 min: checks the key, network and tool calling for each model
#   scripts/run_arc.sh start      # starts one background run per model; safe to repeat (it resumes)
#   scripts/run_arc.sh status     # arms finished per model, gates, last log lines
#   scripts/run_arc.sh stop       # stops the runs; `start` again resumes where they stopped
#
# The first command asks for your API key (https://llm.arc.vt.edu > Settings > Account > API keys) and
# stores it in .arc_key (mode 600, git-ignored); or set ARC_API_KEY. Models: ARC_MODELS (space-separated);
# default gpt-oss-120b and DeepSeek-V4.1-Flash, run in parallel (ARC allows 10 requests in flight per
# model and 20 per user; each run uses at most --workers, default 8). Extra arguments after the command go
# to experiments/arc_run.py, e.g. `scripts/run_arc.sh start --workers 6`.
#
# Results: runs/arc/<model>/results/{l1r,l1x}.jsonl, same format as runs/local_pilot/current.
# Costs nothing (ARC is free for VT users). The laptop needs network and must stay awake (handled here).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
CMD="${1:-}"; shift || true
MODELS=(${ARC_MODELS:-gpt-oss-120b DeepSeek-V4.1-Flash})
# ARC allows 20 requests in flight per user; each run uses at most 9 (--workers < 10).
(( ${#MODELS[@]} <= 2 )) || { echo "at most 2 models at once (ARC: 20 requests in flight per user)" >&2; exit 1; }
OUT="$REPO/runs/arc"
mkdir -p "$OUT"
key_of() { echo "$1" | tr '[:upper:]' '[:lower:]' | tr '/' '_'; }

need_key() {
  if [[ -z "${ARC_API_KEY:-}" && ! -s .arc_key ]]; then
    read -rsp "ARC API key (input hidden): " k; echo
    [[ -n "$k" ]] || { echo "no key given" >&2; exit 1; }
    (umask 077; printf '%s\n' "$k" > .arc_key)
    echo "saved to .arc_key (only you can read it; delete it when the runs are done)"
  fi
}

need_venv() {
  if ! .venv/bin/python -c "import tau2" 2>/dev/null; then
    echo "[setup] harness venv missing or broken: running the local pilot's setup (no GPU work)"
    command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }
    [[ -x .venv/bin/python ]] || uv venv -q -p 3.12 .venv
    [[ -d .deps/tau2-bench/.git ]] || git clone -q https://github.com/sierra-research/tau2-bench .deps/tau2-bench
    git -C .deps/tau2-bench checkout -q 96a3ef92329baf908ffe9dfe188cea34e8701d2a
    uv pip install -q -p .venv/bin/python -e .deps/tau2-bench websockets numpy huggingface_hub
  fi
}

case "$CMD" in
  probe)
    need_key; need_venv
    for m in "${MODELS[@]}"; do
      echo "=== $m"
      .venv/bin/python -m experiments.arc_run --model "$m" --only probe "$@" 2>&1 \
        | grep -E "probe:|failed|FAIL|error|Error|not offered|cannot reach|rejected" | grep -v "^ *$" || true
      st="$OUT/$(key_of "$m")/pilot_state.json"
      .venv/bin/python - "$st" <<'EOF'
import json, sys
s = json.load(open(sys.argv[1]))["stages"].get("probe", {})
if s.get("status") == "done":
    p = s["tool_probe"]
    print(f"  OK: {p['valid']}/{p['requests']} valid tool calls, relied_on filled {p['relied_on_rate']:.0%}, "
          f"one-word reply in {s['latency_s']} s")
else:
    print("  PROBE FAILED:", s.get("error", s))
EOF
    done
    ;;
  start)
    need_key; need_venv
    INHIBIT=()
    command -v systemd-inhibit >/dev/null && INHIBIT=(systemd-inhibit --what=sleep:idle:handle-lid-switch \
      --who="agos-arc" --why="ARC API runs" --mode=block)
    for m in "${MODELS[@]}"; do
      k="$(key_of "$m")"
      if pgrep -f "experiments.arc_run --model $m( |$)" >/dev/null; then echo "$m: already running"; continue; fi
      log="$OUT/$k.log"
      nohup setsid "${INHIBIT[@]}" .venv/bin/python -m experiments.arc_run --model "$m" "$@" >> "$log" 2>&1 < /dev/null &
      echo "$m: started (PID $!), log $log"
    done
    echo "check progress with: scripts/run_arc.sh status"
    ;;
  status)
    for m in "${MODELS[@]}"; do
      k="$(key_of "$m")"; d="$OUT/$k"
      run="stopped"; pgrep -f "experiments.arc_run --model $m( |$)" >/dev/null && run="running"
      echo "=== $m ($run)"
      [[ -d "$d" ]] || { echo "  not started"; continue; }
      .venv/bin/python - "$d" <<'EOF'
import collections, json, pathlib, sys
d = pathlib.Path(sys.argv[1])
if not (d / "pilot_state.json").exists():
    log = d / "logs" / "pilot.log"
    last = log.read_text().strip().splitlines()[-1] if log.exists() and log.read_text().strip() else ""
    print("  queued:" if "waiting for" in last else "  not started yet:", last[24:200])
    sys.exit(0)
st = json.loads((d / "pilot_state.json").read_text())
print("  stages:", {k: v.get("status") for k, v in st["stages"].items()})
for b in ("l1r", "l1x"):
    p = d / "results" / f"{b}.jsonl"
    rows = []
    for line in (p.read_text().splitlines() if p.exists() else []):
        try: rows.append(json.loads(line))
        except ValueError: pass
    c = collections.Counter(r.get("status") for r in rows)
    ok = [r for r in rows if r.get("status") == "ok"]
    sr = sum(bool(r.get("success")) for r in ok) / len(ok) if ok else 0
    print(f"  {b}: {dict(c)}  success among ok arms {sr:.0%}")
# progress against the plan the run logged when each block started ("N arms to run (M already done")
import datetime, re, time
log = (d / "logs" / "pilot.log").read_text() if (d / "logs" / "pilot.log").exists() else ""
for b, label in (("l1r", "main design"), ("l1x", "extension")):
    m = None
    for m in re.finditer(rf"^(\S+ \S+),\d+ INFO {b}: \d+ recordings, (\d+) arms to run \((\d+) already done", log, re.M):
        pass
    if not m:
        continue
    start = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
    todo, before = int(m.group(2)), int(m.group(3))
    p = d / "results" / f"{b}.jsonl"
    done = sum(1 for line in p.read_text().splitlines() if '"status": "ok"' in line or "infeasible" in line) \
        if p.exists() else 0
    new = max(0, done - before)
    rate = new / max(1e-9, (time.time() - start) / 3600)
    left = max(0, todo - new)
    eta = time.strftime("%a %H:%M", time.localtime(time.time() + left / rate * 3600)) if rate and left else "-"
    print(f"  {label} ({b}): {min(new, todo)}/{todo} arms this session, {rate:.0f}/h, "
          + ("finished" if not left else f"est. done {eta}"))
for s in d.glob("results/screen_l1r_*.json"):
    scr = json.loads(s.read_text())
    print(f"  solved recordings branched: {sum(len(v['kept']) for v in scr.values())} on "
          f"{sum(bool(v['kept']) for v in scr.values())} of {len(scr)} tasks")
EOF
      tail -n 1 "$d/logs/pilot.log" 2>/dev/null | cut -c1-160 | sed 's/^/  last log: /'
    done
    ;;
  stop)
    pkill -f "experiments.arc_run" && echo "stopped; 'scripts/run_arc.sh start' resumes" || echo "nothing running"
    ;;
  *)
    sed -n '2,17p' "$0"; exit 1 ;;
esac
