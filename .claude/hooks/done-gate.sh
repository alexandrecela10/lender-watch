#!/usr/bin/env bash
# Stop hook. Claude can't end a session that changed this repo while a check fails.
#
# Runs: make test, make lint, make evals. If app/ changed, also needs a verifier receipt for this
# exact tree (written by verifier-receipt.sh when the verifier's browser step has run).
# Also blocks when fewer tests pass than in the last green run: deleting tests needs Alexandre.
#
# Fast paths: nothing changed on this branch, or this exact tree already passed. Both exit 0 at once.
# Third failed stop in a row: lets the session stop, and writes .claude/gate-state/needs-you,
# because three failed fix attempts is when Alexandre steps in.
#
# Exit 2 keeps Claude working and shows it the failing check.
# GATE_TEST, GATE_LINT, GATE_EVALS override the commands (the seeded-fault tests use small ones).

source "$(dirname "$0")/gate-lib.sh"
need_jq
cat >/dev/null
in_git || exit 0
cd "$root" || exit 0
mkdir -p "$state"

changed=$(changed_files)
[ -z "$changed" ] && exit 0

key=$(tree_key)
[ "$(cat "$state/last-green" 2>/dev/null)" = "$key" ] && exit 0

failed=()
run_check() { # name, command
  local name=$1 cmd=$2
  if ! bash -c "$cmd" >"$state/last-$name.log" 2>&1; then
    failed+=("$name: \`$cmd\` failed. Last lines:
$(tail -15 "$state/last-$name.log")")
  fi
}
run_check test "${GATE_TEST:-make test}"
run_check lint "${GATE_LINT:-make lint}"
run_check evals "${GATE_EVALS:-make evals}"

# Test count may not drop below the last green run.
passed=$(grep -oE '[0-9]+ passed' "$state/last-test.log" | tail -1 | awk '{print $1}')
floor=$(cat "$state/test-floor" 2>/dev/null || echo 0)
if [ -n "$passed" ] && [ "$passed" -lt "$floor" ]; then
  failed+=("test count: $passed tests pass, the last green run had $floor. Deleting or skipping tests needs Alexandre.")
fi

# A change people can see is checked from their side.
if echo "$changed" | grep -q '^app/'; then
  if [ "$(cat "$state/verifier-receipt" 2>/dev/null)" != "$key" ]; then
    failed+=("browser check: app/ changed, and the verifier's browser step (.claude/agents/verifier.md step 6) has not run on this exact version. Run the verifier agent, then stop again.")
  fi
fi

if [ ${#failed[@]} -eq 0 ]; then
  echo "$key" >"$state/last-green"
  [ -n "$passed" ] && echo "$passed" >"$state/test-floor"
  rm -f "$state/fail-count" "$state/needs-you"
  exit 0
fi

n=$(($(cat "$state/fail-count" 2>/dev/null || echo 0) + 1))
echo "$n" >"$state/fail-count"
report=$(printf '%s\n\n' "${failed[@]}")

if [ "$n" -ge 3 ]; then
  {
    echo "NEEDS YOU: $n failed fix attempts in a row ($(date -u +%FT%TZ))."
    echo "$report"
  } >"$state/needs-you"
  echo "Done gate: $n failed attempts in a row. Stopping and handing over to Alexandre (.claude/gate-state/needs-you). Do not report this work as done." >&2
  exit 0
fi

{
  echo "Not done. The done gate failed (attempt $n of 3 before Alexandre is called):"
  echo
  echo "$report"
  echo "Fix the code, not the check. Never edit tests to make them pass."
} >&2
exit 2
