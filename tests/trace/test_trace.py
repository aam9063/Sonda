"""The flight from an entry point to persistence, and the confidence of every hop."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from scripts import make_fixture
from sonda.graph import RepositoryMap
from sonda.graph import build_map as build_repository_map
from sonda.history import analyze_history
from sonda.models import Anchor, Claim, Edge, Node
from sonda.scan import scan_repository
from sonda.scan.rules import find_claims
from sonda.trace import trace_path

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def graph_of(nodes: list[str], edges: list[tuple[str, str, str]]) -> RepositoryMap:
    return RepositoryMap(
        root="/repo",
        head_commit="0" * 40,
        nodes=[Node(id=path, path=path, lang="python", ring=2) for path in nodes],
        edges=[Edge(src=src, dst=dst, kind=kind) for src, dst, kind in edges],  # type: ignore[arg-type]
    )


def claim_for(route: str, path: str) -> Claim:
    return Claim(
        id=f"claim-{path}",
        kind="entry_point",
        statement=f"FastAPI route {route}",
        tag="confirmed",
        basis="rule:py:fastapi-route",
        anchors=[
            Anchor(
                path=path,
                start_line=1,
                end_line=2,
                content_sha256="0" * 64,
                commit="0" * 40,
            )
        ],
        freshness="fresh",
        created_at=NOW,
    )


def test_a_route_traces_to_persistence(tmp_path: Path) -> None:
    (tmp_path / "app" / "repositories").mkdir(parents=True)
    (tmp_path / "app" / "api").mkdir(parents=True)
    (tmp_path / "app" / "api" / "users.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "app" / "repositories" / "user_repository.py").write_text(
        "import sqlite3\n", encoding="utf-8"
    )
    repository = graph_of(
        ["app/api/users.py", "app/repositories/user_repository.py"],
        [("app/api/users.py", "app/repositories/user_repository.py", "import")],
    )

    path = trace_path(
        tmp_path,
        repository,
        "GET /users/",
        claims=[claim_for("GET /users/", "app/api/users.py")],
    )

    assert path.reaches_persistence is True
    assert [hop.node for hop in path.hops] == [
        "app/api/users.py",
        "app/repositories/user_repository.py",
    ]
    assert all(hop.confidence == "confirmed" for hop in path.hops)
    assert path.hops[0].reason == "entry point"


def test_a_dependency_injection_hop_is_inferred_and_never_confirmed(tmp_path: Path) -> None:
    (tmp_path / "app" / "api").mkdir(parents=True)
    (tmp_path / "app" / "services").mkdir(parents=True)
    (tmp_path / "app" / "api" / "users.py").write_text(
        "from app.services.user_service import get_user_service\n"
        "def handler(service=Depends(get_user_service)):\n"
        "    return service\n",
        encoding="utf-8",
    )
    (tmp_path / "app" / "services" / "user_service.py").write_text(
        "from app.storage.store import Store\n", encoding="utf-8"
    )
    (tmp_path / "app" / "storage").mkdir(parents=True)
    (tmp_path / "app" / "storage" / "store.py").write_text("import sqlite3\n", encoding="utf-8")
    repository = graph_of(
        ["app/api/users.py", "app/services/user_service.py", "app/storage/store.py"],
        [
            ("app/api/users.py", "app/services/user_service.py", "import"),
            ("app/services/user_service.py", "app/storage/store.py", "import"),
        ],
    )

    path = trace_path(
        tmp_path,
        repository,
        "GET /users/",
        claims=[claim_for("GET /users/", "app/api/users.py")],
    )

    assert [(hop.node, hop.confidence) for hop in path.hops] == [
        ("app/api/users.py", "confirmed"),
        ("app/services/user_service.py", "inferred"),
        ("app/storage/store.py", "confirmed"),
    ]
    assert "dependency injection" in path.hops[1].reason


def test_an_unresolvable_entry_returns_a_reason(tmp_path: Path) -> None:
    path = trace_path(tmp_path, graph_of(["app/a.py"], []), "GET /nope")

    assert path.hops == []
    assert path.reaches_persistence is False
    assert path.reason == "cannot resolve entry: GET /nope"


def test_the_fixture_route_reaches_persistence_with_a_confidence_on_every_hop(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    scan = scan_repository(repo)
    history = analyze_history(repo)
    repository = build_repository_map(repo, scan, history)
    claims = find_claims(repo, scan, now=NOW)

    path = trace_path(repo, repository, "GET /users/", claims=claims)

    assert path.reaches_persistence is True
    assert all(hop.confidence in ("confirmed", "inferred") for hop in path.hops)
    assert path.hops[-1].confidence in ("confirmed", "inferred")


def test_a_factory_name_that_merely_contains_the_stem_is_not_injection(tmp_path: Path) -> None:
    """`user` inside `get_all_users` must not turn a plain import into an inferred hop."""
    (tmp_path / "app" / "api").mkdir(parents=True)
    (tmp_path / "app" / "user").mkdir(parents=True)
    (tmp_path / "app" / "api" / "users.py").write_text(
        "from app.user.store import store\n"
        "def handler(service=Depends(get_all_users)):\n"
        "    return service\n",
        encoding="utf-8",
    )
    (tmp_path / "app" / "user" / "store.py").write_text("import sqlite3\n", encoding="utf-8")
    repository = graph_of(
        ["app/api/users.py", "app/user/store.py"],
        [("app/api/users.py", "app/user/store.py", "import")],
    )

    path = trace_path(
        tmp_path,
        repository,
        "GET /users/",
        claims=[claim_for("GET /users/", "app/api/users.py")],
    )

    assert path.hops[1].confidence == "confirmed"
