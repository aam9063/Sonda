"""Shared helpers for scan tests: a tiny throwaway git repository."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from scripts import make_fixture


@pytest.fixture
def small_repo(tmp_path: Path) -> Iterator[Path]:
    """A committed repository with python, typescript and plain files."""
    repo = tmp_path / "repo"
    repo.mkdir()
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    sources = {
        "README.md": "# Small\n",
        "pyproject.toml": '[project]\nname = "small"\nversion = "0.1.0"\n',
        "src/main.py": "from src.helpers import shape\n\n\ndef run() -> str:\n    return shape()\n",
        "src/helpers.py": 'class Shape:\n    pass\n\n\ndef shape() -> str:\n    return "s"\n',
        "src/util.ts": "export class Util {\n  id(): number {\n    return 1;\n  }\n}\n",
    }
    for relative, content in sources.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "init", date="2026-01-01")
    yield repo
