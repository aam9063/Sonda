"""I-5: only allowlisted commands run in a sandbox, with a timeout, always recorded."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from sonda.ledger import Ledger
from sonda.sandbox import TIMEOUT_EXIT_CODE, Sandbox, SandboxViolationError


def _recorded(tmp_path: Path) -> list[str]:
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        return [run.argv[0] for run in ledger.list_runs()]


def test_an_allowlisted_command_is_executed_and_recorded(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        sandbox = Sandbox(sandbox_repo, ledger=ledger)
        sandbox.create(mission_id="m-1", slug="add-user-phone")

        run = sandbox.run(("pytest",))

    assert run.exit_code == 0
    assert _recorded(tmp_path) == ["pytest"]


def test_a_sandbox_cannot_exist_without_a_ledger() -> None:
    assert inspect.signature(Sandbox).parameters["ledger"].default is inspect.Parameter.empty


@pytest.mark.parametrize(
    "argv",
    [("ls",), ("python", "-c", "print(1)"), ("pytest", "--version")],
)
def test_a_command_outside_the_allowlist_runs_nothing_and_records_nothing(
    sandbox_repo: Path, tmp_path: Path, argv: tuple[str, ...]
) -> None:
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        sandbox = Sandbox(sandbox_repo, ledger=ledger)
        sandbox.create(mission_id="m-1", slug="add-user-phone")

        with pytest.raises(SandboxViolationError):
            sandbox.run(argv)

    assert ledger.list_runs() == []


def test_a_run_that_outlives_its_timeout_is_killed_and_still_recorded(
    slow_repo: Path, tmp_path: Path
) -> None:
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        sandbox = Sandbox(slow_repo, ledger=ledger)
        sandbox.create(mission_id="m-1", slug="add-user-phone")

        run = sandbox.run(("pytest",), timeout_s=0.5)

    assert run.exit_code == TIMEOUT_EXIT_CODE
    assert _recorded(tmp_path) == ["pytest"]


@pytest.mark.parametrize("timeout_s", [0.0, -1.0])
def test_a_timeout_is_required_and_must_be_positive(
    sandbox_repo: Path, tmp_path: Path, timeout_s: float
) -> None:
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        sandbox = Sandbox(sandbox_repo, ledger=ledger)
        sandbox.create(mission_id="m-1", slug="add-user-phone")

        with pytest.raises(SandboxViolationError):
            sandbox.run(("pytest",), timeout_s=timeout_s)

    assert ledger.list_runs() == []
