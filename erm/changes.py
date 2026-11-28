"""What changed between two runs of the same list. Code decides, not a model, so the same two runs always give the
same changes.

Kinds of change, per company:
- newly_flagged ("Flag raised"): the flag went up (Not flagged to Worth a look, or either to Flagged).
- worse: same flag, Worth a look or Flagged, and the size-weighted value fell by DROP_POINTS or more.
- eased: the flag went down but is not cleared (Flagged to Worth a look).
- cleared: the flag went down to Not flagged.
- new_lender_data: no lender loans last run, loans now.
- lender_data_gone: lender loans last run, none now.
Every change carries a filing link. A change that would have none is not reported, and is counted instead.

Changed by the engine vs at the company. A change is "changed by the engine" when:
- the flag rule changed (`rule_version` differs), or
- the same quarter was read from different data (`as_of` equal, `data_version` differs), or
- the company was linked to a lender name it was not linked to last run (a matching change, not a company change).
A new quarter always comes with new data, so `data_version` moving with `as_of` is expected and is not, on its own,
an engine change.

Two runs on different lists (`list_hash` differs) are not compared. Only names added and removed are reported.
"""

from __future__ import annotations

import hashlib

from erm.api import FLAG_LABELS
from erm.signals import DROP_POINTS

LEVEL = {
    FLAG_LABELS["none"]: 0,
    FLAG_LABELS["worth_a_look"]: 1,
    FLAG_LABELS["flagged"]: 2,
}
KIND_WORDS = {
    "newly_flagged": "Flag raised",
    "worse": "Worse",
    "eased": "Eased",
    "cleared": "Cleared",
    "new_lender_data": "New lender data",
    "lender_data_gone": "Lender data gone",
}
ORDER = list(KIND_WORDS)
DIFFERENT_LISTS = (
    "These runs checked different lists, so only names added and removed are reported. "
    "Check the same list twice to see what changed at each company."
)


def _key(name: str) -> str:
    return " ".join(str(name).split()).casefold()


def _pct(v) -> str:
    return "no value" if v is None else f"{v:.1f}%"


def _linked(row: dict) -> set[str]:
    return {c["listed_as"] for c in row.get("linked_because", [])}


def _links(row: dict) -> list[dict]:
    """Every loan's lender, filing link and filing row. Loans without both a link and a row are left out."""
    return [
        {
            "lender": loan.get("lender"),
            "filing_url": loan["filing_url"],
            "filing_row": loan["filing_row"],
        }
        for loan in row.get("loans", [])
        if loan.get("filing_url") and loan.get("filing_row")
    ]


def alert_id(list_hash: str, as_of: str, name: str, kind: str) -> str:
    """Stable id for one alert: the same list, quarter, company and kind always give the same id."""
    raw = "|".join((list_hash, as_of, _key(name), kind))
    return hashlib.sha256(raw.encode()).hexdigest()[:10]


def _kind(old: dict, new: dict) -> tuple[str, str] | None:
    """The kind of change for one company and a one-line description, or None when nothing changed."""
    had, has = bool(old.get("loans")), bool(new.get("loans"))
    if not had and has:
        return (
            "new_lender_data",
            f"Lender loans found for the first time: {new['flag']}, {_pct(new['value_pct'])} of amount owed.",
        )
    if had and not has:
        return (
            "lender_data_gone",
            f"No lender loans this run. Last run: {old['flag']}, {_pct(old['value_pct'])}.",
        )
    if not has:
        return None
    before, after = LEVEL.get(old["flag"], 0), LEVEL.get(new["flag"], 0)
    move = f"{old['flag']} to {new['flag']}, {_pct(old['value_pct'])} to {_pct(new['value_pct'])} of amount owed."
    if after > before:
        return "newly_flagged", move
    if after < before:
        return ("cleared" if after == 0 else "eased"), move
    if (
        after > 0
        and old["value_pct"] is not None
        and new["value_pct"] is not None
        and old["value_pct"] - new["value_pct"] >= DROP_POINTS
    ):
        return "worse", f"Still {new['flag']}, {move.split(', ', 1)[1]}"
    return None


def _engine_reasons(old_run: dict, new_run: dict) -> list[str]:
    reasons = []
    if old_run["rule_version"] != new_run["rule_version"]:
        reasons.append(
            f"The flag rule changed ({old_run['rule_version']} to {new_run['rule_version']})."
        )
    if (
        old_run["as_of"] == new_run["as_of"]
        and old_run["data_version"] != new_run["data_version"]
    ):
        reasons.append(
            f"The same quarter ({new_run['as_of']}) was read from different lender data."
        )
    return reasons


def compare(old_run: dict, new_run: dict) -> dict:
    """Only what changed from `old_run` to `new_run`, split into changed at the company and changed by the engine."""
    old_rows = {_key(r["name"]): r for r in old_run["rows"]}
    new_rows = {_key(r["name"]): r for r in new_run["rows"]}
    base = {
        "old_run": old_run["run_id"],
        "new_run": new_run["run_id"],
        "list_id": new_run["list_id"],
        "from_quarter": old_run["as_of"],
        "to_quarter": new_run["as_of"],
        "added": sorted(
            (new_rows[k]["name"] for k in new_rows.keys() - old_rows.keys()),
            key=str.casefold,
        ),
        "removed": sorted(
            (old_rows[k]["name"] for k in old_rows.keys() - new_rows.keys()),
            key=str.casefold,
        ),
    }
    if old_run["list_hash"] != new_run["list_hash"]:
        return {
            **base,
            "compared": False,
            "why_not": DIFFERENT_LISTS,
            "at_company": [],
            "by_engine": [],
            "engine_reasons": [],
            "counts": _counts([], [], base, 0),
        }

    run_reasons = _engine_reasons(old_run, new_run)
    at_company, by_engine, unlinked = [], [], 0
    for key, new in new_rows.items():
        old = old_rows[key]
        found = _kind(old, new)
        if found is None:
            continue
        kind, what = found
        links = _links(new) or _links(old)
        if not links:
            unlinked += 1  # never report a change without its source
            continue
        new_names = sorted(_linked(new) - _linked(old))
        reasons = list(run_reasons)
        if new_names and kind != "new_lender_data":
            reasons.append(
                "Linked to a lender name it was not linked to last run: "
                + ", ".join(new_names)
                + "."
            )
        change = {
            "alert_id": alert_id(
                new_run["list_hash"], new_run["as_of"], new["name"], kind
            ),
            "name": new["name"],
            "kind": kind,
            "label": KIND_WORDS[kind],
            "what": what,
            "flag_before": old["flag"],
            "flag_after": new["flag"],
            "value_pct_before": old["value_pct"],
            "value_pct_after": new["value_pct"],
            "what_it_shows": new.get("what_it_shows") or old.get("what_it_shows") or "",
            "listed_as": new["listed_as"] or old["listed_as"],
            "new_links": new_names,
            "filing_url": new.get("filing_url")
            or old.get("filing_url")
            or links[0]["filing_url"],
            "sources": links,
            "to_confirm": len(new.get("to_confirm", [])),
            "changed_by": "engine" if reasons else "company",
            "engine_reasons": reasons,
        }
        (by_engine if reasons else at_company).append(change)

    def order(c):
        return (ORDER.index(c["kind"]), c["name"].casefold())

    at_company.sort(key=order)
    by_engine.sort(key=order)
    return {
        **base,
        "compared": True,
        "why_not": None,
        "at_company": at_company,
        "by_engine": by_engine,
        "engine_reasons": run_reasons,
        "counts": _counts(at_company, by_engine, base, unlinked),
    }


def _counts(at_company: list, by_engine: list, base: dict, unlinked: int) -> dict:
    return {
        "at_company": len(at_company),
        "by_engine": len(by_engine),
        "added": len(base["added"]),
        "removed": len(base["removed"]),
        "left_out_no_filing_link": unlinked,
        **{
            kind: sum(c["kind"] == kind for c in at_company + by_engine)
            for kind in ORDER
        },
    }


def as_text(changes: dict) -> str:
    """The changes as short plain lines, worst first, each with its filing link. No change, no line."""
    lines = [f"What changed, {changes['from_quarter']} to {changes['to_quarter']}:"]
    if not changes["compared"]:
        lines.append(changes["why_not"])
    for title, items in (
        ("Changed at the company", changes["at_company"]),
        ("Changed by the engine, not the company", changes["by_engine"]),
    ):
        if items:
            lines.append(f"\n{title}:")
            for c in items:
                lines.append(
                    f"- [{c['alert_id']}] {c['name']}: {c['label']}. {c['what']}"
                )
                for reason in c["engine_reasons"]:
                    lines.append(f"  Why the engine: {reason}")
                lines.append(f"  Filing: {c['filing_url']}")
    for title, names in (
        ("Names added", changes["added"]),
        ("Names removed", changes["removed"]),
    ):
        if names:
            lines.append(f"\n{title}: {', '.join(names)}")
    if len(lines) == 1:
        lines.append("Nothing changed.")
    return "\n".join(lines)
