from __future__ import annotations

from pathlib import Path

from scripts.check_arch import Violations, check_comments, check_file


def make_package(tmp_path: Path) -> Path:
    package = tmp_path / "src" / "sonda"
    for module in ("ledger", "sandbox", "scan", "llm"):
        (package / module).mkdir(parents=True)
    return package


def write(package: Path, relative: str, source: str) -> Path:
    path = package / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return path


def test_sqlite3_is_allowed_only_in_the_ledger(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    allowed = write(package, "ledger/store.py", "import sqlite3\n")
    denied = write(package, "scan/walker.py", "import sqlite3\n")
    findings = Violations(tmp_path)

    check_file(allowed, findings, package)
    assert findings.items == []

    check_file(denied, findings, package)
    assert "module-ownership" in findings.items[0]
    assert "sqlite3" in findings.items[0]


def test_subprocess_is_allowed_only_in_gitio_and_sandbox(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    allowed = write(package, "sandbox/runner.py", "from subprocess import run\n")
    denied = write(package, "scan/walker.py", "from subprocess import run\n")
    findings = Violations(tmp_path)

    check_file(allowed, findings, package)
    assert findings.items == []

    check_file(denied, findings, package)
    assert "module-ownership" in findings.items[0]
    assert "subprocess" in findings.items[0]


def test_llm_client_is_allowed_only_in_the_llm_module(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    allowed = write(package, "llm/client.py", "import openai\n")
    denied = write(package, "scan/walker.py", "import openai\n")
    findings = Violations(tmp_path)

    check_file(allowed, findings, package)
    assert findings.items == []

    check_file(denied, findings, package)
    assert "module-ownership" in findings.items[0]
    assert "openai" in findings.items[0]


def test_shell_true_and_forbidden_calls_are_rejected(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    findings = Violations(tmp_path)

    check_file(
        write(package, "sandbox/shell.py", "import subprocess\n"),
        findings,
        package,
    )
    assert findings.items == []

    cases = {
        "sandbox/shell_flag.py": "import subprocess\nsubprocess.run(['ls'], shell=True)\n",
        "sandbox/shell_off.py": "import subprocess\nsubprocess.run(['ls'], shell=False)\n",
        "sandbox/system.py": "import os\nos.system('ls')\n",
        "sandbox/eval.py": "eval('1 + 1')\n",
        "sandbox/pickle.py": "import pickle\n",
    }
    for relative, source in cases.items():
        findings = Violations(tmp_path)
        check_file(write(package, relative, source), findings, package)
        expected = 0 if relative.endswith("shell_off.py") else 1
        assert len(findings.items) == expected, f"{relative}: {findings.items}"


def test_syntax_error_is_reported_instead_of_crashing(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    broken = write(package, "scan/broken.py", "def broken(:\n")
    findings = Violations(tmp_path)

    check_file(broken, findings, package)

    assert len(findings.items) == 1
    assert "syntax-error" in findings.items[0]


def test_narrating_comments_are_rejected(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    narrating = write(
        package,
        "scan/notes.py",
        "value = 1  # Albert said never to change this\n",
    )
    explaining = write(
        package,
        "scan/explained.py",
        "value = 1  # Rounds up so the ring stays inside the viewport\n",
    )
    findings = Violations(tmp_path)

    check_comments(explaining, findings)
    assert findings.items == []

    check_comments(narrating, findings)
    assert "comment-history" in findings.items[0]


def test_todo_needs_an_issue_and_suppressions_need_a_reason(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    findings = Violations(tmp_path)

    check_comments(write(package, "scan/ok.py", "x = 1  # TODO(#42) revisit\n"), findings)
    assert findings.items == []

    check_comments(write(package, "scan/bare_todo.py", "x = 1  # TODO revisit\n"), findings)
    assert "comment-history" in findings.items[0]
    assert "TODO(#issue)" in findings.items[0]

    findings = Violations(tmp_path)
    check_comments(
        write(package, "scan/ignored.py", "x = 1  # noqa: E501  # platform line length\n"),
        findings,
    )
    assert findings.items == []

    findings = Violations(tmp_path)
    check_comments(write(package, "scan/silent.py", "x = 1  # noqa: E501\n"), findings)
    assert "suppression-reason" in findings.items[0]
