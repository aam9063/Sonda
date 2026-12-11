"""Mission state machine with human gates.

The runner walks `locating -> impact -> net -> proposal -> behavior_diff ->
receipt` and owns no policy of its own. The net is the characterisation test
the model wrote, judged by running the allowlisted suite inside the mission
worktree (I-4, I-5): green opens the approval gate, red stops the mission with
`red_net` and the model is never asked for a proposal (I-6). The gate is passed
only by `MissionRunner.approve`, which lives on no machine surface (I-9).

Everything the model produces is written inside the worktree, and any model
output recorded as evidence goes through the ledger with an `llm:` basis and
the `inferred` tag (I-1); the ledger itself refuses anything else. Every
transition is persisted to `<repo>/.sonda/missions/<id>/mission.json` and a
mission that reaches `receipt` gets `receipt.md` in the same directory, redacted
before it is written (I-7). A later runner reloads the record, and `approve`
or `discard` refuse with a clear error when the mission cannot be continued.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
)

from sonda.graph import RepositoryMap, build_map
from sonda.history import analyze_history
from sonda.impact import impact_of
from sonda.ledger import Ledger
from sonda.llm import LlmClient, LlmResponse
from sonda.missions.cases import (
    BehaviorCase,
    BehaviorDiffRefusal,
    CaseOutcome,
    JunitSandbox,
    RunReport,
    StreamForgeryError,
    build_cases,
    new_report_path,
    parse_report_stream,
    parse_verbose_stdout,
    reconcile,
)
from sonda.missions.receipt import write_receipt
from sonda.missions.record import (
    MissionClaimLine,
    MissionEvidence,
    MissionRecord,
    MissionRecordError,
    MissionUntil,
    UnknownMissionError,
    load_record,
    record_dir,
    save_record,
)
from sonda.models import Claim, Run
from sonda.sandbox import EXCERPT_LIMIT, AllowedCommand, Sandbox, SandboxError, slugify
from sonda.scan import scan_repository

__all__ = [
    "BehaviorCase",
    "BehaviorDiffRefusal",
    "Mission",
    "MissionError",
    "MissionEvent",
    "MissionRunner",
    "MissionState",
    "MissionStep",
    "MissionStepName",
    "MissionUntil",
]

MissionState = Literal[
    "locating",
    "impact",
    "net",
    "proposal",
    "behavior_diff",
    "receipt",
    "stopped",
    "discarded",
]
MissionStepName = Literal["locating", "impact", "net", "proposal", "behavior_diff", "receipt"]
StepStatus = Literal["pending", "running", "passed", "failed", "waiting_approval"]

_STEP_ORDER: tuple[MissionStepName, ...] = (
    "locating",
    "impact",
    "net",
    "proposal",
    "behavior_diff",
    "receipt",
)
_TERMINAL_STATES: tuple[MissionState, ...] = ("stopped", "discarded", "receipt")
_UNTIL_VALUES: tuple[MissionUntil, ...] = ("net", "proposal", "receipt")

_NO_LLM_MESSAGE = (
    "missions need a model to locate the target, write the characterisation "
    "test and propose the change: --no-llm loses missions (BRIEF 8.1)"
)
_MAX_PROMPT_PATHS = 200


class MissionError(RuntimeError):
    """The request cannot be served: unknown id, wrong state or no model configured."""


class MissionStep(BaseModel):
    """One step of the pipeline and the evidence it collected."""

    name: MissionStepName
    state: StepStatus = "pending"
    detail: str = ""
    run_ids: list[str] = Field(default_factory=list[str])


class MissionEvent(BaseModel):
    """One transition of a mission, streamed to the API as it happens."""

    mission_id: str
    seq: int
    state: MissionState
    step: MissionStepName
    detail: str
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Mission(BaseModel):
    """The full record of one mission, as the CLI and the API show it.

    ``cases`` holds the per-test behaviour diff of S9, with ids redacted (I-7);
    it stays empty when no allowlisted command produced a per-test report, and
    also when the two channels behind a side disagree: a refused table is a
    first-class outcome, so ``cases_refusal`` says which side refused and why,
    and stays None while the table was agreed by both channels. An empty
    ``cases`` list without a refusal genuinely means no test was measured.
    """

    id: str
    intent: str
    state: MissionState = "locating"
    branch: str = ""
    worktree: str = ""
    stop_reason: str | None = None
    steps: list[MissionStep] = Field(default_factory=list[MissionStep])
    receipt_path: str | None = None
    cases: list[BehaviorCase] = Field(default_factory=list[BehaviorCase])
    cases_refusal: BehaviorDiffRefusal | None = None

    @model_serializer(mode="wrap")
    def _without_unset_refusal(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Serialize the refusal only when one exists.

        A payload without a refusal keeps exactly the keys it always had, so
        every client that reads ``cases`` keeps working unchanged; a refused
        payload carries ``cases_refusal`` instead of implying that nothing
        changed through an empty list.
        """
        payload = handler(self)
        if payload.get("cases_refusal") is None:
            payload.pop("cases_refusal", None)
        return payload


MissionRecord.model_rebuild()


class _LocateAnswer(BaseModel):
    """Where the model would start a change for the intent."""

    target: str
    reason: str = ""


class _CharacterisationTest(BaseModel):
    """A test the model wrote to pin the current behaviour."""

    path: str
    content: str
    rationale: str = ""


class _ProposedEdit(BaseModel):
    """One file the model proposes to rewrite, with its full new content."""

    path: str
    content: str


class _Proposal(BaseModel):
    """The change the model proposes once the net is green."""

    summary: str
    edits: list[_ProposedEdit] = Field(min_length=1)


class _MissionRecord:
    """Everything the runner needs to continue one mission after the gate."""

    def __init__(
        self,
        mission: Mission,
        *,
        until: MissionUntil,
        sandbox: Sandbox,
    ) -> None:
        self.mission = mission
        self.until: MissionUntil = until
        self.sandbox = sandbox
        self.seq = 0
        self.target = ""
        self.evidence = MissionEvidence()
        self.before_report: RunReport | None = None


class MissionRunner:
    """Starts missions and walks them to their `until` target, one gate at a time."""

    def __init__(
        self,
        repo: Path,
        *,
        ledger: Ledger,
        llm: LlmClient | None,
        emit: Callable[[MissionEvent], None] | None = None,
        allowlist: Sequence[AllowedCommand] | None = None,
    ) -> None:
        self._repo = Path(repo)
        self._ledger = ledger
        self._llm = llm
        self._on_event = emit
        self._missions: dict[str, _MissionRecord] = {}
        self._allowlist = list(allowlist) if allowlist is not None else None

    def start(self, intent: str, *, until: MissionUntil = "receipt") -> Mission:
        """Run a new mission from ``intent`` up to ``until``, stopping at the gate."""
        if self._llm is None:
            raise MissionError(_NO_LLM_MESSAGE)
        if until not in _UNTIL_VALUES:
            raise MissionError(f"invalid until {until!r}: expected net, proposal or receipt")
        repository_map = _build_map(self._repo)
        mission_id = uuid4().hex
        mission = Mission(
            id=mission_id,
            intent=intent,
            steps=[MissionStep(name=name) for name in _STEP_ORDER],
        )
        sandbox = JunitSandbox(self._repo, ledger=self._ledger, allowlist=self._allowlist)
        worktree = sandbox.create(mission_id=mission_id, slug=slugify(intent))
        mission.branch = sandbox.branch
        mission.worktree = str(worktree)
        record = _MissionRecord(mission, until=until, sandbox=sandbox)
        self._missions[mission_id] = record
        self._guarded(record, lambda: self._locate(record, repository_map))
        return mission

    def approve(self, mission_id: str) -> Mission:
        """Pass the approval gate and continue the mission (I-9)."""
        record = self._record(mission_id)
        if not _at_gate(record.mission):
            raise MissionError(f"mission {mission_id} is not waiting at the approval gate")
        self._guarded(record, lambda: self._run_proposal(record))
        return record.mission

    def discard(self, mission_id: str) -> Mission:
        """End a mission without applying anything, leaving no step running."""
        record = self._record(mission_id)
        mission = record.mission
        if mission.state in _TERMINAL_STATES:
            raise MissionError(f"mission {mission_id} already finished in state {mission.state}")
        running = [step for step in mission.steps if step.state == "running"]
        waiting = [step for step in mission.steps if step.state == "waiting_approval"]
        for step in [*running, *waiting]:
            step.state = "pending"
            step.detail = ""
        mission.state = "discarded"
        mission.stop_reason = "discarded"
        record.sandbox.remove()
        active = running[0] if running else (waiting[0] if waiting else None)
        self._emit(
            record,
            state="discarded",
            step=active.name if active is not None else mission.steps[0].name,
            detail="discarded before the proposal was applied",
        )
        return mission

    def get(self, mission_id: str) -> Mission | None:
        """Return the mission, reloading its record when this process never saw it."""
        record = self._missions.get(mission_id)
        if record is not None:
            return record.mission
        try:
            loaded = load_record(self._repo, mission_id)
        except UnknownMissionError:
            return None
        except MissionRecordError as error:
            raise MissionError(str(error)) from error
        return loaded.mission

    def _record(self, mission_id: str) -> _MissionRecord:
        record = self._missions.get(mission_id)
        if record is not None:
            return record
        try:
            loaded = load_record(self._repo, mission_id)
        except MissionRecordError as error:
            raise MissionError(str(error)) from error
        mission = loaded.mission
        if mission.state in _TERMINAL_STATES:
            raise MissionError(f"mission {mission_id} already finished in state {mission.state}")
        if not _at_gate(mission):
            raise MissionError(f"mission {mission_id} is not waiting at the approval gate")
        record = _from_record(self._repo, mission_id, loaded, self._ledger)
        self._missions[mission_id] = record
        return record

    def _locate(self, record: _MissionRecord, repository_map: RepositoryMap) -> None:
        self._begin(record, "locating")
        answer = self._ask(
            record, _locate_prompt(record, repository_map), _LocateAnswer, "locating"
        )
        if answer is None:
            return
        target = answer.value.target
        if target not in {node.id for node in repository_map.nodes}:
            self._stop(
                record,
                "unknown_target",
                name="locating",
                detail=f"the model located {target!r}, which is not a file of the map",
            )
            return
        record.target = target
        record.evidence.locate_call_id = answer.call_id
        record.evidence.target_reason = answer.value.reason
        reason = f": {answer.value.reason}" if answer.value.reason else ""
        self._finish(record, "locating", detail=f"target {target}{reason}", next_state="impact")
        self._run_impact(record, repository_map)

    def _run_impact(self, record: _MissionRecord, repository_map: RepositoryMap) -> None:
        self._begin(record, "impact")
        report = impact_of(repository_map, record.target)
        detail = (
            f"{len(report.direct)} direct and {len(report.indirect)} indirect dependents, "
            f"{len(report.cochange)} co-change partners"
        )
        record.evidence.impact_detail = detail
        self._finish(record, "impact", detail=detail, next_state="net")
        self._run_net(record)

    def _run_net(self, record: _MissionRecord) -> None:
        self._begin(record, "net")
        answer = self._ask(record, _net_prompt(record), _CharacterisationTest, "net")
        if answer is None:
            return
        record.evidence.net_path = answer.value.path
        record.evidence.net_rationale = answer.value.rationale
        record.evidence.net_call_id = answer.call_id
        test_path = _worktree_path(record.sandbox.worktree, answer.value.path)
        if test_path is None or test_path.exists():
            self._stop(
                record,
                "llm_error",
                name="net",
                detail=(
                    f"the model wants to write the characterisation test at "
                    f"{answer.value.path!r}, which is not a new file inside the worktree"
                ),
            )
            return
        try:
            test_path.parent.mkdir(parents=True, exist_ok=True)
            test_path.write_text(answer.value.content, encoding="utf-8", newline="\n")
        except OSError as error:
            self._stop(record, "sandbox_error", name="net", detail=_reason(error))
            return
        run_ids: list[str] = []
        verbose: dict[str, CaseOutcome] = {}
        verbose_truncated = False
        stream: dict[str, CaseOutcome] = {}
        stream_forgery = ""
        report = self._open_report(record)
        record.before_report = report
        report.begin_run()
        for command in record.sandbox.allowlist():
            try:
                run = record.sandbox.run(command.argv)
            except SandboxError as error:
                self._stop(record, "sandbox_error", name="net", detail=_reason(error))
                return
            run_ids.append(run.id)
            if _carries_the_report(run):
                verbose = parse_verbose_stdout(run.stdout_excerpt)
                verbose_truncated = _verbose_truncated(run)
                try:
                    stream = parse_report_stream(record.sandbox.report_stream)
                except StreamForgeryError as error:
                    stream_forgery = str(error)
            if run.exit_code != 0:
                self._stop(
                    record,
                    "red_net",
                    name="net",
                    detail=(
                        f"{command.key} exited {run.exit_code}: the net must be green "
                        "before any proposal (I-6)"
                        + _printed(run.stdout_excerpt, run.stderr_excerpt)
                    ),
                )
                return
        record.evidence.before_verbose = verbose
        record.evidence.before_verbose_truncated = verbose_truncated
        record.evidence.before_stream = stream
        record.evidence.before_stream_forgery = stream_forgery
        record.evidence.before_report = report.path.name
        record.evidence.before_report_started = report.started_at or 0.0
        self._record_claim(
            record,
            call_id=answer.call_id,
            run_ids=run_ids,
            statement=(
                f"characterisation test {answer.value.path} passes on the untouched worktree"
            ),
        )
        self._finish(
            record,
            "net",
            detail=f"{answer.value.path} passes the allowlisted suite",
            next_state="net",
            run_ids=run_ids,
        )
        if record.until == "net":
            return
        self._open_gate(record)

    def _open_gate(self, record: _MissionRecord) -> None:
        step = _step_of(record.mission, "proposal")
        step.state = "waiting_approval"
        self._emit(
            record,
            state="net",
            step="proposal",
            detail="waiting for a person to approve the proposal step (I-9)",
        )

    def _run_proposal(self, record: _MissionRecord) -> None:
        llm = self._llm
        if llm is None:
            raise MissionError(_NO_LLM_MESSAGE)
        self._begin(record, "proposal")
        answer = self._ask(record, _proposal_prompt(record), _Proposal, "proposal")
        if answer is None:
            return
        record.evidence.proposal_summary = answer.value.summary
        record.evidence.proposal_call_id = answer.call_id
        record.evidence.proposal_paths = [edit.path for edit in answer.value.edits]
        next_state: MissionState = "proposal" if record.until == "proposal" else "behavior_diff"
        self._finish(record, "proposal", detail=answer.value.summary, next_state=next_state)
        if record.until != "proposal":
            self._run_behavior_diff(record, proposal=answer.value, call_id=answer.call_id)

    def _run_behavior_diff(
        self,
        record: _MissionRecord,
        *,
        proposal: _Proposal,
        call_id: str,
    ) -> None:
        self._begin(record, "behavior_diff")
        before = self._before_evidence(record)
        paths: list[Path] = []
        for edit in proposal.edits:
            path = _worktree_path(record.sandbox.worktree, edit.path)
            if path is None:
                self._stop(
                    record,
                    "llm_error",
                    name="behavior_diff",
                    detail=(
                        f"the model proposed to edit {edit.path!r}, "
                        "which is not inside the worktree"
                    ),
                )
                return
            paths.append(path)
        for path, edit in zip(paths, proposal.edits, strict=True):
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(edit.content, encoding="utf-8", newline="\n")
            except OSError as error:
                self._stop(record, "sandbox_error", name="behavior_diff", detail=_reason(error))
                return
        report = self._open_report(record)
        report.begin_run()
        run_ids: list[str] = []
        after_verbose: dict[str, CaseOutcome] = {}
        after_truncated = False
        after_stream: dict[str, CaseOutcome] = {}
        after_stream_forgery = ""
        for command in record.sandbox.allowlist():
            try:
                run = record.sandbox.run(command.argv)
            except SandboxError as error:
                self._stop(record, "sandbox_error", name="behavior_diff", detail=_reason(error))
                return
            run_ids.append(run.id)
            if _carries_the_report(run):
                after_verbose = parse_verbose_stdout(run.stdout_excerpt)
                after_truncated = _verbose_truncated(run)
                try:
                    after_stream = parse_report_stream(record.sandbox.report_stream)
                except StreamForgeryError as error:
                    after_stream_forgery = str(error)
            if run.exit_code != 0:
                self._stop(
                    record,
                    "behavior_diff",
                    name="behavior_diff",
                    detail=(
                        f"{command.key} exited {run.exit_code}: the proposed change "
                        "breaks the characterisation suite"
                    ),
                )
                return
        if after_stream_forgery:
            after: dict[str, CaseOutcome] | BehaviorDiffRefusal = BehaviorDiffRefusal(
                side="after", reason="stream_forgery", tests=[after_stream_forgery]
            )
        else:
            after = reconcile(
                "after",
                report.parse(),
                after_verbose,
                verbose_truncated=after_truncated,
                stream=after_stream,
            )
        detail = "the suite stays green with the change applied"
        if isinstance(before, BehaviorDiffRefusal):
            record.mission.cases = []
            record.mission.cases_refusal = before
            detail = f"behaviour diff refused: {before.reason} ({before.side} side)"
        elif isinstance(after, BehaviorDiffRefusal):
            record.mission.cases = []
            record.mission.cases_refusal = after
            detail = f"behaviour diff refused: {after.reason} ({after.side} side)"
        else:
            record.mission.cases = build_cases(
                before,
                after,
                [edit.path for edit in proposal.edits],
            )
        self._record_claim(
            record,
            call_id=call_id,
            run_ids=run_ids,
            statement="behaviour after the proposed change matches the characterisation suite",
        )
        self._finish(
            record,
            "behavior_diff",
            detail=detail,
            next_state="receipt",
            run_ids=run_ids,
        )
        self._run_receipt(record)

    def _run_receipt(self, record: _MissionRecord) -> None:
        self._begin(record, "receipt")
        try:
            receipt = write_receipt(_persisted(record), self._repo)
        except MissionRecordError as error:
            self._stop(record, "receipt_error", name="receipt", detail=_reason(error))
            return
        record.mission.receipt_path = str(receipt)
        self._finish(
            record,
            "receipt",
            detail=f"branch {record.mission.branch} holds the change in its worktree",
            next_state="receipt",
        )

    def _begin(self, record: _MissionRecord, name: MissionStepName) -> None:
        record.mission.state = name
        step = _step_of(record.mission, name)
        step.state = "running"
        self._emit(record, state=name, step=name, detail=f"{name} started")

    def _finish(
        self,
        record: _MissionRecord,
        name: MissionStepName,
        *,
        detail: str,
        next_state: MissionState,
        run_ids: list[str] | None = None,
    ) -> None:
        step = _step_of(record.mission, name)
        step.state = "passed"
        step.detail = detail
        step.run_ids = run_ids if run_ids is not None else []
        record.mission.state = next_state
        self._emit(record, state=next_state, step=name, detail=detail)

    def _stop(
        self,
        record: _MissionRecord,
        reason: str,
        *,
        name: MissionStepName,
        detail: str,
    ) -> None:
        step = _step_of(record.mission, name)
        step.state = "failed"
        step.detail = detail
        record.mission.state = "stopped"
        record.mission.stop_reason = reason
        removal_error = self._remove_worktree(record)
        if removal_error:
            step.detail = f"{step.detail} (worktree kept: {removal_error})"
        self._emit(record, state="stopped", step=name, detail=step.detail)

    def _remove_worktree(self, record: _MissionRecord) -> str:
        """Remove the worktree, returning why it could not be removed.

        A mission that is stopping stays stopped even if cleaning up fails, so
        the failure is reported instead of escaping and masking the stop reason.
        """
        try:
            record.sandbox.remove()
        except Exception as error:  # noqa: BLE001  # a failed cleanup must not hide the stop
            return _reason(error)
        return ""

    def _emit(
        self,
        record: _MissionRecord,
        *,
        state: MissionState,
        step: MissionStepName,
        detail: str,
    ) -> None:
        record.seq += 1
        self._persist(record)
        if self._on_event is None:
            return
        self._on_event(
            MissionEvent(
                mission_id=record.mission.id,
                seq=record.seq,
                state=state,
                step=step,
                detail=detail,
            )
        )

    def _persist(self, record: _MissionRecord) -> None:
        save_record(self._repo, _persisted(record))

    def _guarded(self, record: _MissionRecord, walk: Callable[[], None]) -> None:
        """Run one walk so that a failure to persist the record still ends the mission."""
        try:
            walk()
        except MissionRecordError as error:
            name = record.mission.state
            step = name if name in _STEP_ORDER else _STEP_ORDER[0]
            try:
                self._stop(record, "record_error", name=step, detail=_reason(error))
            except MissionRecordError as stop_failure:
                record.mission.stop_reason = (
                    f"record_error (record unwritable: {_reason(stop_failure)})"
                )

    def _ask[Schema: BaseModel](
        self,
        record: _MissionRecord,
        prompt: str,
        schema: type[Schema],
        name: MissionStepName,
    ) -> LlmResponse[Schema] | None:
        llm = self._llm
        if llm is None:
            raise MissionError(_NO_LLM_MESSAGE)
        try:
            return llm.complete_structured(prompt, schema)
        except Exception as error:  # noqa: BLE001  # any client failure must still end the mission
            self._stop(record, "llm_error", name=name, detail=_reason(error))
            return None

    def _record_claim(
        self,
        record: _MissionRecord,
        *,
        call_id: str,
        run_ids: list[str],
        statement: str,
    ) -> None:
        self._ledger.add_claim(
            Claim(
                id=uuid4().hex,
                kind="behavior",
                statement=statement,
                tag="inferred",
                basis=f"llm:{call_id}",
                run_ids=run_ids,
                freshness="fresh",
                created_at=datetime.now(UTC),
            )
        )
        record.evidence.claims.append(
            MissionClaimLine(
                statement=statement,
                tag="inferred",
                basis=f"llm:{call_id}",
                runs=list(run_ids),
            )
        )

    def _open_report(self, record: _MissionRecord) -> RunReport:
        """Open the report slot of the coming runs, outside the worktree.

        The path lives in the mission's record directory under an unpredictable
        name: proposal edits are contained to the worktree (I-4), so they can
        neither overwrite an existing report nor plant a fabricated one, and a
        fresh name per run keeps an older report from standing in for a new
        one.
        """
        directory = record_dir(self._repo, record.mission.id)
        directory.mkdir(parents=True, exist_ok=True)
        report = RunReport(new_report_path(directory))
        sandbox = record.sandbox
        if isinstance(sandbox, JunitSandbox):
            sandbox.begin_report(report.path)
        return report

    def _before_evidence(
        self, record: _MissionRecord
    ) -> dict[str, CaseOutcome] | BehaviorDiffRefusal:
        """The per-test outcomes of the run on the intact worktree, or its refusal.

        The report of the net run is read before any proposal edit is written,
        and it counts only when the net run itself produced it. The three
        channels of the before side are attributed to that run: the report
        through its modification time, the verbose outcomes as persisted when
        the run finished, and the reporter stream read over the socket while
        the run happened, so a later process rebuilds the same evidence and
        refuses exactly where a first-process run would have.
        """
        if record.evidence.before_stream_forgery:
            return BehaviorDiffRefusal(
                side="before",
                reason="stream_forgery",
                tests=[record.evidence.before_stream_forgery],
            )
        report = record.before_report
        if report is None:
            report = self._persisted_before_report(record)
        junit = report.parse() if report is not None else {}
        return reconcile(
            "before",
            junit,
            dict(record.evidence.before_verbose),
            verbose_truncated=record.evidence.before_verbose_truncated,
            stream=dict(record.evidence.before_stream),
        )

    def _persisted_before_report(self, record: _MissionRecord) -> RunReport | None:
        """The before-side report slot, rebuilt from the persisted record."""
        evidence = record.evidence
        if not evidence.before_report or evidence.before_report_started <= 0.0:
            return None
        path = _record_report_path(self._repo, record.mission.id, evidence.before_report)
        if path is None:
            return None
        return RunReport(path, started_at=evidence.before_report_started)


def _record_report_path(repo: Path, mission_id: str, name: str) -> Path | None:
    """A persisted report name resolved inside the record dir, or None when unsafe."""
    if not name or Path(name).is_absolute() or "/" in name or "\\" in name or ".." in name:
        return None
    return record_dir(repo, mission_id) / name


def _printed(*excerpts: str) -> str:
    """The first line one of the command's streams printed, for a detail a human can act on.

    The excerpts arrive already redacted from the sandbox (I-7), so quoting
    them cannot leak a secret. They are read in order, so stdout keeps its
    place and stderr steps in only when stdout printed nothing: a command
    whose whole failure lives on stderr still tells what it said. A command
    that printed nothing anywhere adds nothing.
    """
    for excerpt in excerpts:
        for line in excerpt.splitlines():
            stripped = line.strip()
            if stripped:
                return f"; it printed: {stripped}"
    return ""


def _carries_the_report(run: Run) -> bool:
    """Whether this run measured tests through the sandbox's junit flags."""
    return any(argument.startswith("--junitxml=") for argument in run.argv)


def _verbose_truncated(run: Run) -> bool:
    """Whether the run's stored excerpt reached the cap, so its tail may be gone.

    ``redact`` can inflate the text with markers, so reaching the cap is a
    bound on what the channel can prove, never proof that something is hidden:
    the refusal downstream says the channel was truncated, a machine limit.
    """
    return len(run.stdout_excerpt) >= EXCERPT_LIMIT


def _reason(error: BaseException) -> str:
    """Return one readable line for a failure that ended a step."""
    text = str(error).strip() or type(error).__name__
    return text.splitlines()[0]


def _at_gate(mission: Mission) -> bool:
    return mission.state == "net" and _step_of(mission, "proposal").state == "waiting_approval"


def _persisted(record: _MissionRecord) -> MissionRecord:
    """The persisted record of a mission as it stands right now."""
    return MissionRecord(
        mission=record.mission,
        until=record.until,
        target=record.target,
        seq=record.seq,
        evidence=record.evidence,
    )


def _from_record(
    repo: Path, mission_id: str, loaded: MissionRecord, ledger: Ledger
) -> _MissionRecord:
    """Rebuild a runner record from ``mission.json`` or refuse with a clear error."""
    mission = loaded.mission
    worktree = Path(mission.worktree)
    expected_root = record_dir(repo, mission_id)
    if not worktree.resolve().is_relative_to(expected_root):
        raise MissionError(
            f"the record of mission {mission.id} names a worktree outside "
            "the mission directory, so it cannot be continued"
        )
    if not (worktree / ".git").exists():
        raise MissionError(
            f"the worktree of mission {mission.id} no longer exists at {worktree}; "
            "the mission cannot be continued"
        )
    sandbox = JunitSandbox(repo, ledger=ledger)
    sandbox.adopt(worktree, mission.branch or "")
    record = _MissionRecord(mission, until=loaded.until, sandbox=sandbox)
    record.seq = loaded.seq
    record.target = loaded.target
    record.evidence = loaded.evidence
    return record


def _step_of(mission: Mission, name: MissionStepName) -> MissionStep:
    for step in mission.steps:
        if step.name == name:
            return step
    raise MissionError(f"mission {mission.id} has no step {name}")


def _worktree_path(worktree: Path, relative: str) -> Path | None:
    """Resolve a model-proposed path inside the worktree, or None when it escapes (I-4)."""
    candidate = Path(relative)
    if not relative or candidate.is_absolute() or ".." in candidate.parts:
        return None
    resolved = (worktree / candidate).resolve()
    if not resolved.is_relative_to(worktree.resolve()):
        return None
    return resolved


def _build_map(repo: Path) -> RepositoryMap:
    """Build the deterministic map the locating and impact steps read."""
    scan = scan_repository(repo)
    history = analyze_history(repo)
    return build_map(repo, scan, history)


def _locate_prompt(record: _MissionRecord, repository_map: RepositoryMap) -> str:
    paths = sorted(node.id for node in repository_map.nodes)
    listing = "\n".join(paths[:_MAX_PROMPT_PATHS])
    return (
        "Repository files:\n"
        f"{listing}\n"
        "\n"
        f"Intent: {record.mission.intent}\n"
        "\n"
        "Which single file should a change fulfilling this intent start from?\n"
        'Answer with json: {"target": one of the listed files, '
        '"reason": short justification}'
    )


def _net_prompt(record: _MissionRecord) -> str:
    return (
        f"Intent: {record.mission.intent}\n"
        f"Target file: {record.target}\n"
        "\n"
        "Write one characterisation test that pins the current behaviour around the "
        "target, so the effect of a later change is judged against it. It must pass on "
        "the untouched code and live in the repository's test suite.\n"
        'Answer with json: {"path": relative path of the new test file, '
        '"content": full source of the test file, "rationale": short justification}'
    )


def _proposal_prompt(record: _MissionRecord) -> str:
    return (
        f"Intent: {record.mission.intent}\n"
        f"Target file: {record.target}\n"
        "\n"
        "Propose the change as complete new file contents.\n"
        'Answer with json: {"summary": one line, '
        '"edits": [{"path": relative path, "content": complete new content of that file}]}'
    )
