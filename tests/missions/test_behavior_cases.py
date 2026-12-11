"""The behaviour diff cases of S9: per-test outcomes before and after the change.

Each colour is asserted through the public mission payload and the persisted
record, never through private attributes: green for a case whose outcome did
not change, amber for a change the model's proposal covers, red for a change it
does not. In every colour here the suite as a whole stays green; a red suite
stops the mission in `stopped` with reason `behavior_diff` before any case is
collected, which `tests/missions/test_terminal.py` already pins.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from tests import support_repos
from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_PROPOSAL_EMPTYING_TEST,
    REPLY_PROPOSAL_FORGING_BOTH,
    REPLY_PROPOSAL_FORGING_CONFTEST,
    REPLY_PROPOSAL_FORGING_CONFTEST_VIA_ARGV,
    REPLY_PROPOSAL_FORGING_CONNECT_FIRST,
    REPLY_PROPOSAL_FORGING_DUPLICATE,
    REPLY_PROPOSAL_FORGING_FLIP_FAILED,
    REPLY_PROPOSAL_PLANTING_ONLY,
    REPLY_PROPOSAL_PLANTING_REPORT,
    REPLY_PROPOSAL_REQUESTED_TEST,
    REPLY_PROPOSAL_SAFE,
    REPLY_PROPOSAL_UNREQUESTED,
    RunnerBuild,
    build_on,
)

from sonda.ledger import Ledger
from sonda.llm import FakeProvider, LlmClient
from sonda.missions import MissionRunner
from sonda.missions.cases import (
    BehaviorDiffRefusal,
    CaseOutcome,
    StreamForgeryError,
    parse_report_stream,
    reconcile,
)
from sonda.sandbox import AllowedCommand

_SECRET_TOKEN = "ghp_0123456789abcdefghijklmnopqrstuvwxyz"  # noqa: S105  # a fixture secret


def _record_cases(repo: Path, mission_id: str) -> list[dict[str, object]]:
    """The persisted cases of a mission, exactly as ``mission.json`` holds them."""
    payload = json.loads(
        (repo / ".sonda" / "missions" / mission_id / "mission.json").read_text(encoding="utf-8")
    )
    return payload["mission"]["cases"]


def _persisted_claims(repo: Path, mission_id: str) -> list[dict[str, object]]:
    """The persisted claims of a mission, exactly as ``mission.json`` holds them."""
    payload = json.loads(
        (repo / ".sonda" / "missions" / mission_id / "mission.json").read_text(encoding="utf-8")
    )
    return payload["evidence"]["claims"]


def test_an_unchanged_case_is_green_in_the_mission_payload(
    mission_repo: Path,
    build_runner: Callable[..., RunnerBuild],
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    assert set(by_test) == {
        "tests/test_ok.py::test_ok",
        "tests/test_characterisation.py::test_value_is_pinned",
    }
    for case in finished.cases:
        assert case.before == "passed"
        assert case.after == "passed"
        assert case.requested is False
    assert _record_cases(mission_repo, mission.id) == [case.model_dump() for case in finished.cases]


def test_a_changed_case_the_proposal_requested_is_amber(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_REQUESTED_TEST]
    )
    mission = built.runner.start("make the flip test unconditional")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "passed"
    assert flip.requested is True
    for test, case in by_test.items():
        if test != "tests/test_flip.py::test_flip":
            assert case.before == "passed"
            assert case.after == "passed"


def test_a_changed_case_the_proposal_did_not_request_is_red(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_UNREQUESTED]
    )
    mission = built.runner.start("drop the marker file")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "passed"
    assert flip.requested is False
    for test, case in by_test.items():
        if test != "tests/test_flip.py::test_flip":
            assert case.before == "passed"
            assert case.after == "passed"


def test_a_secret_in_a_test_id_is_redacted_in_the_persisted_cases(
    tmp_path: Path,
    ledger: Ledger,
) -> None:
    """A parametrized test id echoes its parameters, secrets included."""
    repo = support_repos.build_repo(
        tmp_path / "repo",
        {
            "README.md": "# Passing fixture\n",
            "pyproject.toml": '[project]\nname = "sandbox-fixture"\nversion = "0.1.0"\n',
            "src/pkg/__init__.py": "VALUE = 1\n",
            "tests/test_echo.py": (
                "import pytest\n"
                "\n"
                "\n"
                f'@pytest.mark.parametrize("name", ["{_SECRET_TOKEN}"])\n'
                "def test_echo(name: str) -> None:\n"
                "    assert name\n"
            ),
        },
    )
    built = build_on(repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases
    assert all(_SECRET_TOKEN not in case.test for case in finished.cases)
    assert any("[redacted:github-token]" in case.test for case in finished.cases)
    for case in _record_cases(repo, mission.id):
        assert _SECRET_TOKEN not in str(case["test"])


def test_the_after_side_is_measured_even_when_a_second_runner_passes_the_gate(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """The run that proves the change happens after the gate, whoever passes it."""
    started = build_on(flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN])
    mission = started.runner.start("make the flip test unconditional")

    fresh = build_on(flipping_repo, ledger, [REPLY_PROPOSAL_REQUESTED_TEST])
    finished = fresh.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "passed"
    assert flip.requested is True


def test_a_non_pytest_allowlist_reaches_receipt_with_an_empty_case_list(
    mission_repo: Path,
    ledger: Ledger,
) -> None:
    allowlist = [
        AllowedCommand(
            key="probe",
            argv=("python", "-c", "print(1)"),
            reason="explicit allowlist whose command is not pytest",
        )
    ]
    fake = FakeProvider(replies=[REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    llm = LlmClient(provider=fake, model="fake-model")
    runner = MissionRunner(mission_repo, ledger=ledger, llm=llm, allowlist=allowlist)
    mission = runner.start("keep the value pinned")

    finished = runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    worktree = Path(mission.worktree)
    assert [path.name for path in worktree.iterdir() if "junit" in path.name.lower()] == []


def test_a_planted_report_cannot_forge_the_before_side(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """P1: a proposal edit planting the report name never becomes the before side.

    The proposal rewrites the flip test (a real amber change) and plants a
    report claiming every case passed. The before side must stay the real
    outcome of the net run, where the flip test was still skipped.
    """
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_PLANTING_REPORT]
    )
    mission = built.runner.start("make the flip test unconditional")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "passed"
    assert flip.requested is True


def test_an_atexit_forgery_cannot_forge_the_after_side(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """P2: report code the proposal plants in the worktree is never the after side.

    The proposal adds a root ``conftest.py`` whose ``atexit`` hook rewrites the
    report after pytest flushes it, turning a genuinely green suite into a
    forged red row. The suite itself is green, so the real outcome must stand.
    """
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_FORGING_CONFTEST]
    )
    mission = built.runner.start("forge a red row")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    assert by_test["tests/test_ok.py::test_ok"].after == "passed"
    assert by_test["tests/test_flip.py::test_flip"].after == "skipped"


def test_a_test_that_vanished_is_shown_as_missing(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """P3: a test present before and absent after gets an explicit row.

    The proposal empties the flip test file, so the test stops being collected.
    It must not disappear from the table: its row reads ``after="missing"``.
    """
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_EMPTYING_TEST]
    )
    mission = built.runner.start("empty the flip test file")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "missing"
    assert flip.requested is True
    assert by_test["tests/test_ok.py::test_ok"].after == "passed"


def test_a_planted_report_on_the_degrade_path_builds_no_cases(
    mission_repo: Path,
    ledger: Ledger,
) -> None:
    """P4: with no pytest in the allowlist a planted report is never a table.

    No allowlisted run produces a report, so no case can exist at all, planted
    or not, and the mission still reaches ``receipt`` with its claims intact.
    """
    allowlist = [
        AllowedCommand(
            key="probe",
            argv=("python", "-c", "print(1)"),
            reason="explicit allowlist whose command is not pytest",
        )
    ]
    fake = FakeProvider(replies=[REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_PLANTING_ONLY])
    llm = LlmClient(provider=fake, model="fake-model")
    runner = MissionRunner(mission_repo, ledger=ledger, llm=llm, allowlist=allowlist)
    mission = runner.start("keep the value pinned")

    finished = runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    claims = _persisted_claims(mission_repo, mission.id)
    assert any("behaviour after the proposed change" in str(claim["statement"]) for claim in claims)


def test_an_honest_run_still_yields_the_exact_cases(
    mission_repo: Path,
    build_runner: Callable[..., RunnerBuild],
) -> None:
    """The refusal must not fire when the two channels agree on an honest run.

    The exact cases of T10 stay, and no refusal is recorded, when the junit
    report and the verbose stdout agree side by side.
    """
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    assert set(by_test) == {
        "tests/test_ok.py::test_ok",
        "tests/test_characterisation.py::test_value_is_pinned",
    }
    for case in finished.cases:
        assert case.before == "passed"
        assert case.after == "passed"
        assert case.requested is False
    assert finished.cases_refusal is None
    assert _record_cases(mission_repo, mission.id) == [case.model_dump() for case in finished.cases]


def test_a_conftest_that_rewrites_the_report_yields_a_refused_table(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """P5: the residual L17 vector now refuses instead of trusting the report.

    The proposal adds a root ``conftest.py`` that finds the run's report
    through ``sys.argv`` and rewrites it after pytest flushed it, turning a
    genuinely green suite into a forged red row. The report and the verbose
    stdout now disagree, so the whole table is refused -- not shown -- and the
    mission still reaches ``receipt`` with its claims intact.
    """
    built = build_on(
        flipping_repo,
        ledger,
        [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_FORGING_CONFTEST_VIA_ARGV],
    )
    mission = built.runner.start("forge a red row through sys.argv")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    refusal = finished.cases_refusal
    assert refusal is not None
    assert refusal.side == "after"
    assert refusal.reason == "outcome_mismatch"
    assert "tests/test_ok.py::test_ok" in refusal.tests
    claims = _persisted_claims(flipping_repo, mission.id)
    assert any("behaviour after the proposed change" in str(claim["statement"]) for claim in claims)


def test_a_report_and_a_stdout_channel_that_disagree_refuse_and_name_the_test(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """P6: one mismatched outcome refuses the table and names the test.

    The forged report keeps the genuinely passing test_ok at passed but makes
    the genuinely skipped test_flip read failed, so the two channels for the
    after side disagree on exactly one test. The refusal must name it.
    """
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_FORGING_FLIP_FAILED]
    )
    mission = built.runner.start("forge a failed row for the skipped test")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    refusal = finished.cases_refusal
    assert refusal is not None
    assert refusal.side == "after"
    assert refusal.reason == "outcome_mismatch"
    assert "tests/test_flip.py::test_flip" in refusal.tests


def test_a_vanished_test_still_reads_missing_rather_than_refusing(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """P3 honest twin: a vanished test keeps its row when both channels agree.

    The proposal empties the flip test file, so the test is absent from both
    channels after the change: the absence is signal agreement, not a refusal,
    and the row still reads ``after="missing"``.
    """
    built = build_on(
        flipping_repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_EMPTYING_TEST]
    )
    mission = built.runner.start("empty the flip test file")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    flip = by_test["tests/test_flip.py::test_flip"]
    assert flip.before == "skipped"
    assert flip.after == "missing"
    assert finished.cases_refusal is None


def _junit_map(count: int) -> dict[str, CaseOutcome]:
    """A junit channel holding ``count`` passing tests, from test_000 up."""
    return {f"tests/test_many.py::test_many[{index:03d}]": "passed" for index in range(count)}


_MANY_CASES = 60
"""Enough parametrized cases for a verbose channel beyond an old excerpt cap."""


def test_an_honest_suite_beyond_the_old_excerpt_cap_still_reconciles(
    tmp_path: Path,
    ledger: Ledger,
) -> None:
    """An honest suite whose verbose output exceeds an old excerpt cap is exact.

    The sandbox stores a bounded excerpt of every run, so a suite larger than
    that bound once lost the tail of its verbose channel and was refused as if
    the channels disagreed. With the raised limit the whole channel arrives:
    every test is in the table, nothing is refused, and the stored excerpt is
    still redacted (I-7).
    """
    repo = support_repos.build_repo(
        tmp_path / "repo",
        {
            "README.md": "# Passing fixture\n",
            "pyproject.toml": '[project]\nname = "sandbox-fixture"\nversion = "0.1.0"\n',
            "src/pkg/__init__.py": "VALUE = 1\n",
            "tests/test_ok.py": "def test_ok() -> None:\n    assert True\n",
            "tests/test_many.py": (
                "import pytest\n"
                "\n"
                "\n"
                "@pytest.mark.parametrize(\n"
                '"v",\n'
                f'    ["{_SECRET_TOKEN}"] + list(range({_MANY_CASES})),\n'
                ")\n"
                "def test_many(v: object) -> None:\n"
                "    assert v is not None\n"
            ),
        },
    )
    built = build_on(repo, ledger, [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_SAFE])
    mission = built.runner.start("keep the value pinned")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    by_test = {case.test: case for case in finished.cases}
    # test_ok + the characterisation test + the 60 ranged cases + the secret one.
    assert len(by_test) == _MANY_CASES + 3
    assert f"tests/test_many.py::test_many[{_MANY_CASES - 1}]" in by_test
    for case in finished.cases:
        assert case.before == "passed"
        assert case.after == "passed"
    assert finished.cases_refusal is None
    stored = ledger.list_runs()
    excerpts = [run.stdout_excerpt for run in stored if "test_many" in run.stdout_excerpt]
    assert excerpts, "the large suite's verbose lines must be recorded at all"
    assert all(_SECRET_TOKEN not in excerpt for excerpt in excerpts)
    assert any("[redacted:github-token]" in excerpt for excerpt in excerpts)


def test_a_truncated_verbose_channel_is_a_machine_limit_not_an_accusation() -> None:
    """A verbose channel cut at the excerpt cap refuses as truncated.

    When the verbose channel reached the sandbox's excerpt limit, the tests it
    cannot show may simply have fallen off the end. The refusal must say the
    channel was truncated, a machine limit; the same mismatch without the
    truncated channel stays an accusation of disagreement between channels.
    """
    junit = _junit_map(50)
    verbose: dict[str, CaseOutcome] = {
        test_id: outcome for index, (test_id, outcome) in enumerate(junit.items()) if index < 40
    }

    truncated = reconcile("after", junit, verbose, verbose_truncated=True)
    refused = reconcile("after", junit, verbose)

    assert isinstance(truncated, BehaviorDiffRefusal)
    assert truncated.reason == "truncated_verbose"
    assert "tests/test_many.py::test_many[040]" in truncated.tests
    assert isinstance(refused, BehaviorDiffRefusal)
    assert refused.reason == "presence_mismatch"


def test_a_truncated_channel_refuses_even_when_the_sets_agree() -> None:
    """A report trimmed to the visible set cannot become a table.

    A channel that hit its cap cannot prove a test is absent, so a forged
    report trimmed to what the truncated stdout still shows would otherwise
    produce a table full of false "missing" rows. Both channels agreeing on a
    truncated side is still no evidence, so the side is refused.
    """
    junit = _junit_map(3)
    verbose: dict[str, CaseOutcome] = {
        test_id: outcome for index, (test_id, outcome) in enumerate(junit.items()) if index < 2
    }

    refusal = reconcile("after", junit, verbose, verbose_truncated=True)

    assert isinstance(refusal, BehaviorDiffRefusal)
    assert refusal.reason == "truncated_verbose"


def test_an_outcome_mismatch_wins_over_truncation() -> None:
    """A disagreement both channels can see is provable, so it is named as one."""
    junit: dict[str, CaseOutcome] = {"tests/test_one.py::test_one": "passed"}
    verbose: dict[str, CaseOutcome] = {"tests/test_one.py::test_one": "failed"}

    refusal = reconcile("after", junit, verbose, verbose_truncated=True)

    assert isinstance(refusal, BehaviorDiffRefusal)
    assert refusal.reason == "outcome_mismatch"


def test_parse_report_stream_refuses_a_duplicate_test() -> None:
    """A test may appear once in the stream; a duplicate is a forgery (F3).

    The reporter emits one line per test as each test finishes, so a second
    line for the same id can only be a forged write racing the real one. The
    parser raises instead of letting the later line override the earlier one,
    which is what turns a late forgery into a visible refusal.
    """
    text = (
        "tests/test_a.py::test_a\tpassed\n"
        "tests/test_b.py::test_b\tskipped\n"
        "tests/test_a.py::test_a\tfailed\n"
    )

    with pytest.raises(StreamForgeryError):
        parse_report_stream(text)

    same_outcome = "tests/test_a.py::test_a\tpassed\ntests/test_a.py::test_a\tpassed\n"
    with pytest.raises(StreamForgeryError):
        parse_report_stream(same_outcome)


def test_parse_report_stream_drops_unparseable_lines_and_redacts_ids() -> None:
    """Unparseable lines are not evidence, and a secret in an id is redacted (I-7)."""
    text = f"garbage with no separator\ntests/test_echo.py::test_echo[{_SECRET_TOKEN}]\tpassed\n"

    parsed = parse_report_stream(text)

    assert len(parsed) == 1
    test_id = next(iter(parsed))
    assert _SECRET_TOKEN not in test_id
    assert "[redacted:github-token]" in test_id


def test_a_conftest_that_forges_both_channels_is_refused_by_the_stream(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """F3: both legacy channels forged in agreement still refuses via the stream.

    A conftest that rewrites the junit report (atexit) and appends a forged
    verbose line (pytest_terminal_summary) keeps the two legacy channels in
    agreement on a red row the run never produced. The reporter stream, read by
    the parent while the run happened, records the genuine outcome, so the
    three-way reconcile refuses instead of showing a forged table.
    """
    built = build_on(
        flipping_repo,
        ledger,
        [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_FORGING_BOTH],
    )
    mission = built.runner.start("forge both channels in agreement")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    refusal = finished.cases_refusal
    assert refusal is not None
    assert refusal.side == "after"
    assert refusal.reason == "outcome_mismatch"
    assert "tests/test_ok.py::test_ok" in refusal.tests


def test_a_conftest_that_connects_to_the_report_socket_first_cannot_replace_the_stream(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """A connect-first conftest replaces the accepted stream, and is refused.

    The conftest reads ``SONDA_REPORT_PORT`` and connects before the reporter,
    so the parent accepts its connection and the reporter's own emissions are
    lost. Its forged stream disagrees with the two legacy channels, so the
    three-way reconcile refuses instead of showing a forged table.
    """
    built = build_on(
        flipping_repo,
        ledger,
        [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_FORGING_CONNECT_FIRST],
    )
    mission = built.runner.start("connect to the report socket first")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    refusal = finished.cases_refusal
    assert refusal is not None
    assert refusal.side == "after"
    assert refusal.reason == "outcome_mismatch"
    assert "tests/test_ok.py::test_ok" in refusal.tests


def test_a_duplicate_injected_into_the_live_reporter_stream_refuses_as_forgery(
    flipping_repo: Path,
    ledger: Ledger,
) -> None:
    """A second line for a test in the live stream is a forgery, not an override.

    The conftest finds the reporter plugin's open socket and sends a duplicate
    ``test_ok`` line after the real one, so the stream parser raises and the
    side refuses as ``stream_forgery`` instead of letting the later line win.
    """
    built = build_on(
        flipping_repo,
        ledger,
        [REPLY_LOCATE, REPLY_NET_GREEN, REPLY_PROPOSAL_FORGING_DUPLICATE],
    )
    mission = built.runner.start("inject a duplicate into the reporter stream")

    finished = built.runner.approve(mission.id)

    assert finished.state == "receipt"
    assert finished.cases == []
    refusal = finished.cases_refusal
    assert refusal is not None
    assert refusal.side == "after"
    assert refusal.reason == "stream_forgery"
    assert "tests/test_ok.py::test_ok" in refusal.tests
