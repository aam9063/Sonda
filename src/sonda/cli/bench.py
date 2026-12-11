"""The logic of ``sonda bench``: entry-point precision, recall and scan time.

The Typer command stays a thin wrapper in :mod:`sonda.cli`; this module takes
plain arguments so tests can call the logic without the CLI. The bench never
writes a ledger or a map: it scans in memory, matches scanned ``entry_point``
claims against the hand-written truth of ``bench/<name>/truth.yaml`` and
reports one row per pinned repository.

A repository is skipped, never fabricated, when its truth file is missing;
every truth row must carry a ``source`` citation, or the whole bench stops
(a truth row without one is a guess, not ground truth).
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError

from sonda import gitio
from sonda.cli.errors import CliError
from sonda.graph import build_map
from sonda.history import analyze_history
from sonda.models import Claim
from sonda.scan import scan_repository
from sonda.scan.rules import find_claims

__all__ = ["BenchOutput", "BenchRow", "run_bench"]


class RepoEntry(BaseModel):
    """One pinned repository as ``bench/repos.yaml`` declares it."""

    name: str
    url: str
    commit: str
    truth: str


class BenchConfig(BaseModel):
    """The parsed ``bench/repos.yaml``: the pinned repositories to measure."""

    repos: list[RepoEntry] = Field(default_factory=list[RepoEntry])


class TruthRow(BaseModel):
    """One hand-written expected entry point with its source citation."""

    file: str
    statement: str
    source: str


class TruthFile(BaseModel):
    """The parsed ``truth.yaml`` of one bench repository."""

    entry_points: list[TruthRow] = Field(default_factory=list[TruthRow])


class BenchMetrics(BaseModel):
    """The measured counts of one repository, before its identity is attached."""

    entry_points_scanned: int
    entry_points_truth: int
    matched: int
    precision: float | None
    recall: float | None
    scan_time_seconds: float


class BenchRow(BaseModel):
    """One measured repository, or the reason it was skipped."""

    name: str
    head_commit: str
    entry_points_scanned: int = 0
    entry_points_truth: int = 0
    matched: int = 0
    precision: float | None = None
    recall: float | None = None
    scan_time_seconds: float | None = None
    skipped: str | None = None


class BenchOutput(BaseModel):
    """JSON payload of ``sonda bench --json``: one row per pinned repository."""

    repos: list[BenchRow] = Field(default_factory=list[BenchRow])


def run_bench(
    config: Path | None = None,
    *,
    fetch: bool = False,
    cache_dir: Path | None = None,
) -> BenchOutput:
    """Measure every repository pinned in ``config`` and return the payload.

    ``config`` defaults to ``bench/repos.yaml`` under the current directory;
    truth paths are resolved relative to the directory that contains the
    ``bench/`` tree. With ``fetch`` each repository is cloned from its URL at
    the pinned commit into ``cache_dir`` (default
    ``<repo root>/.sonda/bench/<name>``); without it the cached checkout must
    already exist at exactly the pinned commit, so a stale cache fails loudly
    instead of measuring the wrong code. Raises :class:`CliError` when the
    configuration is unreadable, a truth row lacks its ``source`` citation, or
    a checkout cannot be pinned.
    """
    root = Path.cwd()
    config_path = config if config is not None else root / "bench" / "repos.yaml"
    if not config_path.is_file():
        raise CliError(f"no bench configuration at {config_path}")
    entries = _read_config(config_path)
    truth_root = config_path.parent.parent
    cache_root = cache_dir if cache_dir is not None else root / ".sonda" / "bench"
    rows: list[BenchRow] = []
    for entry in entries:
        rows.append(_measure(entry, truth_root, cache_root, fetch=fetch))
    return BenchOutput(repos=rows)


def _read_config(config_path: Path) -> list[RepoEntry]:
    try:
        document = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise CliError(f"unreadable bench configuration {config_path}: {error}") from error
    try:
        parsed = BenchConfig.model_validate(document)
    except ValidationError as error:
        raise CliError(f"bench configuration {config_path} is invalid: {error}") from error
    return parsed.repos


def _measure(entry: RepoEntry, truth_root: Path, cache_root: Path, *, fetch: bool) -> BenchRow:
    truth_path = truth_root / entry.truth
    head_commit, repo_path = _checkout(entry, cache_root, fetch=fetch)
    if not truth_path.is_file():
        return BenchRow(
            name=entry.name, head_commit=head_commit, skipped=f"no truth file at {entry.truth}"
        )
    truth = _read_truth(truth_path)
    metrics = _scan_and_match(repo_path, truth)
    return BenchRow(name=entry.name, head_commit=head_commit, **metrics.model_dump())


def _checkout(entry: RepoEntry, cache_root: Path, *, fetch: bool) -> tuple[str, Path]:
    """Return the measured HEAD and its checkout path, never a wrong commit."""
    destination = cache_root / entry.name
    if fetch:
        try:
            gitio.clone_repository(entry.url, destination, commit=entry.commit)
        except gitio.GitError as error:
            raise CliError(f"cannot fetch {entry.name}: {error}") from error
    elif not destination.is_dir():
        raise CliError(
            f"no cached checkout for {entry.name} at {destination}; run sonda bench --fetch first"
        )
    try:
        head = gitio.head_commit(destination)
    except gitio.GitError as error:
        raise CliError(f"cannot measure {entry.name}: {error}") from error
    if head != entry.commit:
        raise CliError(
            f"cached checkout of {entry.name} is at {head}, not the pinned {entry.commit}; "
            "run sonda bench --fetch to refresh it"
        )
    return head, destination


def _read_truth(truth_path: Path) -> list[TruthRow]:
    try:
        document = yaml.safe_load(truth_path.read_text(encoding="utf-8"))
        truth = TruthFile.model_validate(document)
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise CliError(f"unreadable truth file {truth_path}: {error}") from error
    for row in truth.entry_points:
        if not row.source.strip():
            raise CliError(f"truth row without a source citation in {truth_path}: {row.file}")
    return truth.entry_points


def _scan_and_match(repo_path: Path, truth: list[TruthRow]) -> BenchMetrics:
    """Scan in memory, match entry points exactly and time the whole scan."""
    started = time.perf_counter()
    scan = scan_repository(repo_path)
    claims = find_claims(repo_path, scan, now=datetime.now(UTC))
    signals = analyze_history(repo_path)
    build_map(repo_path, scan, signals, claims=claims)
    elapsed = time.perf_counter() - started
    matched, scanned, total_truth = _match(claims, truth)
    return BenchMetrics(
        entry_points_scanned=scanned,
        entry_points_truth=total_truth,
        matched=matched,
        precision=matched / scanned if scanned else None,
        recall=matched / total_truth if total_truth else None,
        scan_time_seconds=elapsed,
    )


def _match(claims: list[Claim], truth: list[TruthRow]) -> tuple[int, int, int]:
    """Count exact matches, scanned entry points and truth rows."""
    entry_points = [claim for claim in claims if claim.kind == "entry_point" and claim.anchors]
    truth_pairs = {(row.file, row.statement) for row in truth}
    scanned_pairs = {(claim.anchors[0].path, claim.statement) for claim in entry_points}
    matched = len(scanned_pairs & truth_pairs)
    return matched, len(scanned_pairs), len(truth_pairs)
