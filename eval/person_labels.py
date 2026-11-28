"""Golden-set pairs labelled by a person, from "false alarm, wrong company" marks on alerts.

Every label in data/eval/answer_key.csv is Claude's. This file holds the first labels from people, kept apart so
the two are never mixed up. Each row says: this listed company is NOT this lender name. A person decided it on an
alert, and the engine must not link the two again on its own.

Two commands:
- export: copy a person's "wrong company" marks from the saved answers into data/eval/person_labels.csv. It only
  appends rows. The file change goes into a pull request, so a person reviews every new label. The marking tool
  never writes here.
- check (run by `make evals`): for each row, ask the engine with no person answers whether it still links the pair.
  A link is a real finding: the same mistake would reach an analyst again. It is reported, never removed to pass.

Usage:
  uv run python -m eval.person_labels export [--store data/decisions.sqlite] [--owner local]
  uv run python -m eval.person_labels check [--public]
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from erm.store import PERSON, Store
from erm.textparse import core

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "data" / "eval" / "person_labels.csv"
FIELDS = [
    "name",
    "lender_name",
    "label",
    "basis",
    "alert_id",
    "as_of",
    "filing_url",
    "decided_at",
]
# An owner nobody uses: the engine answers with rules and shared automated answers only, never a person's.
NOBODY = "person-labels-eval"


def read(path: Path | str = LABELS) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def export(store: Store, owner: str, path: Path | str = LABELS) -> int:
    """Append every new person "wrong company" mark as a no_match label. Returns how many rows were added."""
    path = Path(path)
    have = {(r["alert_id"], core(r["lender_name"])) for r in read(path)}
    new = []
    for m in store.marks(owner):
        if m.decided_by != PERSON or m.verdict != "wrong_company" or not m.listed_as:
            continue
        for lender_name in (n.strip() for n in m.listed_as.split(";")):
            if lender_name and (m.alert_id, core(lender_name)) not in have:
                have.add((m.alert_id, core(lender_name)))
                new.append(
                    {
                        "name": m.name,
                        "lender_name": lender_name,
                        "label": "no_match",
                        "basis": PERSON,
                        "alert_id": m.alert_id,
                        "as_of": m.as_of,
                        "filing_url": m.filing_url,
                        "decided_at": m.decided_at,
                    }
                )
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if write_header:
            w.writeheader()
        w.writerows(new)
    return len(new)


def still_linked(engine, labels: list[dict]) -> list[dict]:
    """Labels the engine would still link on its own: each one is a matching mistake that can come back."""
    found = []
    for row in labels:
        res = engine.resolve_entity(
            row["name"], as_of=row["as_of"] or None, owner=NOBODY
        )
        for cand in res.candidates:
            if cand.verdict == "match" and core(cand.borrower) == core(
                row["lender_name"]
            ):
                found.append({**row, "decided_by": cand.decided_by})
    return found


def check(engine_factory, path: Path | str = LABELS) -> tuple[int, list[dict]]:
    """How many person labels there are, and which ones the engine still gets wrong. No engine is built for none."""
    labels = read(path)
    if not labels:
        return 0, []
    return len(labels), still_linked(engine_factory(), labels)


def report(n: int, wrong: list[dict]) -> str:
    """Counts and alert ids only: no company names in output that may reach logs."""
    if n == 0:
        return "person labels  0 (none yet)"
    lines = [f"person labels  {n}, still linked by the engine: {len(wrong)}"]
    lines += [
        f"  still linked: alert {w['alert_id']} (decided by {w['decided_by']})"
        for w in wrong
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--store", default=str(ROOT / "data" / "decisions.sqlite"))
    e.add_argument("--owner", default="local")
    c = sub.add_parser("check")
    c.add_argument(
        "--public", action="store_true", help="use the public sample in data/public/"
    )
    a = ap.parse_args(argv)
    if a.cmd == "export":
        added = export(Store(a.store), a.owner)
        print(
            f"Added {added} person label(s) to {LABELS.relative_to(ROOT)}. Review them in a pull request."
        )
        return
    from erm import runs

    n, wrong = check(runs.public_engine if a.public else runs.full_engine)
    print(report(n, wrong))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
