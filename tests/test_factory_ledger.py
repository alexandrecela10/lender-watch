"""The factory ledger, on made-up session files in tests/fixtures/factory/. No network, no AI model."""

import json
from pathlib import Path

import pytest

from factory import ledger

PROJECTS = Path("tests/fixtures/factory/projects")
PREFIX = "-tmp-demo-repo"
S1 = "11111111-aaaa-4aaa-8aaa-000000000001"
S2 = "22222222-bbbb-4bbb-8bbb-000000000002"
PRICES = ledger.load_prices()

MERGED = [
    {"number": 1, "headRefName": "feat/a", "mergedAt": "2026-01-05T10:40:00Z"},
    {"number": 2, "headRefName": "feat/b", "mergedAt": "2026-01-05T12:00:00Z"},
    {"number": 3, "headRefName": "feat/b", "mergedAt": "2026-01-06T10:00:00Z"},
    {"number": 4, "headRefName": "feat/z", "mergedAt": "2026-01-06T11:00:00Z"},
]


@pytest.fixture(scope="module")
def built():
    return ledger.build(PROJECTS, PREFIX, PRICES, repository="demo/repo")


def record(built, session_id):
    return next(r for r in built.records if r["session_id"] == session_id)


# ---------- prices ----------


def test_price_list_names_its_source_and_date():
    assert PRICES["source"].startswith("https://platform.claude.com/")
    assert PRICES["checked"]
    for model, rates in PRICES["models"].items():
        assert set(ledger.TOKEN_TYPES) <= set(rates), model


def test_cost_adds_each_token_type_at_its_own_price():
    usage = {
        "input_tokens": 10,
        "cache_creation_input_tokens": 1000,
        "cache_creation": {
            "ephemeral_5m_input_tokens": 600,
            "ephemeral_1h_input_tokens": 400,
        },
        "cache_read_input_tokens": 2000,
        "output_tokens": 100,
    }
    # Opus 5.5: 10 at $4, 600 at $5, 400 at $8, 2,000 at $0.20, 100 at $20, per million.
    assert ledger.cost_of("claude-opus-5-5", usage, PRICES) == pytest.approx(0.00864)


def test_cache_writes_with_no_lifetime_are_priced_as_five_minute():
    tokens = ledger.split_usage({"cache_creation_input_tokens": 1000})
    assert tokens["cache_write_5m"] == 1000
    assert tokens["cache_write_1h"] == 0


def test_haiku_prompt_over_the_threshold_pays_the_higher_prices():
    short = {"input_tokens": 100_000, "output_tokens": 1000}
    long = {"input_tokens": 150_000, "output_tokens": 1000}
    assert ledger.cost_of("claude-haiku-5-5", short, PRICES) == pytest.approx(0.0105)
    assert ledger.cost_of("claude-haiku-5-5", long, PRICES) == pytest.approx(0.0775)


def test_web_searches_are_charged_on_top_of_tokens():
    usage = {"output_tokens": 0, "server_tool_use": {"web_search_requests": 3}}
    assert ledger.cost_of("claude-opus-5-5", usage, PRICES) == pytest.approx(0.03)


def test_a_model_missing_from_the_price_list_fails_loudly():
    with pytest.raises(ledger.PriceError, match="not in prices.yaml"):
        ledger.cost_of("claude-made-up-9", {"output_tokens": 1}, PRICES)


def test_fast_mode_and_regional_requests_are_not_priced_silently():
    with pytest.raises(ledger.PriceError, match="speed"):
        ledger.cost_of("claude-opus-5-5", {"output_tokens": 1, "speed": "fast"}, PRICES)
    with pytest.raises(ledger.PriceError, match="region"):
        ledger.cost_of(
            "claude-opus-5-5", {"output_tokens": 1, "inference_geo": "us"}, PRICES
        )


# ---------- finding and reading session files ----------


def test_repo_folder_prefix_copies_claude_codes_naming():
    assert ledger.repo_folder_prefix(Path("/tmp/demo/repo")) == "-tmp-demo-repo"
    assert ledger.repo_folder_prefix(Path("/Users/a.b/My Repo")) == "-Users-a-b-My-Repo"


def test_only_this_repo_and_its_worktrees_are_read():
    found = ledger.session_files(PROJECTS, PREFIX)
    assert [(sid, worktree) for sid, worktree, _, _ in found] == [
        (S1, "main"),
        (S2, "wt-one"),
    ]
    assert [len(subs) for _, _, _, subs in found] == [0, 1]


def user_line(content, **extra):
    return {"type": "user", "message": {"content": content}, **extra}


@pytest.mark.parametrize(
    "row, expected",
    [
        (user_line("Add a ledger command."), True),
        (user_line([{"type": "text", "text": "Pasted, made-up text."}]), True),
        (user_line("<system-reminder>x</system-reminder>\nPlease add a test."), True),
        (user_line("<pasted_content>made-up paste</pasted_content>"), True),
        (user_line("<system-reminder>x</system-reminder>"), False),
        (user_line("<task-notification>done</task-notification>"), False),
        (
            user_line(
                "<system-reminder>x</system-reminder><ci-monitor-event>y</ci-monitor-event>"
            ),
            False,
        ),
        (user_line([{"type": "tool_result", "content": "output"}]), False),
        (user_line("A note from the app.", isMeta=True), False),
        (user_line("Instructions from the main agent.", isSidechain=True), False),
        ({"type": "assistant", "message": {"content": "A reply."}}, False),
    ],
)
def test_person_messages_are_told_apart_from_machine_lines(row, expected):
    assert ledger.is_person_message(row) is expected


# ---------- the ledger ----------


def test_one_record_per_session_oldest_first(built):
    assert [r["session_id"] for r in built.records] == [S1, S2]
    assert built.problems == []


def test_token_sums_count_each_response_once(built):
    # msg_one is written on two lines in the first session and copied into the forked one.
    r1 = record(built, S1)
    assert r1["responses"] == 2
    assert r1["tokens"]["claude-opus-5-5"] == {
        "input": 10,
        "cache_write_5m": 600,
        "cache_write_1h": 400,
        "cache_read": 2000,
        "output": 100,
    }
    assert r1["tokens"]["claude-haiku-5-5"]["input"] == 150_000
    assert "<synthetic>" not in r1["tokens"]
    assert (
        r1["estimated_cost_usd"] == 0.0861
    )  # 0.00864 + 0.0775, saved to four decimals


def test_a_forked_session_does_not_take_the_first_sessions_work(built):
    r2 = record(built, S2)
    assert r2["responses"] == 3  # its own two, plus one from its sub-agent
    assert r2["tokens"]["claude-opus-5-5"]["output"] == 3500
    assert r2["estimated_cost_usd"] == pytest.approx(0.07)
    assert r2["person_messages"] == 1
    assert r2["started"].startswith(
        "2026-01-05T10:00:00"
    )  # the copied lines keep their time


def test_person_messages_subagents_and_links(built):
    r1, r2 = record(built, S1), record(built, S2)
    assert r1["person_messages"] == 2
    assert r1["subagent_runs"] == 0
    assert r2["subagent_runs"] == 1
    assert r1["pr_numbers"] == [1]  # the link to another repository is left out
    assert r1["claude_code_cost_usd"] == pytest.approx(0.08614)
    assert r1["claude_code_output_tokens"] == 1100
    assert r2["claude_code_cost_usd"] is None


def test_cost_is_split_by_the_branch_the_work_happened_on(built):
    assert record(built, S1)["by_branch"] == {
        "feat/a": {"estimated_cost_usd": 0.0086, "responses": 1, "person_messages": 1},
        "feat/b": {"estimated_cost_usd": 0.0775, "responses": 1, "person_messages": 1},
    }
    assert set(record(built, S2)["by_branch"]) == {"feat/b", "feat/c"}


def test_every_cost_is_labelled_as_an_estimate(built):
    for r in built.records:
        assert r["cost_basis"] == "estimated from tokens at list prices, not billed"
        assert r["prices_checked"] == str(PRICES["checked"])


def test_no_message_text_reaches_the_ledger_or_the_report(built, tmp_path):
    out = tmp_path / "ledger.jsonl"
    ledger.write_ledger(built.records, out)
    saved = out.read_text()
    report = ledger.summary(built, PRICES, ledger.per_pull_request(built, MERGED))
    assert len(saved.splitlines()) == 2
    for text in (saved, report):
        for phrase in (
            "ledger command",
            "add a test",
            "next step",
            "Made-up",
            "made-up",
        ):
            assert phrase not in text
    assert set(json.loads(saved.splitlines()[0])) == set(built.records[0])


def test_unreadable_session_is_listed_not_dropped(tmp_path):
    folder = tmp_path / PREFIX
    folder.mkdir()
    (folder / "broken.jsonl").write_text("not json\n")
    built = ledger.build(tmp_path, PREFIX, PRICES)
    assert [r["session_id"] for r in built.records] == ["broken"]
    assert built.records[0]["estimated_cost_usd"] == 0
    assert built.problems == ["broken: no readable line in broken.jsonl"]


# ---------- pull requests ----------


def test_work_goes_to_the_pull_request_of_its_branch(built):
    rows, untied = ledger.per_pull_request(built, MERGED)
    by_number = {r["number"]: r for r in rows}
    assert by_number[1] == {
        "number": 1,
        "sessions": 1,
        "estimated_cost_usd": 0.01,
        "person_messages": 1,
    }
    # feat/b was used for two pull requests: work goes to the first one merged after it happened.
    assert by_number[2]["estimated_cost_usd"] == pytest.approx(0.08, abs=0.005)
    assert by_number[2]["person_messages"] == 1
    assert by_number[3]["estimated_cost_usd"] == 0.01
    assert by_number[3]["sessions"] == 1
    assert by_number[4]["sessions"] == 0
    # feat/c has no merged pull request and its session links to none: reported, not spread.
    assert untied == {"estimated_cost_usd": 0.06, "person_messages": 1}


def test_work_on_an_unmatched_branch_follows_the_sessions_only_link(built):
    rows, untied = ledger.per_pull_request(built, MERGED[:1])
    assert rows[0]["estimated_cost_usd"] == pytest.approx(
        0.09, abs=0.005
    )  # feat/a and feat/b
    assert rows[0]["person_messages"] == 2
    assert (
        untied["estimated_cost_usd"] == 0.07
    )  # the forked session links to no pull request


def test_report_states_totals_and_how_much_is_not_tied(built):
    report = ledger.summary(built, PRICES, ledger.per_pull_request(built, MERGED))
    assert "Sessions recorded: 2." in report
    assert "Estimated cost, all sessions: $0.16." in report
    assert "Merged pull requests: 4. Tied to at least one session: 3." in report
    assert "Not tied: $0.06 and 1 person messages." in report
    assert "Not tied to any session: #4." in report
    assert (
        "In 1 of them it covers the same tokens as our record: ours $0.09, Claude Code's $0.09"
        in report
    )
    assert "estimated from tokens at list prices, not billed" in report


def test_report_without_github_says_the_step_was_skipped(built):
    assert "Not checked: the GitHub step was skipped." in ledger.summary(
        built, PRICES, None
    )
