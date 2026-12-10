"""``sonda mission`` through the CLI: start, approve and discard (T6, S7).

Every rule of the command is asserted through the Typer CLI the way a person
runs it: Rich output or one JSON object, exit codes, and stderr for errors.
The model is always the fake provider from the environment, so no network and
no real key is involved. The repository under test is the current directory,
which is how the command finds its repo.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tests import support_repos
from typer.testing import CliRunner

from scripts import make_fixture
from sonda.cli import app
from sonda.ledger import Ledger

runner = CliRunner()

_LOCATE_TARGET = "src/pkg/__init__.py"

_NET_TEST = (
    "import sys\n"
    "from pathlib import Path\n"
    "\n"
    "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
    "\n"
    "from pkg import VALUE  # noqa: E402\n"
    "\n"
    "\n"
    "def test_value_is_pinned() -> None:\n"
    "    assert VALUE == 1\n"
)

REPLY_LOCATE = json.dumps({"target": _LOCATE_TARGET, "reason": "VALUE lives here"})
REPLY_NET_GREEN = json.dumps(
    {
        "path": "tests/test_characterisation.py",
        "content": _NET_TEST,
        "rationale": "pins the VALUE constant the repo already has",
    }
)
REPLY_PROPOSAL_SAFE = json.dumps(
    {
        "summary": "rewrite the readme",
        "edits": [{"path": "README.md", "content": "# Changed readme\n"}],
    }
)

_MISSION_KEYS = {
    "id",
    "intent",
    "state",
    "branch",
    "worktree",
    "stop_reason",
    "steps",
    "receipt_path",
    "cases",
}


@pytest.fixture
def mission_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A committed Python repository whose suite passes, made the current directory."""
    repo = support_repos.passing_python_repo(tmp_path / "repo")
    monkeypatch.chdir(repo)
    return repo


@pytest.fixture
def scripted_llm(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[str]], None]:
    """Point the command at the fake provider with the given scripted replies."""

    def script(replies: list[str]) -> None:
        monkeypatch.setenv("SONDA_LLM_PROVIDER", "fake")
        monkeypatch.setenv("SONDA_LLM_FAKE_REPLIES", "\x1f".join(replies))

    return script


@pytest.fixture
def no_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove every provider configuration, the way a machine without keys looks."""
    monkeypatch.delenv("SONDA_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("SONDA_LLM_FAKE_REPLIES", raising=False)


def start_json(scripted_llm: Callable[[list[str]], None]) -> dict[str, Any]:
    """Start a mission with --json and return its payload."""
    scripted_llm([REPLY_LOCATE, REPLY_NET_GREEN])
    result = runner.invoke(app, ["mission", "keep the value pinned", "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def full_mission_json(scripted_llm: Callable[[list[str]], None]) -> dict[str, Any]:
    """Start a mission and approve it, returning the approved payload."""
    started = start_json(scripted_llm)
    scripted_llm([REPLY_PROPOSAL_SAFE])
    result = runner.invoke(app, ["mission", "approve", started["id"], "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


# Rule 1: the record is persisted, reloaded and refused with clear errors.


def test_start_persists_the_record_under_sonda(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    payload = start_json(scripted_llm)

    record_path = mission_repo / ".sonda" / "missions" / payload["id"] / "mission.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["mission"]["id"] == payload["id"]
    assert record["mission"]["state"] == "net"
    assert record["mission"]["branch"] == payload["branch"]
    assert record["until"] == "receipt"
    assert record["target"] == _LOCATE_TARGET


def test_approve_continues_a_mission_started_by_another_process(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    started = start_json(scripted_llm)

    scripted_llm([REPLY_PROPOSAL_SAFE])
    result = runner.invoke(app, ["mission", "approve", started["id"], "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["state"] == "receipt"
    assert payload["receipt_path"].endswith("receipt.md")
    assert Path(payload["receipt_path"]).is_file()


def test_approve_of_an_unknown_id_exits_1_with_stderr_only(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    scripted_llm([REPLY_PROPOSAL_SAFE])

    result = runner.invoke(app, ["mission", "approve", "0" * 32])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "unknown mission" in result.stderr


def test_approve_reports_a_worktree_that_no_longer_exists(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    started = start_json(scripted_llm)
    shutil.rmtree(started["worktree"])

    result = runner.invoke(app, ["mission", "approve", started["id"], "--json"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "no longer exists" in result.stderr


def test_discard_ends_the_mission_and_persists_the_state(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    started = start_json(scripted_llm)

    result = runner.invoke(app, ["mission", "discard", started["id"], "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["state"] == "discarded"
    record = json.loads(
        (mission_repo / ".sonda" / "missions" / payload["id"] / "mission.json").read_text(
            encoding="utf-8"
        )
    )
    assert record["mission"]["state"] == "discarded"
    assert not Path(payload["worktree"]).exists()


# Rule 2: the receipt states the evidence of the mission.


def test_the_receipt_documents_every_step_of_the_mission(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    payload = full_mission_json(scripted_llm)

    receipt = Path(payload["receipt_path"]).read_text(encoding="utf-8")
    assert "Intent: keep the value pinned" in receipt
    assert f"Target: {_LOCATE_TARGET}" in receipt
    assert "dependents" in receipt
    assert "File: tests/test_characterisation.py" in receipt
    assert "Summary: rewrite the readme" in receipt
    assert "tag: inferred" in receipt
    assert "basis: llm:" in receipt
    assert "green" in receipt.lower()


def test_every_recorded_run_id_appears_in_the_receipt(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    payload = full_mission_json(scripted_llm)

    receipt = Path(payload["receipt_path"]).read_text(encoding="utf-8")
    with Ledger(mission_repo / ".sonda" / "ledger.sqlite3") as ledger:
        run_ids = [run.id for run in ledger.list_runs()]
    assert run_ids
    for run_id in run_ids:
        assert run_id in receipt


# Rule 3: no secret reaches the receipt.


def test_a_secret_in_the_model_output_never_reaches_the_receipt(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    token = "ghp_0123456789abcdefghijklmnopqrstuvwxyz"  # noqa: S105  # a fixture secret
    leaky_net = json.dumps(
        {
            "path": "tests/test_characterisation.py",
            "content": _NET_TEST,
            "rationale": f"pins VALUE; api key {token}",
        }
    )
    leaky_proposal = json.dumps(
        {
            "summary": f"rewrite the readme for key {token}",
            "edits": [{"path": "README.md", "content": f"# Changed readme\n{token}\n"}],
        }
    )
    scripted_llm([REPLY_LOCATE, leaky_net])
    started = json.loads(runner.invoke(app, ["mission", "pin it", "--json"]).stdout)
    scripted_llm([leaky_proposal])

    result = runner.invoke(app, ["mission", "approve", started["id"], "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    receipt = Path(payload["receipt_path"]).read_text(encoding="utf-8")
    assert token not in receipt
    assert "[redacted:" in receipt


# Rule 4: nothing is written outside .sonda except the worktree.


def test_a_full_mission_writes_nothing_outside_sonda(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    full_mission_json(scripted_llm)

    status = make_fixture.git(mission_repo, "status", "--porcelain")
    lines = [line for line in status.splitlines() if line.strip()]
    assert lines
    assert all(line.startswith("?? .sonda/") for line in lines)


# Rule 5: start prints each step and ends with the state, or one JSON object.


def test_start_prints_each_step_and_the_final_state(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    scripted_llm([REPLY_LOCATE, REPLY_NET_GREEN])

    result = runner.invoke(app, ["mission", "keep the value pinned"])

    assert result.exit_code == 0, result.output
    for name in ("locating", "impact", "net"):
        assert name in result.output
    assert "state: net" in result.output
    assert "Receipt:" not in result.output


def test_start_json_prints_only_the_mission_payload(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    scripted_llm([REPLY_LOCATE, REPLY_NET_GREEN])

    result = runner.invoke(app, ["mission", "keep the value pinned", "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert set(payload) == _MISSION_KEYS
    assert payload["state"] == "net"
    assert [step["name"] for step in payload["steps"]] == [
        "locating",
        "impact",
        "net",
        "proposal",
        "behavior_diff",
        "receipt",
    ]


# Rule 6: the gate belongs to the person, and the command says how to pass it.


def test_start_tells_the_person_how_to_approve_or_discard(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    scripted_llm([REPLY_LOCATE, REPLY_NET_GREEN])

    result = runner.invoke(app, ["mission", "keep the value pinned"])

    assert result.exit_code == 0, result.output
    assert "waiting for your approval" in result.output
    approve = re.search(r"sonda mission approve ([0-9a-f]{32})", result.output)
    discard = re.search(r"sonda mission discard ([0-9a-f]{32})", result.output)
    assert approve is not None
    assert discard is not None
    assert approve.group(1) == discard.group(1)
    record_path = mission_repo / ".sonda" / "missions" / approve.group(1) / "mission.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["mission"]["steps"][3]["state"] == "waiting_approval"


def test_there_is_no_non_interactive_way_past_the_gate(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    scripted_llm([REPLY_LOCATE, REPLY_NET_GREEN])

    yes = runner.invoke(app, ["mission", "keep the value pinned", "--yes"])
    force = runner.invoke(app, ["mission", "keep the value pinned", "--force"])

    assert yes.exit_code != 0
    assert force.exit_code != 0
    assert not (mission_repo / ".sonda" / "missions").exists()


# Rule 7: --no-llm refuses instead of running half a mission.


def test_no_llm_refuses_a_mission_before_anything_is_created(
    mission_repo: Path, no_llm: None
) -> None:
    result = runner.invoke(app, ["mission", "keep the value pinned", "--no-llm"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "no-llm" in result.stderr
    assert not (mission_repo / ".sonda" / "missions").exists()


def test_no_llm_refuses_the_approval_without_consuming_the_gate(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    started = start_json(scripted_llm)

    result = runner.invoke(app, ["mission", "approve", started["id"], "--no-llm"])

    assert result.exit_code == 1
    assert "no-llm" in result.stderr
    record = json.loads(
        (mission_repo / ".sonda" / "missions" / started["id"] / "mission.json").read_text(
            encoding="utf-8"
        )
    )
    assert record["mission"]["state"] == "net"
    assert record["mission"]["steps"][3]["state"] == "waiting_approval"


# Rule 8: every error leaves as one line on stderr, never a traceback.


def test_a_finished_mission_refuses_further_gate_commands(
    mission_repo: Path,
    scripted_llm: Callable[[list[str]], None],
) -> None:
    started = start_json(scripted_llm)
    discard = runner.invoke(app, ["mission", "discard", started["id"], "--json"])
    assert discard.exit_code == 0, discard.output

    result = runner.invoke(app, ["mission", "approve", started["id"], "--json"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "already finished in state discarded" in result.stderr
    assert "Traceback" not in result.stderr
    assert "Traceback" not in result.stdout


def test_a_mission_without_a_configured_provider_refuses(mission_repo: Path, no_llm: None) -> None:
    result = runner.invoke(app, ["mission", "keep the value pinned"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "no llm provider configured" in result.stderr
    assert "Traceback" not in result.stderr
