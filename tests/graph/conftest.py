"""Shared helpers for graph tests: a small layered chain repository."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.history import HistorySignals, analyze_history
from sonda.scan import ScanResult, scan_repository

_CHAIN_SOURCES = {
    "src/main.py": (
        "from src.runner import execute\n\n\ndef main() -> int:\n    return execute()\n"
    ),
    "src/runner.py": (
        "from src.core import compute\n\n\ndef execute() -> int:\n    return compute()\n"
    ),
    "src/core.py": ("from src.store import load\n\n\ndef compute() -> int:\n    return load()\n"),
    "src/store.py": "def load() -> int:\n    return 1\n",
    "tests/test_core.py": (
        "from src.core import compute\n\n\ndef test_compute() -> None:\n    assert compute() == 1\n"
    ),
    "web/main.ts": 'import { Feature } from "./feature";\n\nexport const start = Feature;\n',
    "web/feature.ts": "export class Feature {}\n",
    "web/orphan.ts": 'import { Missing } from "missing-package";\n',
}


@pytest.fixture
def chain(tmp_path: Path) -> Iterator[tuple[Path, ScanResult, HistorySignals]]:
    """A repository with the import chain main -> runner -> core -> store and a test."""
    repo = tmp_path / "repo"
    repo.mkdir()
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    for relative, content in _CHAIN_SOURCES.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(
        repo,
        "commit",
        "--quiet",
        "--message",
        "chain",
        date=(date.today() - timedelta(days=30)).isoformat(),
    )
    scan = scan_repository(repo)
    history = analyze_history(repo, since_days=90, reference_date=date.today())
    yield repo, scan, history
