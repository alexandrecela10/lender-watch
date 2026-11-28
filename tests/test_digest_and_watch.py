"""The scheduled run and the email digest. No engine, no network: `check` replays the fixture runs, and the SMTP
client is a fake that records what it would have sent."""

import copy
import datetime as dt
import email
from pathlib import Path
from typing import ClassVar

import pytest

from erm import changes, digest, runs, watch

FIXTURES = Path(__file__).parent / "fixtures/runs"
RUN_FIELDS = set(runs.RUN_FIELDS)


def _result(quarter, data_version):
    """A fixture run's check result, stamped with the data version the engine would report."""
    run = runs.load_run(FIXTURES / f"fixture-2026q{quarter}.json")
    return {
        **{k: v for k, v in run.items() if k not in RUN_FIELDS},
        "data_version": data_version,
    }


@pytest.fixture
def q1q2():
    return tuple(runs.load_run(FIXTURES / f"fixture-2026q{i}.json") for i in (1, 2))


class FakeSMTP:
    sent: ClassVar[list] = []

    def __init__(self, host, port, timeout):
        self.calls = [("connect", host, port)]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


ENV = {
    "DIGEST_SMTP_HOST": "smtp.example.test",
    "DIGEST_SMTP_USER": "u",
    "DIGEST_SMTP_PASSWORD": "p",
    "DIGEST_FROM": "watch@example.test",
    "DIGEST_TO": "me@example.test",
}


def _pass(tmp_path, quarter, data_version, **kw):
    rows = runs.read_list(
        Path(__file__).resolve().parents[1] / "data/demo/sample_list.csv"
    )
    return watch.run_after_refresh(
        lambda _rows: _result(quarter, data_version),
        rows,
        "demo",
        data_version=data_version,
        rule_version="flag-v1",
        runs_dir=tmp_path / "runs",
        outbox=tmp_path / "outbox",
        now=dt.datetime(2026, 7, quarter, tzinfo=dt.UTC),
        **kw,
    )


# --- digest -------------------------------------------------------------------------------------------


def test_the_digest_lists_only_the_changes_with_link_id_and_how_to_mark(q1q2):
    found = changes.compare(*q1q2)
    text = digest.body(found)
    assert text.startswith(
        "3 alert(s) changed at the company and 0 changed by the engine."
    )
    for c in found["at_company"]:
        assert f"[{c['alert_id']}] {c['name']}" in text
        assert c["filing_url"] in text
    assert "Foundation" not in text and "Apex Group" not in text
    assert 'mark alert <id> as" one of: "early warning"' in text
    assert "not advice" in text
    assert (
        digest.subject(found)
        == "Lender Watch: 3 changes on list demo (2026-03-31 to 2026-06-30)"
    )


def test_engine_changes_are_listed_apart_and_wait_for_a_person(q1q2):
    old, new = q1q2
    new = copy.deepcopy(new)
    new["rule_version"] = "flag-v2"
    text = digest.body(changes.compare(old, new))
    assert "Changed at the company" not in text
    assert "Changed by the engine, not the company (these wait for a person):" in text
    assert "flag-v1 to flag-v2" in text


def test_the_digest_is_written_to_the_outbox_as_an_email(tmp_path, q1q2):
    path = digest.write_outbox(digest.build(changes.compare(*q1q2)), tmp_path)
    assert path == tmp_path / "fixture-2026q2.eml"
    msg = email.message_from_bytes(path.read_bytes())
    assert msg["Subject"].startswith("Lender Watch: 3 changes")
    assert "sec.gov" in msg.get_payload()


def test_sending_needs_every_setting_and_exactly_one_recipient():
    assert digest.smtp_config({}) is None
    assert digest.smtp_config({**ENV, "DIGEST_SMTP_PASSWORD": ""}) is None
    assert digest.smtp_config(ENV)["port"] == 587
    with pytest.raises(ValueError, match="one address"):
        digest.smtp_config({**ENV, "DIGEST_TO": "a@x.test, b@x.test"})


# --- scheduled run ------------------------------------------------------------------------------------


def test_the_first_run_is_saved_with_nothing_to_compare(tmp_path):
    out = _pass(tmp_path, 1, "v1")
    assert out["status"] == "ran" and out["why"] == "first run for this list"
    assert out["changes"] is None and out["digest_path"] is None
    assert len(runs.list_runs(tmp_path / "runs", "demo")) == 1


def test_without_new_data_it_does_nothing(tmp_path):
    _pass(tmp_path, 1, "v1")
    out = _pass(tmp_path, 2, "v1")
    assert out["status"] == "no_new_data"
    assert len(runs.list_runs(tmp_path / "runs")) == 1
    assert not (tmp_path / "outbox").exists()


def test_after_a_refresh_it_runs_and_writes_a_digest_but_sends_nothing(tmp_path):
    FakeSMTP.sent = []
    _pass(tmp_path, 1, "v1")
    out = _pass(tmp_path, 2, "v2", env=ENV, smtp=FakeSMTP)
    assert out["why"] == "new lender data"
    assert out["changes"]["at_company"] == 3
    assert Path(out["digest_path"]).exists()
    assert out["sent"] is False and FakeSMTP.sent == []


def test_send_without_settings_keeps_the_digest_in_the_outbox(tmp_path):
    _pass(tmp_path, 1, "v1")
    out = _pass(tmp_path, 2, "v2", send=True, env={})
    assert out["sent"] is False and "kept in the outbox" in out["not_sent"]


def test_send_with_settings_goes_through_smtp_to_one_address(tmp_path):
    FakeSMTP.sent = []
    _pass(tmp_path, 1, "v1")
    out = _pass(tmp_path, 2, "v2", send=True, env=ENV, smtp=FakeSMTP)
    assert out["sent"] is True
    assert [m["To"] for m in FakeSMTP.sent] == ["me@example.test"]


def test_the_scheduled_run_logs_no_company_name(tmp_path, caplog):
    caplog.set_level("INFO")
    _pass(tmp_path, 1, "v1")
    _pass(tmp_path, 2, "v2")
    logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    for name in ("KnowBe4", "Exabeam", "Anaplan", "Foundation", "Apex"):
        assert name not in logged
