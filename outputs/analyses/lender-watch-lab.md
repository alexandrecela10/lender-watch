# Lender Watch Lab: results

**Date:** 2026-12-01 · **Owner:** Alexandre Cela · **Status:** measured on public data. No LP has used it. Matching labels are Claude's.
**Intent:** `intent/lender-watch-lab.md`. **Code:** `lab/`. **Results files:** `lab/results/`. **App:** the "Lab: early warning" tab.

## Decisions

1. **Add a markdown-risk ranking to Lender Watch, as a short list.** A trained model picks companies that lenders mark down next quarter better than the plain rule does: 44% of its top 2% against 32%.
2. **Let Claude read numbers from filings, with code checking each one.** Claude read 44 of 44 fair values right. Code confirms each number is printed in the source row before it's shown.
3. **Keep the shipped matching method.** A learned matcher is worse: 93% precision against 100%. The answer key still needs a person's check.
4. **Drop the "lenders disagree" idea.** The gap between lenders predicts almost nothing on its own.

## 1. Early warning

**Question:** from this quarter's filings, which companies will lenders mark down next quarter?

**Event:** lenders' size-weighted value falls 5 points of par or more next quarter and ends below 95% of par. Only lenders present in both quarters count, so a new lender can't fake a fall.

**Data:** SEC BDC data sets, 16 quarter ends from September 2022 to June 2026. 94,108 company-quarters; 77,854 have a next quarter; 2,979 of those fell (3.8%).

**Test:** walk forward. Each test quarter is scored by models trained only on earlier quarters. Inputs were picked on 4 validation quarters (Dec 2023 to Sep 2024). Then the 6 test quarters (Dec 2024 to Mar 2026) were scored once. 37,851 test rows, 1,560 falls, base rate 4.1%.

| Method | Average precision | Ranks a fall above a steady one | Top 5% that fell |
|---|---|---|---|
| Plain rule: lowest value first | 0.236 | 85% | 33% |
| Plain rule: biggest gap between lenders first | 0.073 | 53% | 14% |
| Logistic regression | 0.218 | 81% | 31% |
| **Gradient boosting** | **0.292** | **87%** | **34%** |

- **Gain over the plain rule:** +0.041 to +0.073 average precision (95% range, resampling companies). Boosting wins in all 6 test quarters.
- **Where the gain sits:** at the very top. 44% of the model's top 2% fell, against 32% for the rule. At 5% to 30% of names the two are within 3 points.

| Names you read | Rule: share that fell | Model: share that fell | Rule: falls caught | Model: falls caught |
|---|---|---|---|---|
| 2% | 32% | 44% | 16% | 22% |
| 5% | 33% | 34% | 40% | 43% |
| 10% | 25% | 25% | 61% | 62% |
| 30% | 12% | 12% | 85% | 88% |

- **Odds:** close to right. In the tenth with the highest chance, the model said 25% and 25% fell. In the lower tenths it says about 1% and about 1% fall.
- **What it uses:** value now (by far), the lowest lender's value, change last quarter. The gap between lenders, debt size and lien add nothing.

**Leakage checks**

| Check | Result |
|---|---|
| Train only on earlier quarters | Built into the test; a unit test fails if any training row is from the test quarter or later |
| Pick inputs before scoring the test | Picked on 2024 quarters; trend inputs won 0.257 to 0.249 |
| Shuffle quarters instead | 0.290 against 0.292 forward. About the same: mixing quarters leaks little here |
| Prior-period comparison rows | Dropped. Each filing repeats last year-end; only its own schedule counts |

**Label change, disclosed.** The first label was "falls 5 points or more" with no floor. Under it, boosting tied the rule (0.228 against 0.230). Reading the model's watchlist showed loans valued at 108% and 114% of par near the top. A fall from 108 to 101 is repricing, not stress. So the label gained "ends below 95% of par". The change came from reading names, not from test scores, but it was made after the test was first run. Treat the gain as one honest iteration, not a pre-registered result.

**Review fix, disclosed.** An independent code review found that "ends below 95%" used every lender, while the fall used only lenders present in both quarters. Now both use the same lenders. One label changed. Retraining on it moved the model from 0.288 to 0.292, a shift well inside the 95% range. A check also now drops any change across a missing quarter.

## 2. Reading filings

**Question:** can an agent extract loan values from a filing without a person checking?

**Test:** 44 loan rows from 12 lenders, June 2026 filings. Claude got the table header and one row. The answer key is the value each lender tagged in XBRL in the same filing. Cost: $0.17.

| Field | Claude | Numbers read by position |
|---|---|---|
| Fair value | 44 of 44 | 33 of 44 (6 wrong unit) |
| Cost | 43 of 44 (1 blank) | 37 of 44 (6 wrong unit) |
| Amount owed | 43 of 44 (1 blank) | 33 of 44 (6 wrong unit) |

**The check that makes it safe:** each value Claude returns must be printed, as a whole number, in the source row. 130 of 132 values passed, all right. It blocked the 2 blanks. No wrong value passed.

The first run showed 3 misses per field. All 3 were the test's fault: it matched "492" inside "22,492" and picked the wrong row. Fixed, then rerun.

**The rule**

| Output | Cost of an error | Can code check it? | Who signs it off |
|---|---|---|---|
| A number from a filing | High: a false alarm to a GP | Yes: it must be printed in the source row | Agent extracts, code checks, unchecked numbers never shown |
| Same company or not | High | No: it needs knowledge of the business | Exact rule, then Claude, unclear pairs to a person |
| Chance of a markdown | Medium: it orders a reading list | Only a quarter later | Shown as an estimate, back-test rerun each quarter by hand |
| Wording of an explanation | Low | Yes: code fills every number | Agent writes the words only |

## 3. Matching

**Question:** does a learned matcher beat the shipped method (exact-name rule, then Claude as judge)?

**Test:** 1,008 pairs, 84 companies, 5 folds split by company. Labels are Claude's.

| Method | Precision | Recall | Wrong pairs |
|---|---|---|---|
| Name appears in the row | 92.6% | 93.6% | 13 |
| Exact-name rule, then Claude (shipped) | 100% | 93.6% | 0 |
| Logistic regression on name and sector features, cut-off 0.5 | 92.9% | 91.3% | 12 |

- **Leakage, measured:** splitting by pair instead of by company lifts the learned model's average precision from 0.877 to 0.939. The same company's other pairs leak its answer.
- **Circularity:** Claude's judge scored against Claude's labels. A sheet of 313 pairs from 26 random companies is ready for a person (`data/eval/person_label_sheet.csv`). `uv run python -m lab.matching agree` scores it.

## Limits

- Lenders' values are their own estimates, not market prices.
- A company that repays or is written off leaves the data and has no label. Both outcomes are missed.
- Non-accrual is tagged on 8 rows in a recent month, so it can't be a label.
- Amended filings: 8 of 2,067 lender-quarters were filed twice, 4 after the next quarter's filings were out. Each amendment repeats the original's values, so using only first filings gives the same result (0.292). The loader's `keep="first"` option reruns this check.
- Extraction rows were picked where the tagged fair value is printed in the row, so Claude's 44 of 44 on fair value is partly built in. Cost and amount owed are the fairer test: 43 of 44.
- The company key is a simple rule on lenders' text. On the matching answer key it splits 2 of 32 companies (both borrow under another name) and merges 1 of 450 other-company loans. Before its word lists were tuned on those same errors it split 6. Rebuilding with the tuned key moved the model from 0.290 to 0.288; fixing the label's end level (below) moved it to 0.292.
- No LP has used this. That a 5-point fall matters to them is inferred.

## Reproduce

```
uv run python -m lab.panel --raw data/raw/bdc --out data/lab/panel.parquet   # about 1 minute, needs the SEC files
uv sync --group lab && uv run python -m lab.predict                             # walk-forward test, logs to MLflow
uv run python -m lab.extract --rows 60 --live                                   # about $0.17
uv run python -m lab.matching learned                                           # needs data/holdings_clean.parquet
```
