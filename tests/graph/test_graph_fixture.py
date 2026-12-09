"""The graph over the generated fixture-shop repository, built in-process."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.graph import RepositoryMap, build_map
from sonda.history import analyze_history
from sonda.scan import scan_repository


@pytest.fixture
def fixture_map(tmp_path: Path) -> Iterator[RepositoryMap]:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    scan = scan_repository(repo)
    history = analyze_history(repo, since_days=400, reference_date=date(2026, 3, 1))
    yield build_map(repo, scan, history)


def test_fixture_map_has_python_and_typescript_nodes(fixture_map: RepositoryMap) -> None:
    ids = {node.id for node in fixture_map.nodes}

    assert "app/main.py" in ids
    assert "app/api/users.py" in ids
    assert "app/services/user_service.py" in ids
    assert "web/src/app/users.service.ts" in ids


def test_fixture_map_has_at_least_one_ring_one_node(fixture_map: RepositoryMap) -> None:
    rings = {node.id: node.ring for node in fixture_map.nodes}

    assert any(node.ring == 1 for node in fixture_map.nodes)
    assert rings["app/main.py"] == 1


def test_fixture_map_records_churn_from_the_fixture_history(fixture_map: RepositoryMap) -> None:
    assert sum(node.churn_90d for node in fixture_map.nodes) > 0
