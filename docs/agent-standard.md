# How we use agents and check their work in Lender Watch

One page. Applies to every place an AI agent reads, writes or decides in this repo. Evidence: `outputs/analyses/lender-watch-lab.md`.

## The rule

**Sort every agent output by two questions: what does an error cost, and can code check it?**

| | Code can check it | Code can't check it |
|---|---|---|
| **Error is costly** | Agent does it, code checks every item, unchecked items never shown | Agent proposes, a person decides when unsure, the person's answer wins forever |
| **Error is cheap** | Agent does it, code spot-checks | Agent does it, a person reviews samples |

Example: Claude reads a fair value of 10,873 from a filing row. Code confirms "10,873" is printed in that row, so it's shown. Had Claude returned 10,837, the check fails and the value is left out. Without the check, a typo becomes a false alarm to a GP.

## Where each output sits today

| Output | Cost of an error | Check | Who signs off |
|---|---|---|---|
| A number from a filing | High | The number must be printed in the source row (`lab/extract.py` `is_printed`: 130 of 132 passed, all right) | Code. Today the product reads tagged values, so no agent is involved yet |
| Same company or not | High | None possible in code | Exact rule, then Claude, then a person |
| Chance of a markdown | Medium | Only a quarter later, by back-test | Shown as an estimate. Rerun `lab.predict` each quarter (by hand today) |
| Wording around numbers | Low | Code fills every number | Code |

## Five practices

1. **Measure before trusting.** Every agent task has an answer key and a plain baseline. Claude read 44 of 44 values; reading by position got 33. Without the baseline, 44 of 44 says little.
2. **Split by what leaks.** Matching splits by company; prediction splits by time. Splitting matching by pair lifted a score from 0.88 to 0.94 with nothing learned.
3. **Pick on validation, report on test, once.** Choices made after seeing test scores are written down in the report.
4. **Say who labelled.** Claude's labels are marked as Claude's. A person's label overrides them and is never mixed in.
5. **Every shown value cites its source.** A filing URL and a row. A model's estimate is labelled as one.

## Before shipping an agent change

- [ ] Answer key and baseline exist, and both scores are in the pull request.
- [ ] The output sits in one cell of the table above, and its check is in code.
- [ ] Cost per run is capped and recorded.
- [ ] Anything chosen after seeing test results is disclosed.
