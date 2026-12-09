"""Shared fixtures for the API tests: the deterministic fixture-shop repository.

The repository is built in-process by ``scripts.make_fixture`` inside a session
temporary directory; no test here binds a real port, so the suite is safe in CI.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts import make_fixture
from sonda.api import create_app
from sonda.cli.scan import run_scan


@pytest.fixture(scope="session")
def fixture_repo(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The scanned fixture-shop repository, built once for the whole API test session."""
    repo = tmp_path_factory.mktemp("api") / "fixture-shop"
    make_fixture.build(repo)
    run_scan(repo)
    yield repo


@pytest.fixture
def client(fixture_repo: Path) -> Iterator[TestClient]:
    """A test client over the API app for the fixture-shop repository."""
    yield TestClient(create_app(fixture_repo))
