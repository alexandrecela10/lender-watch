# Drift log: software-factory.md

One row per build step. A departure is a file the step changed that its plan step does not name, or a planned file it left unchanged.

| Date | Step | Changed, not planned | Planned, not changed |
|---|---|---|---|
| 2026-12-05 | F1 | `CLAUDE.md`, `docs/learn/09-a-ledger-for-agent-runs.md`, `factory/__init__.py`, `outputs/analyses/factory-ledger.md`, `tests/fixtures/factory/README.md`, `tests/fixtures/factory/projects/-tmp-demo-repo--claude-worktrees-wt-one/22222222-bbbb-4bbb-8bbb-000000000002.jsonl`, `tests/fixtures/factory/projects/-tmp-demo-repo--claude-worktrees-wt-one/22222222-bbbb-4bbb-8bbb-000000000002/subagents/agent-a1.jsonl`, `tests/fixtures/factory/projects/-tmp-demo-repo-two/33333333-cccc-4ccc-8ccc-000000000003.jsonl`, `tests/fixtures/factory/projects/-tmp-demo-repo/11111111-aaaa-4aaa-8aaa-000000000001.jsonl` | `tests/fixtures/factory/` |

Notes:
- F1: `CLAUDE.md`, the lesson note, `factory/__init__.py` and the totals report are asked for by the plan's shared rules, but the step's "Files:" line did not name them.
- F1: the fixture rows are one planned folder listed file by file. The check compares names, so it reports both sides.
