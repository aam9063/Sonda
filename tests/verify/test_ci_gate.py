"""Tests for the ``--ci`` gate: exit-worthy drift is drift inside changed paths."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from sonda.ledger import Ledger
from sonda.models import Anchor, Claim, Run
from sonda.verify import verify_ledger

WriteFile = Callable[[Path, str, str], None]
AnchorHash = Callable[[Path, str, int, int], str]
MakeClaim = Callable[..., Claim]
MakeRun = Callable[..., Run]

APP = "src/app/main.py"
SOURCE = 'def health() -> str:\n    return "ok"\n'


def add_anchor_claim(
    ledger: Ledger,
    make_claim: MakeClaim,
    root: Path,
    anchor_hash: AnchorHash,
    *,
    path: str = APP,
    claim_id: str = "claim-1",
) -> Claim:
    anchor = Anchor(
        path=path,
        start_line=1,
        end_line=1,
        content_sha256=anchor_hash(root, path, 1, 1),
        commit="0" * 40,
    )
    claim = make_claim(claim_id=claim_id, statement=f"{path}:1", anchors=[anchor])
    ledger.add_claim(claim)
    return claim


def test_a_stale_claim_anchored_in_a_changed_path_fails_ci(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    write_file(tmp_path, APP, SOURCE.replace("def health", "def wellness"))

    report = verify_ledger(tmp_path, ledger)

    assert report.should_fail_ci({APP}) is True
    assert report.should_fail_ci({"docs/readme.md"}) is False


def test_a_missing_claim_anchored_in_a_changed_path_fails_ci(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    (tmp_path / APP).unlink()

    report = verify_ledger(tmp_path, ledger)

    assert report.should_fail_ci({APP}) is True
    assert report.should_fail_ci({"docs/readme.md"}) is False


def test_drift_outside_the_changed_paths_does_not_fail_ci(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    write_file(tmp_path, "src/app/util.py", "def helper() -> int:\n    return 1\n")
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    add_anchor_claim(
        ledger,
        make_claim,
        tmp_path,
        anchor_hash,
        path="src/app/util.py",
        claim_id="claim-2",
    )
    write_file(tmp_path, APP, SOURCE.replace("def health", "def wellness"))

    report = verify_ledger(tmp_path, ledger)

    assert report.claims[0].freshness == "stale"
    assert report.should_fail_ci({"src/app/util.py"}) is False
    assert report.should_fail_ci({APP}) is True
    assert report.should_fail_ci(set()) is False


def test_an_unchanged_claim_inside_a_changed_path_does_not_fail_ci(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    write_file(tmp_path, APP, SOURCE + "\n")

    report = verify_ledger(tmp_path, ledger)

    assert report.claims[0].freshness == "fresh"
    assert report.should_fail_ci({APP}) is False
