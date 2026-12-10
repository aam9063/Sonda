"""Shared helpers for sandbox tests: throwaway repositories with a real suite."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tests import support_repos


@pytest.fixture
def sandbox_repo(tmp_path: Path) -> Iterator[Path]:
    """A committed Python repository whose test suite passes."""
    yield support_repos.passing_python_repo(tmp_path / "repo")


@pytest.fixture
def failing_repo(tmp_path: Path) -> Iterator[Path]:
    """A committed Python repository whose test suite fails."""
    yield support_repos.failing_python_repo(tmp_path / "failing")


@pytest.fixture
def slow_repo(tmp_path: Path) -> Iterator[Path]:
    """A committed Python repository whose suite outlives a short timeout."""
    yield support_repos.slow_python_repo(tmp_path / "slow")


@pytest.fixture
def leaky_repo(tmp_path: Path) -> Iterator[Path]:
    """A committed Python repository whose failing suite prints a credential."""
    yield support_repos.leaky_python_repo(tmp_path / "leaky")
