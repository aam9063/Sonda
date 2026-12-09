"""The dependency graph: nodes, edges, rings, risk and the written map."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sonda.graph import RepositoryMap, build_map, write_map
from sonda.history import HistorySignals
from sonda.models import Anchor, Claim
from sonda.scan import ScanResult

Chain = tuple[Path, ScanResult, HistorySignals]


def _entry_claim(claim_id: str, path: str, *, basis: str = "rule:py:fastapi-route") -> Claim:
    return Claim(
        id=claim_id,
        kind="entry_point",
        statement="GET /ping",
        tag="confirmed",
        basis=basis,
        anchors=[
            Anchor(path=path, start_line=1, end_line=1, content_sha256="0" * 64, commit="head")
        ],
        freshness="fresh",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_nodes_cover_every_scanned_file(chain: Chain) -> None:
    repo, scan, history = chain
    repository_map = build_map(repo, scan, history)

    assert [node.id for node in repository_map.nodes] == sorted(info.path for info in scan.files)
    assert all(node.id == node.path for node in repository_map.nodes)
    languages = {node.id: node.lang for node in repository_map.nodes}
    assert languages["src/main.py"] == "python"
    assert languages["web/main.ts"] == "typescript"


def test_python_import_edges_resolve_to_tracked_files(chain: Chain) -> None:
    repo, scan, history = chain
    repository_map = build_map(repo, scan, history)

    imports = {(edge.src, edge.dst) for edge in repository_map.edges if edge.kind == "import"}

    assert ("src/main.py", "src/runner.py") in imports
    assert ("src/runner.py", "src/core.py") in imports
    assert ("src/core.py", "src/store.py") in imports


def test_typescript_import_edges_resolve_to_tracked_files(chain: Chain) -> None:
    repo, scan, history = chain
    repository_map = build_map(repo, scan, history)

    imports = {(edge.src, edge.dst) for edge in repository_map.edges if edge.kind == "import"}

    assert ("web/main.ts", "web/feature.ts") in imports


def test_unresolved_imports_produce_no_edge(chain: Chain) -> None:
    repo, scan, history = chain
    repository_map = build_map(repo, scan, history)

    assert not any(edge.src == "web/orphan.ts" for edge in repository_map.edges)
    assert all(edge.dst != "missing-package" for edge in repository_map.edges)


def test_a_test_file_produces_a_covers_edge(chain: Chain) -> None:
    repo, scan, history = chain
    repository_map = build_map(repo, scan, history)

    covers = {(edge.src, edge.dst) for edge in repository_map.edges if edge.kind == "covers"}

    assert ("tests/test_core.py", "src/core.py") in covers


def test_rings_follow_the_import_chain(chain: Chain) -> None:
    repo, scan, history = chain
    repository_map = build_map(repo, scan, history)

    rings = {node.id: node.ring for node in repository_map.nodes}

    assert rings["src/main.py"] == 1
    assert rings["src/runner.py"] == 2
    assert rings["src/core.py"] == 3
    assert rings["src/store.py"] == 4
    assert rings["tests/test_core.py"] == 4
    assert rings["web/main.ts"] == 1
    assert rings["web/feature.ts"] == 2
    assert rings["web/orphan.ts"] == 4
    assert all(node.ring_claim_id == "" for node in repository_map.nodes)


def test_entry_point_claims_set_ring_one(chain: Chain) -> None:
    repo, scan, history = chain
    claim = _entry_claim("claim-1", "src/runner.py")

    repository_map = build_map(repo, scan, history, claims=[claim])

    rings = {node.id: node.ring for node in repository_map.nodes}
    assert rings["src/runner.py"] == 1
    assert rings["src/main.py"] == 2
    assert rings["src/core.py"] == 2
    assert rings["src/store.py"] == 3
    assert rings["web/feature.ts"] == 4
    assert all(node.ring_claim_id == "" for node in repository_map.nodes)


def test_risk_scores_are_deterministic_and_within_unit_range(chain: Chain) -> None:
    repo, scan, history = chain
    first = build_map(repo, scan, history)
    second = build_map(repo, scan, history)

    assert [node.risk_score for node in first.nodes] == [node.risk_score for node in second.nodes]
    assert all(0.0 <= node.risk_score <= 1.0 for node in first.nodes)


def test_risk_score_combines_churn_fan_in_and_missing_coverage(chain: Chain) -> None:
    repo, scan, history = chain
    repository_map = build_map(repo, scan, history)
    by_id = {node.id: node for node in repository_map.nodes}

    assert by_id["src/store.py"].risk_score == pytest.approx(0.28)
    assert by_id["src/core.py"].risk_score == pytest.approx(0.17)


def test_route_edges_come_from_route_claims_only(chain: Chain) -> None:
    repo, scan, history = chain
    route_claim = _entry_claim("route-1", "src/runner.py")
    cli_claim = _entry_claim("cli-1", "src/runner.py", basis="rule:py:cli-command")

    repository_map = build_map(repo, scan, history, claims=[route_claim, cli_claim])

    routes = {
        (edge.src, edge.dst, edge.claim_id) for edge in repository_map.edges if edge.kind == "route"
    }
    assert routes == {("src/runner.py", "src/core.py", "route-1")}


def test_edges_are_sorted_and_deterministic(chain: Chain) -> None:
    repo, scan, history = chain
    first = build_map(repo, scan, history)
    second = build_map(repo, scan, history)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    keys = [(edge.kind, edge.src, edge.dst, edge.claim_id) for edge in first.edges]
    assert keys == sorted(keys)


def test_write_map_writes_byte_stable_sorted_json(chain: Chain, tmp_path: Path) -> None:
    repo, scan, history = chain
    first_path = tmp_path / "first.json"
    second_path = tmp_path / "second.json"

    write_map(build_map(repo, scan, history), first_path)
    write_map(build_map(repo, scan, history), second_path)

    assert first_path.read_bytes() == second_path.read_bytes()
    text = first_path.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert "\r" not in text
    assert text.startswith('{\n  "edges"')
    assert set(json.loads(text)) == {"edges", "head_commit", "nodes", "root"}


def test_write_map_round_trips_through_pydantic(chain: Chain, tmp_path: Path) -> None:
    repo, scan, history = chain
    target = tmp_path / "map.json"

    write_map(build_map(repo, scan, history), target)

    restored = RepositoryMap.model_validate_json(target.read_text(encoding="utf-8"))
    assert restored == build_map(repo, scan, history)
