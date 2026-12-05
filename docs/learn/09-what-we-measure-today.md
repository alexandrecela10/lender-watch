# 09. The ladder: usage, quality, cost, action, impact

Milestone M0 of `plans/adoption-and-impact.md`. Written 2026-12-04. Every output below is real.

## What it is

A ladder of five questions about any AI tool: did it run, was it right, what did it cost, did a person act on it, was it worth it. Each rung is harder to measure than the last. Most teams stop at the first and call it adoption.

Example: a dashboard says "40 runs this week". That's the first rung. If nobody opened a flag, those 40 runs changed nothing. Had an analyst confirmed 10 flags, you could show which answers someone used.

## Without vs with

**The question: is anyone using Lender Watch?**

Without the ladder, you count rows. This is a copy of the repo nobody has ever used, right after the test suite ran:

```
runs  names  flagged
23    52     22        <- rows tagged mcp, desk, service_api, service_mcp
```

It looks like 23 uses. The true number is 0.

With the ladder, you ask which rung each number sits on and what is missing:

| Rung | Today |
|---|---|
| Usage | Recorded, but tests and people look the same |
| Quality | Precision 1.000, recall 0.936, against labels Claude made |
| Cost | $0.11 for 24 judge calls, all while building |
| Action | Verdicts are saved. Flags nobody acted on aren't, so no share exists |
| Impact | Nothing |

## One thing that went wrong

The intent file wasn't in this copy of the repo. It existed only in the main checkout, never committed. I copied it in unchanged. Then the main checkout turned out to be older than `origin/main`: it has no `mark_alert`. Reading only that folder, I would have built a second verdict tool next to the one that exists.

## Check yourself

1. Why is "number of runs" a weak adoption metric?
2. `mark_alert` already saved verdicts. What was still missing?
3. Why can't we quote 1.000 precision as "never wrong"?

<details><summary>Answers</summary>

1. It counts the tool running, not a person using the answer. Here, tests alone made 23 rows that looked like use.
2. The flags nobody acted on. A share needs both numbers: verdicts given, and flags shown.
3. It's measured on 1,028 pairs that Claude labelled. No person has labelled any. It means "agrees with Claude's labels, with no false match in that sample".

</details>

## In one line

Before I built a dashboard I checked what the usage log counted, and 23 of the runs that looked like users were our own test suite.
