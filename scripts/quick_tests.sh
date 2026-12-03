#!/usr/bin/env bash
# Quick regression check (about 25 s) for refactoring: every offline test runs, but the airline-task loops
# use 4 representative tasks instead of all of them (see QUICK_TASKS in tests/test_pilot.py).
# Run the full suite (.venv/bin/python -m unittest discover tests, about 105 s) before any GPU run or commit.
#
#   scripts/quick_tests.sh            # all tests, quick mode
#   scripts/quick_tests.sh -v         # extra arguments go to unittest
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
AGOS_QUICK=1 exec .venv/bin/python -m unittest discover tests "$@"
