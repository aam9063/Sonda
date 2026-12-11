"""The receipt a person reads before deciding to keep a mission's change.

The receipt states evidence only: what was asked, where the change starts, the
measured blast radius, the characterisation test and the runs that prove it,
the proposed change with the model call that produced it, the behaviour after
the change, and every claim with its tag and basis. The whole document is
redacted before it is written, so a secret that reached a model answer can
never reach the receipt (I-7).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from sonda.missions.record import MissionRecord, MissionRecordError, record_dir
from sonda.models.redact import redact

if TYPE_CHECKING:
    from sonda.missions import Mission

__all__ = ["render_receipt", "write_receipt"]


def write_receipt(record: MissionRecord, repo: Path) -> Path:
    """Render the receipt of a mission, redact it and write it next to its record."""
    try:
        directory = record_dir(repo, record.mission.id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "receipt.md"
        path.write_text(render_receipt(record), encoding="utf-8", newline="\n")
    except OSError as error:
        raise MissionRecordError(
            f"could not write the receipt of mission {record.mission.id}: {_one_line(error)}"
        ) from error
    return path


def render_receipt(record: MissionRecord) -> str:
    """Return the receipt of a mission as redacted markdown."""
    mission = record.mission
    evidence = record.evidence
    blocks = [
        "# Mission receipt",
        "",
        f"Mission: {mission.id}",
        f"Branch: {mission.branch}",
        f"Worktree: {mission.worktree}",
        "",
        "## What was asked",
        "",
        f"Intent: {mission.intent}",
        f"Depth: run until {record.until}",
        "",
        "## Where the change starts",
        "",
        f"Target: {record.target}",
        f"Why: {evidence.target_reason or 'the model gave no reason'}",
        _call_line(evidence.locate_call_id, "located by"),
        "",
        "## Blast radius",
        "",
        evidence.impact_detail or "no impact was measured",
        "",
        "## Characterisation test",
        "",
        f"File: {evidence.net_path or 'none'}",
        f"Rationale: {evidence.net_rationale or 'none'}",
        _call_line(evidence.net_call_id, "written by"),
        *_run_lines(
            mission,
            "net",
            "Runs that prove the suite is green on the untouched worktree",
        ),
        "",
        "## Proposed change",
        "",
        f"Summary: {evidence.proposal_summary or 'none'}",
        _call_line(evidence.proposal_call_id, "produced by"),
        *_path_lines("Files rewritten in the worktree", evidence.proposal_paths),
        "",
        "## Behaviour after the change",
        "",
        _step_detail(mission, "behavior_diff"),
        *_refusal_lines(mission),
        *_run_lines(
            mission,
            "behavior_diff",
            "Runs that prove the suite is green with the change applied",
        ),
        "",
        "## Claims",
        "",
        *_claim_lines(record),
    ]
    return redact("\n".join(blocks) + "\n")


def _call_line(call_id: str, role: str) -> str:
    return f"Model call: llm:{call_id} ({role} the model)" if call_id else "Model call: none"


def _step_detail(mission: Mission, name: str) -> str:
    for step in mission.steps:
        if step.name == name:
            return f"Detail: {step.detail or 'none'}"
    return "Detail: none"


def _refusal_lines(mission: Mission) -> list[str]:
    """Why no behaviour table exists, when the mission refused it (T10b)."""
    refusal = mission.cases_refusal
    if refusal is None:
        return []
    named = ", ".join(refusal.tests) if refusal.tests else "no test named"
    return [f"Refused: {refusal.reason} on the {refusal.side} side ({named})"]


def _run_lines(mission: Mission, name: str, header: str) -> list[str]:
    for step in mission.steps:
        if step.name == name:
            if not step.run_ids:
                return [f"{header}: none"]
            return [f"{header}:", *[f"- run {run_id}" for run_id in step.run_ids]]
    return [f"{header}: none"]


def _path_lines(header: str, paths: list[str]) -> list[str]:
    if not paths:
        return [f"{header}: none"]
    return [f"{header}:", *[f"- {path}" for path in paths]]


def _claim_lines(record: MissionRecord) -> list[str]:
    claims = record.evidence.claims
    if not claims:
        return ["- none"]
    lines: list[str] = []
    for claim in claims:
        runs = " ".join(claim.runs)
        suffix = f", runs: {runs}" if runs else ""
        lines.append(f"- {claim.statement} (tag: {claim.tag}, basis: {claim.basis}{suffix})")
    return lines


def _one_line(error: BaseException) -> str:
    text = str(error).strip() or type(error).__name__
    return text.splitlines()[0]
