"""The mission record survives the process: reload, refuse and report (T5, S5).

Every transition writes ``mission.json`` under ``<repo>/.sonda/missions/<id>/``;
a runner that never started a mission reloads it for ``get`` and rebuilds what
``approve`` and ``discard`` need, or refuses with a clear error instead of
pretending.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_NET_RED,
    REPLY_PROPOSAL_SAFE,
    RunnerBuild,
    step_of,
)

from sonda.ledger import Ledger
from sonda.llm import FakeProvider, LlmClient
from sonda.missions import Mission, MissionError, MissionRunner


def _fresh_runner(mission_repo: Path, ledger: Ledger, replies: list[str]) -> MissionRunner:
    llm = LlmClient(provider=FakeProvider(replies=replies), model="fake-model")
    return MissionRunner(mission_repo, ledger=ledger, llm=llm)


def test_start_persists_the_record_on_every_transition(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild]
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])

    mission = built.runner.start("keep the value pinned", until="net")

    path = mission_repo / ".sonda" / "missions" / mission.id / "mission.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["mission"]["id"] == mission.id
    assert payload["mission"]["state"] == "net"
    assert payload["mission"]["branch"] == mission.branch
    assert payload["until"] == "net"
    assert payload["target"] == "src/pkg/__init__.py"


def test_a_second_runner_reloads_the_record_and_can_approve(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    mission = built.runner.start("keep the value pinned")

    fresh = _fresh_runner(mission_repo, ledger, [REPLY_PROPOSAL_SAFE])
    reloaded = fresh.get(mission.id)
    assert reloaded is not None
    assert reloaded.id == mission.id
    assert step_of(reloaded, "proposal").state == "waiting_approval"

    finished = fresh.approve(mission.id)

    assert finished.state == "receipt"
    record_path = mission_repo / ".sonda" / "missions" / mission.id / "mission.json"
    payload = json.loads(record_path.read_text(encoding="utf-8"))
    assert payload["mission"]["state"] == "receipt"
    receipt = mission_repo / ".sonda" / "missions" / mission.id / "receipt.md"
    assert receipt.is_file()
    assert finished.receipt_path == str(receipt)


def test_get_returns_none_for_an_id_the_runner_never_saw(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    built.runner.start("keep the value pinned", until="net")

    fresh = MissionRunner(mission_repo, ledger=ledger, llm=None)

    assert fresh.get("0" * 32) is None


def test_get_reports_a_record_it_cannot_read(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    mission = built.runner.start("keep the value pinned", until="net")
    path = mission_repo / ".sonda" / "missions" / mission.id / "mission.json"
    path.write_text("{not json", encoding="utf-8")

    fresh = MissionRunner(mission_repo, ledger=ledger, llm=None)

    with pytest.raises(MissionError, match="unreadable"):
        fresh.get(mission.id)


def test_a_mission_whose_worktree_is_gone_cannot_be_continued(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    mission = built.runner.start("keep the value pinned")
    shutil.rmtree(mission.worktree)

    fresh = _fresh_runner(mission_repo, ledger, [REPLY_PROPOSAL_SAFE])

    with pytest.raises(MissionError, match="no longer exists"):
        fresh.approve(mission.id)


def test_an_escaping_mission_id_is_refused_before_any_file_is_touched(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    built.runner.start("keep the value pinned", until="net")
    fresh = MissionRunner(mission_repo, ledger=ledger, llm=None)

    with pytest.raises(MissionError, match="plain path segment"):
        fresh.approve("../escape")
    with pytest.raises(MissionError, match="plain path segment"):
        fresh.discard("../escape")


def test_a_record_written_before_the_cases_field_still_loads(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    mission = built.runner.start("keep the value pinned", until="net")
    path = mission_repo / ".sonda" / "missions" / mission.id / "mission.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["mission"].pop("cases", None)
    path.write_text(json.dumps(payload), encoding="utf-8")

    fresh = MissionRunner(mission_repo, ledger=ledger, llm=None)

    reloaded = fresh.get(mission.id)
    assert reloaded is not None
    assert reloaded.cases == []


def test_a_mission_that_already_stopped_cannot_be_continued(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_RED])
    mission = built.runner.start("pin a value the repo does not have")

    fresh = MissionRunner(mission_repo, ledger=ledger, llm=None)

    with pytest.raises(MissionError, match="already finished in state stopped"):
        fresh.approve(mission.id)


def test_a_full_mission_keeps_its_evidence_for_the_receipt(
    mission_repo: Path, build_runner: Callable[..., RunnerBuild], ledger: Ledger
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])
    mission = built.runner.start("keep the value pinned")

    fresh = _fresh_runner(mission_repo, ledger, [REPLY_PROPOSAL_SAFE])
    finished = fresh.approve(mission.id)
    assert isinstance(finished, Mission)
    receipt = (mission_repo / ".sonda" / "missions" / mission.id / "receipt.md").read_text(
        encoding="utf-8"
    )
    assert "src/pkg/__init__.py" in receipt
    assert "tests/test_characterisation.py" in receipt
    assert "rewrite the readme" in receipt
