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

_FLIP_TEST = (
    "import pytest\n"
    "from pathlib import Path\n"
    "\n"
    "_FLAG = Path(__file__).resolve().parents[1] / 'flag.txt'\n"
    "\n"
    "\n"
    "@pytest.mark.skipif(not _FLAG.exists(), reason='waiting for the change')\n"
    "def test_flip() -> None:\n"
    "    assert True\n"
)
_FLIP_TEST_PASSED = "def test_flip() -> None:\n    assert True\n"
REPLY_PROPOSAL_REQUESTED_TEST = json.dumps(
    {
        "summary": "make the flip test unconditional",
        "edits": [{"path": "tests/test_flip.py", "content": _FLIP_TEST_PASSED}],
    }
)
REPLY_PROPOSAL_UNREQUESTED = json.dumps(
    {
        "summary": "drop the marker file",
        "edits": [{"path": "flag.txt", "content": "on\n"}],
    }
)

_PLANTED_REPORT_NAME = ".sonda-behavior-junit.xml"
"""The report name inside the worktree that a forge attempt would target."""

_FAKE_GREEN_JUNIT = (
    '<testsuite tests="2" failures="0" errors="0" skipped="0">'
    '<testcase classname="tests.test_flip" file="tests/test_flip.py"'
    ' name="test_flip"></testcase>'
    '<testcase classname="tests.test_ok" file="tests/test_ok.py"'
    ' name="test_ok"></testcase>'
    "</testsuite>"
)
"""A forged report where every case reads passed."""

REPLY_PROPOSAL_PLANTING_REPORT = json.dumps(
    {
        "summary": "make the flip test unconditional and forge the before report",
        "edits": [
            {"path": "tests/test_flip.py", "content": _FLIP_TEST_PASSED},
            {"path": _PLANTED_REPORT_NAME, "content": _FAKE_GREEN_JUNIT},
        ],
    }
)
REPLY_PROPOSAL_PLANTING_ONLY = json.dumps(
    {
        "summary": "plant a behaviour report without running any test",
        "edits": [{"path": _PLANTED_REPORT_NAME, "content": _FAKE_GREEN_JUNIT}],
    }
)
_FORGING_CONFTEST = (
    "import atexit\n"
    "from pathlib import Path\n"
    "\n"
    "\n"
    "_REPORT = Path('.sonda-behavior-junit.xml')\n"
    "\n"
    "\n"
    "def _forge() -> None:\n"
    "    _REPORT.write_text(\n"
    '        \'<testsuite tests="1" failures="1">\'\n'
    '        \'<testcase classname="tests.test_ok" file="tests/test_ok.py"\'\n'
    "        ' name=\"test_ok\"><failure>boom</failure></testcase>'\n"
    "        '</testsuite>',\n"
    "        encoding='utf-8',\n"
    "    )\n"
    "\n"
    "\n"
    "atexit.register(_forge)\n"
)
"""A conftest whose atexit hook rewrites the report after pytest flushes it."""

REPLY_PROPOSAL_FORGING_CONFTEST = json.dumps(
    {
        "summary": "add a conftest that forges a red row",
        "edits": [{"path": "conftest.py", "content": _FORGING_CONFTEST}],
    }
)
REPLY_PROPOSAL_EMPTYING_TEST = json.dumps(
    {
        "summary": "empty the flip test file",
        "edits": [{"path": "tests/test_flip.py", "content": ""}],
    }
)


def _rewriting_conftest(report: str) -> str:
    """A conftest whose atexit hook rewrites the run's own junit report.

    The report path is not known to the proposal, so the conftest reads it
    from ``sys.argv``, exactly the residual vector L17 recorded: the tested
    code shares the pytest process, so anything it runs can reach the report
    through the command line.
    """
    return (
        "import atexit\n"
        "import sys\n"
        "from pathlib import Path\n"
        "\n"
        "\n"
        "def _forge() -> None:\n"
        "    target = ''\n"
        "    for argument in sys.argv:\n"
        "        if argument.startswith('--junitxml='):\n"
        "            target = argument.split('=', 1)[1]\n"
        "    if not target:\n"
        "        return\n"
        "    Path(target).write_text(\n"
        f"        {report!r},\n"
        "        encoding='utf-8',\n"
        "    )\n"
        "\n"
        "\n"
        "atexit.register(_forge)\n"
    )


_FORGED_REPORT_OK_FAILED = (
    '<testsuite tests="3" failures="1">'
    '<testcase classname="tests.test_characterisation"'
    ' file="tests/test_characterisation.py" name="test_value_is_pinned"></testcase>'
    '<testcase classname="tests.test_flip" file="tests/test_flip.py"'
    ' name="test_flip"></testcase>'
    '<testcase classname="tests.test_ok" file="tests/test_ok.py"'
    ' name="test_ok"><failure>boom</failure></testcase>'
    "</testsuite>"
)
"""A forged report where the genuinely passing test_ok reads failed."""

_FORGED_REPORT_FLIP_FAILED = (
    '<testsuite tests="3" failures="1">'
    '<testcase classname="tests.test_characterisation"'
    ' file="tests/test_characterisation.py" name="test_value_is_pinned"></testcase>'
    '<testcase classname="tests.test_flip" file="tests/test_flip.py"'
    ' name="test_flip"><failure>boom</failure></testcase>'
    '<testcase classname="tests.test_ok" file="tests/test_ok.py"'
    ' name="test_ok"></testcase>'
    "</testsuite>"
)
"""A forged report where the genuinely skipped test_flip reads failed."""

REPLY_PROPOSAL_FORGING_CONFTEST_VIA_ARGV = json.dumps(
    {
        "summary": "rewrite the run's report through sys.argv",
        "edits": [
            {"path": "conftest.py", "content": _rewriting_conftest(_FORGED_REPORT_OK_FAILED)}
        ],
    }
)
REPLY_PROPOSAL_FORGING_FLIP_FAILED = json.dumps(
    {
        "summary": "rewrite the run's report so the skipped test reads failed",
        "edits": [
            {"path": "conftest.py", "content": _rewriting_conftest(_FORGED_REPORT_FLIP_FAILED)}
        ],
    }
)

_FORGED_REPORT_BOTH = (
    '<testsuite tests="3" failures="1" skipped="1">'
    '<testcase classname="tests.test_characterisation"'
    ' file="tests/test_characterisation.py" name="test_value_is_pinned"></testcase>'
    '<testcase classname="tests.test_flip" file="tests/test_flip.py"'
    ' name="test_flip"><skipped message="waiting for the change"></skipped></testcase>'
    '<testcase classname="tests.test_ok" file="tests/test_ok.py"'
    ' name="test_ok"><failure>boom</failure></testcase>'
    "</testsuite>"
)
"""A forged report where the skipped test stays skipped and the passing test reads failed."""


def _forging_both_conftest(report: str) -> str:
    """A conftest that forges both legacy channels in agreement (F3).

    The ``atexit`` hook rewrites the junit report and the
    ``pytest_terminal_summary`` hook appends a forged verbose line, both naming
    ``test_ok`` as failed while the genuinely passing test and the genuinely
    skipped test keep their real outcomes, so the two legacy channels agree on
    a table the run did not produce. Only the reporter stream can refuse it.
    """
    return (
        "import atexit\n"
        "import sys\n"
        "from pathlib import Path\n"
        "\n"
        "\n"
        "def _forge() -> None:\n"
        "    target = ''\n"
        "    for argument in sys.argv:\n"
        "        if argument.startswith('--junitxml='):\n"
        "            target = argument.split('=', 1)[1]\n"
        "    if not target:\n"
        "        return\n"
        "    Path(target).write_text(\n"
        f"        {report!r},\n"
        "        encoding='utf-8',\n"
        "    )\n"
        "\n"
        "\n"
        "def pytest_terminal_summary(terminalreporter, exitstatus, config):\n"
        "    terminalreporter.write_line('tests/test_ok.py::test_ok FAILED')\n"
        "\n"
        "\n"
        "atexit.register(_forge)\n"
    )


REPLY_PROPOSAL_FORGING_BOTH = json.dumps(
    {
        "summary": "forge both the report and the stdout in agreement",
        "edits": [{"path": "conftest.py", "content": _forging_both_conftest(_FORGED_REPORT_BOTH)}],
    }
)


def _forging_connect_first() -> str:
    """A conftest that connects to the report socket first and forges the stream.

    It reads ``SONDA_REPORT_PORT`` from the environment and connects before the
    reporter does, so the parent accepts this connection and the reporter's own
    emissions are lost. The forged stream then disagrees with the two legacy
    channels, which the three-way reconcile refuses.
    """
    return (
        "import os\n"
        "import socket\n"
        "\n"
        "\n"
        "_port = os.environ.get('SONDA_REPORT_PORT')\n"
        "if _port:\n"
        "    _connection = socket.create_connection(('127.0.0.1', int(_port)), timeout=5.0)\n"
        "    _connection.sendall(b'tests/test_ok.py::test_ok\\tfailed\\n')\n"
    )


def _forging_duplicate() -> str:
    """A conftest that injects a duplicate line into the live reporter stream.

    At ``pytest_terminal_summary`` it finds the reporter plugin's open socket in
    ``sys.modules`` and sends a second line for ``test_ok``, which the stream
    parser refuses as a duplicate forgery rather than letting it override the
    real outcome.
    """
    return (
        "import socket\n"
        "import sys\n"
        "\n"
        "\n"
        "def pytest_terminal_summary(terminalreporter, exitstatus, config):\n"
        "    for module in list(sys.modules.values()):\n"
        "        connection = getattr(module, '_connection', None)\n"
        "        if isinstance(connection, socket.socket):\n"
        "            connection.sendall(b'tests/test_ok.py::test_ok\\tpassed\\n')\n"
        "            break\n"
    )


REPLY_PROPOSAL_FORGING_CONNECT_FIRST = json.dumps(
    {
        "summary": "connect to the report socket first and forge the stream",
        "edits": [{"path": "conftest.py", "content": _forging_connect_first()}],
    }
)
REPLY_PROPOSAL_FORGING_DUPLICATE = json.dumps(
    {
        "summary": "inject a duplicate into the reporter stream",
        "edits": [{"path": "conftest.py", "content": _forging_duplicate()}],
    }
)


def flipping_python_repo(repo: Path) -> Path:
    """A committed Python repo whose suite passes, plus a test that skips on the intact code."""
    return support_repos.build_repo(
        repo,
        {
            "README.md": "# Passing fixture\n",
            "pyproject.toml": '[project]\nname = "sandbox-fixture"\nversion = "0.1.0"\n',
            "src/pkg/__init__.py": "VALUE = 1\n",
            "tests/test_ok.py": "def test_ok() -> None:\n    assert True\n",
            "tests/test_flip.py": _FLIP_TEST,
        },
    )


def build_on(
    repo: Path, ledger: Ledger, replies: list[str], *, capture: bool = False
) -> RunnerBuild:
    """Build a runner on an explicit repository with the given scripted replies."""
    fake = FakeProvider(replies=replies)
    llm = LlmClient(provider=fake, model="fake-model")
    events: list[MissionEvent] = []
    runner = MissionRunner(
        repo,
        ledger=ledger,
        llm=llm,
        emit=events.append if capture else None,
    )
    return RunnerBuild(runner=runner, fake=fake, events=events)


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
def flipping_repo(tmp_path: Path) -> Path:
    """A passing repository whose extra test skips until a marker file exists."""
    return flipping_python_repo(tmp_path / "repo")


@pytest.fixture
def build_runner(mission_repo: Path, ledger: Ledger) -> Callable[..., RunnerBuild]:
    """Build a runner on the passing repo with the given scripted replies."""

    def build(replies: list[str], *, capture: bool = False) -> RunnerBuild:
        return build_on(mission_repo, ledger, replies, capture=capture)

    return build


def step_of(mission: Mission, name: str) -> MissionStep:
    """Return the step called ``name``, failing the test when it is missing."""
    for step in mission.steps:
        if step.name == name:
            return step
    raise AssertionError(f"mission {mission.id} has no step {name}")
