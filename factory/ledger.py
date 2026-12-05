"""One record per Claude Code session on this repo: tokens, estimated cost, how often a person typed.

Reads the session files Claude Code keeps on this computer (~/.claude/projects/), writes one JSON line
per session to data/factory/ledger.jsonl (git-ignored), and prints totals. With GitHub access it also
ties the work to merged pull requests.

    uv run python -m factory.ledger                 build the ledger and print the totals
    uv run python -m factory.ledger --no-github     skip the pull request step (no network)
    uv run python -m factory.ledger --report outputs/analyses/factory-ledger.md

What a record holds: ids, branch names, times, counts and dollars. Never any message text.
Dollars are estimated from tokens at the list prices in factory/prices.yaml. They are not billed amounts.
No AI model is called.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

PRICES_PATH = Path(__file__).with_name("prices.yaml")
LEDGER_PATH = Path("data/factory/ledger.jsonl")
PROJECTS_DIR = Path.home() / ".claude" / "projects"
WORKTREE_MARK = "--claude-worktrees-"
COST_LABEL = "estimated from tokens at list prices, not billed"
NO_BRANCH = "(no branch recorded)"

TOKEN_TYPES = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")

# A "user" line in a session file is not always a person typing. Lines that open with one of these
# tags were written by the app: a finished background task, a CI event, the output of a local command.
MACHINE_TAGS = {
    "task-notification",
    "ci-monitor-event",
    "side-sessions-event",
    "local-command-stdout",
    "local-command-stderr",
    "local-command-caveat",
    "artifact-content-authored-by-others",
}
_REMINDER = re.compile(r"\s*<system-reminder>.*?</system-reminder>", re.S)
_LEADING_TAG = re.compile(r"\s*<([a-zA-Z_-]+)")


class PriceError(Exception):
    """A request can't be priced. The ledger stops instead of guessing."""


@dataclass
class Session:
    session_id: str
    worktree: str
    first_seen: str = ""
    last_seen: str = ""
    pr_numbers: set[int] = field(default_factory=set)
    subagent_runs: int = 0
    claude_code_cost_usd: float | None = None
    claude_code_output_tokens: int | None = None


@dataclass
class Ledger:
    records: list[dict]  # one per session, oldest first; this is what gets saved
    slices: list[dict]  # one per model response or person message; kept in memory only
    problems: list[str]


# ---------- prices ----------


def load_prices(path: Path = PRICES_PATH) -> dict:
    return yaml.safe_load(path.read_text())


def split_usage(usage: dict) -> dict[str, int]:
    """The five token counts we price, from one API response's usage block."""
    written = int(usage.get("cache_creation_input_tokens") or 0)
    by_life = usage.get("cache_creation") or {}
    one_hour = int(by_life.get("ephemeral_1h_input_tokens") or 0)
    # Anything not marked one-hour is priced at the five-minute rate, the lower of the two.
    return {
        "input": int(usage.get("input_tokens") or 0),
        "cache_write_5m": max(written - one_hour, 0),
        "cache_write_1h": one_hour,
        "cache_read": int(usage.get("cache_read_input_tokens") or 0),
        "output": int(usage.get("output_tokens") or 0),
    }


def cost_of(model: str, usage: dict, prices: dict) -> float:
    """Estimated dollars for one API response. Raises PriceError when it can't be priced."""
    rates = prices["models"].get(model)
    if rates is None:
        raise PriceError(
            f"Model {model!r} is not in {PRICES_PATH.name}. Add its prices from {prices['source']}."
        )
    speed = usage.get("speed") or "standard"
    if speed != "standard":
        raise PriceError(
            f"A {model} request ran at speed {speed!r}. {PRICES_PATH.name} holds standard prices only."
        )
    geo = usage.get("inference_geo") or "global"
    if geo not in ("global", "not_available"):
        raise PriceError(
            f"A {model} request ran in region {geo!r}. {PRICES_PATH.name} holds global prices only."
        )
    tokens = split_usage(usage)
    long_prompt = rates.get("long_prompt")
    if long_prompt:
        prompt = sum(tokens[t] for t in TOKEN_TYPES if t != "output")
        if prompt > long_prompt["over_tokens"]:
            rates = long_prompt
    dollars = sum(tokens[t] * rates[t] for t in TOKEN_TYPES) / 1_000_000
    searches = (usage.get("server_tool_use") or {}).get("web_search_requests") or 0
    return dollars + searches * prices.get("web_search_usd_per_1000", 0) / 1000


# ---------- reading session files ----------


def repo_folder_prefix(repo_root: Path | None = None) -> str:
    """How Claude Code names this repo's folders under ~/.claude/projects/."""
    if repo_root is None:
        git_dir = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        repo_root = Path(git_dir).parent
    return re.sub(r"[^A-Za-z0-9]", "-", str(repo_root))


def session_files(
    projects_dir: Path, prefix: str
) -> list[tuple[str, str, Path, list[Path]]]:
    """(session id, worktree, main file, sub-agent files) for every session of this repo."""
    found = []
    for folder in sorted(projects_dir.glob(f"{prefix}*")):
        rest = folder.name[len(prefix) :]
        if rest and not rest.startswith(WORKTREE_MARK):
            continue  # another repo whose path starts with the same letters
        worktree = rest[len(WORKTREE_MARK) :] if rest else "main"
        for main in sorted(folder.glob("*.jsonl")):
            subs = sorted((folder / main.stem / "subagents").glob("*.jsonl"))
            found.append((main.stem, worktree, main, subs))
    return found


def _lines(path: Path):
    with path.open() as f:
        for line in f:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                yield row


def is_person_message(row: dict) -> bool:
    """True when a 'user' line was typed or pasted by a person. Reads the text, keeps none of it."""
    if row.get("type") != "user" or row.get("isSidechain") or row.get("isMeta"):
        return False
    content = (row.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(b.get("type") == "tool_result" for b in content if isinstance(b, dict)):
            return False
        content = " ".join(
            b.get("text", "")
            for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        )
    if not isinstance(content, str):
        return False
    text = content
    while (m := _REMINDER.match(text)) is not None:
        text = text[m.end() :]
    if not text.strip():
        return False
    tag = _LEADING_TAG.match(text)
    return not (tag and tag.group(1) in MACHINE_TAGS)


def read_sessions(projects_dir: Path, prefix: str, repository: str | None = None):
    """Parse every session file once. Returns (sessions, responses, person_messages, problems).

    responses: API response id -> {when, session, branch, model, usage}. One response is written on
    several lines and copied into forked sessions, so it is kept once, under the session it was made in.
    person_messages: line id -> (copied, when, session, branch), kept once in the same way.
    """
    sessions: dict[str, Session] = {}
    responses: dict[str, dict] = {}
    person: dict[str, tuple[bool, str, str, str]] = {}
    problems: list[str] = []

    for session_id, worktree, main, subs in session_files(projects_dir, prefix):
        s = sessions.setdefault(session_id, Session(session_id, worktree))
        s.subagent_runs += len(subs)
        seen_any = False
        for path, is_sub in [(main, False)] + [(p, True) for p in subs]:
            for row in _lines(path):
                seen_any = True
                kind = row.get("type")
                when = (
                    row.get("timestamp")
                    if isinstance(row.get("timestamp"), str)
                    else ""
                )
                branch = row.get("gitBranch") or NO_BRANCH
                # A forked session starts with copies of the first one's lines. A copy keeps the
                # first session's id, so the first session stays the owner.
                copied = row.get("sessionId") not in (None, session_id)
                if when:
                    s.first_seen = min(s.first_seen or when, when)
                    s.last_seen = max(s.last_seen, when)
                if kind == "pr-link" and isinstance(row.get("prNumber"), int):
                    if repository is None or row.get("prRepository") == repository:
                        s.pr_numbers.add(row["prNumber"])
                elif kind == "cost-state" and isinstance(
                    row.get("totalCostUSD"), (int, float)
                ):
                    s.claude_code_cost_usd = float(row["totalCostUSD"])
                    s.claude_code_output_tokens = sum(
                        int(u.get("outputTokens") or 0)
                        for u in (row.get("modelUsage") or {}).values()
                    )
                elif kind == "assistant":
                    msg = row.get("message") or {}
                    usage, model = msg.get("usage"), msg.get("model")
                    key = msg.get("id") or row.get("uuid")
                    if (
                        not isinstance(usage, dict)
                        or not model
                        or model == "<synthetic>"
                        or not key
                    ):
                        continue
                    _keep(
                        responses,
                        key,
                        {
                            "copied": copied,
                            "when": when,
                            "session": session_id,
                            "branch": branch,
                            "model": model,
                            "usage": usage,
                        },
                    )
                elif not is_sub and is_person_message(row):
                    key = row.get("uuid") or f"{session_id}:{when}"
                    new = (copied, when, session_id, branch)
                    if key not in person or new < person[key]:
                        person[key] = new
        if not seen_any:
            problems.append(f"{session_id}: no readable line in {main.name}")
    return sessions, responses, person, problems


def _keep(responses: dict[str, dict], key: str, new: dict) -> None:
    """Keep one copy per response: the session it was made in, with the fullest token count."""
    old = responses.get(key)
    if old is None:
        responses[key] = new
        return
    owner = min(old, new, key=lambda r: (r["copied"], r["when"] or "9", r["session"]))
    fullest = max(old, new, key=lambda r: int(r["usage"].get("output_tokens") or 0))
    responses[key] = {**owner, "model": fullest["model"], "usage": fullest["usage"]}


# ---------- building the ledger ----------


def build(
    projects_dir: Path, prefix: str, prices: dict, repository: str | None = None
) -> Ledger:
    sessions, responses, person, problems = read_sessions(
        projects_dir, prefix, repository
    )
    tokens: dict[str, dict[str, dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: dict.fromkeys(TOKEN_TYPES, 0))
    )
    slices = []
    for r in responses.values():
        slices.append(
            {
                "session": r["session"],
                "branch": r["branch"],
                "when": r["when"],
                "cost": cost_of(r["model"], r["usage"], prices),
                "responses": 1,
                "person": 0,
            }
        )
        for kind, n in split_usage(r["usage"]).items():
            tokens[r["session"]][r["model"]][kind] += n
    for _copied, when, sid, branch in person.values():
        slices.append(
            {
                "session": sid,
                "branch": branch,
                "when": when,
                "cost": 0.0,
                "responses": 0,
                "person": 1,
            }
        )

    totals: dict[str, dict[str, dict]] = defaultdict(
        lambda: defaultdict(lambda: {"cost": 0.0, "responses": 0, "person": 0})
    )
    for sl in slices:
        bucket = totals[sl["session"]][sl["branch"]]
        for k in ("cost", "responses", "person"):
            bucket[k] += sl[k]

    records = []
    for s in sorted(sessions.values(), key=lambda s: (s.first_seen, s.session_id)):
        by_model = {m: dict(t) for m, t in sorted(tokens[s.session_id].items())}
        by_branch = {
            b: {
                "estimated_cost_usd": round(t["cost"], 4),
                "responses": t["responses"],
                "person_messages": t["person"],
            }
            for b, t in sorted(totals[s.session_id].items())
        }
        records.append(
            {
                "session_id": s.session_id,
                "worktree": s.worktree,
                "started": s.first_seen,
                "ended": s.last_seen,
                "models": sorted(by_model),
                "tokens": by_model,
                "by_branch": by_branch,
                "responses": sum(b["responses"] for b in by_branch.values()),
                "estimated_cost_usd": round(
                    sum(t["cost"] for t in totals[s.session_id].values()), 4
                ),
                "cost_basis": COST_LABEL,
                "prices_checked": str(prices["checked"]),
                "claude_code_cost_usd": s.claude_code_cost_usd,
                "claude_code_output_tokens": s.claude_code_output_tokens,
                "person_messages": sum(
                    b["person_messages"] for b in by_branch.values()
                ),
                "subagent_runs": s.subagent_runs,
                "pr_numbers": sorted(s.pr_numbers),
            }
        )
    return Ledger(records, slices, problems)


def write_ledger(records: list[dict], path: Path = LEDGER_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for r in records:
            f.write(json.dumps(r, sort_keys=True) + "\n")


# ---------- pull requests ----------


def github_repository() -> str:
    return subprocess.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def merged_pull_requests() -> list[dict]:
    """Merged pull requests of this repo: number, branch and merge time. Needs `gh` and the network."""
    out = subprocess.run(
        ["gh", "pr", "list", "--state", "merged", "--limit", "500"]
        + ["--json", "number,headRefName,mergedAt"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out)


def per_pull_request(ledger: Ledger, merged: list[dict]) -> tuple[list[dict], dict]:
    """Estimated cost and person messages per merged pull request, and what could not be tied.

    Each model response and each person message carries the git branch it happened on. It goes to
    the merged pull request made from that branch. When a branch was used for several pull requests,
    it goes to the first one merged after it happened. Work on a branch with no merged pull request
    goes to the session's linked pull request only when the session links to exactly one. Anything
    else is left untied and reported, never spread across pull requests.
    """
    by_branch: dict[str, list[dict]] = defaultdict(list)
    for p in sorted(merged, key=lambda p: p["mergedAt"]):
        by_branch[p["headRefName"]].append(p)
    merged_numbers = {p["number"] for p in merged}
    linked = {
        r["session_id"]: [n for n in r["pr_numbers"] if n in merged_numbers]
        for r in ledger.records
    }
    rows = {
        n: {
            "number": n,
            "sessions": set(),
            "estimated_cost_usd": 0.0,
            "person_messages": 0,
        }
        for n in merged_numbers
    }
    untied = {"estimated_cost_usd": 0.0, "person_messages": 0}
    for sl in ledger.slices:
        number = None
        candidates = by_branch.get(sl["branch"])
        if candidates:
            later = [p for p in candidates if p["mergedAt"] >= sl["when"]]
            number = (later[0] if later else candidates[-1])["number"]
        elif len(linked.get(sl["session"], [])) == 1:
            number = linked[sl["session"]][0]
        target = rows[number] if number is not None else untied
        target["estimated_cost_usd"] += sl["cost"]
        target["person_messages"] += sl["person"]
        if number is not None:
            target["sessions"].add(sl["session"])
    out = []
    for row in sorted(rows.values(), key=lambda r: r["number"]):
        out.append(
            {
                **row,
                "sessions": len(row["sessions"]),
                "estimated_cost_usd": round(row["estimated_cost_usd"], 2),
            }
        )
    untied["estimated_cost_usd"] = round(untied["estimated_cost_usd"], 2)
    return out, untied


# ---------- report ----------


def summary(
    ledger: Ledger, prices: dict, pull_requests: tuple[list[dict], dict] | None
) -> str:
    records = ledger.records
    total = sum(r["estimated_cost_usd"] for r in records)
    lines = [
        "# Factory ledger: what the coding agents on this repo used",
        "",
        f"Built {dt.date.today()}. Prices checked {prices['checked']} ({prices['source']}).",
        f"Every dollar figure is {COST_LABEL}.",
        "Counts only. No message text is kept.",
        "",
        "## Sessions",
        "",
        f"- Sessions recorded: {len(records)}.",
        f"- Sessions that could not be read: {len(ledger.problems)}.",
        f"- Estimated cost, all sessions: ${total:,.2f}.",
        f"- Messages typed by a person, all sessions: {sum(r['person_messages'] for r in records)}.",
        f"- Sub-agent runs: {sum(r['subagent_runs'] for r in records)}.",
    ]
    dated = [r for r in records if r["started"]]
    if dated:
        first = min(r["started"] for r in dated)[:10]
        last = max(r["ended"] for r in dated)[:10]
        lines.append(f"- Period covered: {first} to {last}.")
    by_model: dict[str, int] = defaultdict(int)
    for r in records:
        for model, t in r["tokens"].items():
            by_model[model] += t["output"]
    if by_model:
        shares = ", ".join(
            f"{m} {n:,}" for m, n in sorted(by_model.items(), key=lambda x: -x[1])
        )
        lines.append(f"- Output tokens by model: {shares}.")

    # Claude Code saves its own cost figure in some sessions, often before the session ends.
    # Compare only where it covers the same output tokens as our record.
    same = [
        r
        for r in records
        if r["claude_code_cost_usd"] is not None
        and r["claude_code_output_tokens"]
        == sum(t["output"] for t in r["tokens"].values())
    ]
    held = sum(1 for r in records if r["claude_code_cost_usd"] is not None)
    if held:
        ours = sum(r["estimated_cost_usd"] for r in same)
        theirs = sum(r["claude_code_cost_usd"] for r in same)
        lines.append(
            f"- Cross-check: {held} sessions hold Claude Code's own cost figure. In {len(same)} of them "
            f"it covers the same tokens as our record: ours ${ours:,.2f}, Claude Code's ${theirs:,.2f}. "
            "In the others it was saved before the session ended, so it is not compared."
        )
    if pull_requests is None:
        lines += [
            "",
            "## Merged pull requests",
            "",
            "Not checked: the GitHub step was skipped.",
        ]
        return "\n".join(lines) + "\n"

    rows, untied = pull_requests
    matched = [p for p in rows if p["sessions"]]
    lines += [
        "",
        "## Merged pull requests",
        "",
        f"- Merged pull requests: {len(rows)}. Tied to at least one session: {len(matched)}.",
    ]
    if matched:
        costs = [p["estimated_cost_usd"] for p in matched]
        typed = [p["person_messages"] for p in matched]
        lines.append(
            f"- Estimated cost per merged pull request: median ${statistics.median(costs):,.2f}, "
            f"lowest ${min(costs):,.2f}, highest ${max(costs):,.2f}."
        )
        lines.append(
            f"- Person messages per merged pull request: median {statistics.median(typed):g}, "
            f"lowest {min(typed)}, highest {max(typed)}."
        )
        lines.append(
            f"- Tied to a merged pull request: ${sum(costs):,.2f} of ${total:,.2f}. "
            f"Not tied: ${untied['estimated_cost_usd']:,.2f} and {untied['person_messages']} person "
            "messages. That is work on a branch with no merged pull request: questions, plans, "
            "work on the main branch, open work."
        )
        lines += [
            "- Rule: work goes to the pull request made from the git branch it happened on.",
            "",
            "| Pull request | Sessions | Estimated cost | Person messages |",
            "|---|---|---|---|",
        ]
        lines += [
            f"| #{p['number']} | {p['sessions']} | ${p['estimated_cost_usd']:,.2f} | {p['person_messages']} |"
            for p in matched
        ]
    unmatched = [p["number"] for p in rows if not p["sessions"]]
    if unmatched:
        lines += [
            "",
            "Not tied to any session: " + ", ".join(f"#{n}" for n in unmatched) + ".",
        ]
    lines += [
        "",
        "## Limits",
        "",
        "- Only sessions whose files are still on this computer are counted.",
        "- Work done on the main branch before a branch was made is not tied to a pull request.",
        "- A pull request shows 0 person messages when its messages were typed on another branch.",
        "- One price list is applied to every session, whatever its date.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--projects-dir", type=Path, default=PROJECTS_DIR)
    ap.add_argument(
        "--prefix", help="folder name prefix; default: worked out from this repo's path"
    )
    ap.add_argument("--out", type=Path, default=LEDGER_PATH)
    ap.add_argument(
        "--no-github", action="store_true", help="skip the pull request step"
    )
    ap.add_argument("--report", type=Path, help="also write the totals to this file")
    a = ap.parse_args()

    prices = load_prices()
    prefix = a.prefix or repo_folder_prefix()
    repository = None if a.no_github else github_repository()
    ledger = build(a.projects_dir, prefix, prices, repository)
    write_ledger(ledger.records, a.out)
    pull_requests = (
        None if a.no_github else per_pull_request(ledger, merged_pull_requests())
    )
    text = summary(ledger, prices, pull_requests)
    for p in ledger.problems:
        text += f"Could not read: {p}\n"
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(text)
    print(text, end="")
    print(f"Wrote {len(ledger.records)} records to {a.out}")


if __name__ == "__main__":
    main()
