"""``GET /api/map``: the repository map, served or built in memory, never written."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from sonda import gitio


def test_map_serves_the_current_map_json(client: TestClient, fixture_repo: Path) -> None:
    map_path = fixture_repo / ".sonda" / "map.json"
    assert map_path.is_file()
    before = map_path.read_bytes()

    response = client.get("/api/map")

    assert response.status_code == 200
    payload = response.json()
    paths = {node["path"] for node in payload["nodes"]}
    assert "app/api/users.py" in paths
    assert "app/main.py" in paths
    assert payload["edges"], "the fixture has import edges"
    assert payload["head_commit"] == gitio.head_commit(fixture_repo)
    assert map_path.read_bytes() == before


def test_map_builds_in_memory_when_map_json_is_missing(
    client: TestClient, fixture_repo: Path
) -> None:
    map_path = fixture_repo / ".sonda" / "map.json"
    backup = map_path.read_bytes()
    map_path.unlink()
    try:
        response = client.get("/api/map")
        assert response.status_code == 200
        payload = response.json()
        assert payload["nodes"]
        assert "app/api/users.py" in {node["path"] for node in payload["nodes"]}
        assert payload["head_commit"] == gitio.head_commit(fixture_repo)
    finally:
        map_path.write_bytes(backup)


def test_map_never_writes_during_a_get(client: TestClient, fixture_repo: Path) -> None:
    sonda_dir = fixture_repo / ".sonda"
    backup = fixture_repo / ".sonda-backup"
    sonda_dir.rename(backup)
    try:
        response = client.get("/api/map")

        assert response.status_code == 200
        assert response.json()["nodes"]
        assert not sonda_dir.exists()
    finally:
        backup.rename(sonda_dir)


def test_map_ignores_map_json_that_is_not_current(client: TestClient, fixture_repo: Path) -> None:
    map_path = fixture_repo / ".sonda" / "map.json"
    before = map_path.read_bytes()
    stale = before.replace(gitio.head_commit(fixture_repo).encode(), b"0" * 40, 1)
    assert stale != before
    map_path.write_bytes(stale)
    try:
        response = client.get("/api/map")
        assert response.status_code == 200
        payload = response.json()
        assert payload["head_commit"] == gitio.head_commit(fixture_repo)
        assert payload["nodes"]
    finally:
        map_path.write_bytes(before)
