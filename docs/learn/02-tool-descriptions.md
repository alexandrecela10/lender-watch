# 02. Tool descriptions are the product

Stream A, step 1. Date: 2026-11-28. Data: the public sample, `data/demo/sample_list.csv` (6 names).

## The idea in everyday words

Claude never sees your code. It sees two things: the tool's description, which decides **whether** it calls the tool, and the tool's answer, which decides **what it says next**. Both are text written for a reader who is in a hurry. So the first lines of each are the product.

- **Description:** Claude reads it before every turn and picks a tool from it. A vague description means the tool is skipped, or called when it shouldn't be. `make tool-choice` measures this: 20 prompts that must call Lender Watch and 10 that must not.
- **Answer:** Claude reads it top to bottom. If the top is 40,000 characters of JSON, Claude has to find the worst company itself, and it may round or average numbers on the way. If the top is a short ranked table, it can show the table as it is.

Example: KnowBe4 is the worst name on the list (lenders value its debt at 78.0% of what they're owed, down 11.3 points). Before this step, that fact sat inside row 1 of a long JSON answer, next to 12 loans. Had the list been ordered differently, the worst company could have been row 40, and Claude would have to scan every row to find it.

## The same question, without and with the step

Question: "Check these 6 portfolio companies for lender stress." Claude calls `check_lenders` once with all 6 names.

**Without (before commit A1).** The answer was one text block of JSON, 41,904 characters. Its first lines:

```
{
  "rows": [
    {
      "name": "KnowBe4",
      "result": "Found",
      "flag": "Flagged",
      "what_it_shows": "Lenders value this debt at 78.0% of the amount owed on average, down 11.3 points in a quarter. ...",
      "listed_as": "KnowBe4 Inc.",
      "lenders": 9,
      ...
```

**With.** The first text block is now this table (real output). The rows follow unchanged as a second block and in `structuredContent`. Since step 3, the structured content also starts with the same table, one line per item, because Claude Code passes the model only the structured content (lesson 05):

```
Lender Watch, quarter ending 2026-06-30 (change against 2026-03-31). 6 names: 2 flagged, 3 matches to confirm, 1 with no lender data.
Worst first. Value is the lenders' own estimate as % of the amount owed, size-weighted. Show these numbers as they are.

| # | Company | Flag | Value | Change in a quarter | Quarter | To confirm | Filing |
|---|---|---|---|---|---|---|---|
| 1 | KnowBe4 | Flagged | 78.0% | -11.3 pts | 2026-06-30 |  | https://www.sec.gov/ix?doc=/Archives/edgar/data/1812554/000181255426000047/orcic-20260630.htm |
| 2 | Exabeam | Flagged | 86.2% | -3.1 pts | 2026-06-30 | 1 | https://www.sec.gov/ix?doc=/Archives/edgar/data/1747777/000174777726000028/ortf-20260630.htm |
| 3 | Anaplan | Worth a look | 98.3% | -0.4 pts | 2026-06-30 |  | https://www.sec.gov/ix?doc=/Archives/edgar/data/1950803/000119312526351731/na-20260630.htm |
| 4 | Apex Group | Not flagged | 94.8% | +3.6 pts | 2026-06-30 | 1 | https://www.sec.gov/ix?doc=/Archives/edgar/data/1812554/000181255426000047/orcic-20260630.htm |
| 5 | Foundation | Not flagged | 98.7% | no earlier quarter | 2026-06-30 | 1 | https://www.sec.gov/ix?doc=/Archives/edgar/data/1920145/000119312526340582/ck0001920145-20260630.htm |
| 6 | Not A Real Company Xyzzy | No public lender found |  |  | 2026-06-30 |  | none |
```

What decides the order: flag level first (Flagged, Worth a look, Not flagged), then the lowest value. Names with no numbers go last. The code only sorts and formats. Every number is copied from `assist.check_list`; a test checks that each value and change in the table appears in the rows as it is.

The description gained two sentences telling Claude the table comes first and to show it as it is. `make tool-choice` after the change, 3 runs on `claude-opus-5-5`:

| Run | Must call | Must not call | Cost (USD) | Result |
|---|---|---|---|---|
| 1 | 20 of 20 | 10 of 10 | 0.31 | PASS |
| 2 | 20 of 20 | 10 of 10 | 0.26 | PASS |
| 3 | 20 of 20 | 10 of 10 | 0.26 | PASS |

## One thing that went wrong

The tool's Python function now returns an MCP result (a summary block plus the rows), not a plain dictionary. Seven older tests called the function directly and read `out["rows"]`. They would have failed for a reason unrelated to the behaviour they test. The fix was a test helper that reads the rows from the result's structured content, with every assertion left as it was. Lesson: when a tool's answer has two readers (Claude reads text, code reads structure), keep the structure identical and add the text beside it.

Also: `make tool-choice` runs 3 times by default, so one check cost $0.83, not the $0.25 the README quotes for one run.
