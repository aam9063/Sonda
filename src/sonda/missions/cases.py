"""Per-test outcomes for the behaviour diff (S9), read from pytest's junit XML.

pytest writes the report natively, so the sandbox's pytest commands gain
``--junitxml`` and the XML is parsed with the standard library: no new
dependency and no custom reporter. An allowlisted command that is not pytest
keeps its command-level result and contributes no cases. Test ids are redacted
only when they are persisted (I-7), and a report that is missing or unreadable
degrades to no cases instead of failing the mission.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel

from sonda.models.redact import redact
from sonda.sandbox import AllowedCommand, Sandbox

__all__ = [
    "JUNIT_REPORT_NAME",
    "BehaviorCase",
    "JunitSandbox",
    "build_cases",
    "parse_junit",
    "with_junit_report",
]

JUNIT_REPORT_NAME = ".sonda-behavior-junit.xml"
"""Where the junit report of a step lives, inside the mission's worktree."""

JUNIT_FLAGS = ("-o", "junit_family=xunit1", f"--junitxml={JUNIT_REPORT_NAME}")
"""Flags pinned so every pytest reports the same junit family and file."""

CaseOutcome = Literal["passed", "failed", "skipped", "missing"]


class BehaviorCase(BaseModel):
    """One test's outcome before and after the proposed change (S9).

    ``requested`` is a heuristic that compares the test's file with the paths
    the model proposed to edit, so it is an ``inferred`` fact, never confirmed.
    """

    test: str
    before: CaseOutcome
    after: CaseOutcome
    requested: bool = False


class JunitSandbox(Sandbox):
    """A sandbox whose pytest commands also write the junit report of the step."""

    def allowlist(self) -> list[AllowedCommand]:
        return [with_junit_report(command) for command in super().allowlist()]


def with_junit_report(command: AllowedCommand) -> AllowedCommand:
    """Return ``command`` with the junit report appended when it runs pytest."""
    if command.key != "pytest":
        return command
    return command.model_copy(update={"argv": (*command.argv, *JUNIT_FLAGS)})


def parse_junit(path: Path) -> dict[str, CaseOutcome]:
    """Map raw test id to outcome (``passed``, ``failed`` or ``skipped``).

    The ids are left unredacted here so ``build_cases`` can match the two runs
    by the same key; it redacts them right before they are persisted (I-7). A
    missing or malformed report is an empty map, never an error: a run without
    junit data simply contributes no cases.
    """
    try:
        # S314: a defusedxml dependency is out of scope here (T10); the report is
        # written by the engine's own pytest run inside the worktree, and a
        # malformed report degrades to no cases instead of failing the mission.
        root = ET.parse(path).getroot()  # noqa: S314  # reason above
    except (OSError, ET.ParseError):
        return {}
    results: dict[str, CaseOutcome] = {}
    for element in root.iter("testcase"):
        test_id = _test_id(element)
        if test_id is not None:
            results[test_id] = _outcome(element)
    return results


def build_cases(
    before: dict[str, CaseOutcome],
    after: dict[str, CaseOutcome],
    proposed_paths: list[str],
) -> list[BehaviorCase]:
    """Match the two runs by test id, in the order of the after run.

    ``requested`` is a heuristic that compares the test's file with the paths
    the model proposed to edit, so it is an ``inferred`` fact, never confirmed.
    """
    requested = {_posix(path) for path in proposed_paths}
    cases: list[BehaviorCase] = []
    for test_id, after_outcome in after.items():
        file_path = test_id.split("::", 1)[0]
        cases.append(
            BehaviorCase(
                test=redact(test_id),
                before=before.get(test_id, "missing"),
                after=after_outcome,
                requested=file_path in requested,
            )
        )
    return cases


def _posix(path: str) -> str:
    return PurePosixPath(path.replace("\\", "/")).as_posix()


def _test_id(element: ET.Element) -> str | None:
    """The raw pytest node id of a testcase, or None when it has no name.

    The ``file`` attribute is the stable part of the id across the two runs;
    the class part is recovered from ``classname`` by stripping the module
    prefix, and a report without one falls back to ``file::name``.
    """
    name = element.get("name")
    if not name:
        return None
    file_attr = element.get("file")
    if not file_attr:
        classname = element.get("classname") or ""
        return f"{classname}::{name}" if classname else name
    file_path = file_attr.replace("\\", "/")
    module = file_path.removesuffix(".py").replace("/", ".")
    classname = element.get("classname") or ""
    if module and classname.startswith(f"{module}."):
        return f"{file_path}::{classname[len(module) + 1 :]}::{name}"
    return f"{file_path}::{name}"


def _outcome(element: ET.Element) -> CaseOutcome:
    if element.find("skipped") is not None:
        return "skipped"
    if element.find("failure") is not None or element.find("error") is not None:
        return "failed"
    return "passed"
