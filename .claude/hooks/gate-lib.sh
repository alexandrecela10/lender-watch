#!/usr/bin/env bash
# Shared helpers for the done gates (tests-for-change.sh, done-gate.sh, verifier-receipt.sh).
# Sourced, never run. Each function works from the repo root in $root.
#
# GATE_BASE overrides the commit the change is measured from (default: where this branch left origin/main).
# GATE_STATE overrides the folder the gates write to (default: .claude/gate-state, git-ignored,
# and closed to agent edits by a deny rule and the sandbox).

root="${CLAUDE_PROJECT_DIR:-$(pwd)}"
state="${GATE_STATE:-$root/.claude/gate-state}"

in_git() { git -C "$root" rev-parse --git-dir >/dev/null 2>&1; }

base_commit() {
  if [ -n "${GATE_BASE:-}" ]; then echo "$GATE_BASE"; return; fi
  git -C "$root" merge-base HEAD origin/main 2>/dev/null || git -C "$root" rev-parse HEAD 2>/dev/null
}

# Every file this branch changed: committed since the base, staged, unstaged, or new and not ignored.
changed_files() {
  local base
  base=$(base_commit)
  {
    [ -n "$base" ] && git -C "$root" diff --name-only "$base" 2>/dev/null
    git -C "$root" ls-files --others --exclude-standard 2>/dev/null
  } | sort -u
}

# One hash for the exact state of the work: HEAD, every uncommitted change, every new file.
# Two runs on the same tree give the same key, so a green result can be reused.
tree_key() {
  {
    git -C "$root" rev-parse HEAD 2>/dev/null
    git -C "$root" diff HEAD --binary 2>/dev/null
    git -C "$root" ls-files --others --exclude-standard -z 2>/dev/null |
      (cd "$root" && xargs -0 shasum 2>/dev/null)
  } | shasum | awk '{print $1}'
}

# A file's last-change time, in seconds. GNU stat (Linux) first: on Linux, BSD's `stat -f %m` doesn't fail,
# it prints filesystem data, so trying it first gives a wrong value. On macOS `stat -c` fails and BSD stat runs.
mtime() {
  stat -c %Y "$1" 2>/dev/null || stat -f %m "$1"
}

need_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "Blocked: jq is not installed, so this safety check cannot run. Install it with \`brew install jq\`." >&2
    exit 2
  fi
}
