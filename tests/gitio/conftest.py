"""Shared helpers for gitio tests: a tiny throwaway git repository."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from scripts import make_fixture


@pytest.fixture
def small_repo(tmp_path: Path) -> Iterator[Path]:
    """A minimal committed repository: two nested sources and a readme."""
    repo = tmp_path / "repo"
    repo.mkdir()
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    sources = {
        "README.md": "# Small\n",
        "src/main.py": "print('hello')\n",
        "src/deep/mod.py": "value = 1\n",
        "src/util.ts": "export const value = 1;\n",
    }
    for relative, content in sources.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "init", date="2026-01-01")
    yield repo
