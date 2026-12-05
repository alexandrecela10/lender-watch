# 09. A ledger for agent runs: you can't improve what leaves no record

Step F1 of `plans/software-factory.md`. Written 2026-12-05.
Evidence: 50 Claude Code session files on one computer, read on 5 December 2026, and 22 merged pull requests on GitHub. Dollar figures are estimated from tokens at list prices, not billed. One person, one repo, 29 days. No other team was interviewed.

## Decision first

**Cost per pull request is now a number, so F2 to F7 can go ahead.** The estimate matches Claude Code's own figure to the cent where both cover the same tokens. Treat the per-pull-request split for early November as low: see "What it can't tell you yet".

## The idea in everyday words

- **A run record** is one line per agent session: when it ran, which model, how many tokens, an estimated cost, and how many times a person typed.
- **A ledger** is the list of those records. It holds counts and ids. It never holds what was said.
- **A unit** turns a total into something you can act on. "$303 in a month" says little. "$2 for a typical pull request, $34 for the largest" tells you where to look.
- **A cross-check** is a second source for the same number. Without one, an estimate is a guess with decimals.

## Without and with the step

**Without.** We knew the AI judge cost $1.97 for three live runs, because the product records it. We did not know what any pull request cost to build. A session ended and its token counts stayed in a file nobody read.

**With.** `make ledger`, real output on 5 December 2026:

```
- Sessions recorded: 50.
- Estimated cost, all sessions: $303.02.
- Messages typed by a person, all sessions: 223.
- Cross-check: 39 sessions hold Claude Code's own cost figure. In 32 of them it covers
  the same tokens as our record: ours $14.79, Claude Code's $14.79.
- Merged pull requests: 22. Tied to at least one session: 21.
- Estimated cost per merged pull request: median $2.25, lowest $0.17, highest $34.08.
```

The totals move a little on each run, because the session doing the work is itself being recorded.

## Four things the data taught us

| What we assumed | What the files showed | What the ledger does |
|---|---|---|
| One line is one model response | A response is written on several lines, each with the token count so far | Keeps one copy per response, the fullest |
| One file is one session's work | A forked session starts with copies of the first session's lines. 274 of 3,116 responses sat in more than one file | Leaves each response with the session it was made in |
| A session builds one pull request | One session linked to 15 pull requests | Splits cost by the git branch each response happened on |
| Claude Code's own cost figure is the answer | It is saved before long sessions end. It covered the full session in 32 of 39 cases | Uses it as a cross-check only where the token counts match |

**One example and its opposite.** Splitting by branch ties $34.08 to pull request #19 and $0.17 to #16. The first version split each session evenly across its linked pull requests. It showed $4.39 for every one of #1 to #16, a number that described no pull request.

## What it can't tell you yet

- **$138 of $303 is tied to no merged pull request.** That is questions, plans, open work and work typed on the main branch. It is reported, never spread across pull requests.
- **Pull requests #1 to #16 are understated.** They came from one session that worked mostly on the main branch and made a branch when it opened each pull request. $46 sits on main.
- **Sessions start on 7 November.** The repo's first commit is 2 November. Earlier session files are not on this computer.
- **It is an estimate.** Tokens times list prices. A subscription plan is billed differently.
- **It says nothing about quality.** A cheap pull request that broke CI looks good here. Step F4 adds the first quality score.

## The factory lesson

The talk's rule is "measure everything", and the reason is practical: every later step reads these records. A score (F4) needs a run to score. A benchmark (F6) needs a cost to compare. A spending cap (F7) needs a typical cost to set it from. The ledger is the cheapest step and it blocks the most.

## Sources

- Zach Lloyd, "Engineer Your Coding Agents Like Any Other System", AI Engineer channel: the sections on recorded agent runs and on throughput and cost.
- Anthropic, AI-Native SDLC Playbook, page 29: sessions per engineer, counted from exported usage data.
- Anthropic pricing page, read 2026-12-05: https://platform.claude.com/docs/en/about-claude/pricing
