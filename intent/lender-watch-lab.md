# Intent: Lender Watch Lab, predict lender stress and prove every number

Author: Alexandre Cela. Status: built 2026-12-01. Results: `outputs/analyses/lender-watch-lab.md`.
Source: `outputs/analyses/matching-comparison.md` (2026-11-02).
Evidence: public filings only. No LP analyst interviewed; the pain is inferred. Every model claim gets a baseline, a test on unseen data and a leakage check.

## Problem

- Lender Watch says what lenders think a loan is worth today. It can't say which loans will be marked down next quarter.
- Every matching label is Claude's, so the 100% matching precision is Claude grading Claude.
- The matching method was picked and scored on the same 84 companies. No held-out test.
- Case: plain name search attached Wheel Pros loans to "PROS". An analyst would raise a false alarm with a GP.

## Proposed outcome

1. **Prediction model (the ML core).** One row per loan per quarter from SEC BDC data. Label: next quarter the mark falls 5 points or more, or the loan goes on non-accrual. Features: current mark, last change, gap between lenders holding the same loan, number of lenders, interest margin and PIK if tagged, industry. Compare a plain rule, logistic regression and gradient boosting. Train on earlier quarters, test on later ones. Check that predicted odds match what happened. Track runs in MLflow.
2. **Matching, checked by a person.** Alexandre labels about 300 pairs. Compare name rules, a learned matcher and the Claude judge, split by company.
3. **Extraction scored on real filings.** Claude reads values from filing tables. The filers' own XBRL tags are the answer key. Output: which fields an agent may extract unchecked.
4. **One-page standard** for using agents and checking their work. Used by Lender Watch and PM OS.

What should change:
- Model's gain over the plain rule ("below 90 now stays below 90") on later quarters: unobserved. A null result gets reported.
- Agreement between Alexandre's labels and Claude's: unobserved.
- Matching precision and recall on unseen companies: unobserved. Floors 0.97 and 0.90.

Must not get worse: values without a filing link, 0. `make evals` stays PASS.

## Affected users and systems

Users: Alexandre now; later the LP analyst, who gets an early warning if the model works.
Systems: SEC BDC data sets, EDGAR filings, `erm/` (read only), `eval/`, Claude judge, MLflow, optionally Databricks Free Edition.

## Constraints

- Public data only. No employer, client or counterparty names.
- No leakage: split by quarter for prediction, by company for matching. Pick cut-offs on validation data, never test data.
- Labels say who made them: person or Claude.
- Use `ddate` as the period. Weight by loan size. Principal may be in local currency.
- Lab code stays out of `erm/` until a report says to ship it.
- SEC: declared User-Agent, 5 requests per second, cache downloads. Keys in `.env` only.

## Open questions

- How many quarters exist? Under about 6, the model can't be tested on later quarters.
- How many markdown events are there? In the tens, the result is noise.
- Are interest margin, PIK and non-accrual tagged in XBRL? If not, those features and labels drop.
