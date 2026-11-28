"""Quarterly report on alerts and verdicts: is the loop learning, and can Claude's verdicts stay final?

Per quarter: alerts raised, how many have a verdict and from whom, early warnings and false alarms by cause, how
often a person disagreed with Claude in the checked sample, and what happened a quarter later. Counts only, no
company names, so it can be pasted or logged.

Usage: uv run python -m eval.alert_report [--owner local] [--store data/decisions.sqlite] [--runs data/runs]
"""

from __future__ import annotations

import argparse
import itertools
from collections import Counter
from pathlib import Path

from erm import alert_review, changes, runs as runs_mod
from erm.store import JUDGE, PERSON, Store
from eval import alert_outcomes, person_labels

ROOT = Path(__file__).resolve().parent.parent


def alerts_by_quarter(runs_dir: Path | str) -> dict[str, set[str]]:
    """Alert ids raised in each quarter, from consecutive runs of each list."""
    found: dict[str, set[str]] = {}
    by_list: dict[str, list[dict]] = {}
    for run in runs_mod.list_runs(runs_dir):
        by_list.setdefault(run["list_id"], []).append(run)
    for runs in by_list.values():
        for old, new in itertools.pairwise(runs):
            diff = changes.compare(old, new)
            for c in diff["at_company"] + diff["by_engine"]:
                found.setdefault(new["as_of"], set()).add(c["alert_id"])
    return found


def build(store: Store, owner: str, runs_dir: Path | str, policy=None) -> dict:
    policy = policy or alert_review.load_policy()
    marks = store.marks(owner)
    raised = alerts_by_quarter(runs_dir)
    finals = {m.alert_id: store.final_mark(m.alert_id, owner) for m in marks}
    quarters = sorted(set(raised) | {m.as_of for m in finals.values()})
    outs = alert_outcomes.outcomes(store, owner, runs_dir)
    per_q = []
    for q in quarters:
        f = [m for m in finals.values() if m.as_of == q]
        verdicts = Counter(m.verdict for m in f)
        o = [r for r in outs if r["as_of"] == q]
        per_q.append(
            {
                "quarter": q,
                "alerts": len(raised.get(q, set()) | {m.alert_id for m in f}),
                "with_verdict": len(f),
                "by_person": sum(m.decided_by == PERSON for m in f),
                "by_claude": sum(m.decided_by == JUDGE for m in f),
                "early_warning": verdicts["early_warning"],
                "false_alarm_wrong_company": verdicts["wrong_company"],
                "false_alarm_not_stressed": verdicts["not_stressed"],
                "outcome_known": sum(r["outcome"] != "not_yet" for r in o),
                "borne_out_person": _rate(o, PERSON),
                "borne_out_claude": _rate(o, JUDGE),
            }
        )
    d = alert_review.disagreement(marks)
    n_labels = len(person_labels.read())
    return {
        "policy_version": policy.version,
        "quarters": per_q,
        "checked": d["checked"],
        "disagreed": d["disagreed"],
        "disagreement_share": d["share"],
        "limit": policy.max_disagreement_share,
        "claude_final": not alert_review.suspended(policy, marks),
        "person_labels": n_labels,
    }


def _rate(rows: list[dict], decided_by: str) -> tuple[int, int]:
    """(borne out, known) for one decider."""
    judged = [
        alert_outcomes.borne_out(r) for r in rows if r["decided_by"] == decided_by
    ]
    known = [b for b in judged if b is not None]
    return sum(known), len(known)


def as_text(report: dict) -> str:
    out = []
    share = report["disagreement_share"]
    if report["checked"] == 0:
        out.append(
            "Claude's verdicts: not checked by a person yet, so trust in them is unmeasured."
        )
    else:
        verdict = (
            "stay final"
            if report["claude_final"]
            else "are suspended: every alert goes to a person"
        )
        out.append(
            f"Claude's verdicts {verdict}. A person disagreed on {report['disagreed']} of "
            f"{report['checked']} checked ({share:.0%}; limit {report['limit']:.0%})."
        )
    out.append(f"Person labels in the golden set: {report['person_labels']}.")
    out.append(f"Review policy version: {report['policy_version']}.")
    if not report["quarters"]:
        out.append("No alerts yet.")
    for q in report["quarters"]:
        bp, kp = q["borne_out_person"]
        bc, kc = q["borne_out_claude"]
        quarter = (
            f"Quarter {q['quarter']}: {q['alerts']} alert(s), {q['with_verdict']} with a verdict "
            f"({q['by_person']} by a person, {q['by_claude']} by Claude)."
        )
        causes = (
            f"  Early warnings {q['early_warning']}; false alarms: wrong company "
            f"{q['false_alarm_wrong_company']}, not stressed {q['false_alarm_not_stressed']}."
        )
        later = (
            f"  A quarter later: outcome known for {q['outcome_known']}; borne out "
            f"{bp} of {kp} by a person, {bc} of {kc} by Claude."
        )
        out += ["", quarter, causes, later]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--owner", default="local")
    ap.add_argument("--store", default=str(ROOT / "data" / "decisions.sqlite"))
    ap.add_argument("--runs", default=str(runs_mod.RUNS_DIR))
    a = ap.parse_args(argv)
    print(as_text(build(Store(a.store), a.owner, a.runs)))


if __name__ == "__main__":
    main()
