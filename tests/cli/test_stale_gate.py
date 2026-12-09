"""The M1 acceptance gate: mutating a file stales exactly the claims anchored to it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from typer.testing import CliRunner

from scripts import make_fixture
from sonda.cli import app

runner = CliRunner()

ANCHORED_FILE = "app/api/users.py"


def fixture_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    return repo


def run_json(arguments: list[str]) -> tuple[int, dict[str, Any]]:
    result = runner.invoke(app, arguments)
    if not result.stdout.strip():
        return result.exit_code, {}
    return result.exit_code, cast("dict[str, Any]", json.loads(result.stdout))


def _diagnosis(repo: Path, payload: dict[str, Any]) -> str:
    """A failure message with the state that decides the gate."""
    status = make_fixture.git(repo, "status", "--porcelain")
    diff = make_fixture.git(repo, "diff", "--name-only", "HEAD")
    freshness = {claim["claim_id"]: claim["freshness"] for claim in payload.get("claims", [])}
    paths = sorted(
        {
            anchor["path"]
            for claim in payload.get("claims", [])
            for anchor in cast("list[dict[str, Any]]", claim["anchors"])
        }
    )
    return (
        f"should_fail_ci={payload.get('should_fail_ci')} "
        f"freshness={freshness} anchor_paths={paths} "
        f"git status={(status or '').strip()!r} git diff={(diff or '').strip()!r}"
    )


def drift_inside_anchor(repo: Path, report: dict[str, Any], path: str) -> None:
    """Change one line of every anchor that points at ``path``.

    The acceptance criterion is file level: mutating a file must stale every
    claim anchored to it. Each claim pins its own line range, so the drift has
    to land inside every range, and no line is added or removed, which would
    shift the ranges below it.
    """
    starts: set[int] = set()
    for claim in cast("list[dict[str, Any]]", report["claims"]):
        for anchor in cast("list[dict[str, Any]]", claim["anchors"]):
            if anchor["path"] == path:
                starts.add(int(anchor["start_line"]))
    assert starts, f"no claim is anchored to {path}"
    target = repo / path
    lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
    for start_line in sorted(starts):
        index = start_line - 1
        lines[index] = lines[index].rstrip("\n") + "  # drift\n"
    target.write_text("".join(lines), encoding="utf-8", newline="\n")


def claims_by_path(payload: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Group verified claims by the paths their anchors cover."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for claim in cast("list[dict[str, Any]]", payload["claims"]):
        for anchor in cast("list[dict[str, Any]]", claim["anchors"]):
            grouped.setdefault(cast("str", anchor["path"]), []).append(claim)
    return grouped


def test_mutating_one_file_stales_exactly_the_claims_anchored_to_it(tmp_path: Path) -> None:
    repo = fixture_repo(tmp_path)
    scan_code, scan_payload = run_json(["scan", str(repo), "--json"])
    assert scan_code == 0, scan_payload
    before_code, before = run_json(["verify", str(repo), "--json"])
    assert before_code == 0
    assert {claim["freshness"] for claim in before["claims"]} == {"fresh"}
    anchored = claims_by_path(before)
    assert ANCHORED_FILE in anchored, sorted(anchored)

    drift_inside_anchor(repo, before, ANCHORED_FILE)

    after_code, after = run_json(["verify", str(repo), "--json"])

    assert after_code == 0

    touched = {claim["claim_id"] for claim in anchored[ANCHORED_FILE]}
    stale = {claim["claim_id"] for claim in after["claims"] if claim["freshness"] == "stale"}
    fresh = {claim["claim_id"] for claim in after["claims"] if claim["freshness"] == "fresh"}

    assert stale == touched, f"stale {sorted(stale)} vs anchored {sorted(touched)}"
    assert not (fresh & touched), "a claim anchored to the mutated file kept fresh"
    assert len(fresh) + len(stale) == len(after["claims"])


def test_the_ci_gate_fails_for_drift_in_a_changed_file(tmp_path: Path) -> None:
    repo = fixture_repo(tmp_path)
    assert run_json(["scan", str(repo), "--json"])[0] == 0
    assert run_json(["verify", str(repo), "--json"])[0] == 0
    drift_inside_anchor(repo, run_json(["verify", str(repo), "--json"])[1], ANCHORED_FILE)

    code, payload = run_json(["verify", str(repo), "--ci", "--json"])

    assert code == 1, _diagnosis(repo, payload)
    assert payload["should_fail_ci"] is True, _diagnosis(repo, payload)


def test_committed_drift_does_not_fail_an_unrelated_ci_run(tmp_path: Path) -> None:
    repo = fixture_repo(tmp_path)
    assert run_json(["scan", str(repo), "--json"])[0] == 0
    assert run_json(["verify", str(repo), "--json"])[0] == 0
    drift_inside_anchor(repo, run_json(["verify", str(repo), "--json"])[1], ANCHORED_FILE)
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "drift", date="2026-03-01")

    code, payload = run_json(["verify", str(repo), "--ci", "--json"])

    assert code == 0, _diagnosis(repo, payload)
    assert payload["should_fail_ci"] is False, _diagnosis(repo, payload)
    assert any(claim["freshness"] == "stale" for claim in payload["claims"]), _diagnosis(
        repo, payload
    )
    assert any(claim["freshness"] == "fresh" for claim in payload["claims"]), _diagnosis(
        repo, payload
    )


def test_a_clean_repository_passes_the_ci_gate(tmp_path: Path) -> None:
    repo = fixture_repo(tmp_path)
    assert run_json(["scan", str(repo), "--json"])[0] == 0

    code, payload = run_json(["verify", str(repo), "--ci", "--json"])

    assert code == 0
    assert payload["should_fail_ci"] is False


def test_an_unresolvable_base_ref_is_a_reported_error(tmp_path: Path) -> None:
    repo = fixture_repo(tmp_path)
    assert run_json(["scan", str(repo), "--json"])[0] == 0

    result = runner.invoke(app, ["verify", str(repo), "--ci", "--base-ref", "no-such-ref"])

    assert result.exit_code == 1
    assert "cannot compare against" in result.stderr
