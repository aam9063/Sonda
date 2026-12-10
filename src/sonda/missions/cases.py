"""Per-test outcomes for the behaviour diff (S9), read from pytest's junit XML.

pytest writes the report natively, so the sandbox's pytest commands gain
``--junitxml`` and the XML is parsed with the standard library: no new
dependency and no custom reporter. The report of a run lives outside the
worktree, in the mission's record directory, under an unpredictable per-run
name: proposal edits are contained to the worktree (I-4), so they can neither
overwrite the report of the run before the change nor plant one for the run
after it. A report counts as evidence only when the run itself produced it. An
allowlisted command that is not pytest keeps its command-level result and
contributes no cases. Test ids are redacted only when they are persisted (I-7),
and a report that is missing or unreadable degrades to no cases instead of
failing the mission.
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel

from sonda.ledger import Ledger
from sonda.models.redact import redact
from sonda.sandbox import AllowedCommand, Sandbox

__all__ = [
    "BehaviorCase",
    "CaseOutcome",
    "JunitSandbox",
    "RunReport",
    "build_cases",
    "junit_flags",
    "new_report_path",
    "parse_junit",
    "with_junit_report",
]

JUNIT_FAMILY_FLAGS = ("-o", "junit_family=xunit1")
"""Flags pinned so every pytest reports the same junit family."""

CaseOutcome = Literal["passed", "failed", "skipped", "missing"]


def junit_flags(report_path: Path) -> tuple[str, ...]:
    """The pytest flags that aim the junit report of a run at ``report_path``."""
    return (*JUNIT_FAMILY_FLAGS, f"--junitxml={report_path}")


def new_report_path(directory: Path) -> Path:
    """An unpredictable per-run report path inside ``directory``.

    A fresh name per run means the report of an earlier run can never stand in
    for the evidence of a later one.
    """
    return directory / f"junit-{uuid4().hex}.xml"


class BehaviorCase(BaseModel):
    """One test's outcome before and after the proposed change (S9).

    ``requested`` is a heuristic that compares the test's file with the paths
    the model proposed to edit, so it is an ``inferred`` fact, never confirmed.
    """

    test: str
    before: CaseOutcome
    after: CaseOutcome
    requested: bool = False


class RunReport:
    """The junit report of one run, kept outside the worktree and attributed to it.

    A report counts as evidence of a run only when that run produced it: its
    modification time must not predate the run's start, so a file planted
    before the run or left over from an earlier one is treated as absent, never
    as evidence. Residual limit: the tested code shares the pytest process, so
    code it runs can still find the report through ``sys.argv`` and overwrite
    it during the run itself; closing that needs a reporter outside the tested
    process.
    """

    def __init__(self, path: Path, *, started_at: float | None = None) -> None:
        self.path = path
        self.started_at = started_at

    def begin_run(self) -> None:
        """Mark the moment the run that must produce this report starts."""
        self.started_at = time.time()

    def parse(self) -> dict[str, CaseOutcome]:
        """The report's cases, or an empty map unless this run produced it.

        A coarse filesystem clock can only push a genuine report to absent,
        which is the safe direction.
        """
        if self.started_at is None:
            return {}
        try:
            modified = self.path.stat().st_mtime
        except OSError:
            return {}
        if modified < self.started_at:
            return {}
        return parse_junit(self.path)


class JunitSandbox(Sandbox):
    """A sandbox whose pytest commands also write the junit report of the run.

    The mission runner points each side's report at a fresh path outside the
    worktree with :meth:`begin_report` before the runs of that side happen.
    """

    def __init__(
        self,
        repo: Path,
        *,
        ledger: Ledger,
        allowlist: Sequence[AllowedCommand] | None = None,
    ) -> None:
        super().__init__(repo, ledger=ledger, allowlist=allowlist)
        self._report_path: Path | None = None

    def begin_report(self, report_path: Path) -> None:
        """Aim the junit flags of the coming runs at ``report_path``."""
        self._report_path = report_path

    def allowlist(self) -> list[AllowedCommand]:
        return [with_junit_report(command, self._report_path) for command in super().allowlist()]


def with_junit_report(command: AllowedCommand, report_path: Path | None) -> AllowedCommand:
    """Return ``command`` with the junit report appended when it runs pytest."""
    if command.key != "pytest" or report_path is None:
        return command
    return command.model_copy(update={"argv": (*command.argv, *junit_flags(report_path))})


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

    A test that ran before and not after keeps its row with ``after="missing"``:
    a case the change made disappear must be shown, never dropped.
    ``requested`` is a heuristic that compares the test's file with the paths
    the model proposed to edit, so it is an ``inferred`` fact, never confirmed.
    """
    requested = {_posix(path) for path in proposed_paths}
    cases = [
        _case(test_id, before.get(test_id, "missing"), after_outcome, requested)
        for test_id, after_outcome in after.items()
    ]
    cases.extend(
        _case(test_id, before_outcome, "missing", requested)
        for test_id, before_outcome in before.items()
        if test_id not in after
    )
    return cases


def _case(
    test_id: str,
    before: CaseOutcome,
    after: CaseOutcome,
    requested: set[str],
) -> BehaviorCase:
    file_path = test_id.split("::", 1)[0]
    return BehaviorCase(
        test=redact(test_id),
        before=before,
        after=after,
        requested=file_path in requested,
    )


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
