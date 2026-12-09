"""Shape tests for the shared pydantic models (BRIEF.md 6.2)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from sonda.models import Anchor, Claim, Run

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
SHA = "a" * 64


def make_anchor() -> Anchor:
    return Anchor(
        path="src/app/main.py",
        start_line=1,
        end_line=3,
        content_sha256=SHA,
        commit="0" * 40,
    )


def make_run() -> Run:
    return Run(
        id="run-1",
        argv=["pytest", "-q"],
        cwd="/repo",
        exit_code=0,
        stdout_sha256=SHA,
        stdout_excerpt="ok",
        duration_ms=12,
        started_at=NOW,
    )


def make_claim() -> Claim:
    return Claim(
        id="claim-1",
        kind="entry_point",
        statement="src/app/main.py defines GET /health",
        tag="inferred",
        basis="rule:fastapi-routes",
        anchors=[make_anchor()],
        run_ids=[],
        freshness="fresh",
        created_at=NOW,
        verified_at=None,
    )


def test_anchor_keeps_every_field() -> None:
    anchor = make_anchor()
    assert anchor.path == "src/app/main.py"
    assert (anchor.start_line, anchor.end_line) == (1, 3)
    assert anchor.content_sha256 == SHA
    assert anchor.commit == "0" * 40


def test_run_keeps_every_field() -> None:
    run = make_run()
    assert run.id == "run-1"
    assert run.argv == ["pytest", "-q"]
    assert run.cwd == "/repo"
    assert run.exit_code == 0
    assert run.stdout_sha256 == SHA
    assert run.stdout_excerpt == "ok"
    assert run.duration_ms == 12
    assert run.started_at == NOW


def test_claim_keeps_every_field_and_defaults() -> None:
    claim = make_claim()
    assert claim.id == "claim-1"
    assert claim.kind == "entry_point"
    assert claim.tag == "inferred"
    assert claim.basis == "rule:fastapi-routes"
    assert claim.freshness == "fresh"
    assert claim.created_at == NOW
    assert claim.verified_at is None
    assert claim.run_ids == []
    assert claim.anchors == [make_anchor()]


@pytest.mark.parametrize(
    ("field", "value"),
    [("kind", "opinion"), ("tag", "maybe"), ("freshness", "ok")],
)
def test_claim_rejects_unknown_literals(field: str, value: str) -> None:
    fields = {
        "id": "claim-1",
        "kind": "entry_point",
        "statement": "x",
        "tag": "inferred",
        "basis": "rule:fastapi-routes",
        "freshness": "fresh",
        "created_at": NOW,
    }
    fields[field] = value
    with pytest.raises(ValidationError):
        Claim.model_validate(fields)
