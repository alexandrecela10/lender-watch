# 04. Two servers, one assistant

Stream C, step 2. Written 2026-11-28. Both runs below are real, saved in `tracker/recordings/`, and replayable with `uv run python -m tracker.record_demo --replay`.

## The idea in everyday words

- **The assistant carries the data between servers.** The portfolio tracker and Lender Watch never talk to each other. Claude asks the tracker for the list, reads the answer, and puts the names into its call to Lender Watch.
- **So neither server depends on the other.** Lender Watch has no idea a tracker exists (no code in `erm/` changed). Swap the stand-in tracker for a real one and Lender Watch is untouched.
- **Each server holds its own access rights.** The tracker decides who may read a portfolio. Lender Watch decides who may save a match answer. In a real firm the tracker should check the person's own rights. That is not tested here: the stand-in has no sign-in.
- **The tool descriptions do the wiring.** `get_portfolio` says its items "fit straight into Lender Watch's check_lenders `companies` list". Nothing else tells Claude how to join the two.

Example: Claude calls `get_portfolio("demo-fund-i")` and gets six companies with sponsor, sector and a synthetic size. It sends name, sponsor and sector to `check_lenders` and keeps the size for its table. Had the tracker called Lender Watch itself, every tracker would need Lender Watch code, and the engine could no longer stay source-agnostic.

## The same question, pasted and fetched

Both runs: Claude Agent SDK, `claude-sonnet-5-5`, no person typing, only three tools allowed.

| | Pasted names | Fetched from the tracker |
|---|---|---|
| Question | "Check these companies against lender filings for early warnings: KnowBe4, Apex Group, Foundation, Exabeam, Anaplan, Not A Real Company Xyzzy." | "Check my portfolio Demo Fund I against lender filings for early warnings." |
| Names typed by the person | 6 | 0 |
| Tool calls | `check_lenders` | `list_portfolios`, `get_portfolio`, `check_lenders` |
| What Claude sent to `check_lenders` | names only: `{"name": "KnowBe4"}` ... | names with sponsor and sector: `{"name": "KnowBe4", "sponsor": "Vista Equity Partners", "sector": "Security"}` ... |
| Flags | KnowBe4 and Exabeam flagged, Anaplan worth a look | the same |
| Extra in the answer | none | a synthetic position size per company, marked synthetic, and "your tracker says that sixth name is not a real company" |
| Turns, cost, time | 2, $0.11, 22 s | 4, $0.11, 26 s |

Claude's first line, fetched run: "**Two of your six companies are flagged (KnowBe4 and Exabeam), and Anaplan is worth a look.**"

What to notice:
- Fetching added two tool calls and about 4 seconds, and cost the same.
- The flags are the same. The sponsor and sector didn't change any result on these six names. They are hints the engine uses on unclear names. Whether they help on a larger list is unobserved.
- `check_lenders` was called once with all six names, not six times.
- Claude kept the synthetic label on the sizes, because the tracker's answer and tool description both say it.

## One thing that went wrong

The first recorded answer ended with a "What I did | Why it helps | Risk if skipped" table. That table is Alexandre's personal habit for Claude Code, stored in Claude Code's memory of past sessions on this computer. The run had user and project settings switched off (`setting_sources=[]`), but that memory still loaded. So a "replayable" run depended on whose computer it ran on. The fix: `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` in the SDK's environment (`tracker/record_demo.py`). The second run's answer had no such table. Lesson: an agent run is only reproducible once you have listed everything it reads, including memory you didn't write for it.

## Try it

```bash
uv run python -m tracker.record_demo --replay
```

To connect both servers in Claude Desktop, follow `tracker/README.md`.
