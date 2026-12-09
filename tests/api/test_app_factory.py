"""The ``create_app`` factory: loopback-only hosts and the ``/`` HTML surface."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sonda import api
from sonda.api import create_app


def test_create_app_rejects_a_non_loopback_host(fixture_repo: Path) -> None:
    with pytest.raises(ValueError, match="loopback"):
        create_app(fixture_repo, host="0.0.0.0")  # noqa: S104  # the forbidden host is the test subject


def test_create_app_rejects_a_lan_host(fixture_repo: Path) -> None:
    with pytest.raises(ValueError, match="loopback"):
        create_app(fixture_repo, host="192.168.0.10")


def test_create_app_accepts_loopback_aliases(fixture_repo: Path) -> None:
    for host in ("127.0.0.1", "localhost", "::1"):
        app = create_app(fixture_repo, host=host)
        assert app is not None


def test_create_app_rejects_a_non_repository(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not a git repository"):
        create_app(tmp_path)


def test_root_serves_the_fallback_page_while_the_ui_is_not_built(
    client: TestClient,
) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "not built yet" in response.text
    assert "/api/map" in response.text


def test_create_app_serves_the_ui_dir_passed_to_it(fixture_repo: Path, tmp_path: Path) -> None:
    ui_dir = tmp_path / "ui"
    ui_dir.mkdir()
    (ui_dir / "index.html").write_text(
        "<!doctype html><html><body><div id='radar'>served ui dir</div></body></html>",
        encoding="utf-8",
        newline="\n",
    )
    ui_client = TestClient(create_app(fixture_repo, ui_dir=ui_dir))

    response = ui_client.get("/")

    assert response.status_code == 200
    assert "served ui dir" in response.text
    assert ui_client.get("/api/claims").status_code == 200


def test_create_app_rejects_a_ui_dir_without_index_html(fixture_repo: Path, tmp_path: Path) -> None:
    ui_dir = tmp_path / "ui"
    ui_dir.mkdir()

    with pytest.raises(ValueError, match=r"index\.html"):
        create_app(fixture_repo, ui_dir=ui_dir)


def test_root_serves_the_built_ui_when_the_static_directory_has_an_index(
    fixture_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text(
        "<!doctype html><html><body><div id='radar'>radar</div></body></html>",
        encoding="utf-8",
        newline="\n",
    )
    monkeypatch.setattr(api, "_STATIC_DIR", static)
    ui_client = TestClient(create_app(fixture_repo))

    response = ui_client.get("/")

    assert response.status_code == 200
    assert "radar" in response.text
    api_client_response = ui_client.get("/api/claims")
    assert api_client_response.status_code == 200
