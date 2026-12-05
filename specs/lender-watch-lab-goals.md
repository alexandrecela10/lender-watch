# Goals: Lender Watch Lab

Exit criteria for `intent/lender-watch-lab.md`. Each resolves yes or no. Passing bar: all of 1 to 8; 9 and 10 are open by design.

| # | Criterion | Status 2026-12-01 |
|---|---|---|
| 1 | The panel covers at least 6 quarters, so a time split exists | Yes: 16 quarters |
| 2 | A unit test fails if any training row is from the test quarter or later | Yes: `tests/test_lab.py` |
| 3 | Inputs are picked on validation quarters before test quarters are scored | Yes: `lab/predict.py` `choose_features` |
| 4 | The model is compared with a plain rule, with a 95% range on the gain | Yes: +0.037 to +0.071 |
| 5 | Calibration is reported | Yes: `lab/results/summary.json` |
| 6 | Claude's extraction is scored against XBRL tags with a baseline beside it | Yes: 44 of 44 against 33 of 44 |
| 7 | The learned matcher is scored with folds split by company, and the pair-split score is shown beside it | Yes: 0.877 against 0.939 |
| 8 | The app tab and the case study show only numbers present in `lab/results/` or the report | Yes |
| 9 | A person has labelled the matching sheet and `lab.matching agree` has run | No: sheet ready, 313 pairs |
| 10 | The agent standard is used by a second project | No: written, not adopted |
