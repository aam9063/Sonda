"""The net step: a green characterisation suite opens the gate, a red one stops (I-6)."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_NET_RED,
    RunnerBuild,
    step_of,
)

from sonda.ledger import Ledger
from sonda.llm import FakeProvider, LlmClient
from sonda.missions import MissionRunner
from sonda.sandbox import AllowedCommand


def test_a_green_net_writes_its_test_only_inside_the_worktree(
    build_runner: Callable[..., RunnerBuild], mission_repo: Path
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])

    mission = built.runner.start("keep the value pinned", until="net")

    assert mission.state == "net"
    assert step_of(mission, "net").state == "passed"
    assert Path(mission.worktree, "tests", "test_characterisation.py").is_file()
    assert not (mission_repo / "tests" / "test_characterisation.py").exists()


def test_a_red_net_stops_the_mission_and_never_asks_for_a_proposal(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_RED])

    mission = built.runner.start("change the value")

    assert mission.state == "stopped"
    assert mission.stop_reason == "red_net"
    assert step_of(mission, "net").state == "failed"
    assert step_of(mission, "proposal").state == "pending"
    assert len(built.fake.requests) == 2
    assert all("proposal" not in request.prompt.lower() for request in built.fake.requests)


def test_a_red_net_detail_says_what_the_command_printed(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    """A failed step must name its reason, not only its exit code."""
    built = build_runner([REPLY_LOCATE, REPLY_NET_RED])

    mission = built.runner.start("change the value")

    detail = step_of(mission, "net").detail
    assert "exited" in detail
    assert "it printed:" in detail


def _stderr_shim(directory: Path, name: str, line: str, *, exit_code: int = 1) -> None:
    """Write an executable ``name`` into ``directory`` that prints ``line`` on stderr."""
    if sys.platform == "win32":
        (directory / f"{name}.cmd").write_text(
            f"@echo {line}>&2\r\n@exit /b {exit_code}\r\n",
            encoding="utf-8",
        )
        return
    script = directory / name
    script.write_text(f'#!/bin/sh\necho "{line}" >&2\nexit {exit_code}\n', encoding="utf-8")
    script.chmod(0o755)


def test_a_red_net_command_failing_only_on_stderr_says_what_it_said(
    mission_repo: Path,
    ledger: Ledger,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stop detail must quote the failing command, whatever stream it used."""
    shims = tmp_path / "shims"
    shims.mkdir()
    _stderr_shim(shims, "sonda-net-probe", "pnpm-err: cache directory is missing")
    monkeypatch.setenv("PATH", f"{shims}{os.pathsep}{os.environ['PATH']}")
    fake = FakeProvider(replies=[REPLY_LOCATE, REPLY_NET_GREEN])
    runner = MissionRunner(
        mission_repo,
        ledger=ledger,
        llm=LlmClient(provider=fake, model="fake-model"),
        allowlist=[
            AllowedCommand(
                key="net-probe",
                argv=("sonda-net-probe",),
                reason="a suite whose failure is only on stderr",
            )
        ],
    )

    mission = runner.start("change the value")

    assert mission.state == "stopped"
    assert mission.stop_reason == "red_net"
    detail = step_of(mission, "net").detail
    assert "it printed:" in detail
    assert "pnpm-err: cache directory is missing" in detail
