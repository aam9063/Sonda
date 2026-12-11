"""The net step: a green characterisation suite opens the gate, a red one stops (I-6)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_NET_RED,
    RunnerBuild,
    step_of,
)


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
