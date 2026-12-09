"""Deterministic per-stack rules that emit confirmed claims.

Each rules module owns one stack and exposes a single function. This registry
is the only place that decides which stacks run, so a caller never has to know
the rule ids. Coverage limits for an empty search belong to the caller that
owns the ledger, never to a rules module (I-8).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sonda.models import Claim
from sonda.scan import ScanResult
from sonda.scan.rules.python_rules import find_python_claims
from sonda.scan.rules.typescript_rules import find_typescript_claims

__all__ = ["find_claims"]


def find_claims(repo: Path, scan: ScanResult, *, now: datetime) -> list[Claim]:
    """Run every rule whose stack the scan detected, in a stable order."""
    claims: list[Claim] = []
    if scan.stack.python:
        claims.extend(find_python_claims(repo, scan, now=now))
    if scan.stack.typescript:
        claims.extend(find_typescript_claims(repo, scan, now=now))
    return sorted(claims, key=lambda claim: (_anchor_path(claim), claim.id))


def _anchor_path(claim: Claim) -> str:
    return claim.anchors[0].path if claim.anchors else ""
