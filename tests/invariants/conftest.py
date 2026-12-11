"""Shared factories and fixtures for the invariant tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pytest
from tests import support_repos

from scripts import make_fixture
from sonda.ledger import Ledger
from sonda.models import Anchor, Claim, ClaimKind, ClaimTag, Run

REPO_FILES: dict[str, str] = {
    "README.md": "# bind invariant repository\n",
    "pyproject.toml": '[project]\nname = "bind"\nversion = "0.1.0"\n',
    "app/main.py": "def main() -> None:\n    return None\n",
}


@pytest.fixture
def git_repo(tmp_path: Path) -> Iterator[Path]:
    """A minimal committed git repository for by-construction invariant checks."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for relative, content in REPO_FILES.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "init", date="2026-01-01")
    yield repo


NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


@pytest.fixture
def make_anchor() -> Callable[..., Anchor]:
    def _make(
        path: str = "src/app/main.py",
        start_line: int = 1,
        end_line: int = 3,
        content_sha256: str | None = None,
    ) -> Anchor:
        return Anchor(
            path=path,
            start_line=start_line,
            end_line=end_line,
            content_sha256=content_sha256 if content_sha256 is not None else digest("anchor"),
            commit="0" * 40,
        )

    return _make


@pytest.fixture
def make_run() -> Callable[..., Run]:
    def _make(
        run_id: str = "run-1",
        argv: list[str] | None = None,
        exit_code: int = 0,
        stdout_excerpt: str = "3 passed in 0.12s",
        duration_ms: int = 120,
    ) -> Run:
        return Run(
            id=run_id,
            argv=argv if argv is not None else ["pytest", "-q"],
            cwd="/repo",
            exit_code=exit_code,
            stdout_sha256=digest(stdout_excerpt),
            stdout_excerpt=stdout_excerpt,
            duration_ms=duration_ms,
            started_at=NOW,
        )

    return _make


@pytest.fixture
def make_claim(make_anchor: Callable[..., Anchor]) -> Callable[..., Claim]:
    def _make(
        claim_id: str = "claim-1",
        kind: ClaimKind = "entry_point",
        statement: str = "src/app/main.py defines GET /health",
        tag: ClaimTag = "inferred",
        basis: str = "rule:fastapi-routes",
        anchors: list[Anchor] | None = None,
        run_ids: list[str] | None = None,
    ) -> Claim:
        return Claim(
            id=claim_id,
            kind=kind,
            statement=statement,
            tag=tag,
            basis=basis,
            anchors=anchors if anchors is not None else [make_anchor()],
            run_ids=run_ids if run_ids is not None else [],
            freshness="fresh",
            created_at=NOW,
        )

    return _make


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger(tmp_path / "ledger.sqlite3") as opened:
        yield opened


@pytest.fixture
def sandbox_repo(tmp_path: Path) -> Iterator[Path]:
    """A committed Python repository whose test suite passes."""
    yield support_repos.passing_python_repo(tmp_path / "sandbox-repo")


@pytest.fixture
def slow_repo(tmp_path: Path) -> Iterator[Path]:
    """A committed Python repository whose suite outlives a short timeout."""
    yield support_repos.slow_python_repo(tmp_path / "slow-repo")
