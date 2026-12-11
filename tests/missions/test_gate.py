"""The approval gate: only `approve` passes it, and only while it is waiting (I-9)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_PROPOSAL_SAFE,
    RunnerBuild,
    step_of,
)

from sonda.missions import MissionError


def test_start_waits_at_the_gate_and_only_approve_passes_it(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])

    mission = built.runner.start("keep the value pinned")

    assert mission.state == "net"
    assert step_of(mission, "proposal").state == "waiting_approval"
    assert [step.state for step in mission.steps[:3]] == ["passed", "passed", "passed"]
    assert len(built.fake.requests) == 2

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert step_of(finished, "proposal").state == "passed"
    assert len(built.fake.requests) == 3


def test_approve_refuses_an_unknown_mission(build_runner: Callable[..., RunnerBuild]) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])

    with pytest.raises(MissionError, match="unknown mission"):
        built.runner.approve("no-such-mission")


def test_approve_refuses_a_mission_not_waiting_at_the_gate(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned", until="net")

    with pytest.raises(MissionError, match="approval gate"):
        built.runner.approve(mission.id)


def test_approve_refuses_a_second_time_after_the_gate(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned")
    built.runner.approve(mission.id)

    with pytest.raises(MissionError, match="approval gate"):
        built.runner.approve(mission.id)


def test_get_returns_the_mission_and_none_for_an_unknown_id(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    mission = built.runner.start("keep the value pinned", until="net")

    assert built.runner.get(mission.id) is mission
    assert built.runner.get("missing") is None
