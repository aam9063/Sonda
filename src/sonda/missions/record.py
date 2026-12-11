"""The persisted mission record under ``<repo>/.sonda/missions/<id>/``.

A mission outlives the process that started it, so every transition is written
to ``mission.json`` and a later runner reloads it for ``get``, ``approve`` and
``discard``. The record holds the full ``Mission`` payload plus what a
continuation needs: the ``until`` target, the located target, the event
sequence and the evidence the receipt will quote. Path handling mirrors the
sandbox: a mission id is one plain path segment and everything stays inside
the repository (I-4).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from sonda.missions.cases import CaseOutcome

if TYPE_CHECKING:
    from sonda.missions import Mission

__all__ = [
    "MissionClaimLine",
    "MissionEvidence",
    "MissionRecord",
    "MissionRecordError",
    "MissionUntil",
    "UnknownMissionError",
    "load_record",
    "receipt_file",
    "record_dir",
    "save_record",
]

MissionUntil = Literal["net", "proposal", "receipt"]

_MISSION_ID_ERROR = (
    "a mission id must be one plain path segment: no separators, no '..' and no absolute path"
)


class MissionRecordError(RuntimeError):
    """The persisted record of a mission cannot be read or written."""


class UnknownMissionError(MissionRecordError):
    """No record of this mission exists where this runner looks."""


class MissionClaimLine(BaseModel):
    """One claim the mission recorded, quoted in the receipt with its basis."""

    statement: str
    tag: str
    basis: str
    runs: list[str] = Field(default_factory=list[str])


class MissionEvidence(BaseModel):
    """What the runner gathered while walking, enough to render the receipt.

    ``before_report`` is the name of the net run's junit report inside the
    mission's record directory, and ``before_report_started`` the moment that
    run started, so a later process can attribute the before side of the
    behaviour diff to the run that produced it. ``before_verbose`` is the
    same run's second channel, its verbose outcomes keyed by already-redacted
    test id (I-7), and ``before_verbose_truncated`` says whether that channel
    reached the sandbox's excerpt cap, so the rebuilt before side refuses as a
    machine limit exactly where a first-process run would have.
    """

    locate_call_id: str = ""
    target_reason: str = ""
    impact_detail: str = ""
    net_path: str = ""
    net_rationale: str = ""
    net_call_id: str = ""
    proposal_summary: str = ""
    proposal_call_id: str = ""
    proposal_paths: list[str] = Field(default_factory=list[str])
    before_report: str = ""
    before_report_started: float = 0.0
    before_verbose: dict[str, CaseOutcome] = Field(default_factory=dict[str, CaseOutcome])
    before_verbose_truncated: bool = False
    before_stream: dict[str, CaseOutcome] = Field(default_factory=dict[str, CaseOutcome])
    before_stream_forgery: str = ""
    claims: list[MissionClaimLine] = Field(default_factory=list[MissionClaimLine])


class MissionRecord(BaseModel):
    """Everything a later process needs to continue one mission."""

    mission: Mission
    until: MissionUntil
    target: str = ""
    seq: int = 0
    evidence: MissionEvidence = Field(default_factory=MissionEvidence)


def validate_mission_id(mission_id: str) -> str:
    """Return ``mission_id`` when it is one plain path segment, raise otherwise."""
    if (
        not mission_id
        or Path(mission_id).is_absolute()
        or "/" in mission_id
        or "\\" in mission_id
        or ".." in mission_id
    ):
        raise MissionRecordError(_MISSION_ID_ERROR)
    return mission_id


def record_dir(repo: Path, mission_id: str) -> Path:
    """The record directory of a mission, resolved and kept inside the repo (I-4)."""
    validate_mission_id(mission_id)
    directory = (Path(repo) / ".sonda" / "missions" / mission_id).resolve()
    if not directory.is_relative_to(Path(repo).resolve()):
        raise MissionRecordError(_MISSION_ID_ERROR)
    return directory


def record_file(repo: Path, mission_id: str) -> Path:
    """The ``mission.json`` file of a mission."""
    return record_dir(repo, mission_id) / "mission.json"


def receipt_file(repo: Path, mission_id: str) -> Path:
    """The ``receipt.md`` file of a mission."""
    return record_dir(repo, mission_id) / "receipt.md"


def save_record(repo: Path, record: MissionRecord) -> None:
    """Write the record of a mission, replacing whatever the last transition left."""
    try:
        directory = record_dir(repo, record.mission.id)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "mission.json").write_text(
            record.model_dump_json(), encoding="utf-8", newline="\n"
        )
    except OSError as error:
        raise MissionRecordError(
            f"could not write the record of mission {record.mission.id}: {_one_line(error)}"
        ) from error


def load_record(repo: Path, mission_id: str) -> MissionRecord:
    """Load and validate the record of a mission.

    Raises :class:`UnknownMissionError` when no record exists (or the id can
    never name one) and :class:`MissionRecordError` when the file exists but
    cannot be read as a record.
    """
    try:
        path = record_file(repo, mission_id)
    except MissionRecordError as error:
        raise UnknownMissionError(str(error)) from error
    if not path.is_file():
        raise UnknownMissionError(f"unknown mission {mission_id}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return MissionRecord.model_validate(payload)
    except (OSError, ValueError) as error:
        raise MissionRecordError(
            f"the record of mission {mission_id} is unreadable: {_one_line(error)}"
        ) from error


def _one_line(error: BaseException) -> str:
    text = str(error).strip() or type(error).__name__
    return text.splitlines()[0]
