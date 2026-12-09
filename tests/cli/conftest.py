"""Shared fixtures for the CLI tests: deterministic git repositories under ``tmp_path``."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from scripts import make_fixture

MINI_REPO_FILES: dict[str, str] = {
    "pyproject.toml": (
        "[project]\n"
        'name = "mini"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.11"\n'
        'dependencies = ["fastapi>=0.115"]\n'
    ),
    "README.md": "# mini\n\nA tiny FastAPI service used by the CLI tests.\n",
    "app/__init__.py": "",
    "app/main.py": (
        "from fastapi import FastAPI\n"
        "\n"
        "app = FastAPI()\n"
        "\n"
        "\n"
        '@app.get("/health")\n'
        "def health() -> dict[str, str]:\n"
        '    return {"status": "ok"}\n'
    ),
    "app/utils.py": "def helper() -> int:\n    return 1\n",
}


@pytest.fixture
def mini_repo(tmp_path: Path) -> Iterator[Path]:
    """A one-commit git repository with a FastAPI entry point, built in ``tmp_path``."""
    repo = tmp_path / "mini"
    repo.mkdir()
    for relative, content in MINI_REPO_FILES.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "init", date="2026-01-01")
    yield repo


@pytest.fixture
def plain_repo(tmp_path: Path) -> Iterator[Path]:
    """A git repository whose only tracked file is documentation."""
    repo = tmp_path / "docs-only"
    repo.mkdir()
    (repo / "README.md").write_text("# docs only\n", encoding="utf-8", newline="\n")
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "docs", date="2026-01-01")
    yield repo


@pytest.fixture(autouse=True)
def wide_console(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render Rich output at a fixed wide width.

    CI runs on an 80 column terminal, where Rich wraps paths and the help panel
    mid-word. The assertions look for whole file names and option names, so the
    width is pinned instead of matching a wrapped rendering.
    """
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setenv("LINES", "60")
