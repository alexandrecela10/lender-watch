# LinkedIn project entry: Lender Watch Lab

**Name:** Lender Watch Lab

**Description:**

A short list of your companies that lenders are likely to mark down next quarter, tested on four years of public filings.

Problem: an analyst at an investor in private equity funds hears about a markdown after it's published.

For: investors in private equity funds.

Demo: https://lender-watch.streamlit.app (Lab tab, live after the next deploy)

What was tested, on US regulator (SEC) lender filings, 16 quarters from September 2022 to June 2026:

- Early warning: of the 2% of borrowers a gradient boosting model ranks highest, 44% were marked down 5 points or more the next quarter. Ranking by lowest value gets 32%; all borrowers, 4%. Tested on 6 later quarters, each scored by a model trained only on earlier ones. Gain over the plain rule: +0.041 to +0.073 average precision (95% range).
- Lenders disagreeing on a loan does not predict a markdown on its own. Hypothesis dropped.
- Reading filings: Claude read 44 of 44 loan values right; reading numbers by position got 33. Code checks each number is printed in the source row, and no wrong number passed.
- Matching: a learned matcher (92.9% precision) lost to an exact-name rule plus Claude as judge (100%, on labels Claude wrote). Splitting by pair instead of by company would have inflated its score from 0.88 to 0.94.

Limits: no investor has used it; the 95% of par floor in the event was added after the first run; matching labels await a person's check.

Built with Python, scikit-learn, MLflow, Claude API, Streamlit.
