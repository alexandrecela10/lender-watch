#!/usr/bin/env bash
# TaskCompleted hook. A task can't be marked complete while the tests for what changed fail.
# Runs only the tests tied to changed Python files, so it takes seconds, not the 7-minute full run:
#   a changed test file; tests/test_<name>.py for a changed <pkg>/<name>.py; any test that imports it.
# The full run happens at stop time (done-gate.sh).
# Exit 2 keeps the task open and shows the failures to Claude.
# GATE_PYTEST overrides the test command (default: uv run pytest).

source "$(dirname "$0")/gate-lib.sh"
need_jq
cat >/dev/null # the task details are not needed: the change on disk is what gets checked
in_git || exit 0
cd "$root" || exit 0

tests=()
while IFS= read -r f; do
  [ -f "$f" ] || continue
  case "$f" in
    tests/*.py) [[ "$(basename "$f")" == test_*.py ]] && tests+=("$f") ;;
    *.py)
      stem=$(basename "$f" .py)
      mod=$(echo "${f%.py}" | tr '/' '.')
      pkg=${mod%.*}
      [ -f "tests/test_$stem.py" ] && tests+=("tests/test_$stem.py")
      while IFS= read -r t; do tests+=("$t"); done < <(
        grep -lE "(from|import)[[:space:]]+${mod//./\\.}([^A-Za-z0-9_]|$)|from[[:space:]]+${pkg//./\\.}[[:space:]]+import[[:space:]].*\\b$stem\\b" tests/test_*.py 2>/dev/null
      )
      ;;
  esac
done < <(changed_files)

[ ${#tests[@]} -eq 0 ] && exit 0
# macOS ships bash 3.2 (no mapfile). Test paths in this repo have no spaces.
tests=($(printf '%s\n' "${tests[@]}" | sort -u))

read -r -a runner <<<"${GATE_PYTEST:-uv run pytest}"
if ! out=$("${runner[@]}" -q "${tests[@]}" 2>&1); then
  {
    echo "Task not complete: the tests for what changed fail (${tests[*]})."
    echo "$out" | tail -25
    echo "Fix the code, not the test. Then mark the task complete again."
  } >&2
  exit 2
fi
exit 0
