"""Every failure path ends in a terminal state, never in a half-open mission."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from tests.missions.conftest import REPLY_LOCATE, REPLY_NET_GREEN, RunnerBuild, step_of
from tests.missions.conftest import REPLY_PROPOSAL_BREAKING as REPLY_PROPOSAL

from sonda.missions import MissionError


def test_discard_ends_the_mission_and_leaves_no_step_running(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    mission = built.runner.start("keep the value pinned")
    assert step_of(mission, "proposal").state == "waiting_approval"

    discarded = built.runner.discard(mission.id)

    assert discarded.state == "discarded"
    assert discarded.stop_reason == "discarded"
    assert all(step.state not in ("running", "waiting_approval") for step in discarded.steps)
    assert not Path(mission.worktree).exists()
    with pytest.raises(MissionError, match="approval gate"):
        built.runner.approve(discarded.id)


def test_discard_refuses_an_unknown_mission(build_runner: Callable[..., RunnerBuild]) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])

    with pytest.raises(MissionError, match="unknown mission"):
        built.runner.discard("no-such-mission")


def test_a_behavior_diff_failure_stops_the_mission(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL])
    mission = built.runner.start("change the value")

    stopped = built.runner.approve(mission.id)

    assert stopped.state == "stopped"
    assert stopped.stop_reason == "behavior_diff"
    assert step_of(stopped, "behavior_diff").state == "failed"
