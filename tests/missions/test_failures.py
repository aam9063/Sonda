"""A step that raises still ends the mission in a terminal state instead of leaking."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pytest
from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_NET_RED,
    RunnerBuild,
    step_of,
)

from sonda.llm import LlmClient
from sonda.missions import MissionError, Sandbox, SandboxError
from sonda.models import BaseModel


@pytest.fixture
def sandbox_that_cannot_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the sandbox fail the way a missing interpreter would."""

    def boom(self: Sandbox, argv: Sequence[str], *, timeout_s: float = 120.0) -> None:
        message = "the allowlisted command could not start"
        raise SandboxError(message)

    monkeypatch.setattr(Sandbox, "run", boom)


@pytest.fixture
def sandbox_that_cannot_be_removed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the cleanup fail, which must not change why the mission stopped."""

    def boom(self: Sandbox) -> None:
        message = "could not remove the worktree"
        raise SandboxError(message)

    monkeypatch.setattr(Sandbox, "remove", boom)


def test_a_sandbox_failure_during_the_net_stops_the_mission(
    build_runner: Callable[..., RunnerBuild], sandbox_that_cannot_run: None
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])

    mission = built.runner.start("pin the value")

    assert mission.state == "stopped"
    assert mission.stop_reason == "sandbox_error"
    assert step_of(mission, "net").state == "failed"
    assert "could not start" in step_of(mission, "net").detail


def test_a_model_failure_that_is_not_an_llm_error_still_stops_the_mission(
    build_runner: Callable[..., RunnerBuild], monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom[Schema: BaseModel](self: LlmClient, prompt: str, schema: type[Schema]) -> None:
        message = "the provider took too long"
        raise TimeoutError(message)

    monkeypatch.setattr(LlmClient, "complete_structured", boom)
    built = build_runner([])

    mission = built.runner.start("pin the value")

    assert mission.state == "stopped"
    assert mission.stop_reason == "llm_error"
    assert step_of(mission, "locating").state == "failed"
    assert "too long" in step_of(mission, "locating").detail


def test_a_cleanup_failure_does_not_hide_the_reason_the_mission_stopped(
    build_runner: Callable[..., RunnerBuild], sandbox_that_cannot_be_removed: None
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_RED])

    mission = built.runner.start("pin the value")

    assert mission.state == "stopped"
    assert mission.stop_reason == "red_net"
    assert "worktree kept" in step_of(mission, "net").detail


def test_a_stopped_mission_never_opens_the_gate(
    build_runner: Callable[..., RunnerBuild], sandbox_that_cannot_run: None
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN], capture=True)

    mission = built.runner.start("pin the value")

    assert step_of(mission, "proposal").state == "pending"
    assert "waiting_approval" not in [event.detail for event in built.events]
    with pytest.raises(MissionError):
        built.runner.approve(mission.id)
