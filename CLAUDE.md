# Entity Reconciliation Machine

**Product:** an entity reconciliation engine for private capital. It links the same company across sources that name it differently, and returns facts with a link to the source row. First use: LP analysts see lender-side stress (BDC loan marks) on the companies inside their PE funds.

**Brief and decisions:** `outputs/opportunity-analyses/`, then `outputs/prds/`. Earlier drafts: `docs/archive/PRD_1.md`, `docs/archive/CLAUDE_1.md` (context only, not binding).

**Hard constraints**
- Public data only (SEC EDGAR, SEC BDC data sets, sponsor websites). No employer, client or counterparty data. Company names from public sources are fine.
- Every fact keeps its source (filing URL + row). No uncited value is ever shown.
- Pain is inferred from public signals until real LP users are interviewed. Say so in every document.
- Core engine stays source-agnostic so other side projects and customers can plug in their own lists and sources.
- SEC access: declared User-Agent, max 5 requests/second, cache every download under `data/raw/` (git-ignored).
- Keys live in `.env`. Never print or commit them.

**Stack:** Python 3.12 via `uv`. Engine in `erm/`, app in `app/`, measurement in `eval/`, data in `data/`. See `README.md`.

## Commands

Run from the repo root. Healthy output in brackets.
- `make test`: runs `uv run pytest` [`N passed` with 0 failed and 0 errors, about 7 minutes; the first run on a machine adds about 100 seconds to build the app's search index]
- `make lint`: runs `ruff check` and `ruff format --check` [`All checks passed!` then `N files already formatted`; any `Would reformat` line is a failure]
- `make evals`: offline eval gate, `uv run python -m eval.offline`, thresholds in `evals/thresholds.yaml` [`precision 1.000`, `recall 0.936`, `PASS`]. It replays saved name-search hits and judge verdicts, so it only re-tests the exact-name rule live.
- `make bands`: compares the share of names needing a person's review with the provisional range in `evals/bands.yaml`, `uv run python -m eval.bands` [`No check made` until enough runs exist, or `No action needed`; it exits 1 and writes a draft intent when the share is outside the range]
- `make impact`: is anyone using it, what do they do with its flags, what could it be worth; writes `outputs/impact/`. It reads `data/metrics.sqlite` and replays a scripted demo, no network [`Wrote .../report.md`, then one line on real use]. Runs count as real only after `real_use_since` in `evals/impact.yaml`. Alexandre sets that date; never fill it in. `minutes_per_manual_check` is 15, an estimate nobody has timed; never change it without Alexandre or call it measured. Never present demo or builder runs as use
- `make run`: the review app, `uv run streamlit run app/review.py` [Streamlit prints a local URL]
- `make desk`: the workbook with an assistant, `uv run python -m app.desk.server` [prints `Analyst Desk is ready` and a local URL; first run on a machine adds about 100 seconds]
- `make excel`: the Lender Watch service over HTTPS on port 3000 for the Excel add-in, no sign-in; needs `npx office-addin-dev-certs install` first [prints `Lender Watch is ready: https://localhost:3000`]
- `make service`: the hosted service run locally, no sign-in, 127.0.0.1 only, `uv run python -m erm.service` [prints `Lender Watch is ready: http://localhost:8770`]
- `make mcp`: the tool server for AI agents, `uv run python -m erm.mcp_server` [no output; it serves over stdin and exits when stdin closes]
- `make tracker`: the stand-in portfolio tracker, its own MCP server, `uv run python -m tracker.server` [no output; serves over stdin]. Public names, synthetic investment sizes
- `make tracker-demo`: replays the saved run of Claude using the tracker, then Lender Watch, no network or key [prints the tool calls and Claude's answer]
- `make loop-demo`: replays the saved end-to-end loop: Claude reads Demo Fund III, asks `what_changed`, the judge settles the small position, a scripted verdict is recorded with `mark_alert` [ends with two marks and `success`]. Re-record: `uv run --with claude-agent-sdk python -m tracker.record_loop --env-file <.env> --data <folder with holdings_clean.parquet>`, about $0.05 plus a few cents of judge calls. Walkthrough: `docs/demo-early-warning-loop.md`. Film it as a 41-second video from the saved run, no network: `uv run --with playwright==1.56.0 --with imageio-ffmpeg python -m tracker.film_loop` [`Wrote .../early-warning-loop-demo.mp4`]
- `uv run python -m erm.watch data/demo/sample_list.csv --list-id demo`: the scheduled run; checks the list only when lender data, flag rule or list changed, saves the run, writes the digest of changes to `data/outbox/` [a run id and counts, or that nothing moved]. `--send` also emails it, only with every SMTP setting in `.env`; a person decides to send. `--sizes tracker/portfolios.json --portfolio demo-fund-i` adds verdicts under `evals/alert_review.yaml`; Claude judges only with `LW_ALERT_JUDGE=1`
- `uv run python -m eval.alert_report`: verdicts per quarter, how often a person disagreed with Claude, outcomes a quarter later [counts only, no company names]
- `make tool-choice`: does Claude call Lender Watch when it should, and only then; sends 30 public prompts to Anthropic, about $0.25 a run [a table with `20 of 20`, `10 of 10`, `PASS`]
- Prototype on synthetic data, this computer only: `uv run python scripts/make_synthetic.py --seed 2026` rebuilds `data/synthetic/` [`Wrote .../data/synthetic`, files identical to git]; `uv run python -m eval.letters --live` sends the 20 synthetic letters to Anthropic and scores the reader, about $0.13 [`Events found: 27 of 27`]. In the tools, the reader and the explainer's wording call Anthropic only with `LW_PROTOTYPE_AI=1`
- `uv run python scripts/make_manifest.py --base-url <https url>`: writes the Excel add-in manifest for one address [`Wrote ... for <url>`]
- `uv run python -m eval.plan_drift plans/<plan>.md <step>`: run right after each build step's commit, then amend the commit with the log; lists files changed outside the step's plan and appends a row to `plans/<plan>-drift.md` [one row, `none` when the build matches the plan]. The log is the control for plan drift: it flags a departure for the reviewer and blocks nothing. Updating the plan in the same commit is optional
- `make lab`: Lender Watch Lab, rebuilds `data/lab/panel.parquet` from `data/raw/bdc/` (about 1 minute) and reruns the walk-forward markdown test, writing `lab/results/` and an MLflow run in `data/lab/mlflow.db` [`boosting minus plain rule ... 95% range: +0.041 to +0.073` on the 23 cached files]. Extraction check: `uv run python -m lab.extract --rows 60 --live`, about $0.17 [`44` rows located, Claude 44 of 44 fair values]. Matching: `uv run python -m lab.matching learned|sheet|agree`. Results and limits: `outputs/analyses/lender-watch-lab.md`
- `make hooks`: run once after cloning: installs the git pre-commit key scan [`pre-commit key scan installed`]
- `make dev`: the review app in Docker, public data, no key [serves on port 8501]
- `make rehearse-rollback GOOD=<commit> NEW=<commit>`: tries a rollback in a separate Docker project; real prod is not touched [ends with `== PASS`]
- `make prod`, `make prod-down`, `make rollback`: real prod. Agents are blocked until a person runs `make approve-prod` in their own terminal. Never try to get around this gate.
- `make host-deploy`: deploys the hosted Lender Watch service to Fly.io from a clean copy of the commit. Same rule: a person approves and runs it. Once `outputs/patches/production-gate-host.patch` is applied, the gate also blocks agents from `fly` commands that change the app.

## Verifying your work

Hooks enforce these rules, so they hold even when an instruction is missed (`.claude/settings.json`):
- Marking a task complete runs the tests for the files that changed (`.claude/hooks/tests-for-change.sh`).
- Stopping runs `make test`, `make lint` and `make evals`, and, if `app/` changed, needs the verifier's browser step on this exact version (`.claude/hooks/done-gate.sh`). Passing tests may not drop in number. After 3 failed stops in a row it hands over to Alexandre in `.claude/gate-state/needs-you`.
- `.env` can't be read, and `data/raw/`, the eval answer files and the guardrails (`.claude/hooks/`, `.claude/agents/`, settings) can't be edited. Shell commands run in a sandbox that enforces the same. Guardrail changes go to Alexandre as a patch in `outputs/patches/`.
- Proof: `uv run pytest tests/test_gates.py` seeds each fault and checks its gate; `scripts/gate-check-live.sh` checks the permission rules and sandbox in a real Claude session.

- Run `make test` and `make lint` before reporting any task done. Paste their output in the report.
- When a test fails, fix the code, not the test.
- Never skip, mark as expected to fail, or delete a failing test.
- For any change under `app/`, also run the verifier's browser step (`.claude/agents/verifier.md` step 6). It checks screenshots against `specs/review-app-acceptance.md`.

## Things Claude gets wrong

Data rules learned the hard way:
- In SEC's `soi.tsv`, use `ddate` as the period. About half the rows are prior-period comparison schedules.
- Check any column or claim against a real filing before relying on it.
- All labels so far are Claude's. Never describe them as human or hand-labelled.
- Principal can be in local currency while cost and value are in US dollars. There is no currency tag.
- Flags use the size-weighted average. A single small position never flags a company.
