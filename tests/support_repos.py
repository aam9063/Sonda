"""Shared helpers for tests that need a real repository with a real test suite."""

from __future__ import annotations

from pathlib import Path

from scripts import make_fixture

_PYPROJECT = """[project]
name = "sandbox-fixture"
version = "0.1.0"
"""


def build_repo(repo: Path, files: dict[str, str]) -> Path:
    """Create ``repo`` as a git repository holding ``files`` in one commit."""
    repo.mkdir(parents=True, exist_ok=True)
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    for relative, content in files.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "init", date="2026-01-01")
    return repo


def passing_python_repo(repo: Path) -> Path:
    """A Python repository whose suite passes."""
    return build_repo(
        repo,
        {
            "README.md": "# Passing fixture\n",
            "pyproject.toml": _PYPROJECT,
            "src/pkg/__init__.py": "VALUE = 1\n",
            "tests/test_ok.py": "def test_ok() -> None:\n    assert True\n",
        },
    )


def failing_python_repo(repo: Path) -> Path:
    """A Python repository whose suite fails."""
    return build_repo(
        repo,
        {
            "README.md": "# Failing fixture\n",
            "pyproject.toml": _PYPROJECT,
            "tests/test_red.py": "def test_red() -> None:\n    assert False\n",
        },
    )


def slow_python_repo(repo: Path) -> Path:
    """A Python repository whose suite outlives a short timeout."""
    return build_repo(
        repo,
        {
            "README.md": "# Slow fixture\n",
            "pyproject.toml": _PYPROJECT,
            "tests/test_slow.py": ("import time\n\ndef test_slow() -> None:\n    time.sleep(30)\n"),
        },
    )


def leaky_python_repo(repo: Path) -> Path:
    """A Python repository whose failing suite prints a credential."""
    return build_repo(
        repo,
        {
            "README.md": "# Leaky fixture\n",
            "pyproject.toml": _PYPROJECT,
            "tests/test_leak.py": (
                "def test_leak() -> None:\n"
                '    print("token ghp_0123456789abcdefghijklmnopqrstuvwxyz")\n'
                "    assert False\n"
            ),
        },
    )
