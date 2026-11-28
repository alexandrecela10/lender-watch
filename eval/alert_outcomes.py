"""What happened after each verdict: the outcome set that tests the flag rule and Claude's verdicts.

A verdict is a call made at one quarter. The next quarter's lender marks show whether it held:
- fell_further: the company's flag went up, or its size-weighted value fell DROP_POINTS or more.
- recovered: the flag cleared, or the value rose DROP_POINTS or more.
- held: neither.
- not_yet: no later quarter of the same list has been checked.

Example: an "early warning" on a company at 86% that is at 78% a quarter later counts as fell_further, so the
warning was borne out. Had it gone back to 95%, it would count as recovered, and the flag may have fired too early.

Computed from saved marks and saved runs, nothing stored apart: a firm's marks never leave its own store.
"""

from __future__ import annotations

from pathlib import Path

from erm import runs as runs_mod
from erm.changes import LEVEL, _key
from erm.signals import DROP_POINTS
from erm.store import Store


def outcome(before: dict, after: dict | None) -> str:
    """Compare one company's row at the verdict's quarter with its row a quarter or more later."""
    if after is None:
        return "not_yet"
    lb, la = LEVEL.get(before.get("flag"), 0), LEVEL.get(after.get("flag"), 0)
    vb, va = before.get("value_pct"), after.get("value_pct")
    if la > lb or (vb is not None and va is not None and vb - va >= DROP_POINTS):
        return "fell_further"
    if (lb > 0 and la == 0) or (
        vb is not None and va is not None and va - vb >= DROP_POINTS
    ):
        return "recovered"
    return "held"


def _row(run: dict, name: str) -> dict | None:
    return next((r for r in run["rows"] if _key(r["name"]) == _key(name)), None)


def outcomes(
    store: Store, owner: str = "local", runs_dir: Path | str = runs_mod.RUNS_DIR
) -> list[dict]:
    """One row per alert with a final verdict: the verdict, who made it, and what happened next."""
    by_list: dict[str, list[dict]] = {}
    out = []
    finals = {}
    for m in store.marks(owner):
        finals[m.alert_id] = store.final_mark(m.alert_id, owner)
    for m in finals.values():
        runs = by_list.setdefault(m.list_id, runs_mod.list_runs(runs_dir, m.list_id))
        at = next((r for r in runs if r["run_id"] == m.run_id), None)
        later = [r for r in runs if r["as_of"] > m.as_of]
        before = _row(at, m.name) if at else None
        after = _row(later[-1], m.name) if later else None
        out.append(
            {
                "alert_id": m.alert_id,
                "as_of": m.as_of,
                "verdict": m.verdict,
                "decided_by": m.decided_by,
                "outcome": outcome(before, after) if before else "not_yet",
                "checked_at": later[-1]["as_of"] if later else None,
            }
        )
    return out


def borne_out(row: dict) -> bool | None:
    """Did the next quarter agree with the verdict? None until it is known or for a wrong-company mark."""
    if row["outcome"] == "not_yet" or row["verdict"] == "wrong_company":
        return None
    if row["verdict"] == "early_warning":
        return row["outcome"] == "fell_further"
    return (
        row["outcome"] != "fell_further"
    )  # not_stressed: borne out unless it fell further
