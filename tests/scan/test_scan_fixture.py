"""The scan against the generated fixture-shop repository: the trap cases."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.scan import scan_repository


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Iterator[Path]:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    yield repo


def test_fixture_head_matches_gitio(fixture_repo: Path) -> None:
    from sonda.gitio import head_commit

    expected = make_fixture.git(fixture_repo, "rev-parse", "HEAD").strip()

    assert head_commit(fixture_repo) == expected


def test_fixture_generated_schema_is_flagged(fixture_repo: Path) -> None:
    result = scan_repository(fixture_repo)

    matches = [item for item in result.files if item.path == "app/generated/schema.py"]
    assert len(matches) == 1
    assert matches[0].generated is True
    assert matches[0].language == "python"


def test_fixture_written_files_are_found_with_the_right_language(fixture_repo: Path) -> None:
    result = scan_repository(fixture_repo)

    paths = {item.path: item.language for item in result.files}
    assert paths["app/routes_custom.py"] == "python"
    assert paths["app/services/user_service.py"] == "python"
    assert paths["web/src/app/users.service.ts"] == "typescript"


def test_fixture_stack_detection(fixture_repo: Path) -> None:
    result = scan_repository(fixture_repo)

    assert result.stack.python is True
    assert result.stack.typescript is True
    assert result.stack.angular is True
    assert result.stack.angular_workspace is False
    assert "web/package.json" in result.stack.manifests


def test_fixture_scan_is_deterministic(fixture_repo: Path) -> None:
    first = scan_repository(fixture_repo).model_dump(mode="json")
    second = scan_repository(fixture_repo).model_dump(mode="json")

    assert first == second
