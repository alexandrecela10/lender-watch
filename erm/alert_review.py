"""Who gives the verdict on each alert, under the written review policy in evals/alert_review.yaml.

Three routes, decided by code, never by a model:
- wait: the alert waits for a person and nobody marks it yet. The engine changed (new rule or data, or a newly
  linked lender name), a name still waits for a person's yes or no, or the alert has no filing link.
- person: a person gives the verdict. Large investments, unknown sizes, and every alert while Claude is suspended.
  Claude may add a suggestion, which is never final.
- judge: Claude's verdict is final unless a person overrides it. Small investments only.

A judge verdict is also sent to a person when it falls in the random sample or says "early warning". The
disagreement in that checked set decides whether Claude keeps its final say.

Example: a $3m position flagged because its lender marks fell is routed to the judge. Claude says "wrong
company". If that alert is in the sample, a person sees it too. Had the position been $40m, a person would decide.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml

from erm.store import JUDGE, PERSON, Mark, Store

POLICY = Path(__file__).resolve().parent.parent / "evals" / "alert_review.yaml"
WAIT, TO_PERSON, TO_JUDGE = "wait", "person", "judge"

log = logging.getLogger("erm.alert_review")


@dataclass(frozen=True)
class Policy:
    large_investment_usd_m: float
    sample_one_in: int
    always_check: tuple[str, ...]
    max_disagreement_share: float
    min_checked_for_limit: int
    version: str


def load_policy(path: Path | str = POLICY) -> Policy:
    raw = Path(path).read_bytes()
    p = yaml.safe_load(raw)
    if int(p["sample_one_in"]) < 1:
        raise ValueError("sample_one_in must be 1 or more")
    return Policy(
        large_investment_usd_m=float(p["large_investment_usd_m"]),
        sample_one_in=int(p["sample_one_in"]),
        always_check=tuple(p.get("always_check", [])),
        max_disagreement_share=float(p["max_disagreement_share"]),
        min_checked_for_limit=int(p["min_checked_for_limit"]),
        version=hashlib.sha256(raw).hexdigest()[:8],
    )


def in_sample(alert_id: str, policy: Policy) -> bool:
    """Random but repeatable: the same alert is always in or out of the sample under the same policy."""
    digest = hashlib.sha256(f"{policy.version}|{alert_id}".encode()).hexdigest()
    return int(digest[:8], 16) % policy.sample_one_in == 0


def disagreement(marks: list[Mark]) -> dict:
    """How often a person disagreed with Claude, over alerts that have both a judge and a person mark."""
    by_alert: dict[str, dict[str, str]] = {}
    for m in marks:
        by_alert.setdefault(m.alert_id, {})[m.decided_by] = m.verdict
    both = [v for v in by_alert.values() if JUDGE in v and PERSON in v]
    disagreed = sum(v[JUDGE] != v[PERSON] for v in both)
    return {
        "checked": len(both),
        "disagreed": disagreed,
        "share": disagreed / len(both) if both else None,
    }


def suspended(policy: Policy, marks: list[Mark]) -> bool:
    """True when people disagree with Claude too often for its verdicts to stay final."""
    d = disagreement(marks)
    return (
        d["checked"] >= policy.min_checked_for_limit
        and d["share"] > policy.max_disagreement_share
    )


def route(
    alert: dict,
    size_usd_m: float | None,
    policy: Policy,
    judge_allowed: bool,
    why_not_judge: str = "Small investment, but Claude's verdicts are not final now.",
) -> tuple[str, str]:
    """The route for one alert from erm/changes.py, and the reason in plain words."""
    if alert.get("changed_by") == "engine":
        return WAIT, "The engine changed, not the company. A person checks it first."
    if alert.get("to_confirm"):
        return WAIT, "A possible lender name still waits for a person's yes or no."
    if not alert.get("filing_url"):
        return WAIT, "No filing link, so nobody can check it."
    if size_usd_m is None:
        return TO_PERSON, "Investment size unknown, so a person decides."
    if size_usd_m >= policy.large_investment_usd_m:
        return TO_PERSON, "Large investment, so a person decides."
    if not judge_allowed:
        return TO_PERSON, why_not_judge
    return (
        TO_JUDGE,
        "Small investment, so Claude's verdict is final unless a person overrides.",
    )


def needs_person_check(alert_id: str, verdict: str, policy: Policy) -> bool:
    return verdict in policy.always_check or in_sample(alert_id, policy)


def mark_from_alert(
    alert: dict,
    run: dict,
    verdict: str,
    decided_by: str,
    reason: str,
    policy: Policy,
    owner: str,
) -> Mark:
    """A Mark for one alert, carrying the alert's filing link and the run it came from."""
    return Mark(
        alert_id=alert["alert_id"],
        owner=owner,
        verdict=verdict,
        decided_by=decided_by,
        reason=reason,
        policy_version=policy.version,
        run_id=run["run_id"],
        list_id=run["list_id"],
        as_of=run["as_of"],
        name=alert["name"],
        kind=alert["kind"],
        listed_as=alert.get("listed_as") or "",
        filing_url=alert["filing_url"],
        decided_at="",
    )


def review(
    changes: dict,
    run: dict,
    sizes: dict[str, float | None],
    store: Store,
    policy: Policy | None = None,
    judge: Callable[[dict, dict | None], tuple[str, str]] | None = None,
    owner: str = "local",
) -> dict:
    """Route every alert, let Claude judge the small ones, and list what each person must look at.

    `judge(alert, row)` returns (verdict, reason), where verdict is one of the three marks or "unsure". Without a
    judge, every alert that is not waiting goes to a person. `sizes` maps a company name to its investment size.
    Returns the queue for a person and counts. Logs carry counts only, never company names.
    """
    policy = policy or load_policy()
    off = suspended(policy, store.marks(owner))
    allowed = judge is not None and not off
    why_not = (
        "Small investment, but people disagreed with Claude too often, so a person decides for now."
        if off
        else "Small investment, but Claude as judge is off, so a person decides."
    )
    rows = {r["name"]: r for r in run["rows"]}
    items, counts = [], {WAIT: 0, TO_PERSON: 0, TO_JUDGE: 0, "check": 0, "unsure": 0}
    for alert in changes["at_company"] + changes["by_engine"]:
        where, why = route(alert, sizes.get(alert["name"]), policy, allowed, why_not)
        counts[where] += 1
        item = {
            "alert_id": alert["alert_id"],
            "name": alert["name"],
            "label": alert["label"],
            "filing_url": alert["filing_url"],
            "route": where,
            "why": why,
            "claude_says": None,
            "claude_reason": None,
            "final": None,
            "person_needed": where != TO_JUDGE,
        }
        done = store.final_mark(alert["alert_id"], owner)
        if done and done.decided_by == PERSON:
            item.update(
                final=done.verdict,
                person_needed=False,
                why="A person already gave the verdict.",
            )
        elif where == TO_PERSON and judge is not None:
            # Large or unknown size: Claude may suggest, never decide. The suggestion is not saved.
            verdict, reason = judge(alert, rows.get(alert["name"]))
            item.update(claude_says=verdict, claude_reason=reason)
        elif where == TO_JUDGE:
            if done:  # Claude already judged this alert under this owner: reuse it, don't pay twice
                verdict, reason = done.verdict, done.reason
            else:
                verdict, reason = judge(alert, rows.get(alert["name"]))
            item.update(claude_says=verdict, claude_reason=reason)
            if verdict == "unsure":
                counts["unsure"] += 1
                item.update(
                    person_needed=True,
                    why="Claude could not decide, so a person decides.",
                )
            else:
                if not done:
                    store.save_mark(
                        mark_from_alert(
                            alert, run, verdict, JUDGE, reason, policy, owner
                        )
                    )
                item["final"] = verdict
                if needs_person_check(alert["alert_id"], verdict, policy):
                    counts["check"] += 1
                    item.update(
                        person_needed=True,
                        why="Claude decided. A person checks this one too, under the review policy.",
                    )
        items.append(item)
    log.info(
        "alert review: %s alerts, %s wait, %s to a person, %s to Claude, %s checked, %s unsure, policy %s",
        len(items),
        counts[WAIT],
        counts[TO_PERSON],
        counts[TO_JUDGE],
        counts["check"],
        counts["unsure"],
        policy.version,
    )
    return {
        "policy_version": policy.version,
        "claude_final": allowed,
        "items": items,
        "counts": counts,
        "for_a_person": [i for i in items if i["person_needed"]],
    }
