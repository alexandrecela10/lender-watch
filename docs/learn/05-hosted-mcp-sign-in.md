# 05. Sign-in for a hosted MCP server, and why the demo has none

Stream A, step 3. Date: 2026-11-28. Data: the public sample, `data/demo/sample_list.csv`.

## The idea in everyday words

A local MCP server runs on your computer and talks to Claude Desktop through a pipe. Nobody else can reach it, so it needs no sign-in. A hosted MCP server sits on the internet at an address such as `https://.../mcp`. Anyone who knows the address can call it, so it has to know who is calling.

MCP uses OAuth for that, in three moves:

1. Claude calls `/mcp` with no token. The server answers **401** and names a metadata address in the `WWW-Authenticate` header.
2. Claude reads that address (the "protected resource metadata"). It names the sign-in provider.
3. The person signs in with that provider. Claude sends the token on every call. The server checks it and knows whose answers to save.

The demo mode turns all of this off. It can do so because it holds nothing worth protecting: public SEC filings only, no AI judge, nothing saved, and no tool that saves anything. What remains is the one risk sign-in doesn't fix: the names a person sends leave their computer. So the demo says that in every answer.

Example: an analyst pastes 6 names. On the hosted service, they first sign in, and a "same company" answer is saved under their name. On the demo, they get the same table with no sign-in, and the answer can't be saved. Had the demo kept `confirm_match` without sign-in, anyone could have overwritten anyone's answers, because every caller would be the same anonymous person.

## The same question, without and with the step

**Without (hosted service, no token).** Real output from the service with sign-in on:

```
POST /mcp tools/list  ->  401
WWW-Authenticate: Bearer resource_metadata="https://lw.test/.well-known/oauth-protected-resource/mcp"
{"error": "Sign in to use Lender Watch."}

GET /.well-known/oauth-protected-resource/mcp
{"resource": "https://lw.test/mcp", "authorization_servers": ["https://auth.test"],
 "bearer_methods_supported": ["header"], "resource_name": "Lender Watch"}
```

**With (demo mode, `LW_DEMO=1`).** No token needed. One tool:

```
POST /mcp tools/list  ->  200  ['check_lenders']
GET /api/status       ->  {"mode": "demo", "auth_required": false, "quarters": ["2026-03-31", "2026-06-30"],
                           "max_names": 50, "notice": "Public demo of Lender Watch. The names you send left your
                           computer and reached this server. ..."}
POST /api/confirm     ->  404  (the demo saves nothing)
```

Then a real run. The demo service ran on this computer (127.0.0.1:8771), and the `claude` CLI (Claude Code, `claude-opus-5-5`) was connected to it as an HTTP connector, with the sample list pasted in. Claude called `check_lenders` once with all 6 names and answered (start of the reply, real output):

```
| # | Company | Flag | Value | Change in a quarter | Quarter | To confirm | Filing |
|---|---|---|---|---|---|---|---|
| 1 | KnowBe4 | Flagged | 78.0% | -11.3 pts | 2026-06-30 |  | [Blue Owl Credit Income 10-Q](https://www.sec.gov/ix?doc=...orcic-20260630.htm) |
| 2 | Exabeam | Flagged | 86.2% | -3.1 pts | 2026-06-30 | 1 | [Blue Owl Technology Finance 10-Q](...) |
...
```

and, near the end:

> One thing to know: this ran on the **public demo server**, so your 6 company names left your computer. Nothing was saved. Because of that, the demo can't record your answers; you'd settle them in your own copy.

Cost of that run: $0.35, 5 turns. The full recording is in the shared notes folder for this group of sessions (`stream-a-claude-run-demo.jsonl`), not in the repo.

How to start it (not deployed; deploying is Alexandre's `make host-deploy`):

```
LW_DEMO=1 LW_HOST=0.0.0.0 uv run python -m erm.service
```

It refuses to start if `LW_AUTH_ISSUER` is also set. It refuses an engine with an AI judge.

## One thing that went wrong

The first recorded run showed that **Claude Code never saw the notice or the ranked table**. When a tool result has both text blocks and structured content, Claude Code passes the model only the structured content. Claude still ranked the list correctly, but in its own words ("about 89%"), and it never said the names had left the computer. The fix moved the notice, the ranked table and the ranked order into the structured content, ahead of the rows. The rows stay byte-identical, so Excel and Claude still agree.

The second run surfaced a smaller gap: Claude offered "Answer yes or no to each and I'll record it" on a server with no saving tool. The notice now says answers can't be recorded on the demo. The third run (above) says so.

Not yet observed: the same run in Claude Desktop, and the demo deployed at a public address. A connector added by URL is called from Anthropic's servers, so it can't reach `localhost`; claude.ai needs the deployed demo or a tunnel.
