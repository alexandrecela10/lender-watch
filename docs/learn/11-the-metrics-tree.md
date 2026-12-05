# 11. The metrics tree: one north star, and what feeds it

Milestone M2 of `plans/adoption-and-impact.md`. Written 2026-12-04. Every output below is real. The demo clicks are scripted.

## What it is

A metrics tree starts from one number that says people get value, then lists what drives it. `make impact` computes it and writes `outputs/impact/report.md`.

| Layer | Question | Moves first (leading) | Proves it (lagging) |
|---|---|---|---|
| Adoption | Do people use it? | Lists checked per week | **Flags with a person's verdict, share of flags shown** |
| Quality | Is it right? | Names a person must settle | Confirmed flags, share of verdicts |
| Cost | What does it cost? | Judge dollars per 100 names | Judge dollars per flag with a verdict |
| Impact | Was it worth it? | Hours saved (a formula) | Flags that changed a decision |

**Why the north star is "flags with a verdict" and not "decisions changed".**
- A verdict takes one click and comes the same day, so the number moves while you can still fix something.
- It needs a person to read the flag and take a position, so running the tool more doesn't raise it.
- "Decisions changed" is closer to value, but it's rare, late, and the person's own word. With few users it would sit at 0 or 1 for months. It stays in the tree as the proof at the end.

Example: 20 flags shown, 2 verdicts. The north star says 10%, so the flags aren't being read, or aren't trusted. "Decisions changed: 0" would have said only that nothing happened.

## Without vs with

**The question: is anyone using it, and is it worth it?**

Without, I open SQLite, guess a query, and get `7 runs, 42 names`. That looks like a small start.

With, one command:

```
$ make impact
Nobody uses it yet. No start date for real use is set in `evals/impact.yaml`, so real runs are 0. Impact is unobserved.
```

All 7 runs were me building it. The report then shows the demo funnel, with its label on the picture:

![Demo funnel](../progress/img/M2-funnel.png)

The demo checks 30 names and shows a flag 10 times. That's 4 different flags, because the same fund is checked more than once.

**Impact is a formula with one assumption.** Hours saved = flags with a verdict × minutes per manual check ÷ 60. The minutes are 15: 10 to find the company's loans, plus 5 to check the matches. Both come from the opportunity analysis, and nobody has timed them. So 2 demo flags give 0.5 hours, which is not a saving. To try another value: `make impact MINUTES=<n>`.

## One thing that went wrong

The first version said the AI judge costs $0.91 per 100 names. One of the two runs with the judge on had 0 answered calls and $0 cost. Counting its 6 names halved the rate. Now only runs where the judge answered count, and the rate is $1.82, from 6 names. The report says that's too few to quote.

## Check yourself

1. Why not use "hours saved" as the north star?
2. The tool ran 7 times. Why does the report say 0 real runs?
3. Why does the formula count only flags with a verdict, not every name checked?

<details><summary>Answers</summary>

1. It's a formula with an assumption inside. Change the assumption and the "result" changes, with nobody using the tool more.
2. Real use starts on a date a person sets. Before that, every run is building or testing.
3. A flag nobody read saved nobody time. It gives a lower number that is easier to defend.

</details>

## In one line

My north star is the share of AI outputs a person takes a position on, because it moves early and you can't raise it by running the tool more.
