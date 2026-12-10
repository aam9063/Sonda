"""The behaviour diff cases of S9: per-test outcomes before and after the change.

Each colour is asserted through the public mission payload and the persisted
record, never through private attributes: green for a case whose outcome did
not change, amber for a change the model's proposal covers, red for a change it
does not. In every colour here the suite as a whole stays green; a red suite
stops the mission in `stopped` with reason `behavior_diff` before any case is
collected, which `tests/missions/test_terminal.py` already pins.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from tests import support_repos
from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_PROPOSAL_REQUESTED_TEST,
    REPLY_PROPOSAL_SAFE,
    REPLY_PROPOSAL_UNREQUESTED,
    RunnerBuild,
    build_on,
)

from sonda.ledger import Ledger
from sonda.llm import FakeProvider, LlmClient
from sonda.missions import MissionRunner
from sonda.sandbox import AllowedCommand

_SECRET_TOKEN = "ghp_0123456789abcdefghijklmnopqrstuvwxyz"  # noqa: S105  # a fixture secret


def _record_cases(repo: Path, mission_id: str) -> list[dict[str, object]]:
    """The persisted cases of a mission, exactly as ``mission.json`` holds them."""
    payload = json.loads(
        (repo / ".sonda" / "missions" / mission_id / "mission.json").read_text(encoding="utf-8")
    )
    return payload["mission"]["cases"]


def test_an_unchanged_case_is_green_in_the_mission_payload(
    mission_repo: Path,
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    assert set(by_test) == {
        "tests/test_ok.py::test_ok",
        "tests/test_characterisation.py::test_value_is_pinned",
    }
    for case in finished.cases:
        assert case.before == "passed"
        assert case.after == "passed"
        assert case.requested is False
    assert _record_cases(mission_repo, mission.id) == [case.model_dump() for case in finished.cases]


def test_a_changed_case_the_proposal_requested_is_amber(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_REQUESTED_TEST]
    )
    mission = built.runner.start("make the flip test unconditional")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "passed"
    assert flip.requested is True
    for test, case in by_test.items():
        if test != "tests/test_flip.py::test_flip":
            assert case.before == "passed"
            assert case.after == "passed"


def test_a_changed_case_the_proposal_did_not_request_is_red(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_UNREQUESTED]
    )
    mission = built.runner.start("drop the marker file")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "passed"
    assert flip.requested is False
    for test, case in by_test.items():
        if test != "tests/test_flip.py::test_flip":
            assert case.before == "passed"
            assert case.after == "passed"


def test_a_secret_in_a_test_id_is_redacted_in_the_persisted_cases(
    tmp_path: Path,
    ledger: Ledger,
) -> None:
    """A parametrized test id echoes its parameters, secrets included."""
    repo = support_repos.build_repo(
        tmp_path / "repo",
        {
            "README.md": "# Passing fixture\n",
            "pyproject.toml": '[project]\nname = "sandbox-fixture"\nversion = "0.1.0"\n',
            "src/pkg/__init__.py": "VALUE = 1\n",
            "tests/test_echo.py": (
                "import pytest\n"
                "\n"
                "\n"
                f'@pytest.mark.parametrize("name", ["{_SECRET_TOKEN}"])\n'
                "def test_echo(name: str) -> None:\n"
                "    assert name\n"
            ),
        },
    )
    built = build_on(repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases
    assert all(_SECRET_TOKEN not in case.test for case in finished.cases)
    assert any("[redacted:github-token]" in case.test for case in finished.cases)
    for case in _record_cases(repo, mission.id):
        assert _SECRET_TOKEN not in str(case["test"])


def test_the_after_side_is_measured_even_when_a_second_runner_passes_the_gate(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """The run that proves the change happens after the gate, whoever passes it."""
    started = build_on(flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN])
    mission = started.runner.start("make the flip test unconditional")

    fresh = build_on(flipping_repo, ledger, [REPLY_PROPOSAL_REQUESTED_TEST])
    finished = fresh.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "passed"
    assert flip.requested is True


def test_a_non_pytest_allowlist_reaches_receipt_with_an_empty_case_list(
    mission_repo: Path,
    ledger: Ledger,
) -> None:
    allowlist = [
        AllowedCommand(
            key="probe",
            argv=("python", "-c", "print(1)"),
            reason="explicit allowlist whose command is not pytest",
        )
    ]
    fake = FakeProvider(replies=[REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    llm = LlmClient(provider=fake, model="fake-model")
    runner = MissionRunner(mission_repo, ledger=ledger, llm=llm, allowlist=allowlist)
    mission = runner.start("keep the value pinned")

    finished = runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    worktree = Path(mission.worktree)
    assert [path.name for path in worktree.iterdir() if "junit" in path.name.lower()] == []
