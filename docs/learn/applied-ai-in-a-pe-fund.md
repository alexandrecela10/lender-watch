# Applied AI in a private equity fund: is the tool used, and is it worth it?

Milestone M4 of `plans/adoption-and-impact.md`. Written 2026-12-04.

**The point:** building an AI tool is half the job. The other half is showing whether people act on what it produces, and saying so plainly when nobody does yet.

## The scenario

An illustration, not a customer. No fund has used the tool, and the pain is inferred from public signals.

- **Who:** a portfolio team at a private equity fund that reviews its companies each quarter.
- **The job:** spot companies whose lenders have marked the debt down.
- **By hand:** search lender filings for each company, check the matches, then compare the loan values. The search and the matching are assumed to take 15 minutes a company. Nobody has timed it.
- **With Lender Watch:** the team gives it a list of companies. It returns flags, each linked to the filing. A person says if a flag is a real warning, and if it changed the plan.
- **What the head of the team asks after a quarter:** did people use it, was it right, what did it cost, and what did it change?

## Walk through the page

Run `make impact`, then open `outputs/impact/index.html`. The question the app asks is in `docs/progress/img/M1-flag-question.png`.

| On the page | What it tells the team |
|---|---|
| Headline | Nobody uses it yet. The page says so first |
| Red bar | The clicks are demo data made by a script, kept apart from real use |
| Funnel | 4 flags shown, 3 looked at, 2 given a verdict, 1 changed a decision. The north star is the share given a verdict. Running the tool more doesn't raise it |
| Minutes box | Time saved is a formula with one assumption, 15 minutes. An analyst can type their own number |
| Quality and cost | More use of a wrong answer isn't a win, so both sit next to usage. Precision is 1.0 against labels an AI made. A person hasn't checked them |

**First weeks with a team:** set the start date for real use, watch the share of flags given a verdict, and fix what people dismiss.

## The metrics tree for any AI workflow in the fund

First break the workflow into steps and pick the one where AI helps. Then fill this in for that step. "Output" means the thing AI produces: a flag, a memo draft, an extracted table, a list of targets.

| Layer | Question | Leading metric (moves first) | Lagging metric (proves it) |
|---|---|---|---|
| Adoption | Do people choose to use it? | People who used it this week, out of those who do the task | Share of outputs a person accepted, edited or rejected. **North star** |
| Quality | Is it right? | Share of outputs sent back or corrected | Errors found after the output was used |
| Cost | What does it cost? | AI cost per output | Total cost per accepted output, including people's checking time |
| Impact | Was it worth it? | Hours saved, by a formula with its assumption shown | Decisions changed, or work done that wasn't done before |

Three uses of it, as illustrations. The last two aren't built.

| Workflow step | Output | North star | Proof at the end |
|---|---|---|---|
| Watching portfolio credit | A flag on a company | Flags with a verdict | Flags that changed a plan |
| Screening new companies | A ranked list of targets | Targets a person accepted or rejected | Accepted targets that reached a first meeting |
| Reading a data room | Answers with a page reference | Answers kept in the memo | Issues found before signing, not after |

**How to roll it out:** record the manual time first, start with one team, read the rejections every week, and widen only when the north star holds.

## Three ways these metrics can lie

| The lie | What happened here | Guard |
|---|---|---|
| **Activity that isn't people.** Tests, demos and the builder look like users | One test run wrote 245 records. 23 carried the tags real use gets | Nothing counts as real until a person sets a start date. Demo data has its own tag and its own file |
| **The wrong bottom number.** A share changes because of what you divide by | Counting a flag each time it's shown: 10. Counting each flag once: 4. Two verdicts read as 20% or 50%. AI cost read as $0.91 or $1.82 per 100 names | One flag, one id. Say what is counted next to the number, and print the query |
| **An assumption dressed as a result.** "We saved 500 hours" | Hours saved depends on minutes per manual check, which nobody has measured | The assumption sits beside the figure, with where it comes from. With no assumption, the figure is "not calculated" |

A fourth risk: a verdict can be given without thinking. If nearly every flag is confirmed, check a sample. The guard isn't built for people's verdicts. It exists for Claude's, which a person samples (`evals/alert_review.yaml`).

## Questions a fund would ask

<details><summary>Nobody uses it yet. Why does this matter?</summary>

It shows the method on a working tool: what to record, what to count, what not to claim. The same tree applies to any AI tool the fund already uses.

</details>

<details><summary>Why not measure return on investment directly?</summary>

It's late and has many causes. It's the proof at the end. Steer by something that moves in days, and have both before asking for more budget.

</details>

<details><summary>What if the verdict share stays at 10%?</summary>

Split it. If flags aren't opened, it's the wrong place or the wrong time in the day. If they're opened and not answered, the proof isn't convincing. If they're dismissed, the rule is wrong. Each has a different fix.

</details>

<details><summary>How do you stop this becoming surveillance of analysts?</summary>

The usage file holds no user name and no company name. It counts what happens to the tool's outputs. A random id joins the events, and that file alone can't turn it back into a name. The answers people give on matches and alerts are saved elsewhere, under their own id, because the tool needs them.

</details>

## What not to claim

- "It saves X hours." Nothing has been measured.
- "Users confirmed half the flags." A script did.
- "It's 100% accurate." It made no false match on 1,028 pairs an AI labelled, and it missed 11 real ones.

More detail: notes [09](09-what-we-measure-today.md), [10](10-recording-what-people-do.md), [11](11-the-metrics-tree.md) and [12](12-one-page-view.md).
