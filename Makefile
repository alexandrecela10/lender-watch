.PHONY: lab test lint evals run desk excel mcp tracker tracker-demo loop-demo service hooks dev prod prod-down rollback approve-prod rehearse-rollback

test:
	uv run pytest

lint:
	uv run ruff check . && uv run ruff format --check .

evals:
	uv run python -m eval.offline

# Does Claude pick the Lender Watch tool when it should, and only then? Sends public prompts to Anthropic.
.PHONY: tool-choice
tool-choice:
	uv run python -m eval.tool_choice --live --summary tool-choice-summary.md

# Is anyone using it, what do they do with its flags, what could it be worth? Writes outputs/impact/. No network.
# MINUTES=<n> tries a value for the one assumption: minutes to check one company by hand.
.PHONY: impact
impact:
	uv run python -m eval.impact $(if $(MINUTES),--minutes $(MINUTES))

.PHONY: bands
bands:
	uv run python -m eval.bands

# What the coding agents on this repo used: tokens, estimated cost, person messages, per merged pull request.
# Reads Claude Code's session files on this computer and asks GitHub for merged pull requests. No AI model.
.PHONY: ledger
ledger:
	uv run python -m factory.ledger --report outputs/analyses/factory-ledger.md

run:
	uv run streamlit run app/review.py

desk:
	uv run python -m app.desk.server

# Lender Watch for real Excel on this computer: the service over HTTPS on port 3000, no sign-in.
excel:
	LW_PORT=3000 LW_TLS_DIR=$$HOME/.office-addin-dev-certs uv run python -m erm.service

# The hosted service, run locally with no sign-in (127.0.0.1 only).
service:
	uv run python -m erm.service

mcp:
	uv run python -m erm.mcp_server

# The stand-in portfolio tracker, its own MCP server over stdin (public names, synthetic sizes).
tracker:
	uv run python -m tracker.server

# Replays the saved run of Claude using the tracker, then Lender Watch. No network, no key.
tracker-demo:
	uv run python -m tracker.record_demo --replay

# Replays the saved end-to-end loop: tracker, what changed, Claude as judge, a person's verdict. No network.
loop-demo:
	uv run python -m tracker.record_loop --replay

# Installs the git pre-commit key scan, so commits made outside Claude Code are checked too.
hooks:
	ln -sf ../../scripts/pre-commit .git/hooks/pre-commit
	@echo "pre-commit key scan installed"

# The review app in Docker, with live code reload. Needs no key.
dev:
	docker compose --profile dev up --build

# Build the current commit's image and run it as prod. Needs a person's approval (make approve-prod).
prod:
	./scripts/prod-deploy.sh

# Stop prod and keep its images. The production gate asks agents for a person's approval first.
prod-down:
	docker compose -p erm --profile prod down

# A person approves one production change, in their own terminal. Agents are blocked from this.
approve-prod:
	./scripts/approve-prod.sh

# Return prod to the previous good image. Needs a person's approval (make approve-prod).
rollback:
	./scripts/rollback.sh

# Deploy the current commit of the hosted Lender Watch service to Fly.io. Needs a person's approval (make approve-prod).
.PHONY: host-deploy
host-deploy:
	./scripts/host-deploy.sh

# Try a rollback in a separate Docker project. Real prod is not touched.
# Usage: make rehearse-rollback GOOD=<commit> NEW=<commit>
rehearse-rollback:
	./scripts/rehearse-rollback.sh $(GOOD) $(NEW)

# Lender Watch Lab: rebuild the company-quarter panel and rerun the walk-forward test (needs SEC files in data/raw/bdc).
lab:
	uv run python -m lab.panel --raw data/raw/bdc --out data/lab/panel.parquet
	uv sync --group lab && uv run python -m lab.predict
