"""The email digest of what changed: only the changes, each with its filing link and how to mark it.

Written to data/outbox/ as a .eml file by default. Real sending happens only when asked (`send=True`) and every
SMTP setting is in .env. Any mail provider that offers SMTP works; none is chosen yet. Sending goes to one address
only, so a digest with company names can't fan out to a list by mistake.

.env settings (names only, values stay in .env):
    DIGEST_SMTP_HOST, DIGEST_SMTP_PORT (default 587, STARTTLS), DIGEST_SMTP_USER, DIGEST_SMTP_PASSWORD,
    DIGEST_FROM, DIGEST_TO (one address)
"""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTBOX = ROOT / "data/outbox"
SMTP_SETTINGS = (
    "DIGEST_SMTP_HOST",
    "DIGEST_SMTP_USER",
    "DIGEST_SMTP_PASSWORD",
    "DIGEST_FROM",
    "DIGEST_TO",
)
MARKS = (
    "early warning",
    "false alarm, wrong company",
    "false alarm, not stressed",
)
HOW_TO_MARK = (
    'How to mark an alert: in Claude, say "mark alert <id> as" one of: '
    + "; ".join(f'"{m}"' for m in MARKS)
    + ". Nothing is marked until you say so."
)
FOOTER = (
    "Values are lenders' own estimates of what the loans are worth, as % of the amount owed, not market prices. "
    "Bigger loans count more. Banks don't publish their loans, so a company can be under stress and not show here. "
    "This is a record of what filings say, not advice."
)

log = logging.getLogger("erm.digest")


def has_changes(changes: dict) -> bool:
    return bool(
        changes["at_company"]
        or changes["by_engine"]
        or changes["added"]
        or changes["removed"]
    )


VERDICT_WORDS = {
    "early_warning": "early warning",
    "wrong_company": "false alarm, wrong company",
    "not_stressed": "false alarm, not stressed",
    "unsure": "can't tell",
}


def _verdict_line(item: dict | None) -> str | None:
    """Who gives the verdict on this alert, from erm.alert_review. None when no review ran."""
    if item is None:
        return None
    said = VERDICT_WORDS.get(item.get("claude_says") or "", None)
    if item["route"] == "judge" and item["final"]:
        line = f"  Verdict: {VERDICT_WORDS[item['final']]}, by Claude under the review policy."
        if item.get("claude_reason"):
            line += f" Reason: {item['claude_reason']}"
        if item["person_needed"]:
            line += " Please check it too."
        return line
    if item["final"]:
        return f"  Verdict: {VERDICT_WORDS[item['final']]}, by a person."
    if item["route"] == "wait":
        return f"  Waits for a person: {item['why']}"
    line = f"  Needs your verdict: {item['why']}"
    if said:
        line += f" Claude suggests: {said}."
    return line


def _alert_lines(c: dict, item: dict | None = None) -> list[str]:
    lines = [f"[{c['alert_id']}] {c['name']}: {c['label']}. {c['what']}"]
    verdict = _verdict_line(item)
    if verdict:
        lines.append(verdict)
    if c.get("what_it_shows"):
        lines.append(f"  What lenders show: {c['what_it_shows']}")
    for reason in c["engine_reasons"]:
        lines.append(f"  Why this is the engine, not the company: {reason}")
    if c.get("to_confirm"):
        lines.append(
            f"  {c['to_confirm']} possible lender name(s) still wait for your yes or no."
        )
    lines.append(f"  Filing: {c['filing_url']}")
    return lines


def subject(changes: dict) -> str:
    n = changes["counts"]["at_company"] + changes["counts"]["by_engine"]
    span = f"{changes['from_quarter']} to {changes['to_quarter']}"
    if not changes["compared"]:
        return f"Lender Watch: list {changes['list_id']} changed, names only ({span})"
    return f"Lender Watch: {n} change{'s' if n != 1 else ''} on list {changes['list_id']} ({span})"


def body(changes: dict, review: dict | None = None) -> str:
    """Decision first: how many alerts need a verdict, then each alert with its link and id.

    With `review` (from erm.alert_review.review), each alert says who gives the verdict: Claude under the policy,
    you, or a person once a pending check is done.
    """
    c = changes["counts"]
    items = {i["alert_id"]: i for i in (review or {}).get("items", [])}
    out = []
    if changes["compared"] and review is not None:
        mine = len(review["for_a_person"])
        by_claude = sum(
            1 for i in review["items"] if i["route"] == "judge" and i["final"]
        )
        out.append(
            f"{mine} alert(s) need a person's verdict. Claude settled {by_claude} under the review policy."
        )
    elif changes["compared"]:
        out.append(
            f"{c['at_company']} alert(s) changed at the company and {c['by_engine']} changed by the engine. "
            "Each one needs your verdict."
        )
    else:
        out.append(changes["why_not"])
    out += ["", HOW_TO_MARK]
    if changes["at_company"]:
        out += ["", "Changed at the company:"]
        for item in changes["at_company"]:
            out += _alert_lines(item, items.get(item["alert_id"]))
    if changes["by_engine"]:
        out += [
            "",
            "Changed by the engine, not the company (these wait for a person):",
        ]
        for item in changes["by_engine"]:
            out += _alert_lines(item, items.get(item["alert_id"]))
    if changes["added"]:
        out += ["", f"Names added to the list: {', '.join(changes['added'])}"]
    if changes["removed"]:
        out += ["", f"Names removed from the list: {', '.join(changes['removed'])}"]
    if c.get("left_out_no_filing_link"):
        out += [
            "",
            f"{c['left_out_no_filing_link']} change(s) left out because no filing link was found.",
        ]
    out += [
        "",
        FOOTER,
        f"Runs compared: {changes['old_run']} and {changes['new_run']}.",
    ]
    return "\n".join(out) + "\n"


def build(
    changes: dict,
    review: dict | None = None,
    to_addr: str = "you@localhost",
    from_addr: str = "lender-watch@localhost",
) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject(changes)
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg["Date"] = formatdate(usegmt=True)
    msg["X-Lender-Watch-Run"] = changes["new_run"]
    msg.set_content(body(changes, review), cte="8bit")
    return msg


def write_outbox(msg: EmailMessage, outbox: Path | str = OUTBOX) -> Path:
    """Save the email as <run id>.eml. Nothing leaves the computer."""
    outbox = Path(outbox)
    outbox.mkdir(parents=True, exist_ok=True)
    path = outbox / f"{msg['X-Lender-Watch-Run']}.eml"
    path.write_bytes(bytes(msg))
    log.info("digest written", extra={"run_id": msg["X-Lender-Watch-Run"]})
    return path


def smtp_config(env=os.environ) -> dict | None:
    """The SMTP settings, or None when any is missing. Refuses more than one recipient."""
    if any(not env.get(k) for k in SMTP_SETTINGS):
        return None
    to_addr = env["DIGEST_TO"].strip()
    if any(sep in to_addr for sep in (",", ";", " ")):
        raise ValueError("DIGEST_TO must be one address.")
    return {
        "host": env["DIGEST_SMTP_HOST"],
        "port": int(env.get("DIGEST_SMTP_PORT") or 587),
        "user": env["DIGEST_SMTP_USER"],
        "password": env["DIGEST_SMTP_PASSWORD"],
        "from": env["DIGEST_FROM"],
        "to": to_addr,
    }


def send(msg: EmailMessage, config: dict, smtp=smtplib.SMTP) -> None:
    """Send one digest over SMTP with STARTTLS. `smtp` is replaceable so tests never open a connection."""
    msg.replace_header("To", config["to"])
    msg.replace_header("From", config["from"])
    with smtp(config["host"], config["port"], timeout=30) as server:
        server.starttls()
        server.login(config["user"], config["password"])
        server.send_message(msg)
    log.info("digest sent", extra={"run_id": msg["X-Lender-Watch-Run"]})
