"""Behavior tests for verify_ledger: I-3 anchor freshness recomputed at HEAD."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from sonda.ledger import Ledger
from sonda.models import Anchor, Claim, Run
from sonda.verify import VerifyReport, verify_ledger

WriteFile = Callable[[Path, str, str], None]
AnchorHash = Callable[[Path, str, int, int], str]
MakeClaim = Callable[..., Claim]
MakeRun = Callable[..., Run]

APP = "src/app/main.py"
SOURCE = 'def health() -> str:\n    return "ok"\n\n\ndef ready() -> str:\n    return "ready"\n'


def add_anchor_claim(
    ledger: Ledger,
    make_claim: MakeClaim,
    root: Path,
    anchor_hash: AnchorHash,
    *,
    path: str = APP,
    start: int = 1,
    end: int = 2,
    claim_id: str = "claim-1",
    freshness: str = "fresh",
) -> Claim:
    anchor = Anchor(
        path=path,
        start_line=start,
        end_line=end,
        content_sha256=anchor_hash(root, path, start, end),
        commit="0" * 40,
    )
    claim = make_claim(
        claim_id=claim_id,
        statement=f"{path}:{start}-{end}",
        anchors=[anchor],
        freshness=freshness,
    )
    ledger.add_claim(claim)
    return claim


def test_a_fresh_claim_with_an_unchanged_file_stays_fresh(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)

    report = verify_ledger(tmp_path, ledger)

    assert len(report.claims) == 1
    assert report.claims[0].claim_id == "claim-1"
    assert report.claims[0].freshness == "fresh"
    assert report.claims[0].anchors[0].outcome == "unchanged"
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "fresh"


def test_a_mutated_line_inside_the_range_becomes_stale(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    write_file(tmp_path, APP, SOURCE.replace('"ok"', '"error"'))

    report = verify_ledger(tmp_path, ledger)

    assert report.claims[0].freshness == "stale"
    assert report.claims[0].anchors[0].outcome == "stale"
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "stale"


def test_a_deleted_file_becomes_missing(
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

    assert report.claims[0].freshness == "missing"
    assert report.claims[0].anchors[0].outcome == "missing"
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "missing"


def test_a_stale_claim_never_returns_to_fresh_when_the_content_comes_back(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    write_file(tmp_path, APP, SOURCE.replace('"ok"', '"error"'))
    verify_ledger(tmp_path, ledger)
    write_file(tmp_path, APP, SOURCE)

    report = verify_ledger(tmp_path, ledger)

    assert report.claims[0].freshness == "stale"
    assert report.claims[0].anchors[0].outcome == "unchanged"
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "stale"


def test_a_missing_claim_does_not_return_to_fresh_when_the_file_is_restored(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    (tmp_path / APP).unlink()
    verify_ledger(tmp_path, ledger)
    write_file(tmp_path, APP, SOURCE)

    report = verify_ledger(tmp_path, ledger)

    assert report.claims[0].freshness == "missing"
    assert report.claims[0].anchors[0].outcome == "unchanged"
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "missing"


def test_a_crlf_checkout_verifies_fresh(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    crlf_source = SOURCE.replace("\n", "\r\n")
    write_file(tmp_path, APP, crlf_source)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)

    report = verify_ledger(tmp_path, ledger)

    assert report.claims[0].freshness == "fresh"
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "fresh"


def test_a_bom_prefixed_file_verifies_fresh(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    target = tmp_path / APP
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"\xef\xbb\xbf" + SOURCE.encode("utf-8"))
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)

    report = verify_ledger(tmp_path, ledger)

    assert report.claims[0].freshness == "fresh"


def test_a_file_in_another_encoding_reports_missing_with_a_reason(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    (tmp_path / APP).write_bytes(b"caf\xe9 = 1\n")

    report = verify_ledger(tmp_path, ledger)

    anchor = report.claims[0].anchors[0]
    assert report.claims[0].freshness == "missing"
    assert anchor.outcome == "missing"
    assert anchor.reason != ""
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "missing"


def test_an_anchor_range_that_no_longer_exists_reports_missing(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash, start=1, end=4)
    write_file(tmp_path, APP, 'def health() -> str:\n    return "ok"\n')

    report = verify_ledger(tmp_path, ledger)

    anchor = report.claims[0].anchors[0]
    assert report.claims[0].freshness == "missing"
    assert anchor.outcome == "missing"
    assert anchor.reason != ""


def test_a_claim_with_no_anchors_is_skipped(
    tmp_path: Path,
    ledger: Ledger,
    make_claim: MakeClaim,
    make_run: MakeRun,
) -> None:
    ledger.add_run(make_run())
    claim = make_claim(run_ids=["run-1"], anchors=[])
    ledger.add_claim(claim)

    report = verify_ledger(tmp_path, ledger)

    assert report.claims == []
    stored = ledger.get_claim("claim-1")
    assert stored is not None
    assert stored.freshness == "fresh"


def test_two_runs_on_the_same_content_return_identical_reports(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash, claim_id="claim-1")
    write_file(tmp_path, "src/app/util.py", "def helper() -> int:\n    return 1\n")
    add_anchor_claim(
        ledger,
        make_claim,
        tmp_path,
        anchor_hash,
        path="src/app/util.py",
        claim_id="claim-2",
    )
    write_file(tmp_path, APP, SOURCE.replace('"ok"', '"error"'))

    first = verify_ledger(tmp_path, ledger)
    second = verify_ledger(tmp_path, ledger)

    assert first.model_dump() == second.model_dump()
    assert first.model_dump_json() == second.model_dump_json()


def test_the_report_serializes_to_json(
    tmp_path: Path,
    ledger: Ledger,
    write_file: WriteFile,
    anchor_hash: AnchorHash,
    make_claim: MakeClaim,
) -> None:
    write_file(tmp_path, APP, SOURCE)
    add_anchor_claim(ledger, make_claim, tmp_path, anchor_hash)
    write_file(tmp_path, APP, SOURCE.replace('"ok"', '"error"'))

    report = verify_ledger(tmp_path, ledger)

    payload = report.model_dump(mode="json")
    assert isinstance(payload, dict)
    assert VerifyReport.model_validate(payload) == report
