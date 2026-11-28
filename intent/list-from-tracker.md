# Intent: get the company list from a tracking system, not from copy and paste

Author: Alexandre Cela. Status: draft, awaiting correction by the author.
Evidence: the use case came from one conversation with a risk specialist at an institutional investor (not named here). That a firm's tracking system can be reached from a chat assistant is assumed, not observed.

## Problem

- To check my companies, I copy names out of the system that tracks our portfolio and paste them into the chat.
- That is slow, and the pasted list goes stale the day a company is added.
- One case: the demo list has 6 names, typed by hand (observed: `data/demo/sample_list.csv`). A real list is larger. Its size is unobserved.

## Proposed outcome

I ask "check my portfolio against lender filings". The assistant fetches the list from the tracking system itself, then hands it to Lender Watch. I paste nothing.

What we build:
1. A small stand-in tracking system with public company names, that a chat assistant can read. It lives in its own folder and touches nothing in the engine.
2. A recorded example of the assistant using both: tracker first, then Lender Watch.
3. A lesson note in `docs/learn/`: the same question with pasted names and with fetched names (real output), and one thing that went wrong.

What should change:
- Names I paste to check my portfolio: from all of them to 0.
- Steps between "company added to the tracker" and "company included in the check": from a manual copy to none.

What must not get worse:
- The engine stays independent of any one tracking system. No engine code changes in this intent.
- Company names in logs: 0.
- `make test`, `make lint` and `make evals` stay green.

## Affected users and systems

Users: risk specialists and LP analysts who already work in a chat assistant.
Systems: a new folder for the stand-in tracker (name to agree in the plan), `docs/learn/`. Not `erm/`.

## Constraints

- Public data only. The stand-in tracker holds public names. Never name an organisation Alexandre is applying to.
- A real portfolio list is confidential. This intent proves the pattern on public names. It does not connect to any real system.
- The assistant carries the list between the two systems. The engine never logs in to the tracker.

## Open questions

- Depends on `intent/watchlist-in-chat.md` step 1 (a tool that takes a whole list). Until that exists, the example uses the one-name tools.
- Does a real tracking system offer a connection a chat assistant can use? Unobserved. If not, an export file is the fallback.
- Who is allowed to read the list? In a real firm the person's own access rights should decide. Not tested here.
