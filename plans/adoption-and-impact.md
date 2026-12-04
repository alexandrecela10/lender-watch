# Plan: from usage logs to adoption and business impact

Date: 2026-12-04. Source: `intent/adoption-and-impact.md`. Status: built step by step, awaiting Alexandre's review.
Evidence: the repo's code at `1283d39`. No analyst has used the tool. Adoption and impact are unobserved.

## Summary

- **Goal.** One command, `make impact`, says whether anyone uses Lender Watch, what they do with its flags, and what that could be worth.
- **Unit of count.** One flag is one company in one quarter for one person. Showing it three times is still one flag.
- **North star.** Flags with a person's verdict, out of flags shown.
- **Names stay out.** The metrics file gets counts and random ids. The link from a company to its random id stays in the decision store, which already holds names.
- **No real use is claimed by default.** Runs count as real only after a start date Alexandre sets in `evals/impact.yaml`. The date is empty.

## Not tackled

- Named users. Missing: a login on the local tools.
- Time a person spends inside the tool. Missing: a reason to track it.
- Whether a flag led to a trade or a call. Missing: a link to the firm's own records. A person can say so, and that is recorded as their word.

### M0. Baseline

Files: `intent/adoption-and-impact.md`, `docs/progress/README.md`, `docs/progress/M0-baseline.md`, `docs/learn/09-what-we-measure-today.md`, `docs/decisions.md`

### M1. Action events

Files: `erm/actions.py`, `erm/telemetry.py`, `erm/store.py`, `erm/assist.py`, `erm/alert_tools.py`, `erm/lender_tools.py`, `erm/service.py`, `erm/runs.py`, `erm/watch.py`, `app/review.py`, `app/desk/server.py`, `tests/conftest.py`, `tests/test_actions.py`, `docs/progress/README.md`, `docs/learn/10-recording-what-people-do.md`, `docs/decisions.md`

### M2. Metrics tree and impact report

Files: `eval/impact.py`, `eval/impact_demo.py`, `evals/impact.yaml`, `Makefile`, `pyproject.toml`, `uv.lock`, `.gitignore`, `tests/test_impact.py`, `outputs/impact/report.md`, `outputs/impact/funnel.png`, `outputs/impact/quality-cost.png`, `docs/progress/README.md`, `docs/progress/img/M2-funnel.png`, `docs/learn/11-the-metrics-tree.md`, `docs/decisions.md`, `CLAUDE.md`

### M3. One-page view

Files: `eval/impact_page.py`, `eval/impact.py`, `tests/test_impact_page.py`, `outputs/impact/index.html`, `docs/progress/README.md`, `docs/progress/img/M3-page.png`, `docs/learn/12-one-page-view.md`, `docs/decisions.md`

### M4. Applied AI scenario

Files: `docs/learn/applied-ai-in-a-pe-fund.md`, `docs/progress/README.md`
