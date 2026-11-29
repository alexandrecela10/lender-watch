# Drift log: portfolio-risk-loop.md

One row per build step. A departure is a file the step changed that its plan step does not name, or a planned file it left unchanged.

| Date | Step | Changed, not planned | Planned, not changed |
|---|---|---|---|
| 2026-11-28 | B1 (files from the session brief; plan has no `### B1.` section) | none | none |
| 2026-11-28 | B2 (files from the session brief; plan has no `### B2.` section) | none | none |
| 2026-11-28 | B3 (files from the session brief; plan has no `### B3.` section) | `erm/runs.py` | none |
| 2026-11-28 | C1 | none | none |
| 2026-11-28 | C2 | `tracker/recordings/check-pasted.json` | none |
| 2026-11-28 | M1 | none | none (corrected: the step listed the plan, which the tool never counts) |
| 2026-11-28 | D1 | none | none (corrected: the step listed the plan, which the tool never counts) |
| 2026-11-28 | D2 | none | none |
| 2026-11-28 | D3 | none | none |
| 2026-11-28 | D4 | none | none |
| 2026-11-28 | A0 | none | `plans/portfolio-risk-loop-drift.md` |
| 2026-11-28 | A1 | `tests/test_assist.py` | `plans/portfolio-risk-loop-drift.md` |
| 2026-11-28 | A2 | none | `plans/portfolio-risk-loop-drift.md`, `tests/test_lender_tools.py` |
| 2026-11-28 | A3 | `tests/test_lender_tools.py` | `plans/portfolio-risk-loop-drift.md` |
| 2026-11-28 | D5 | none | none (corrected: `CLAUDE.md` moved to step E1, where it changed) |
| 2026-11-28 | E1 | none | none |
