"""Regression tests for the behaviors the independent verifier proved by probe."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from sonda.ledger import Ledger
from sonda.models import Anchor, Freshness
from sonda.verify import verify_ledger

AnchorHash = Callable[[Path, str, int, int], str]
WriteFile = Callable[[Path, str, str], None]
MakeClaim = Callable[..., object]


def anchor_at(
    anchor_hash: AnchorHash,
    repo: Path,
    path: str,
    start_line: int = 1,
    end_line: int = 2,
) -> Anchor:
    return Anchor(
        path=path,
        start_line=start_line,
        end_line=end_line,
        content_sha256=anchor_hash(repo, path, start_line, end_line),
        commit="0" * 40,
    )


def add_claim(
    ledger: Ledger,
    claim_id: str,
    anchors: list[Anchor],
    freshness: Freshness = "fresh",
) -> None:
    from datetime import UTC, datetime

    from sonda.models import Claim

    ledger.add_claim(
        Claim(
            id=claim_id,
            kind="entry_point",
            statement=f"{anchors[0].path} defines a route",
            tag="inferred",
            basis="rule:fastapi-routes",
            anchors=anchors,
            freshness=freshness,
            created_at=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
        )
    )


def test_stale_claim_with_identical_content_stays_stale(
    tmp_path: Path, ledger: Ledger, write_file: WriteFile, anchor_hash: AnchorHash
) -> None:
    repo = tmp_path / "repo"
    write_file(repo, "app/main.py", "one\ntwo\n")
    add_claim(ledger, "seeded-stale", [anchor_at(anchor_hash, repo, "app/main.py")], "stale")

    report = verify_ledger(repo, ledger)

    assert report.claims[0].freshness == "stale"


def test_a_directory_where_the_file_should_be_is_missing(
    tmp_path: Path, ledger: Ledger, write_file: WriteFile
) -> None:
    repo = tmp_path / "repo"
    (repo / "app" / "main.py").mkdir(parents=True)
    add_claim(
        ledger,
        "dir",
        [
            Anchor(
                path="app/main.py",
                start_line=1,
                end_line=2,
                content_sha256="0" * 64,
                commit="0" * 40,
            )
        ],
    )

    report = verify_ledger(repo, ledger)

    assert report.claims[0].freshness == "missing"


def test_invalid_anchor_ranges_are_missing_with_a_reason(
    tmp_path: Path, ledger: Ledger, write_file: WriteFile
) -> None:
    repo = tmp_path / "repo"
    write_file(repo, "app/main.py", "one\ntwo\n")
    anchors = [
        Anchor(
            path="app/main.py",
            start_line=start,
            end_line=end,
            content_sha256="0" * 64,
            commit="0" * 40,
        )
        for start, end in ((0, 1), (3, 2), (9, 9))
    ]
    add_claim(ledger, "ranges", anchors)

    report = verify_ledger(repo, ledger)

    assert report.claims[0].freshness == "missing"
    assert all(check.reason for check in report.claims[0].anchors)


def test_lone_carriage_return_file_verifies_fresh(
    tmp_path: Path, ledger: Ledger, write_file: WriteFile, anchor_hash: AnchorHash
) -> None:
    repo = tmp_path / "repo"
    write_file(repo, "app/main.py", "one\rtwo\rthree\r")
    add_claim(ledger, "cr", [anchor_at(anchor_hash, repo, "app/main.py", 1, 1)])

    report = verify_ledger(repo, ledger)

    assert report.claims[0].freshness == "fresh"


def test_ci_gate_normalizes_dot_prefixed_and_backslash_paths(
    tmp_path: Path, ledger: Ledger, write_file: WriteFile, anchor_hash: AnchorHash
) -> None:
    repo = tmp_path / "repo"
    write_file(repo, "app/main.py", "one\ntwo\n")
    add_claim(ledger, "drift", [anchor_at(anchor_hash, repo, "app/main.py")])
    write_file(repo, "app/main.py", "one\nCHANGED\n")

    report = verify_ledger(repo, ledger)

    assert report.should_fail_ci({Path("./app/main.py").as_posix()})
    assert report.should_fail_ci({"app\\main.py"})


def test_a_two_anchor_claim_fails_ci_only_on_the_changed_anchor(
    tmp_path: Path, ledger: Ledger, write_file: WriteFile, anchor_hash: AnchorHash
) -> None:
    repo = tmp_path / "repo"
    write_file(repo, "app/main.py", "one\ntwo\n")
    write_file(repo, "app/other.py", "alpha\nbeta\n")
    anchors = [
        anchor_at(anchor_hash, repo, "app/main.py"),
        anchor_at(anchor_hash, repo, "app/other.py"),
    ]
    add_claim(ledger, "pair", anchors)
    write_file(repo, "app/other.py", "alpha\nCHANGED\n")

    report = verify_ledger(repo, ledger)

    assert report.claims[0].freshness == "stale"
    assert report.should_fail_ci({"app/other.py"})
    assert not report.should_fail_ci({"app/main.py"})
