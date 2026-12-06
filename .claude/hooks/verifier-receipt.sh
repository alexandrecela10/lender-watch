#!/usr/bin/env bash
# SubagentStop hook. When the verifier agent finishes, records that its browser step ran on this exact tree.
# The receipt is the tree key in .claude/gate-state/verifier-receipt. done-gate.sh requires it when app/ changed.
# The hook writes the receipt, not the agent: agents can't write to .claude/gate-state.
# Evidence: screen1.png to screen5.png in GATE_VERIFY_DIR (default /tmp/erm-verify), each newer than
# the newest changed file under app/. Missing or stale screenshots: no receipt. Never blocks.

source "$(dirname "$0")/gate-lib.sh"
need_jq
input=$(cat)
[ "$(echo "$input" | jq -r '.agent_type // empty')" = verifier ] || exit 0
in_git || exit 0
cd "$root" || exit 0
mkdir -p "$state"

shots="${GATE_VERIFY_DIR:-/tmp/erm-verify}"
newest_app=0
while IFS= read -r f; do
  [ -f "$f" ] || continue
  m=$(stat -f %m "$f" 2>/dev/null || stat -c %Y "$f")
  [ "$m" -gt "$newest_app" ] && newest_app=$m
done < <(changed_files | grep '^app/')

for i in 1 2 3 4 5; do
  s="$shots/screen$i.png"
  [ -f "$s" ] || { echo "No verifier receipt: $s is missing." >&2; exit 0; }
  m=$(stat -f %m "$s" 2>/dev/null || stat -c %Y "$s")
  [ "$m" -ge "$newest_app" ] || { echo "No verifier receipt: $s is older than the last app/ change." >&2; exit 0; }
done

tree_key >"$state/verifier-receipt"
exit 0
