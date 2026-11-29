# 08. A golden set that grows from use, and a judge that earns its autonomy

Stream D of `plans/portfolio-risk-loop.md`, steps D1 to D3. Written 2026-11-28.
Evidence: the two public fixture runs in `tests/fixtures/runs/`, three live calls to Claude as judge on 28 November 2026 ($0.034), and the tests. No analyst has marked an alert yet. Investment sizes are synthetic. The pain is inferred.

## The idea in everyday words

- **A golden set** is a list of questions with known right answers. The evals re-ask them on every change, so a mistake caught once is caught forever.
- **Ours had no person in it.** All 1,028 pairs in `data/eval/answer_key.csv` were labelled by Claude. The first labels from people now come from use: an analyst marks an alert "false alarm, wrong company", and that pair becomes a test.
- **Claude as judge** gives the verdict on alerts nobody has time for. It's allowed to decide only where a written policy says so (`evals/alert_review.yaml`): small investments. On large ones it may only suggest.
- **Autonomy is earned, not granted.** A person checks a random sample of Claude's final verdicts, plus every "early warning". If people disagree too often, Claude's verdicts stop being final, automatically.

## Without and with the step

**Without.** An alert fires for KnowBe4. The analyst reads it, decides, and the decision lives in their head. If the alert came from a wrong match, nothing stops the same wrong match next quarter. Nobody knows how often alerts are right.

**With.** Claude as judge on the three alerts between the two fixture quarters, real output (prompt `2cd614f1`):

```
a7df9dc61b Anaplan: early_warning. Every borrower row reads "Anaplan, Inc.", so the loans are the company's. No repayment or refinancing wording; StepStone marks the "Fourth Amendment Term Loan" at 94.9% versus Agl's 100.0%.
5b4524a028 Exabeam: early_warning. All rows name "LogRhythm, Inc."; the Exabeam link rests on outside knowledge of the 2024 merger. Marks fall to 77.5%, with "6.75% PIK" and no repayment or refinancing mentioned.
424e5215c1 KnowBe4: early_warning. Every row names "KnowBe4, Inc." or "KnowBe4", so the loans match the company. Lenders broadly marked first lien loans down ~11 points to "78.5%". No repayment or refinancing wording explains the drop.
cost $0.034
```

What the policy does with them, using the tracker's synthetic sizes:

| Alert | Size | Route | Why |
|---|---|---|---|
| Anaplan | $61m | person | Large investment: Claude's "early warning" is a suggestion only |
| KnowBe4 | $42m | person | Large investment |
| Exabeam | $27.5m | wait | A lender name (LogRhythm) still waits for a person's yes or no |

So on the demo fund, no alert is settled by Claude alone: every flagged company is a large position. Claude's final say would apply to Foundation ($3m) or Apex Group ($8.5m) if they were flagged.

Then, a quarter later, `eval/alert_outcomes.py` checks each verdict. KnowBe4 went from 89.2% to 78.0% between the fixture quarters: an "early warning" made at the first quarter counts as borne out; a "not stressed" would count as wrong.

## How the pieces fit

| Piece | File | What it does |
|---|---|---|
| Marks | `erm/store.py` | One person mark and one Claude mark per alert; the person's wins |
| Policy | `evals/alert_review.yaml` | Size cut-off, sample rate, disagreement limit; every value provisional |
| Routing | `erm/alert_review.py` | wait, person or Claude, decided by code |
| Judge | `erm/alert_judge.py` | Off by default; "unsure" whenever the texts don't settle it |
| Person labels | `eval/person_labels.py`, `data/eval/person_labels.csv` | "Wrong company" marks become tests; `make evals` fails if the engine still links one |
| Outcomes | `eval/alert_outcomes.py` | Was the verdict borne out a quarter later? |
| Report | `eval/alert_report.py` | Counts per quarter, disagreement, Claude's status |

## The shipping lesson: the same pattern as a release policy

Teams that let an agent merge code write down which changes it may ship alone (small, low-risk), which need a person, and audit a sample of what it shipped. Here, "small investment" plays the part of "low-risk change", and the person's sample plays the part of the audit. The policy is a file in git, so changing a cut-off is a reviewed change with a history.

## One thing that went wrong

My first tests assumed every flagged demo company would reach either a person or Claude. Exabeam reached neither: it still has a lender name waiting for a person's yes or no, so the policy holds it. The code was right and the tests were wrong. The lesson: an alert resting on an unconfirmed match must not be judged at all, by anyone, until the match is settled. Otherwise Claude's verdict would rest on a link nobody has checked.

## Limits

- Every policy number is a guess until a quarter of marks exists.
- Only two quarters of data exist, so outcomes can't be checked yet for real alerts.
- Claude's "early warning" on Anaplan at 98.3% is debatable. That is why every Claude "early warning" goes to a person.
- The judge sends names and filing text to Anthropic. A confidential list runs with it off.
