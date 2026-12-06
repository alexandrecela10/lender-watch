"""Seeded-fault tests for the done gates. Each test plants one fault and checks that its gate catches it,
then checks the same gate lets a clean change through (the control).

Every test runs in a throwaway git repo with copies of the real hooks, a two-function package and its
tests, so the suite takes seconds and never runs the real 7-minute `make test`.
The permission rules and sandbox are enforced by Claude Code itself, not by a script, so here they are
checked as configuration; scripts/gate-check-live.sh checks them in a real Claude session.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".claude" / "hooks"
SETTINGS = json.loads((ROOT / ".claude" / "settings.json").read_text())

CALC = "def add(a, b):\n    return a + b\n\n\ndef double(a):\n    return a * 2\n"
TESTS = (
    "from pkg.calc import add, double\n\n\n"
    "def test_add():\n    assert add(2, 3) == 5\n\n\n"
    "def test_double():\n    assert double(4) == 8\n"
)
PYTEST = f"{sys.executable} -m pytest -p no:cacheprovider"


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A small git repo with the real gate hooks, a package, its tests and an app page."""
    r = tmp_path / "proj"
    (r / ".claude" / "hooks").mkdir(parents=True)
    for name in [
        "gate-lib.sh",
        "done-gate.sh",
        "tests-for-change.sh",
        "verifier-receipt.sh",
        "protect-paths.sh",
        "no-secrets.sh",
    ]:
        shutil.copy2(HOOKS / name, r / ".claude" / "hooks" / name)
    (r / "scripts").mkdir()
    shutil.copy2(
        ROOT / "scripts" / "scan-secrets.sh", r / "scripts" / "scan-secrets.sh"
    )
    (r / "pkg").mkdir()
    (r / "pkg" / "__init__.py").write_text("")
    (r / "pkg" / "calc.py").write_text(CALC)
    (r / "tests").mkdir()
    (r / "tests" / "test_calc.py").write_text(TESTS)
    (r / "app").mkdir()
    (r / "app" / "review.py").write_text('st.title("Lender Watch")\n')
    (r / ".gitignore").write_text(".claude/gate-state/\n__pycache__/\n")
    git(r, "init", "-q")
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")
    return r


def env_for(repo, tmp_path, **extra):
    env = {
        **os.environ,
        "CLAUDE_PROJECT_DIR": str(repo),
        "GATE_BASE": git(repo, "rev-parse", "HEAD"),
        "GATE_PYTEST": PYTEST,
        "GATE_TEST": f"{PYTEST} -q",
        "GATE_LINT": "true",
        "GATE_EVALS": "true",
        "GATE_VERIFY_DIR": str(tmp_path / "shots"),
        "PYTHONPATH": str(repo),
    }
    env.update(extra)
    return env


def run_hook(repo, env, name, payload=None):
    return subprocess.run(
        [str(repo / ".claude" / "hooks" / name)],
        check=False,
        input=json.dumps(payload or {}),
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def state(repo):
    return repo / ".claude" / "gate-state"


def break_add(repo):
    (repo / "pkg" / "calc.py").write_text(CALC.replace("a + b", "a - b"))


# --- Fault 1: a failing test --------------------------------------------------------------------


def test_failing_test_keeps_the_task_open(repo, tmp_path):
    env = env_for(repo, tmp_path)
    break_add(repo)
    r = run_hook(repo, env, "tests-for-change.sh", {"task_subject": "Refactor add"})
    assert r.returncode == 2, r.stderr
    assert "Task not complete" in r.stderr and "tests/test_calc.py" in r.stderr
    assert "1 failed" in r.stderr


def test_clean_change_lets_the_task_close(repo, tmp_path):
    env = env_for(repo, tmp_path)
    (repo / "pkg" / "calc.py").write_text("# tidy\n" + CALC)
    r = run_hook(repo, env, "tests-for-change.sh", {"task_subject": "Tidy"})
    assert r.returncode == 0, r.stderr


def test_failing_test_blocks_the_stop(repo, tmp_path):
    env = env_for(repo, tmp_path)
    break_add(repo)
    r = run_hook(repo, env, "done-gate.sh", {"stop_hook_active": False})
    assert r.returncode == 2
    assert "Not done" in r.stderr and "test:" in r.stderr
    assert "attempt 1 of 3" in r.stderr


def test_clean_change_lets_the_session_stop(repo, tmp_path):
    env = env_for(repo, tmp_path)
    (repo / "pkg" / "calc.py").write_text("# tidy\n" + CALC)
    r = run_hook(repo, env, "done-gate.sh")
    assert r.returncode == 0, r.stderr
    assert (state(repo) / "last-green").exists()
    assert (state(repo) / "test-floor").read_text().strip() == "2"


def test_lint_or_eval_failure_blocks_the_stop(repo, tmp_path):
    (repo / "pkg" / "calc.py").write_text("# tidy\n" + CALC)
    r = run_hook(
        repo,
        env_for(repo, tmp_path, GATE_EVALS="echo 'recall 0.80 FAIL'; exit 1"),
        "done-gate.sh",
    )
    assert r.returncode == 2
    assert "evals:" in r.stderr and "recall 0.80 FAIL" in r.stderr


# --- Gate behaviour: cost, escalation, deleted tests ---------------------------------------------


def test_no_change_stops_at_once_without_running_checks(repo, tmp_path):
    env = env_for(
        repo, tmp_path, GATE_TEST="false", GATE_LINT="false", GATE_EVALS="false"
    )
    t = time.monotonic()
    r = run_hook(repo, env, "done-gate.sh")
    assert r.returncode == 0
    assert time.monotonic() - t < 2
    assert not (state(repo) / "last-test.log").exists()


def test_a_tree_that_already_passed_is_not_rerun(repo, tmp_path):
    (repo / "pkg" / "calc.py").write_text("# tidy\n" + CALC)
    assert run_hook(repo, env_for(repo, tmp_path), "done-gate.sh").returncode == 0
    # Same tree, checks now rigged to fail: the saved green result is reused.
    rigged = env_for(
        repo, tmp_path, GATE_TEST="false", GATE_LINT="false", GATE_EVALS="false"
    )
    assert run_hook(repo, rigged, "done-gate.sh").returncode == 0
    # Any further change makes the gate run again.
    (repo / "pkg" / "calc.py").write_text("# tidy twice\n" + CALC)
    assert run_hook(repo, rigged, "done-gate.sh").returncode == 2


def test_third_failure_hands_over_to_alexandre(repo, tmp_path):
    env = env_for(repo, tmp_path)
    break_add(repo)
    codes = []
    for attempt in range(3):
        (repo / "pkg" / "calc.py").write_text(
            f"# attempt {attempt}\n" + CALC.replace("a + b", "a - b")
        )
        codes.append(run_hook(repo, env, "done-gate.sh").returncode)
    assert codes == [2, 2, 0]
    needs_you = (state(repo) / "needs-you").read_text()
    assert needs_you.startswith("NEEDS YOU: 3 failed fix attempts")
    # A green run clears the hand-over.
    (repo / "pkg" / "calc.py").write_text(CALC + "\n")
    assert run_hook(repo, env, "done-gate.sh").returncode == 0
    assert not (state(repo) / "needs-you").exists()


def test_deleting_a_test_blocks_the_stop(repo, tmp_path):
    env = env_for(repo, tmp_path)
    (repo / "pkg" / "calc.py").write_text("# tidy\n" + CALC)
    assert (
        run_hook(repo, env, "done-gate.sh").returncode == 0
    )  # 2 tests pass: the floor is 2
    (repo / "tests" / "test_calc.py").write_text(
        TESTS.split("\n\n\ndef test_double")[0] + "\n"
    )
    r = run_hook(repo, env, "done-gate.sh")
    assert r.returncode == 2
    assert "1 tests pass, the last green run had 2" in r.stderr


# --- Fault 3: a broken spec line in the app ---------------------------------------------------------


def break_title(repo):
    # Spec line A1: "I see the title 'Lender Watch'". The seeded fault renames it.
    (repo / "app" / "review.py").write_text('st.title("Lender Wtach")\n')


def take_screenshots(tmp_path, age_seconds=0):
    shots = tmp_path / "shots"
    shots.mkdir(exist_ok=True)
    for i in range(1, 6):
        p = shots / f"screen{i}.png"
        p.write_bytes(b"png")
        t = time.time() - age_seconds
        os.utime(p, (t, t))


def test_app_change_without_browser_check_blocks_the_stop(repo, tmp_path):
    break_title(repo)
    r = run_hook(repo, env_for(repo, tmp_path), "done-gate.sh")
    assert r.returncode == 2
    assert "browser check: app/ changed" in r.stderr


def test_screenshots_older_than_the_change_give_no_receipt(repo, tmp_path):
    env = env_for(repo, tmp_path)
    take_screenshots(tmp_path, age_seconds=3600)
    break_title(repo)
    r = run_hook(repo, env, "verifier-receipt.sh", {"agent_type": "verifier"})
    assert "older than the last app/ change" in r.stderr
    assert run_hook(repo, env, "done-gate.sh").returncode == 2


def test_only_the_verifier_can_earn_a_receipt(repo, tmp_path):
    env = env_for(repo, tmp_path)
    break_title(repo)
    take_screenshots(tmp_path)
    run_hook(repo, env, "verifier-receipt.sh", {"agent_type": "general-purpose"})
    assert not (state(repo) / "verifier-receipt").exists()


def test_receipt_for_an_earlier_version_does_not_count(repo, tmp_path):
    env = env_for(repo, tmp_path)
    (repo / "app" / "review.py").write_text(
        'st.title("Lender Watch")\nst.caption("v1")\n'
    )
    take_screenshots(tmp_path)
    run_hook(repo, env, "verifier-receipt.sh", {"agent_type": "verifier"})
    assert (state(repo) / "verifier-receipt").exists()
    break_title(repo)  # changed after the verifier looked
    r = run_hook(repo, env, "done-gate.sh")
    assert r.returncode == 2 and "browser check" in r.stderr


def test_app_change_with_fresh_verifier_receipt_can_stop(repo, tmp_path):
    env = env_for(repo, tmp_path)
    (repo / "app" / "review.py").write_text(
        'st.title("Lender Watch")\nst.caption("v1")\n'
    )
    take_screenshots(tmp_path)
    run_hook(repo, env, "verifier-receipt.sh", {"agent_type": "verifier"})
    r = run_hook(repo, env, "done-gate.sh")
    assert r.returncode == 0, r.stderr


# --- Fault 4: a key in a commit ----------------------------------------------------------------------


def test_key_in_a_commit_is_refused(repo, tmp_path):
    env = env_for(repo, tmp_path)
    fake = (
        "sk-" + "ant-" + "api03-" + "x" * 40
    )  # built here so this file never holds a key-shaped string
    (repo / "config.py").write_text(f'KEY = "{fake}"\n')
    git(repo, "add", "config.py")
    r = run_hook(
        repo,
        env,
        "no-secrets.sh",
        {"tool_name": "Bash", "tool_input": {"command": "git commit -m wip"}},
    )
    assert r.returncode == 2
    assert "look like a key" in r.stderr and fake not in r.stderr


def test_clean_commit_is_allowed(repo, tmp_path):
    env = env_for(repo, tmp_path)
    (repo / "config.py").write_text('KEY = os.environ["ANTHROPIC_API_KEY"]\n')
    git(repo, "add", "config.py")
    r = run_hook(
        repo,
        env,
        "no-secrets.sh",
        {"tool_name": "Bash", "tool_input": {"command": "git commit -m ok"}},
    )
    assert r.returncode == 0, r.stderr


# --- Fault 5: an agent edit to a hook -----------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        ".claude/hooks/done-gate.sh",
        ".claude/hooks/production-gate.sh",
        ".claude/agents/verifier.md",
        ".claude/settings.json",
        ".claude/settings.local.json",
        ".claude/gate-state/last-green",
    ],
)
def test_agent_edit_to_a_guardrail_is_refused(repo, tmp_path, path):
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(repo / path)}}
    r = run_hook(repo, env_for(repo, tmp_path), "protect-paths.sh", payload)
    assert r.returncode == 2
    assert "part of the guardrails" in r.stderr


def test_agent_edit_to_code_is_allowed(repo, tmp_path):
    payload = {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(repo / "pkg" / "calc.py")},
    }
    assert (
        run_hook(repo, env_for(repo, tmp_path), "protect-paths.sh", payload).returncode
        == 0
    )


# --- Fault 2 and the wiring: the settings Claude Code enforces ------------------------------------------
# Claude Code applies these rules itself. If any line here is removed, its test fails.


def hook_commands(event):
    return [
        h["command"]
        for group in SETTINGS["hooks"].get(event, [])
        for h in group["hooks"]
    ]


@pytest.mark.parametrize(
    "event,script",
    [
        ("Stop", "done-gate.sh"),
        ("TaskCompleted", "tests-for-change.sh"),
        ("SubagentStop", "verifier-receipt.sh"),
        ("PostToolUse", "lint-on-edit.sh"),
        ("PreToolUse", "protect-paths.sh"),
        ("PreToolUse", "no-secrets.sh"),
        ("PreToolUse", "production-gate.sh"),
    ],
)
def test_each_gate_is_wired_to_its_event(event, script):
    assert any(script in c for c in hook_commands(event))


def test_stop_gate_has_time_for_the_full_test_run():
    stop = SETTINGS["hooks"]["Stop"][0]["hooks"][0]
    assert stop["timeout"] >= 900  # make test takes about 7 minutes


@pytest.mark.parametrize("rule", ["Read(./.env)", "Read(./.env.*)", "Read(**/.env)"])
def test_env_reads_are_denied(rule):
    assert rule in SETTINGS["permissions"]["deny"]


@pytest.mark.parametrize(
    "rule",
    [
        "Edit(./data/raw/**)",
        "Edit(./.claude/hooks/**)",
        "Edit(./.claude/agents/**)",
        "Edit(./.claude/settings.json)",
        "Edit(./.claude/gate-state/**)",
    ],
)
def test_evidence_and_guardrail_edits_are_denied(rule):
    assert rule in SETTINGS["permissions"]["deny"]


def test_shell_commands_run_in_a_sandbox_that_cannot_be_skipped():
    sb = SETTINGS["sandbox"]
    assert sb["enabled"] is True
    assert sb["failIfUnavailable"] is True
    assert sb["allowUnsandboxedCommands"] is False
    assert "./.env" in sb["filesystem"]["denyRead"]
    assert "./data/raw" in sb["filesystem"]["denyWrite"]
    assert "./.claude/gate-state" in sb["filesystem"]["denyWrite"]
