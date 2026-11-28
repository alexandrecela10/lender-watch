# 01. What an MCP server is

Stream C, step 1. Written 2026-11-28. Every output below is real, from `tracker/server.py` on this computer.

## The idea in everyday words

- **An MCP server is a small program that offers an assistant a menu of actions.** Each action is a "tool": a name, a description in plain English, and the inputs it takes.
- **The assistant reads the menu and decides when to order.** It never sees the code, only the descriptions. So the description is what makes it call the tool at the right time.
- **MCP offers three kinds of item.** Tools are actions the assistant calls. Resources are documents it can read. Prompts are ready-made requests a person picks. Both our servers offer tools only.
- **Local or hosted.** A local server runs on your computer. The app starts it and talks to it through its keyboard input and screen output (stdin and stdout). A hosted server runs on the internet and is reached over HTTP, with sign-in. Lender Watch has both (`erm/mcp_server.py`, `erm/service.py`). The tracker is local only.

Example: Claude Desktop starts `python -m tracker.server`, asks it "what tools do you have?", and gets back `list_portfolios` and `get_portfolio` with their descriptions. Had the description of `get_portfolio` not said "use it when someone asks to check my portfolio", Claude would ask you to paste names instead.

## The same question, without and with the server

**Without: "Which portfolios can I check?"** The assistant has no way to know. You open the tracking system, read the list, and type it in.

**With:** this is what goes over stdin and stdout, three lines in and one answer out.

In (the app sends):

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"terminal","version":"0"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"list_portfolios","arguments":{}}}
```

Out (the server answers id 2):

```json
{"jsonrpc":"2.0","id":2,"result":{"content":[{"text":"{\n  \"portfolios\": [\n    {\n      \"id\": \"demo-fund-i\",\n      \"name\": \"Demo Fund I\",\n      \"companies\": 6\n    },\n    {\n      \"id\": \"demo-fund-ii\",\n      \"name\": \"Demo Fund II\",\n      \"companies\": 6\n    }\n  ]\n}","type":"text"}],"isError":false}}
```

What to notice:
- The answer is plain JSON text. The assistant reads it like any other text and decides what to say.
- `list_portfolios` returns ids and counts, no company names. Names only leave the tracker when the assistant asks for one portfolio with `get_portfolio`.
- The server writes its own log to stderr (`get_portfolio id=demo-fund-ii companies=6`), never to stdout, because stdout is the protocol. A stray `print` would break the conversation.

## One thing that went wrong

The first try sent the three lines and closed stdin at once. Only the `initialize` answer came back. The tool call was dropped, with no error. The server shuts down when its input closes, so it stopped before answering. Keeping the input open two seconds longer fixed it. A real app keeps the connection open for the whole chat, so this only bites when testing by hand. The automated test (`tests/test_tracker.py::test_round_trip_over_stdin`) uses the MCP client library, which waits for each answer.

## Try it

```bash
uv run pytest tests/test_tracker.py -q
```

Healthy output: `10 passed`.
