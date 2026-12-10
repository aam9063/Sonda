"""Events: one per transition, `seq` strictly increasing from 1 (I-9 streaming)."""

from __future__ import annotations

from collections.abc import Callable

from tests.missions.conftest import REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE, RunnerBuild


def test_one_event_per_transition_with_strictly_increasing_seq(
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE], capture=True)

    mission = built.runner.start("keep the value pinned")
    built.runner.approve(mission.id)

    assert [(event.state, event.step) for event in built.events] == [
        ("locating", "locating"),
        ("impact", "locating"),
        ("impact", "impact"),
        ("net", "impact"),
        ("net", "net"),
        ("net", "net"),
        ("net", "proposal"),
        ("proposal", "proposal"),
        ("behavior_diff", "proposal"),
        ("behavior_diff", "behavior_diff"),
        ("receipt", "behavior_diff"),
        ("receipt", "receipt"),
        ("receipt", "receipt"),
    ]
    assert [event.seq for event in built.events] == list(range(1, len(built.events) + 1))
    assert all(event.mission_id == mission.id for event in built.events)
    assert all(event.detail for event in built.events)


def test_discard_appends_one_terminal_event(build_runner: Callable[..., RunnerBuild]) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN], capture=True)

    mission = built.runner.start("keep the value pinned")
    built.runner.discard(mission.id)

    assert built.events[-1].state == "discarded"
    assert built.events[-1].step == "proposal"
    assert [event.seq for event in built.events] == list(range(1, len(built.events) + 1))
