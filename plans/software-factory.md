# Plan: measure and improve the factory that builds this product

Date: 2026-12-05. Owner: Alexandre. Status: draft, awaiting Alexandre's review.
Source: `intent/software-factory.md`. Anthropic's AI-Native SDLC Playbook (pages 29, 42 to 44, 48 to 51). Zach Lloyd's talk "Engineer Your Coding Agents Like Any Other System".
Evidence: this repo's git history and one Claude Code session file, read for field names only. Nothing in this plan has been built. No other team was interviewed. No LP analyst has been interviewed, so the product-side pain is still inferred.

## Summary

- **Goal.** Each agent run leaves a record. A check scores the records. An agent proposes fixes to the factory. A person merges them.
- **Seven steps, one session each.** Each ends with a commit, a drift-log row and a lesson note in `docs/learn/`.
- **Order.** F1 first, because every later step reads its records. F2 before any replay or unattended run. F7 last.
- **No product change.** `erm/`, `app/` and `tracker/` are not touched.
- **Spend.** F1 to F4 call no AI model. F5 to F7 do. Each sets a cap before it runs.

## What already exists (checked 2026-12-05)

| Need | Repo has | Effect on the plan |
|---|---|---|
| Data on each agent run | 48 session files on this computer. Each step holds token counts, model, git branch and time. No dollar amount | F1 reads them. Cost is an estimate from tokens and a dated price list |
| Limits on what an agent can do | Four hooks in `.claude/hooks/`. They block agent tools, not shell commands the agent starts. No sandbox is set | F2 adds the sandbox. Hooks stay |
| A factory definition | `CLAUDE.md`, `REVIEW.md`, 4 skills, 1 agent, 4 hooks, 4 CI workflows, `Makefile`. No single list | F3 adds one file that lists them, and a check |
| A known repeated mistake | `plans/*-drift.md` logs files changed outside the plan | F4 scores that first, because cases exist |
| A way to open a draft from a signal | `eval/bands.py` writes a draft intent on a breach | F5 copies the pattern |
| An agent in CI | `.github/workflows/review.yml` runs Claude on pull requests | F7 copies its setup |

## Shared rules

- New code lives in `factory/`. Tests in `tests/`.
- Run records live in `data/factory/`, git-ignored. They hold counts, costs, ids and branch names. Never message text.
- Test fixtures are made-up session files. No real session text enters git.
- Committed reports hold totals only, under `outputs/analyses/`.
- Every dollar figure from tokens is labelled "estimated from tokens".
- Every AI score is labelled as an AI score.
- After each step's commit: `uv run python -m eval.plan_drift plans/software-factory.md <step>`.
- `make test` and `make lint` pass before each commit. `CLAUDE.md` gets the new command and test count.

## Steps

### F1. Run ledger

Files: `factory/ledger.py`, `factory/prices.yaml`, `tests/test_factory_ledger.py`, `tests/fixtures/factory/`, `.gitignore`, `Makefile`.

1. Read each session file. Write one record per session: session id, branch, start, end, model, tokens by type, estimated cost, messages typed by a person, sub-agent runs.
2. `factory/prices.yaml`: price per token type per model, with the date checked and the source page.
3. Join records to merged pull requests by branch name, using `gh`.
4. `make ledger` prints: runs recorded, pull requests matched, estimated cost per merged pull request, person messages per pull request.

Exit criteria
- Every session file gives a record, or is listed with the reason it failed.
- The share of the 21 merged pull requests matched to a run is printed. Its value is unobserved today.
- Tests: token sums, a model missing from the price list fails loudly, no message text in any record.
- Lesson note: what a run record holds, and why cost needs a unit.

### F2. Sandbox for agent commands

Files: `.claude/settings.json`, `factory/sandbox_probe.py`, `tests/test_factory_sandbox.py`, `Makefile`.

1. Read Claude Code's sandbox documentation first. The setting names below come from the playbook's example (page 42) and are unchecked against the current version.
2. Switch the sandbox on. Refuse to start when it can't start. Never retry a failed command outside it.
3. Allowed websites: only what the repo's commands need. Starting list: GitHub, the Python package index, `sec.gov`, the Anthropic API. Trim after one day of use.
4. Deny reads of `.env*`, `~/.ssh` and cloud credential files. Remove key variables from sandboxed commands.
5. `make sandbox-probe` runs three commands that should fail: read `.env`, read `~/.ssh`, reach a website off the list.

Exit criteria
- 3 of 3 probes blocked. Output recorded.
- `make test`, `make lint` and `make evals` still pass inside the sandbox.
- Commands that need a key (`make tool-choice`, live evals) are listed, with how each gets its key.
- A person reviews and merges the settings change. An agent never widens it.
- Lesson note: hooks limit the agent's tools, the sandbox limits the computer. One case of each.

Risk: the sandbox may break `uv` downloads or the app's first index build. If so, record which website or path was needed and add only that.

### F3. Factory as code

Files: `factory/factory.yaml`, `factory/manifest.py`, `tests/test_factory_manifest.py`, `.github/workflows/ci.yml`.

1. `factory/factory.yaml` lists: skills, agents, hooks, CI workflows, gates and who approves each, models per job, sandbox on or off per job, spending cap per job.
2. `factory/manifest.py` fails when the file and the repo disagree: a hook on disk and not listed, or listed and missing.
3. CI runs the check.

Exit criteria
- The check passes on the current repo, and fails in a test when a hook file is removed.
- Lesson note: why one file lets you branch, compare and roll back a factory.

### F4. One score on every run

Files: `factory/score.py`, `evals/factory_scores.yaml`, `tests/test_factory_score.py`.

1. First score, no AI: did the run change files its plan step did not name? Read from the drift logs and git.
2. Second score, no AI: did the first CI run on the pull request pass?
3. Store scores next to the ledger record. `make ledger` adds both rates.

Exit criteria
- Both rates printed for all matched pull requests. Values unobserved today.
- The known case (3 of 4 steps of the drift-tracking plan) shows up in the output.
- Lesson note: an online score is a check on recorded runs, not on code.

### F5. A fix proposed as a pull request

Files: `factory/propose.py`, `tests/test_factory_propose.py`.

1. Group failed scores by cause. With at least 2 cases of one cause, write a draft change to a factory file and the cases behind it.
2. Default: write the draft to `outputs/patches/`. `--open-pr` is off by default.
3. First target: the test-count line in `CLAUDE.md`, which caused the known case.
4. Uses Claude only with `LW_FACTORY_AI=1`. Cap: $1 per run, estimated from tokens.

Exit criteria
- One draft fix produced from real ledger data. A person merges or rejects it. Either result is recorded.
- The draft never touches `.claude/hooks/`, the sandbox settings or `REVIEW.md` without a line saying a person must approve.
- Lesson note: why the fix is a pull request and not a silent change.

### F6. Benchmark on our own tasks

Files: `factory/bench.py`, `evals/factory_tasks.yaml`, `tests/test_factory_bench.py`.

1. Pick 5 past plan steps. For each: starting commit, the plan step text, and the checks that say it worked (`make test`, `make lint`, `make evals`, files expected).
2. Replay each in a fresh worktree, inside the sandbox, with no key except the model key.
3. Run two setups that differ in one thing only. First comparison: two models.
4. Report per setup: tasks passed, estimated cost, time.

Exit criteria
- A table with 2 setups and 5 tasks. Pass counts and costs are observed, not estimated from memory.
- Cap: $10 for the whole comparison. The run stops at the cap and reports.
- The report says 5 tasks is too few to rank setups with certainty.
- Lesson note: why the only fair test of a model is your own tasks.

### F7. One unattended change

Files: `.github/workflows/factory-run.yml`, `factory/factory.yaml`.

1. A GitHub issue with a set label starts Claude in CI, in a container, with a capped key and a token that can only open a pull request.
2. Scope: one small, low-risk change. First candidate: update a generated doc.
3. The existing review workflow and gates then run as for any pull request. A person merges.

Exit criteria
- One pull request opened with no typed prompt. Its ledger record shows 0 person messages before the pull request.
- The agent holds no production credential. `production-gate.sh` is unchanged.
- Lesson note: what changed between prompting on a laptop and a loop that runs alone.

## Open decisions for Alexandre

- F1: estimated cost, or billed cost from the Anthropic console? Default: estimated, labelled.
- F2: sandbox for every session on this repo, or only replays and unattended runs? Default: every session, because one rule is easier to keep.
- F6: which two setups first? Default: two models, same effort.
- F7: a GitHub Action, or a cloud session? Default: a GitHub Action, because `review.yml` already works that way.
