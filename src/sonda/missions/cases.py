"""Per-test outcomes for the behaviour diff (S9), read from two channels.

pytest writes the junit report natively and, with ``-v``, prints one line per
test to stdout, so the sandbox's pytest commands gain both and the two are
parsed with the standard library: no new dependency and no custom reporter.
Each side of the table is built from the intersection of the two channels, and
any disagreement refuses the whole table: refusal is a first-class outcome
(``Mission.cases_refusal``), not an empty list, because a table of zero rows
would read as "nothing changed", the opposite of the truth. This raises the
cost of forging the table to keeping two channels in agreement; it is not
unforgeable, and nothing in the UI may claim otherwise.

The report of a run lives outside the worktree, in the mission's record
directory, under an unpredictable per-run name: proposal edits are contained
to the worktree (I-4), so they can neither overwrite the report of the run
before the change nor plant one for the run after it. A report counts as
evidence only when the run itself produced it. An allowlisted command that is
not pytest keeps its command-level result and contributes no cases. Test ids
are redacted on every channel before they are matched or persisted (I-7), and
a report that is missing or unreadable degrades to no cases instead of failing
the mission.
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from sonda.ledger import Ledger
from sonda.models.redact import redact
from sonda.sandbox import AllowedCommand, Sandbox

__all__ = [
    "BehaviorCase",
    "BehaviorDiffRefusal",
    "CaseOutcome",
    "JunitSandbox",
    "RunReport",
    "StreamForgeryError",
    "build_cases",
    "junit_flags",
    "new_report_path",
    "parse_junit",
    "parse_report_stream",
    "parse_verbose_stdout",
    "reconcile",
    "with_junit_report",
]

JUNIT_FAMILY_FLAGS = ("-o", "junit_family=xunit1")
"""Flags pinned so every pytest reports the same junit family."""

_VERBOSE_LINE = re.compile(
    r"^(?P<test_id>.*::.*?)\s+(?P<keyword>PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b"
)
_VERBOSE_OUTCOMES: dict[str, CaseOutcome] = {
    "PASSED": "passed",
    "XPASS": "passed",
    "FAILED": "failed",
    "ERROR": "failed",
    "SKIPPED": "skipped",
    "XFAIL": "skipped",
}

_STREAM_OUTCOMES: dict[str, CaseOutcome] = {
    "passed": "passed",
    "failed": "failed",
    "skipped": "skipped",
}
# The self-describing outcomes the reporter writes on its socket stream.

CaseOutcome = Literal["passed", "failed", "skipped", "missing"]

RefusalSide = Literal["before", "after"]
RefusalReason = Literal[
    "empty_channel",
    "presence_mismatch",
    "outcome_mismatch",
    "stream_forgery",
    "truncated_verbose",
]


class BehaviorDiffRefusal(BaseModel):
    """Why the behaviour diff table was refused instead of shown (T10b).

    Each side of the table is built from two independent channels, the junit
    report pytest writes and the verbose outcomes of its stdout. Any
    disagreement refuses the table and is recorded here, next to ``cases`` so
    the API, the CLI ``--json`` and the receipt can all say why no table
    exists. ``tests`` names the tests involved, already redacted (I-7). A
    refusal raises the cost of forging the table to keeping two channels in
    agreement; it does not make the table unforgeable. When the verbose
    channel reached the excerpt cap, ``truncated_verbose`` names a machine
    limit instead of accusing the channels of disagreeing; refusal and no
    table either way.
    """

    side: RefusalSide
    reason: RefusalReason
    tests: list[str] = Field(default_factory=list[str])


def junit_flags(report_path: Path) -> tuple[str, ...]:
    """The pytest flags a measured run gains: the report path and verbose output.

    ``-v`` makes pytest print one line per test to stdout, the second channel
    behind a side of the behaviour table: the sandbox captures it in the run's
    excerpt while the junit report is written separately.
    """
    return (*JUNIT_FAMILY_FLAGS, f"--junitxml={report_path}", "-v")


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
    as evidence. One of the two channels behind a side of the table; the other
    is the run's verbose stdout, and :func:`reconcile` refuses the table when
    the two disagree. Residual limit: forgeries from code running inside the
    pytest process must keep both channels in agreement, which is a higher
    cost, not an impossibility.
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

    The ids are left unredacted here so :func:`reconcile` can align this
    channel with the verbose stdout by redacted id; a missing or malformed
    report is an empty map, never an error: a run without junit data simply
    contributes no cases (or refuses when the other channel is not empty).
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


def parse_report_stream(text: str) -> dict[str, CaseOutcome]:
    """Map test id to outcome from the reporter's socket stream (F3).

    The third channel behind a side of the behaviour table: the Sonda reporter
    emits one line per test, ``<test id>\t<outcome>``, as each test finishes,
    and the parent reads it over a loopback socket while the run happens. A
    test id may appear exactly once; a duplicate is a forgery, because an
    honest reporter never emits two lines for the same test, so it raises
    instead of letting a later line override an earlier one. Ids come back
    redacted (I-7), like the verbose channel, so the three channels are
    compared on the same shape. Lines that do not parse are not evidence, and
    an empty stream against a non-empty side is refused downstream.
    """
    results: dict[str, CaseOutcome] = {}
    for line in text.splitlines():
        raw_id, separator, raw_outcome = line.partition("\t")
        if not separator:
            continue
        outcome = _STREAM_OUTCOMES.get(raw_outcome)
        if outcome is None:
            continue
        test_id = redact(raw_id)
        if test_id in results:
            raise StreamForgeryError(test_id)
        results[test_id] = outcome
    return results


class StreamForgeryError(ValueError):
    """The reporter stream held a duplicate test, a forgery, not an honest run."""


def parse_verbose_stdout(text: str) -> dict[str, CaseOutcome]:
    """Map test id to outcome from pytest's verbose output lines.

    The second channel behind a side of the behaviour table (T10b): with
    ``-v`` pytest prints one line per test, the sandbox captures the output in
    the run's excerpt and redacts it, so ids come back redacted here too.
    Lines that name no test (the session header, the totals) are not evidence.
    """
    results: dict[str, CaseOutcome] = {}
    for line in text.splitlines():
        match = _VERBOSE_LINE.match(line.strip())
        if match is None:
            continue
        outcome = _VERBOSE_OUTCOMES.get(match["keyword"])
        if outcome is not None:
            results[redact(match["test_id"])] = outcome
    return results


def reconcile(
    side: RefusalSide,
    junit: dict[str, CaseOutcome],
    verbose: dict[str, CaseOutcome],
    *,
    verbose_truncated: bool = False,
    stream: dict[str, CaseOutcome] | None = None,
) -> dict[str, CaseOutcome] | BehaviorDiffRefusal:
    """One side's outcomes where every channel agrees, a refusal otherwise.

    The junit report and the verbose stdout are the two channels pytest leaves
    behind; the stream is the third channel the Sonda reporter emitted to the
    parent over a loopback socket while the run happened (F3). The side counts
    only where the two legacy channels agree, and then only where the stream
    agrees with them. A test present in one channel and not in another, two
    different outcomes for the same test, or one channel empty while another is
    not, refuses the table with its reason and the redacted tests involved
    (I-7). Two empty channels agree on no evidence at all, which is the degrade
    path where no allowlisted command measured tests: no cases and no refusal.

    An outcome mismatch on a test every channel can see is an accusation and
    wins, because it is provable. A verbose channel that reached the sandbox's
    excerpt cap refuses the side as ``truncated_verbose`` whatever the sets
    say: a truncated channel cannot prove that a test is absent. The stream is
    never truncated, because the parent reads it from a socket that is not
    capped, so it is the channel that pins the other two.
    """
    agreed = _reconcile_two(side, junit, verbose, verbose_truncated=verbose_truncated)
    if isinstance(agreed, BehaviorDiffRefusal):
        return agreed
    if stream is None:
        return agreed
    return _reconcile_stream(side, stream, agreed)


def _reconcile_two(
    side: RefusalSide,
    junit: dict[str, CaseOutcome],
    verbose: dict[str, CaseOutcome],
    *,
    verbose_truncated: bool,
) -> dict[str, CaseOutcome] | BehaviorDiffRefusal:
    """The two legacy channels must agree before the stream is consulted."""
    junit_ids: dict[str, CaseOutcome] = {
        redact(test_id): outcome for test_id, outcome in junit.items()
    }
    if not junit_ids and not verbose:
        return {}
    if not junit_ids or not verbose:
        present = junit_ids or verbose
        return BehaviorDiffRefusal(side=side, reason="empty_channel", tests=sorted(present))
    disagreement = sorted(
        test_id
        for test_id in set(junit_ids) & set(verbose)
        if junit_ids[test_id] != verbose[test_id]
    )
    if disagreement:
        return BehaviorDiffRefusal(side=side, reason="outcome_mismatch", tests=disagreement)
    if verbose_truncated:
        return BehaviorDiffRefusal(
            side=side, reason="truncated_verbose", tests=sorted(set(junit_ids) ^ set(verbose))
        )
    if set(junit_ids) != set(verbose):
        return BehaviorDiffRefusal(
            side=side,
            reason="presence_mismatch",
            tests=sorted(set(junit_ids) ^ set(verbose)),
        )
    return junit_ids


def _reconcile_stream(
    side: RefusalSide,
    stream: dict[str, CaseOutcome],
    agreed: dict[str, CaseOutcome],
) -> dict[str, CaseOutcome] | BehaviorDiffRefusal:
    """The reporter stream must agree with the two channels that already agreed.

    The stream is Sonda's own channel, read from a socket while the run
    happened, so a disagreement here is a forgery or a machine failure, never
    an honest difference: it refuses the side either way. An empty stream
    against a non-empty agreement is the reporter not having fired, which is
    the empty-channel refusal of the two-channel case.
    """
    if not stream and not agreed:
        return {}
    if not stream or not agreed:
        present = stream or agreed
        return BehaviorDiffRefusal(side=side, reason="empty_channel", tests=sorted(present))
    disagreement = sorted(
        test_id for test_id in set(stream) & set(agreed) if stream[test_id] != agreed[test_id]
    )
    if disagreement:
        return BehaviorDiffRefusal(side=side, reason="outcome_mismatch", tests=disagreement)
    if set(stream) != set(agreed):
        return BehaviorDiffRefusal(
            side=side,
            reason="presence_mismatch",
            tests=sorted(set(stream) ^ set(agreed)),
        )
    return agreed


def build_cases(
    before: dict[str, CaseOutcome],
    after: dict[str, CaseOutcome],
    proposed_paths: list[str],
) -> list[BehaviorCase]:
    """Match the two runs by already-redacted test id, in the order of the after run.

    A test that ran before and not after keeps its row with ``after="missing"``:
    a case the change made disappear must be shown, never dropped. Ids arrive
    redacted from both channels, and ``redact`` is applied once more here since
    it is idempotent, so no raw id is ever persisted (I-7).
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
