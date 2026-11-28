# Plan: a portfolio early-warning loop that runs and learns on its own

Date: 2026-11-28. Owner: Alexandre. Status: draft, awaiting Alexandre's review.
Source: `intent/list-from-tracker.md`, `intent/watchlist-in-chat.md`, `intent/tell-me-what-changed.md`, `intent/alert-feedback-loop.md`.
Evidence: the repo's code at commit `a0abe1c`. Nothing here has run inside Claude end to end. No analyst has been interviewed. The pain is inferred.

## Summary

- **Goal.** Claude fetches the portfolio from a tracker, checks it against lender filings, reports only what changed, and records the analyst's verdict on each alert. Every verdict grows the golden set.
- **Four streams, one shared record.** The record is what `check_list` already returns, saved with a run id. No new format.
- **Order.** Step 0 here. Then three build sessions in parallel, in separate worktrees. Feedback loop after "what changed" step 1. Demo last.
- **Demo.** One recorded run in Claude Desktop with two MCP servers connected: the stand-in tracker and Lender Watch. It runs with no copy and paste.
- **Learning.** Every step ends with a lesson note in `docs/learn/` that teaches one MCP or shipping concept, with real output.

## What already exists (checked 2026-11-28)

| Intent says | Code says | Effect on the plan |
|---|---|---|
| Watchlist: "only one company at a time" | `check_lenders` takes up to 200 names in one call (`erm/assist.py`, `MAX_NAMES = 200`) | Watchlist step 1 is done. Correct the intent. |
| Watchlist: "only on my laptop" | `erm/service.py` serves the same tools over HTTP at `/mcp`, with sign-in, deployable to Fly.io | Step 3 shrinks to: a public demo mode on sample data, no sign-in, no saving tool. Whether it is deployed today is unobserved. |
| Watchlist: "raw data, retold in paragraphs" | Rows already carry `flag`, `what_it_shows`, `as_of`, `filing_url` | Step 2 (the table in chat) is the real remaining work. |
| What changed: "compare with the previous run" | Each row already has `change` against the prior quarter, plus `data_version` and `rule_version` | A run-to-run comparison adds: new flags, cleared flags, and changes caused by a new rule version or new data, reported apart. |
| Feedback: "marks next to match answers" | `confirm_match` and `erm/store.py` already save a person's match answer | The marking tool copies this pattern. |

## The shared run record

A run is the output of `assist.check_list(...)`, saved as one JSON file, plus four fields:

| Field | Meaning |
|---|---|
| `run_id` | Unique id, set when the run is saved |
| `ran_at` | When it ran (UTC) |
| `list_id` | Which list was checked (the tracker's list id, or `pasted`) |
| `list_hash` | A hash of the sorted names, so two runs on different lists are never compared |

Existing fields it already holds: `as_of`, `compared_with`, `data_version`, `rule_version`, `flag_rule`, `counts`, and `rows`. Each row has `flag`, `value_pct`, `change`, `linked_because`, `to_confirm` and `loans` (each with `filing_url` and `filing_row`).

Rules:
- Runs are saved under `data/runs/` (git-ignored). The two demo runs used in tests live under `tests/fixtures/runs/`, built from `data/demo/sample_list.csv` and public data only.
- "What changed" compares two runs only when `list_hash` matches, or reports which names were added and removed.
- A change where `rule_version` or `data_version` differs is labelled "changed by the engine", never "changed at the company".

## Streams and file ownership

No two sessions touch the same file. Shared files (`CLAUDE.md` test count, `README.md`, `docs/learn/README.md`) change only at merge, in this session.

| Session | Owns | Builds | Ends with |
|---|---|---|---|
| **A. Watchlist** | `erm/lender_tools.py`, `erm/mcp_server.py`, `erm/service.py` | Ranked short summary as the tool's first lines; the table in chat (MCP Apps where the client shows it, plain text otherwise); public demo mode on sample data | Lesson note: tool results, structured output, MCP Apps |
| **B. What changed** | new `erm/runs.py` (save and load runs), new `erm/changes.py`, `tests/fixtures/runs/`, the `data/runs/` line in `.gitignore` | Save a run; compare two runs; scheduled run after each data refresh; an email digest of the changes (written to `data/outbox/` in tests, sent to Alexandre only in the demo; the mail provider's key lives in `.env`) | Lesson note: why the engine, not the assistant, decides what changed |
| **C. Tracker** | new `tracker/` (its own small MCP server and a public list) | Stand-in tracking system Claude can read; `list_portfolios` and `get_portfolio` tools; each company carries an investment size, synthetic and labelled as such, which the review policy reads | Lesson note: two MCP servers, one assistant, the assistant carries the data between them |
| **D. Feedback loop** (after B step 1 merges) | `erm/store.py` (new marks table), a new `mark_alert` tool in `erm/lender_tools.py` (after A merges), `data/eval/` person labels, `eval/offline.py` | Three-way mark on each alert; Claude as judge under `evals/alert_review.yaml` (large investment: a person decides, Claude only suggests; small investment: Claude decides, a person checks a random sample and every early warning; engine changes and open names wait for a person); disagreement in the sample suspends Claude's final say above a limit; "wrong company" marks from a person become person labels in `data/eval/person_labels.csv` through a pull request, tested by `make evals`; an outcome set for the flag rule | Lesson note: a golden set that grows from use, and a judge that earns its autonomy |

## Merge order

1. **Step 0** (this session): intents in `intent/`, this plan, Alexandre's corrections.
2. **A, B, C in parallel.** C uses `check_lenders` as it is today, so it doesn't wait for A.
3. **A merges first.** B and C rebase on it.
4. **B merges.** Then **D** starts. It needs B's alerts and A's tool file.
5. **C merges** with its recorded example redone on A's final output.
6. **D merges.**
7. **Demo** (this session): the end-to-end recording.
8. Later, gated: B step 3 (MCP Events) once a client supports it; A's public hosting is Alexandre's `make host-deploy`.

## The demo

What a viewer sees, in Claude Desktop, with the tracker and Lender Watch connected:

1. "Check my portfolio for early warnings." Claude calls `tracker.get_portfolio`, then `lender-watch.check_lenders` with the whole list. No names are pasted.
2. A table appears in the chat, worst first, with a filing link on every row and the quarter it covers.
3. "What changed since last quarter?" Claude calls the comparison and shows only the changes, with "changed by the engine" kept apart.
4. The email digest arrives with the same changes. Small positions already carry Claude's verdict and its reason; large ones say "needs your verdict".
5. "That one is a false alarm, wrong company." Claude calls `mark_alert` after the person says it. The next step shows the new person label in a pull request, and `make evals` testing it. The quarterly report shows how often the analyst disagreed with Claude in the sample.

Recording: a screen recording of Claude Desktop, plus a scripted rerun through the Agent SDK so the demo can be replayed without a person. Both on public data only. Whether Claude Desktop renders MCP Apps tables today is unobserved. Check before promising step 2 of the demo.

## Learning track for Alexandre

One lesson note per step, in `docs/learn/`. Each one gives: the concept in everyday words, the same question without and with the step (real output), and one thing that went wrong.

| Note | Concept | From stream |
|---|---|---|
| 01 | What an MCP server is: tools, resources, prompts; local (stdin) vs hosted (HTTP) | already in repo, written up |
| 02 | Tool descriptions are the product: how Claude decides to call a tool (`make tool-choice`) | A |
| 03 | Structured output and MCP Apps: showing a table, not paragraphs | A |
| 04 | Two servers, one assistant: who carries the data, who holds the access rights | C |
| 05 | Sign-in for hosted MCP (OAuth, protected resource metadata), and why the demo mode has none | A |
| 06 | Deterministic code vs model judgement: why "what changed" is code | B |
| 07 | Notifications and MCP Events: what exists in the specification, and which clients support it | B |
| 08 | A golden set that grows from use; evals as the release gate | D |
| 09 | Shipping it: rate limits, logging without names, cost per run, rollback | all |

## How each stream follows the AI-native SDLC playbook

Each stream passes the playbook's six stages. Each stage commits a file the next one reads, and Alexandre approves at each gate. No build session starts before its spec is approved.

| Stage | File committed | Gate | Check reused from this repo |
|---|---|---|---|
| Plan | `intent/<slug>.md` | Alexandre approves | `intent-md` skill |
| Design | `specs/<slug>.md` + goals file + state file | Alexandre approves after `/prd-review-panel` | `/goal-gate` on the goals file |
| Build | `plans/<slug>.md`, one commit per step | Drift log flags departures | `eval.plan_drift` |
| Test | tests, evals, lesson note | Verifier agent, then Alexandre | `make test`, `make lint`, `make evals`, `.claude/agents/verifier.md` |
| Deploy | pull request; rollback rehearsal | Alexandre merges and runs `make host-deploy` | production gate |
| Maintain | quarterly report, incidents | `make bands`, `make tool-choice` | stream D feeds false alarms back into evals and new intents |

Two additions of ours, not in the playbook: every spec's exit criteria include a recorded Claude run of that step (so the demo builds up step by step), and the Maintain stage's feedback grows the golden set.

## Build steps

One section per step, so `eval.plan_drift` can compare each commit with its planned files. B1 to C2 were written after the build, from the session briefs and the commits (added 2026-11-28).

### A0. Correct the watchlist intent
Files: `intent/watchlist-in-chat.md`

### A1. Ranked summary first in the tool result
Files: `erm/lender_tools.py`, `tests/test_lender_tools.py`

### A2. Table shown in chat
Files: `erm/lender_tools.py`, `erm/mcp_server.py`, `docs/learn/02-tool-descriptions.md`, `docs/learn/03-structured-output-and-mcp-apps.md`

### A3. Public demo mode for the hosted service
Files: `erm/service.py`, `tests/test_service.py`, `docs/learn/05-hosted-mcp-sign-in.md`

### B1. Save and load runs
Files: `erm/runs.py`, `tests/test_runs.py`, `tests/fixtures/runs/fixture-2026q1.json`, `tests/fixtures/runs/fixture-2026q2.json`, `.gitignore`

### B2. Compare two runs
Files: `erm/changes.py`, `tests/test_changes.py`

### B3. Scheduled run and email digest
Files: `erm/watch.py`, `erm/digest.py`, `tests/test_digest_and_watch.py`

### B4. Lesson notes 06 and 07
Files: `docs/learn/06-code-decides-what-changed.md`, `docs/learn/07-notifications-and-mcp-events.md`

### C1. Stand-in tracker server
Files: `tracker/__init__.py`, `tracker/server.py`, `tracker/portfolios.json`, `tests/test_tracker.py`, `docs/learn/01-what-an-mcp-server-is.md`

### C2. Recorded run of Claude using both servers
Files: `tracker/record_demo.py`, `tracker/README.md`, `tracker/recordings/check-portfolio.json`, `tracker/recordings/check-pasted.json`, `tests/test_tracker_recording.py`, `docs/learn/04-two-servers-one-assistant.md`

### M1. Merge follow-ups for B and C
Files: `Makefile`, `.gitignore`, `CLAUDE.md`

The drift tool never counts the plan or its log as changed, so a step that edits the plan doesn't list it.

### D1. Marks on alerts, the review policy, and Claude as judge
Files: `erm/store.py`, `erm/alert_review.py`, `erm/alert_judge.py`, `evals/alert_review.yaml`, `tests/test_alert_marks.py`

### D2. Person labels that `make evals` tests, and the outcome set
Files: `eval/person_labels.py`, `eval/alert_outcomes.py`, `eval/offline.py`, `data/eval/person_labels.csv`, `tests/test_person_labels.py`

Person labels go to their own file, not into `data/eval/answer_key.csv`. Every answer-key pair is Claude's and comes from a fixed pool with stored scores; a person's label is tested live against the engine instead. Keeping them apart also keeps person and Claude labels from mixing.

### D3. Quarterly report and lesson note 08
Files: `eval/alert_report.py`, `docs/learn/08-golden-set-from-use.md`, `tests/test_alert_report.py`

### D4. Verdicts in the email digest and the scheduled run
Files: `erm/digest.py`, `erm/watch.py`, `tests/test_digest_and_watch.py`, `CLAUDE.md`

### D5. what_changed and mark_alert for Claude (after A merges)
Files: `erm/alert_tools.py`, `erm/lender_tools.py`, `erm/mcp_server.py`, `erm/alert_review.py`, `tracker/portfolios.json`, `tests/test_alert_tools.py`, `tests/test_assist.py`, `tests/test_tracker.py`

Local server only: the hosted service keeps exactly two tools (`tests/test_service.py`), so no runs or marks are saved on a shared server yet. `what_changed` is added because the demo's step 3 needs it. A third synthetic portfolio, `demo-fund-iii`, makes Anaplan a small position so the demo can show Claude deciding under the review policy.

### E1. The end-to-end loop demo
Files: `tracker/record_loop.py`, `tracker/recordings/early-warning-loop.json`, `tests/test_loop_recording.py`, `docs/demo-early-warning-loop.md`, `tracker/README.md`, `Makefile`, `CLAUDE.md`

D is built in this session (Alexandre, 2026-11-28: "continue alone"). The marking tool waits for A, which owns `erm/lender_tools.py`.

## Checks at every merge

`make test`, `make lint`, `make evals`. `make tool-choice` when a tool description changes (about $0.25). The drift log, `uv run python -m eval.plan_drift plans/portfolio-risk-loop.md <step>`, after each commit.

## Open questions for Alexandre

- Correct the Watchlist intent to match the code, or let session A do it as its first commit?
- Answered 2026-11-28: alerts land by email and in Claude.
- Which mail provider sends the digest? Needs an account and a key in `.env`; Alexandre sets it up.
- What counts as a small investment, and how big is the audit sample? Ask the risk specialist.
- Answered 2026-11-28: analysts mark alerts; Claude judges the rest under the review policy.
- Demo client: Claude Desktop only, or also claude.ai with the hosted connector? The second needs the service deployed.
