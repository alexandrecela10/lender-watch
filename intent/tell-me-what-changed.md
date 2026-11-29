# Intent: tell me when something changes, without me asking

Author: Alexandre Cela. Status: draft, awaiting correction by the author.
Evidence: the use case came from one conversation with a risk specialist at an institutional investor (not named here). That they want alerts rather than a check they run themselves is inferred.

## Problem

- Today I only learn about a markdown if I remember to run the check.
- Lender numbers arrive in batches, about 42 days after quarter end, and the public source refreshes monthly (source: `intent/lp-credit-readthrough.md`). Nothing tells me a new batch has landed.
- When I do run it, I see this quarter's picture. I can't see what is new since the last time I looked.

## Proposed outcome

When new lender data lands, the engine compares it with the previous run and tells me only what changed: a company newly flagged, a flag that got worse, a flag that cleared, a new company with lender data.

What we build, in order:
1. A "what changed" check: two runs in, a short list of changes out, each with its filing link. A new module, with tests.
2. A scheduled run that calls it after each data refresh and writes the result.
3. An announcement other tools can subscribe to (MCP Events, the new way for a tool to say "something happened"). Only if the chat assistant I use supports it. Otherwise step 2 is the product.

Each step ends with a lesson note in `docs/learn/`: the same situation without the step and with it (real output), and one thing that went wrong.

What should change:
- Changes I learn about without asking: from 0 to all of them.
- Companies I must re-read each quarter: from the whole list to only those that changed. The usual share that changes is unobserved.

What must not get worse:
- Alerts without a filing link: 0.
- Alerts caused by a matching mistake rather than a real change: unobserved, direction down. Count them.
- Company names in logs: 0.
- `make test`, `make lint` and `make evals` stay green.

## Affected users and systems

Users: risk specialists and LP analysts. Later, anyone who wants a quarterly digest.
Systems: a new module in `erm/` for the comparison, `erm/signals.py` (flags, read only), `erm/store.py` (saved answers, read only), a scheduler (not chosen). `erm/mcp_server.py` only in step 3, after `intent/watchlist-in-chat.md` has merged.

## Constraints

- Public data only. Never name an organisation Alexandre is applying to.
- An alert is a fact with a source, not advice. A single small position never triggers one. Flags keep using the size-weighted average.
- A change in how names are matched is not a change in the company. Report the two separately.
- Step 3 follows the published specification. No home-made version of it.

## Open questions

- Which chat assistants support MCP Events today? Unobserved. Check before starting step 3.
- How does a "new portfolio company" reach us? That announcement belongs to the tracking system (`intent/list-from-tracker.md`), not to this engine.
- Answered 2026-11-28: the alert lands by email and in Claude. The email lists only the changes, each with its filing link and how to mark it. In Claude, the same changes come back when asked. An email carries company names off the machine, so the demo sends it to Alexandre only, on public names.
- Only two quarters of data are compared today. Is that enough history to call something a change?
