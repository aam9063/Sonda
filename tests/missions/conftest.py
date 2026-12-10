"""Shared fixtures for mission tests: a passing repo, a ledger and a scripted model.

The model is always the `FakeProvider`, so every prompt that leaves the machine
is recorded and every reply is scripted. The repositories come from
`tests.support_repos`: a committed Python project whose suite passes, so a
green net is reachable and a red net is a scripted bad characterisation test.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple

import pytest
from tests import support_repos

from sonda.ledger import Ledger
from sonda.llm import FakeProvider, LlmClient
from sonda.missions import Mission, MissionEvent, MissionRunner, MissionStep

_LOCATE_TARGET = "src/pkg/__init__.py"

_NET_TEST_TEMPLATE = (
    "import sys\n"
    "from pathlib import Path\n"
    "\n"
    "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
    "\n"
    "from pkg import VALUE  # noqa: E402\n"
    "\n"
    "\n"
    "def test_value_is_pinned() -> None:\n"
    "    assert VALUE == {value}\n"
)

REPLY_LOCATE = json.dumps({"target": _LOCATE_TARGET, "reason": "VALUE lives here"})
REPLY_NET_GREEN = json.dumps(
    {
        "path": "tests/test_characterisation.py",
        "content": _NET_TEST_TEMPLATE.format(value=1),
        "rationale": "pins the VALUE constant the repo already has",
    }
)
REPLY_NET_RED = json.dumps(
    {
        "path": "tests/test_characterisation.py",
        "content": _NET_TEST_TEMPLATE.format(value=999),
        "rationale": "pins a value the repo does not have",
    }
)
REPLY_PROPOSAL_SAFE = json.dumps(
    {
        "summary": "rewrite the readme",
        "edits": [{"path": "README.md", "content": "# Changed readme\n"}],
    }
)
REPLY_PROPOSAL_BREAKING = json.dumps(
    {
        "summary": "bump VALUE",
        "edits": [{"path": _LOCATE_TARGET, "content": "VALUE = 2\n"}],
    }
)


class RunnerBuild(NamedTuple):
    """A runner wired to the scripted provider and, optionally, an event capture."""

    runner: MissionRunner
    fake: FakeProvider
    events: list[MissionEvent]


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        yield ledger


@pytest.fixture
def mission_repo(tmp_path: Path) -> Path:
    """A committed Python repository whose test suite passes."""
    return support_repos.passing_python_repo(tmp_path / "repo")


@pytest.fixture
def build_runner(mission_repo: Path, ledger: Ledger) -> Callable[..., RunnerBuild]:
    """Build a runner on the passing repo with the given scripted replies."""

    def build(replies: list[str], *, capture: bool = False) -> RunnerBuild:
        fake = FakeProvider(replies=replies)
        llm = LlmClient(provider=fake, model="fake-model")
        events: list[MissionEvent] = []
        runner = MissionRunner(
            mission_repo,
            ledger=ledger,
            llm=llm,
            emit=events.append if capture else None,
        )
        return RunnerBuild(runner=runner, fake=fake, events=events)

    return build


def step_of(mission: Mission, name: str) -> MissionStep:
    """Return the step called ``name``, failing the test when it is missing."""
    for step in mission.steps:
        if step.name == name:
            return step
    raise AssertionError(f"mission {mission.id} has no step {name}")
