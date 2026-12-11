"""The `until` target: where a mission stops and what it may never ask for."""

from __future__ import annotations

from collections.abc import Callable

from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_PROPOSAL_SAFE,
    RunnerBuild,
    step_of,
)


def test_until_net_stops_right_after_the_net_result(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])

    mission = built.runner.start("keep the value pinned", until="net")

    assert mission.state == "net"
    assert [step.state for step in mission.steps] == [
        "passed",
        "passed",
        "passed",
        "pending",
        "pending",
        "pending",
    ]
    assert len(built.fake.requests) == 2


def test_until_proposal_reaches_the_proposal_step_after_approval(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])

    mission = built.runner.start("keep the value pinned", until="proposal")
    assert step_of(mission, "proposal").state == "waiting_approval"

    approved = built.runner.approve(mission.id)
    assert approved.state == "proposal"
    assert step_of(approved, "proposal").state == "passed"
    assert step_of(approved, "behavior_diff").state == "pending"
    assert len(built.fake.requests) == 3
