# Intent: every alert gets a verdict, and every verdict makes the engine better

Author: Alexandre Cela. Status: draft, awaiting correction by the author.
Source: the plan for the portfolio risk loop (`plans/portfolio-risk-loop.md`), agreed in chat on 2026-11-28.
Evidence: the use case came from one conversation with a risk specialist at an institutional investor (not named here). No analyst has marked an alert yet. The pain is inferred.

## Problem

- The engine flags companies, but nothing records whether a flag was right.
- A wrong flag has two causes: the wrong loans were matched to the company, or the loans were right and the company was fine. Today both look the same.
- A matching mistake an analyst spots in chat is lost. The same mistake can come back next quarter.
- One case: the golden set `make evals` checks against has 1,028 pairs, every one labelled by Claude, none by a person (observed: `data/eval/answer_key.csv`). A separate 145-pair reference serves the live judge check (`evals/live_reference.csv`).

## Proposed outcome

After each alert, the analyst answers one question: early warning or false alarm. If false alarm, they pick why: wrong company matched, or right company but not stressed. The answer is saved with the alert and its filing links.

- A "wrong company" answer adds the pair to the golden set as a no-match. `make evals` checks it on every run after that.
- A "not stressed" answer is kept as an outcome. Later quarters show whether the lender marks recovered or the company was marked down by its owner. That tells us whether the flag rules predict anything.
- A short report each quarter: alerts sent, marked, early warnings, false alarms by cause.

**Claude as judge, under a written review policy.** Analysts can't mark every alert. A policy file decides who marks each one, the way a release policy decides which changes ship without a person:

| Alert | Who gives the verdict | A person sees it |
|---|---|---|
| Company where our investment is large | A person, always. Claude may suggest a verdict with its reasons. | Every one |
| Company where our investment is small | Claude, as final, unless a person overrides | A random sample, plus every "early warning" |
| Engine changed (new rule or data version), a name still to confirm, or a loan with no filing link | Nobody yet. The alert waits for a person | Every one |

- "Large" and "small" use the investment size from the tracker. The cut-off is Alexandre's to set; the right value is unobserved.
- Claude's verdicts are stored as `decided_by: judge` with the policy version. They never enter the golden set as person labels.
- The sample a person checks measures how often they disagree with Claude. If disagreement rises above a limit set in the policy, Claude's verdicts stop being final and every alert goes to a person until the policy is reviewed.

Example: a small position is flagged because its lender marks fell. Claude marks it "false alarm, wrong company" and it's drawn in the sample. The analyst agrees, so the pair joins the golden set with a person's label. Had the analyst disagreed, the disagreement counts toward the limit. Without the sample, nobody would know whether Claude's verdicts can be trusted.

What should change:
- Alerts with a verdict: from 0 to most of them. Target unobserved; set it after the first quarter.
- Pairs in the golden set labelled by a person: from 0, growing with every "wrong company" answer.
- The same matching mistake alerted twice: unobserved, direction down to 0.
- Share of alerts that are false alarms: unobserved. Measure first, then set a target.
- Alerts on small positions that need a person: from all of them to the sample and the early warnings. Share unobserved.
- How often a person disagrees with Claude's verdict in the sample: unobserved. Measure, then set the limit.

What must not get worse (judge):
- Alerts on large positions settled without a person: 0.
- Claude verdicts counted as person labels: 0.

What must not get worse:
- A verdict never changes a number shown. It changes only the golden set and the outcome record.
- `make test`, `make lint` and `make evals` stay green. A new golden pair that fails `make evals` is a real finding, reported, never removed to pass.
- Company names in logs: 0.

## Affected users and systems

Users: risk specialists and LP analysts who receive alerts. Later, whoever tunes the flag rules.
Systems: alerts from `intent/tell-me-what-changed.md`, the saved answers in `erm/store.py`, the golden set in `data/eval/answer_key.csv`, `eval/offline.py`, a new MCP tool to record the verdict (in the same place as `confirm_match`).

## Constraints

- Public data only. Never name an organisation Alexandre is applying to.
- A person's verdict beats every automated answer, as with `confirm_match`.
- All labels so far are Claude's. Verdicts from a person are stored as `decided_by: person` and never mixed up with Claude's.
- A verdict is about one alert in one quarter. It does not silence the company for later quarters.
- Claude as judge sends company names to Anthropic. Off by default, like the match judge. A confidential list runs with it off, or with a model inside the firm.
- The review policy is a file in git. Changing a cut-off or the disagreement limit is a reviewed change, approved by Alexandre.

## Open questions

- Answered 2026-11-28: analysts can mark alerts, and Claude judges the rest under the review policy.
- What counts as a small investment: a share of the fund, an amount, or a rank in the list? Ask the risk specialist.
- How big must the sample be to trust Claude's verdicts? Unobserved. Depends on how many alerts arrive per quarter.
- How many quarters before "not stressed" can be judged? Unobserved. At least one more quarter of data.
- Who may add to the shared golden set: any analyst, or only after a second person agrees?
