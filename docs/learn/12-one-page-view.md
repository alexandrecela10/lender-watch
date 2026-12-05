# 12. A one-page view you can show in two minutes

Milestone M3 of `plans/adoption-and-impact.md`. Written 2026-12-04. Every output below is real. The demo clicks are scripted.

## What it is

`make impact` now also writes `outputs/impact/index.html`: one file with the funnel, the impact formula, quality, cost and the metrics tree. It opens by double-click, with no server and no internet.

It's built from the same data as `report.md`, so the two can't disagree.

Example: the box "Minutes to check one company by hand" starts at 15, an estimate nobody has timed. The page shows 0.5 hours for the 2 demo flags. In a team review, an analyst types their own number. With 45 typed, it shows 1.5 hours.

## Without vs with

**The question: show me, in two minutes, whether this tool gets used.**

Without the page, you open a terminal, run a command and scroll a 94-line report.

With it, you open one file. The first line is the answer:

![The one-page view](../progress/img/M3-page.png)

The red bar stays on screen while you scroll. It goes away only when real runs exist.

## One thing that went wrong

On a phone, the cost column of the run table was cut off. Nothing was broken in the code and every test passed. I saw it only in a screenshot at phone width. The headings now wrap.

## Check yourself

1. Why is the headline "Nobody uses Lender Watch yet" and not a demo number?
2. Why can anyone change the minutes box?
3. Why a static file and not a live dashboard?

<details><summary>Answers</summary>

1. The headline is what people remember. A demo number there would be read as adoption.
2. The 15 is an assumption nobody has measured. Typing another number shows how much the result depends on it.
3. There are no users, so nothing changes between two looks. A live dashboard adds a server to run and nothing to see.

</details>

## In one line

The headline of my impact page is that nobody uses it yet, and the page shows exactly what I'd measure from the first user on.
