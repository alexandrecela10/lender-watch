"""Two tools that close the loop in chat: what changed since last quarter, and a person's verdict on an alert.

- what_changed: checks the list at the latest quarter and the one before, saves both runs, and returns only the
  changes (erm/changes.py). With investment sizes, each alert also says who gives its verdict under the review
  policy (erm/alert_review.py), and Claude as judge settles small positions when LW_ALERT_JUDGE=1.
- mark_alert: records a person's verdict on one alert. Claude calls it only after the person has said it. A person's
  mark beats Claude's, and "wrong company" marks can later become golden-set tests (eval/person_labels.py).

Registered by erm/lender_tools.py next to confirm_match, and left out with it in the public demo, which has no
sign-in and saves nothing. Logs carry counts and alert ids, never company names.
"""

from __future__ import annotations

import hashlib
import itertools
import logging
import os
from collections.abc import Callable
from pathlib import Path

from erm import actions, alert_judge, alert_review, assist, changes, runs, telemetry
from erm.connectors.bdc import PROFILE
from erm.store import PERSON, VERDICTS

log = logging.getLogger("erm.alert_tools")

WHAT_CHANGED = """What changed for a list of companies since last quarter, from lender filings: Lender Watch.

Use it when someone asks what is new, what changed, which flags were raised or cleared, or which portfolio companies
got worse since the last quarter. Pass the same `companies` as check_lenders, each {name, sector?, sponsor?,
investment_size_usd_m?}; include investment sizes when you have them, for example from a portfolio tracker.
`list_id` names the list, such as the tracker's portfolio id.

Returns first `table`: a Markdown table of the changes, worst first, one row per company with the change, the
investment size, who gives the verdict and the filing link. Show that table to the person as it is, then add at most
two sentences. Who gives the verdict: "Claude decided" (small investment, under the review policy), "needs your
verdict", or "waits for a person". Changes caused by the engine itself (a new rule or newly linked lender name) are
in the table's second part. The JSON after it has each `alert_id`, needed to record a verdict with mark_alert. Values
are lenders' own estimates, not market prices."""

MARK_ALERT = """Record a person's verdict on one alert from what_changed. Call it only after the person has said which
verdict, in their own words; never choose it yourself. `verdict` is one of: "early_warning" (right company, real
stress), "wrong_company" (a false alarm from a matching mistake), "not_stressed" (right company, but the drop isn't
stress). `lender_names` is optional: for "wrong_company", the lender name(s) that are not their company, separated by
";". `changed_decision` is optional: true or false, only if the person said whether this alert changed what they
plan to do. The verdict is saved for that person, beats Claude's, and never changes a number. Returns first `table`: one
row with the verdict, who decided and whether Claude agreed. Show it as it is."""


def _cell(value: object) -> str:
    return "" if value is None else str(value).replace("|", "/").replace("\n", " ")


def _size(value: object) -> str:
    """42.0 shows as 42, 27.5 as 27.5: the tracker's number, without a trailing .0."""
    return f"{value:g}" if isinstance(value, int | float) else _cell(value)


def table(shown: dict, sizes: dict) -> str:
    """The first lines Claude reads from what_changed: a Markdown table, worst first. Only formats what `shown` holds."""
    lines = [
        (
            f"What changed at lenders, quarter ending {shown['from_quarter']} to {shown['to_quarter']}. "
            "Values are lenders' own estimates as % of the amount owed. Show this table as it is."
        ),
        "",
    ]
    parts = [("Changed at the company", shown["changed_at_company"])]
    if shown["changed_by_engine"]:
        parts.append(
            ("Changed by the engine, not the company", shown["changed_by_engine"])
        )
    for title, rows in parts:
        if len(parts) > 1:
            lines += [f"**{title}**", ""]
        if not rows:
            lines += ["Nothing changed.", ""]
            continue
        lines += [
            "| # | Company | Change | What moved | Size ($m) | Verdict | Who decides | Filing |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for i, r in enumerate(rows, start=1):
            verdict = (r["verdict"] or "").replace("_", " ") or (
                f"Claude suggests {r['claude_says'].replace('_', ' ')}"
                if r["claude_says"]
                else ""
            )
            lines.append(
                "| "
                + " | ".join(
                    _cell(c)
                    for c in (
                        i,
                        r["company"],
                        r["change"],
                        r["what"],
                        _size(sizes.get(r["company"])),
                        verdict,
                        r["who_decides"],
                        f"[filing]({r['filing_url']})" if r["filing_url"] else "",
                    )
                )
                + " |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def mark_table(saved: dict) -> str:
    """One row: the verdict just saved, who decided, and how it compares with Claude's."""
    agrees = saved.get("agrees_with_claude")
    compared = (
        "no Claude verdict" if agrees is None else ("agrees" if agrees else "disagrees")
    )
    return (
        "| Alert | Verdict saved | Decided by | Claude had said | Compared with Claude |\n"
        "|---|---|---|---|---|\n"
        f"| {_cell(saved.get('alert_id'))} | {_cell(saved.get('verdict', '').replace('_', ' '))} | person | "
        f"{_cell((saved.get('claude_had_said') or '').replace('_', ' '))} | {compared} |\n"
    )


def _run_for(
    engine,
    rows: list[dict],
    list_id: str,
    as_of: str,
    source: str,
    owner: str,
    folder: Path,
) -> dict:
    """The run for one quarter, saved once: the same list, quarter and data give the same run id."""
    lh = runs.list_hash([r["name"] for r in rows])
    # The owner is part of the id: each person's run uses their own saved answers, so runs are never shared.
    who = hashlib.sha256(owner.encode()).hexdigest()[:6]
    run_id = f"{list_id}-{as_of}-{lh[:8]}-{str(engine.data_version)[:8]}-{who}"
    path = folder / f"{run_id}.json"
    if path.exists():
        return runs.load_run(path)
    result = assist.check_list(
        engine,
        rows,
        PROFILE,
        as_of=as_of,
        owner=owner,
        source=source,
        record_shown=False,  # what_changed records the alerts it shows, not both quarters
    )
    run = runs.make_run(result, list_id, run_id=run_id)
    runs.save_run(run, folder)
    return run


def find_alert(alert_id: str, folder: Path) -> tuple[dict, dict] | None:
    """The alert with this id and the run it came from, searching consecutive saved runs of every list."""
    by_list: dict[str, list[dict]] = {}
    for run in runs.list_runs(folder):
        by_list.setdefault(run["list_id"], []).append(run)
    for saved in by_list.values():
        saved.sort(key=lambda r: r["as_of"])
        for old, new in itertools.pairwise(saved):
            diff = changes.compare(old, new)
            for c in diff["at_company"] + diff["by_engine"]:
                if c["alert_id"] == alert_id:
                    return c, new
    return None


def register(
    mcp,
    engine: Callable,
    owner: Callable[[], str],
    source: str,
    max_names: int,
    runs_dir: Path | str = runs.RUNS_DIR,
    judge_client: Callable | None = None,
) -> None:
    """Add what_changed and mark_alert. `judge_client()` returns an Anthropic client or None."""
    folder = Path(runs_dir)

    @mcp.tool(name="what_changed", description=WHAT_CHANGED)
    def what_changed(companies: list[dict], list_id: str = "pasted") -> dict:
        if len(companies) > max_names:
            raise ValueError(f"Send {max_names} names or fewer at a time.")
        e, who = engine(), owner()
        latest = e.quarter(None)
        before = e.previous(latest)
        if before is None:
            return {
                "compared": False,
                "why_not": "Only one quarter of lender data is loaded.",
            }
        rows = [{k: c.get(k) for k in ("name", "sector", "sponsor")} for c in companies]
        old = _run_for(e, rows, list_id, before, source, who, folder)
        new = _run_for(e, rows, list_id, latest, source, who, folder)
        found = changes.compare(old, new)
        sizes = {c["name"]: c.get("investment_size_usd_m") for c in companies}
        client = judge_client() if (judge_client and alert_judge.enabled()) else None
        review = alert_review.review(
            found,
            new,
            sizes,
            e.store,
            judge=alert_judge.make_judge(client) if client else None,
            owner=who,
        )
        items = {i["alert_id"]: i for i in review["items"]}

        def show(c: dict) -> dict:
            i = items[c["alert_id"]]
            if i["route"] == "judge" and i["final"]:
                who_decides = "Claude decided" + (
                    ", a person checks it too" if i["person_needed"] else ""
                )
            elif i["final"]:
                who_decides = "a person decided"
            elif i["route"] == "wait":
                who_decides = "waits for a person"
            else:
                who_decides = "needs your verdict"
            return {
                "alert_id": c["alert_id"],
                "company": c["name"],
                "change": c["label"],
                "what": c["what"],
                "filing_url": c["filing_url"],
                "verdict": i["final"],
                "who_decides": who_decides,
                "why": i["why"],
                "claude_says": i["claude_says"],
                "claude_reason": i["claude_reason"],
            }

        log.info(
            "what_changed: %s at company, %s by engine, judge %s",
            found["counts"]["at_company"],
            found["counts"]["by_engine"],
            "on" if client else "off",
        )
        actions.flags_shown(
            e.store,
            who,
            [
                (c["name"], found["to_quarter"], c["flag_after"])
                for c in found["at_company"] + found["by_engine"]
            ],
            source,
        )
        shown = {
            "from_quarter": found["from_quarter"],
            "to_quarter": found["to_quarter"],
            "changed_at_company": [show(c) for c in found["at_company"]],
            "changed_by_engine": [show(c) for c in found["by_engine"]],
        }
        return {
            "table": table(shown, sizes),
            **shown,
            "text": changes.as_text(found),
            "names_added": found["added"],
            "names_removed": found["removed"],
            "review_policy": review["policy_version"],
            "claude_verdicts_final": review["claude_final"],
            "how_to_mark": 'Say "mark alert <id> as early warning / wrong company / not stressed".',
        }

    @mcp.tool(name="mark_alert", description=MARK_ALERT)
    def mark_alert(
        alert_id: str,
        verdict: str,
        reason: str = "",
        lender_names: str = "",
        changed_decision: bool | None = None,
    ) -> dict:
        verdict = verdict.strip().lower().replace(" ", "_")
        if verdict not in VERDICTS:
            raise ValueError(f"verdict must be one of: {', '.join(VERDICTS)}")
        hit = find_alert(alert_id, folder)
        if hit is None:
            raise ValueError(
                "No such alert. Run what_changed first, then use an alert_id it returned."
            )
        alert, run = hit
        if lender_names:
            alert = {**alert, "listed_as": lender_names}
        e, who = engine(), owner()
        policy = alert_review.load_policy()
        mark = e.store.save_mark(
            alert_review.mark_from_alert(
                alert, run, verdict, PERSON, reason, policy, who
            )
        )
        events = [
            actions.CONFIRMED if verdict == "early_warning" else actions.DISMISSED
        ]
        if changed_decision is not None:
            events.append(
                actions.DECISION_CHANGED
                if changed_decision
                else actions.DECISION_UNCHANGED
            )
        with telemetry.run(f"{source}_answer", judge_on=False):
            for event in events:
                actions.on_flag(e.store, who, alert["name"], run["as_of"], event)
        judged = [
            m for m in e.store.marks(who, alert_id=alert_id) if m.decided_by != PERSON
        ]
        # No alert id here: it is made from the company name (specs/instrumentation-state.json).
        log.info("mark_alert: one alert marked by a person")
        saved = {
            "saved": True,
            "alert_id": alert_id,
            "company": alert["name"],
            "verdict": mark.verdict,
            "claude_had_said": judged[0].verdict if judged else None,
            "agrees_with_claude": (judged[0].verdict == mark.verdict)
            if judged
            else None,
            "golden_set": "A wrong-company mark becomes a test once exported with eval.person_labels."
            if verdict == "wrong_company"
            else None,
        }
        return {"table": mark_table(saved), **saved}


def judge_client_from_env() -> Callable[[], object]:
    """The judge client, only when LW_ALERT_JUDGE=1 and a key is configured."""

    def get():
        if os.environ.get(alert_judge.ON) != "1":
            return None
        from erm.api import default_client

        return default_client()

    return get
