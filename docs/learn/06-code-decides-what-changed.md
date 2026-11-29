# 06. Code decides what changed, not the assistant

Stream B of `plans/portfolio-risk-loop.md`, steps 1 to 3. Written 2026-11-28.
Evidence: two real runs of `data/demo/sample_list.csv` on the public sample, saved as `tests/fixtures/runs/`. No analyst has read the output. The pain is inferred.

## The idea in everyday words

- **A run** is one check of a list, saved to a file: every company's flag, value and loans, each loan with its filing link.
- **"What changed"** reads two saved runs and lists only the companies whose picture moved.
- **Code does the comparing, not Claude.** The same two runs always give the same changes, with the same alert ids. A model asked "what's new?" can skip a row, invent a change or word the same change two ways.
- **Engine changes are kept apart.** If our flag rule or our matching changed, the company didn't. Mixing the two would send an analyst chasing a change we made ourselves.

## Without and with the step

**Without.** The analyst runs `check_lenders` for the new quarter and reads all six rows. Each row says this quarter's flag and its change against the prior quarter. Nothing says which flags are new, so they compare by memory or by keeping last quarter's sheet.

**With.** `changes.compare(run_q1, run_q2)` on the two fixtures, real output:

```
What changed, 2026-03-31 to 2026-06-30:

Changed at the company:
- [a7df9dc61b] Anaplan: Flag raised. Not flagged to Worth a look, 98.5% to 98.3% of amount owed.
  Filing: https://www.sec.gov/ix?doc=/Archives/edgar/data/1950803/000119312526351731/na-20260630.htm
- [5b4524a028] Exabeam: Flag raised. Worth a look to Flagged, 90.1% to 86.2% of amount owed.
  Filing: https://www.sec.gov/ix?doc=/Archives/edgar/data/1747777/000174777726000028/ortf-20260630.htm
- [424e5215c1] KnowBe4: Worse. Still Flagged, 89.2% to 78.0% of amount owed.
  Filing: https://www.sec.gov/ix?doc=/Archives/edgar/data/1812554/000181255426000047/orcic-20260630.htm
```

Three of six companies to re-read instead of six. Apex Group (91.2% to 94.8%, still Not flagged), Foundation (unchanged) and the made-up name (no data either time) are left out.

**The scheduled run.** `uv run python -m erm.watch data/demo/sample_list.csv --list-id demo --public` checks the list only when lender data, flag rule or list moved since the last saved run. Real output of three passes:

```
Saved run 20261128T182753Z-037b0b92-565515 (first run for this list).
First run for this list, so nothing to compare yet.
No new lender data since run 20261128T182753Z-037b0b92-565515. Nothing to do.
Saved run 20261128T182824Z-037b0b92-6ba161 (new lender data).
Digest written to .../outbox/20261128T182824Z-037b0b92-6ba161.eml.
Not emailed (no --send).
```

The third pass followed a stand-in refresh: a saved previous run with a different data version. The digest lists the same three alerts, each with its id, its filing link and how to mark it ("early warning", "false alarm, wrong company", "false alarm, not stressed").

## The rules, each with its counterfactual

| Rule | Example | Otherwise |
|---|---|---|
| A change is "by the engine" when the flag rule changed | Rule `flag-v1` to `flag-v2`: all three alerts move under "changed by the engine" | The analyst reads a rule change as three companies getting worse |
| ...or when the same quarter was read from new data | Q2 re-read after a late filing: Foundation's flag moves, labelled engine | A data fix looks like company news |
| ...or when the company was linked to a new lender name | Read backwards, Anaplan gains the name "Anaplan Anaplan Inc." and lands under engine | A matching mistake becomes an alert about the company |
| A new quarter with new data is not, on its own, an engine change | Q1 to Q2, data version moves with the quarter: alerts stay "at the company" | Every quarterly alert would be labelled engine, and the split would mean nothing |
| A change without a filing link is counted, never shown | KnowBe4 with its links stripped: left out, `left_out_no_filing_link: 1` | An uncited value reaches the analyst |
| Different lists are not compared | Foundation swapped for another name: only "added" and "removed" | Removed names read as "cleared" |

## One thing that went wrong

The brief said: a change where `data_version` differs is "changed by the engine". In this repo `data_version` is a fingerprint of the whole holdings file, so every data refresh changes it. Applied literally, every alert after every refresh would be labelled "changed by the engine", and "changed at the company" would always be empty. The code uses a narrower rule: data version counts only when the quarter is the same. This is a proposed plan change, reported for Alexandre to accept or reject.

A smaller one: the first test for "cleared" failed. Read backwards, Anaplan really was cleared, but it also gained a lender name, so it sat under "by the engine". The code was right; the test assumed the matching never moves.

## Limits

- Only two quarters exist in the public sample. Whether two runs are enough to call something a change is open.
- "Worse" needs a 5-point fall at the same flag level (`signals.DROP_POINTS`). The right threshold for an alert is unobserved.
- A new lender name always routes a change to the engine group, even when the link is right. Some real changes will wait for a person.
- No email has been sent. The mail provider is not chosen.
