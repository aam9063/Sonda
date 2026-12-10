"""`sonda impact` and `sonda trace` over the deterministic fixture."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from typer.testing import CliRunner

from scripts import make_fixture
from sonda.cli import app

runner = CliRunner()


def scanned_fixture(tmp_path: Path) -> Path:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    scanned = runner.invoke(app, ["scan", str(repo), "--json"])
    assert scanned.exit_code == 0, scanned.output
    return repo


def payload_of(result: Any) -> dict[str, Any]:
    return cast("dict[str, Any]", json.loads(result.stdout))


def test_impact_lists_direct_dependents_and_the_covering_test(tmp_path: Path) -> None:
    repo = scanned_fixture(tmp_path)

    result = runner.invoke(
        app, ["impact", "app/repositories/user_repository.py", str(repo), "--json"]
    )

    assert result.exit_code == 0, result.output
    payload = payload_of(result)
    direct = {node["id"]: node for node in payload["direct"]}
    assert "app/services/user_service.py" in direct
    assert direct["app/services/user_service.py"]["distance"] == 1


def test_impact_of_an_unknown_node_prints_a_reason(tmp_path: Path) -> None:
    repo = scanned_fixture(tmp_path)

    result = runner.invoke(app, ["impact", "app/nope.py", str(repo), "--json"])

    assert result.exit_code == 0
    assert payload_of(result)["reason"] == "unknown node: app/nope.py"


def test_trace_reaches_persistence_and_keeps_inferred_hops_discontinuous(
    tmp_path: Path,
) -> None:
    repo = scanned_fixture(tmp_path)

    result = runner.invoke(app, ["trace", "GET /users/", str(repo), "--json"])

    assert result.exit_code == 0, result.output
    payload = payload_of(result)
    assert payload["reaches_persistence"] is True
    assert any(hop["confidence"] == "inferred" for hop in payload["hops"])
    assert all(hop["reason"] for hop in payload["hops"] if hop["confidence"] == "inferred")


def test_the_commands_require_a_ledger(tmp_path: Path) -> None:
    repo = tmp_path / "unscanned"
    make_fixture.build(repo)

    impact = runner.invoke(app, ["impact", "app/main.py", str(repo)])
    trace = runner.invoke(app, ["trace", "GET /users/", str(repo)])

    assert impact.exit_code == 1
    assert "run sonda scan first" in impact.stderr
    assert trace.exit_code == 1
    assert "run sonda scan first" in trace.stderr
