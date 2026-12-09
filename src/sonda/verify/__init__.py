"""Re-hashes anchors at HEAD and reports freshness (I-3).

For every claim with anchors, each anchored line range is re-read from the
repository at HEAD and hashed with ``sonda.models.hash_lines``. A differing
hash marks the claim ``stale``, an unreadable or absent file marks it
``missing``. A claim whose anchors all still hash equal keeps its current
freshness: it never returns to ``fresh`` on its own, only re-running the rule
or command that produced it can restore that (I-3). Outcomes are persisted
through ``Ledger.set_freshness``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from sonda.ledger import Ledger
from sonda.models import Anchor, Claim, Freshness, hash_lines

__all__ = ["AnchorCheck", "ClaimCheck", "VerifyReport", "verify_ledger"]

AnchorOutcome = Literal["unchanged", "stale", "missing"]

_CAPTURE_ENCODING = "utf-8-sig"


class AnchorCheck(BaseModel):
    """The outcome of re-hashing one anchor at HEAD."""

    path: str
    start_line: int
    end_line: int
    outcome: AnchorOutcome
    reason: str = ""


class ClaimCheck(BaseModel):
    """The outcome of re-verifying one claim against the repository at HEAD."""

    claim_id: str
    statement: str
    freshness: Freshness
    anchors: list[AnchorCheck] = Field(default_factory=list[AnchorCheck])


class VerifyReport(BaseModel):
    """Freshness of every anchored claim after re-hashing at HEAD.

    Deterministic for a given repository content: it carries no wall-clock
    fields, so two runs over unchanged content serialize identically.
    """

    claims: list[ClaimCheck] = Field(default_factory=list[ClaimCheck])

    def should_fail_ci(self, changed_paths: set[str]) -> bool:
        """Return whether any ``stale`` or ``missing`` claim anchors a changed path.

        ``changed_paths`` are repository-root-relative paths of the files a CI
        run touched. Drift in files the run did not touch must not fail CI.
        """
        changed = {_normalize(path) for path in changed_paths}
        return any(
            claim.freshness in ("stale", "missing")
            and any(
                anchor.outcome != "unchanged" and _normalize(anchor.path) in changed
                for anchor in claim.anchors
            )
            for claim in self.claims
        )


def _normalize(path: str) -> str:
    """Normalize a repository path to forward slashes on every platform.

    ``Path.as_posix`` converts only the native separator, so a posix caller
    passing a Windows style path keeps its backslashes and would silently miss
    the anchor it means to match.
    """
    return Path(path).as_posix().replace("\\", "/")


def verify_ledger(repo_root: Path, ledger: Ledger) -> VerifyReport:
    """Re-hash every anchored claim at ``repo_root`` and persist the outcome."""
    root = Path(repo_root)
    checks: list[ClaimCheck] = []
    for claim in ledger.list_claims():
        if not claim.anchors:
            continue
        anchor_checks = [_check_anchor(root, anchor) for anchor in claim.anchors]
        freshness = _resolve_freshness(claim, anchor_checks)
        ledger.set_freshness(claim.id, freshness)
        checks.append(
            ClaimCheck(
                claim_id=claim.id,
                statement=claim.statement,
                freshness=freshness,
                anchors=anchor_checks,
            )
        )
    return VerifyReport(claims=checks)


def _resolve_freshness(claim: Claim, anchor_checks: list[AnchorCheck]) -> Freshness:
    if all(check.outcome == "unchanged" for check in anchor_checks):
        return claim.freshness
    if any(check.outcome == "missing" for check in anchor_checks):
        return "missing"
    return "stale"


def _check_anchor(root: Path, anchor: Anchor) -> AnchorCheck:
    def outcome(value: AnchorOutcome, reason: str = "") -> AnchorCheck:
        return AnchorCheck(
            path=anchor.path,
            start_line=anchor.start_line,
            end_line=anchor.end_line,
            outcome=value,
            reason=reason,
        )

    target = root / anchor.path
    if not target.is_file():
        return outcome("missing", "file is missing")
    try:
        with target.open("r", encoding=_CAPTURE_ENCODING, newline="") as stream:
            text = stream.read()
    except (OSError, UnicodeError) as error:
        return outcome(
            "missing",
            f"file could not be read as {_CAPTURE_ENCODING} with newlines untouched: {error}",
        )
    try:
        digest = hash_lines(text, anchor.start_line, anchor.end_line)
    except ValueError as error:
        return outcome("missing", f"anchor range no longer exists: {error}")
    if digest != anchor.content_sha256:
        return outcome("stale", "anchored lines changed since capture")
    return outcome("unchanged")
