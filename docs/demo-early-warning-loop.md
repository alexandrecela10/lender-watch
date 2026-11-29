# Demo: Claude runs the portfolio early-warning loop end to end

What it shows: Claude reads a portfolio from a tracker, asks Lender Watch what changed since last quarter, and gets each alert routed under a written review policy. Claude as judge settles the small position; the large ones wait for a person. Then a person gives a verdict in plain words, and Claude records it.

Evidence: one recorded run on 29 November 2026 (`tracker/recordings/early-warning-loop.json`), public SEC filings, synthetic investment sizes, and a scripted analyst verdict. No real analyst has run it. The pain is inferred.

## Two ways to show it

| Way | Needs | Time |
|---|---|---|
| Watch the video | Nothing: `outputs/portfolio/lender-watch/early-warning-loop-demo.mp4`, 41 seconds, no sound | 1 minute |
| Replay the recording | Nothing: `make loop-demo` | 1 minute |
| Live in Claude Desktop | Both servers connected (`tracker/README.md`), `data/holdings_clean.parquet`, a key in Lender Watch's `env` for the judge | 5 minutes, first start adds about 100 seconds |

For the live run, add this to the `lender-watch` entry in `claude_desktop_config.json`, next to `args`. `LW_STATE_DIR` keeps the demo's marks in their own folder (copy `data/decisions.sqlite` into it first), so they never reach your real answers or the golden set:

```json
"env": {"LW_ALERT_JUDGE": "1", "ANTHROPIC_API_KEY": "<your key>", "LW_STATE_DIR": "/tmp/lw-demo"}
```

## The script, beat by beat

**1. Ask.** "What changed at the companies in my portfolio Demo Fund III since last quarter? I want the early warnings."

Claude calls `list_portfolios`, `get_portfolio`, then `what_changed` once with all six companies and their investment sizes. Nobody pastes a name.

**2. Read the answer.** Both tools return a Markdown table first and ask Claude to show it as it is, so the answer comes as a table in Claude Desktop and in the recording. From the recorded run, 31 March to 30 June 2026:

| Company | Change | Size (synthetic) | Who decides |
|---|---|---|---|
| KnowBe4 | Worse: 89.2% to 78.0% of amount owed | $42m | You. Claude suggests "early warning" |
| Anaplan | Flag raised: 98.5% to 98.3% | $6m | Claude decided "early warning"; a person checks it too |
| Proofpoint | Cleared: 98.2% to 98.1% | $48m | You. Claude suggests "not stressed" |

Every row has its SEC filing link. Point out: the same tool, two different routes, decided by the policy file `evals/alert_review.yaml`, not by the model.

**3. Give a verdict.** "Mark the Anaplan alert as not stressed: the lower value comes from one lender's amended term loan, not from trouble at the company."

Claude calls `mark_alert`. The answer says the verdict is saved, that Claude had said "early warning", and that the two disagree. That disagreement is what the sample is for: count enough of them and Claude's verdicts stop being final.

**4. Close the loop (optional, terminal).** `uv run python -m eval.alert_report --store /tmp/lw-demo/decisions.sqlite` shows one verdict checked, one disagreement. A "wrong company" verdict would also become a golden-set test through `uv run python -m eval.person_labels export`, and `make evals` would fail if the engine linked that pair again.

## What to say about limits

- Investment sizes and the turn-3 verdict are made up for the demo. Company names and loan values are public filings.
- Claude's "early warning" on Anaplan at 98.3% is debatable. That is why every Claude early warning goes to a person.
- The answer is a Markdown table Claude writes from the tool's own table. The MCP Apps chat table hasn't been seen inside Claude Desktop.
- The video is a replay of the recorded run, drawn as a chat page and filmed in a headless browser (`tracker/film_loop.py`). It is not a screen capture of Claude Desktop. Every word on screen comes from the recording.
- `what_changed` and `mark_alert` exist on the local server only. The hosted service keeps two tools.
- The cost shown in the recording ($0.04) is what the Agent SDK reported for Claude's turns; the judge's own calls inside Lender Watch are extra, a few cents.
