# Intent: the full chat experience for Lender Watch

Author: Alexandre Cela. Status: draft, awaiting correction by the author.
Evidence: the use case came from one conversation with a risk specialist at an institutional investor (not named here). Nobody outside the author has used the tool. That they want it in a chat assistant is inferred.

## Problem

- The engine can be called from a chat assistant (through its MCP server, the plug that lets an assistant use a tool), but only one company at a time, and only on my laptop.
- Answers come back as raw data. The assistant retells it in paragraphs, and I can't see which quarter it covers.
- One case: a list of 6 names takes 6 calls today (observed: each tool takes one name).

## Proposed outcome

I paste a list of company names into the chat. I get one table in the chat, worst first, with a filing link on every row and the quarter it covers. I can then ask for the loans behind any one company. It works from any device, on the public demo data.

What we build next, in order:
1. One tool that takes a whole list and returns a short ranked summary.
2. The table, shown inside the chat. Plain text where a chat app can't show it.
3. An online version anyone can add to their assistant.

Each step ends with a lesson note in `docs/learn/`: what it is in everyday words, the same question on the demo list without the step and with it (real output), and one thing that went wrong.

What should change:
- Calls to check 6 names: from 6 to 1.
- What the assistant must read per company: baseline unobserved, direction down.
- Lists answered with a table in the chat: from 0 to all.
- Usable without my laptop: from no to yes.

What must not get worse:
- Values shown without a filing link: 0.
- Company names in logs, or sent to a third party with the AI judge off: 0.
- `make test`, `make lint` and `make evals` stay green.

## Affected users and systems

Users: risk specialists and LP analysts who already work in a chat assistant. Readers of the lesson notes.
Systems: `erm/mcp_server.py`, `erm/api.py`, the Docker image, a host for the online version (not chosen), `docs/learn/` (new).

## Constraints

- Public data only. Never name an organisation Alexandre is applying to.
- The table shows the engine's numbers as they are. The assistant never recalculates them.
- The online version uses the public sample data, with the AI judge off and no key. It does not offer the tool that saves a person's answer, until there is a login.
- A list sent to the online version leaves the person's computer. The tool says so, and says it is for public names only.

## Open questions

- Which chat apps show the table? Unobserved. Test before promising it.
- How many names can one call take? Time per name is unobserved.
- Would the risk specialist use this in chat, or do they want the spreadsheet? Show them the first working table and ask.
