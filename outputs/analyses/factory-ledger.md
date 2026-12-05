# Factory ledger: what the coding agents on this repo used

Built 2026-12-05. Prices checked 2026-12-05 (https://platform.claude.com/docs/en/about-claude/pricing).
Every dollar figure is estimated from tokens at list prices, not billed.
Counts only. No message text is kept.

## Sessions

- Sessions recorded: 50.
- Sessions that could not be read: 0.
- Estimated cost, all sessions: $303.57.
- Messages typed by a person, all sessions: 223.
- Sub-agent runs: 35.
- Period covered: 2026-11-07 to 2026-12-05.
- Output tokens by model: claude-opus-5-5 2,599,584, claude-fable-5-2 99,151, claude-haiku-5-5 27,559, claude-sonnet-5-5 17,707.
- Cross-check: 39 sessions hold Claude Code's own cost figure. In 32 of them it covers the same tokens as our record: ours $14.79, Claude Code's $14.79. In the others it was saved before the session ended, so it is not compared.

## Merged pull requests

- Merged pull requests: 22. Tied to at least one session: 21.
- Estimated cost per merged pull request: median $2.25, lowest $0.17, highest $34.08.
- Person messages per merged pull request: median 1, lowest 0, highest 26.
- Tied to a merged pull request: $163.63 of $303.57. Not tied: $139.95 and 110 person messages. That is work on a branch with no merged pull request: questions, plans, work on the main branch, open work.
- Rule: work goes to the pull request made from the git branch it happened on.

| Pull request | Sessions | Estimated cost | Person messages |
|---|---|---|---|
| #1 | 1 | $1.40 | 5 |
| #2 | 1 | $3.04 | 4 |
| #3 | 1 | $1.55 | 2 |
| #4 | 1 | $0.73 | 0 |
| #5 | 1 | $1.06 | 0 |
| #6 | 1 | $2.18 | 0 |
| #7 | 1 | $2.70 | 0 |
| #8 | 1 | $0.28 | 0 |
| #10 | 1 | $2.67 | 0 |
| #12 | 1 | $0.39 | 0 |
| #13 | 1 | $2.25 | 0 |
| #14 | 1 | $0.39 | 1 |
| #15 | 1 | $1.37 | 1 |
| #16 | 1 | $0.17 | 0 |
| #17 | 1 | $14.27 | 8 |
| #18 | 1 | $15.13 | 11 |
| #19 | 1 | $34.08 | 19 |
| #20 | 1 | $22.74 | 4 |
| #21 | 3 | $24.70 | 26 |
| #22 | 3 | $18.91 | 23 |
| #23 | 1 | $13.62 | 9 |

Not tied to any session: #11.

## Limits

- Only sessions whose files are still on this computer are counted.
- Work done on the main branch before a branch was made is not tied to a pull request.
- A pull request shows 0 person messages when its messages were typed on another branch.
- One price list is applied to every session, whatever its date.
