"""The logic of ``sonda scan``: scan, rules, ledger, history and map.

The Typer command stays a thin wrapper in :mod:`sonda.cli`; this module takes
plain arguments so tests can call the logic without the CLI. Nothing here
executes scanned code, and every write stays under ``<repo>/.sonda/``.

Coverage limits (I-8): the rule ids below mirror the constants owned by
``sonda.scan.rules``, whose registry does not export them; the ``scan`` and
``verify`` test suites pin both sides so a renamed rule fails loudly here.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from sonda import gitio
from sonda.cli.errors import CliError
from sonda.graph import RepositoryMap, build_map, write_map
from sonda.history import HistorySignals, analyze_history
from sonda.ledger import Ledger
from sonda.models import Claim, ClaimTag, ScanOutput
from sonda.scan import ScanResult, scan_repository
from sonda.scan.rules import find_claims

__all__ = ["run_scan"]

_LEDGER_RELATIVE = ".sonda/ledger.sqlite3"
_MAP_RELATIVE = ".sonda/map.json"
_TAG_ORDER: tuple[ClaimTag, ...] = ("confirmed", "inferred", "unverified")

_RULES_BY_LANGUAGE: dict[str, tuple[str, ...]] = {
    "python": (
        "py:fastapi-route",
        "py:flask-route",
        "py:cli-command",
        "py:custom-route-decorator",
        "py:django-url",
        "py:test-location",
    ),
    "typescript": (
        "ts:angular-route",
        "ts:angular-component",
        "ts:angular-service",
        "ts:exported-entry",
        "ts:test-location",
    ),
}


def run_scan(repo: Path, *, since_days: int = 90, use_llm: bool = False) -> ScanOutput:
    """Scan ``repo`` into the evidence ledger and the map, and return the payload.

    ``since_days`` is the history window for churn and owners. ``use_llm`` is
    accepted for surface parity and does nothing in M1: no LLM module is wired
    yet, so the scan never depends on it. Raises :class:`CliError` when
    ``repo`` is not a git repository.
    """
    root = repo.resolve()
    if not gitio.is_git_repository(root):
        raise CliError(f"not a git repository: {repo}")
    scan = scan_repository(root)
    now = datetime.now(UTC)
    claims = find_claims(root, scan, now=now)
    coverage_limits = _store_claims(root, scan, claims)
    signals = analyze_history(root, since_days=since_days)
    repository_map = _build_map(root, scan, signals, claims)
    write_map(repository_map, root / _MAP_RELATIVE)
    return _payload(scan, repository_map, claims, coverage_limits)


def _store_claims(repo: Path, scan: ScanResult, claims: list[Claim]) -> int:
    """Store new claims and record one coverage limit per empty rule (I-8).

    Returns the number of coverage limits recorded by this run; a scope that
    a previous run already recorded is not appended again.
    """
    (repo / ".sonda").mkdir(exist_ok=True)
    recorded = 0
    with Ledger(repo / _LEDGER_RELATIVE) as ledger:
        for claim in claims:
            if ledger.get_claim(claim.id) is None:
                ledger.add_claim(claim)
        bases = {claim.basis for claim in claims}
        recorded_scopes = {limit.scope for limit in ledger.list_coverage_limits()}
        for scope, reason in _empty_rule_limits(scan, bases):
            if scope in recorded_scopes:
                continue
            ledger.add_coverage_limit(scope, reason)
            recorded += 1
    return recorded


def _empty_rule_limits(scan: ScanResult, bases: set[str]) -> list[tuple[str, str]]:
    """One limit per rule whose stack is present and that produced no claim."""
    limits: list[tuple[str, str]] = []
    stacks: dict[str, bool] = {
        "python": scan.stack.python,
        "typescript": scan.stack.typescript,
    }
    for language, present in stacks.items():
        if not present:
            continue
        for rule_id in _RULES_BY_LANGUAGE[language]:
            basis = f"rule:{rule_id}"
            if basis not in bases:
                limits.append(
                    (
                        basis,
                        f"rule {rule_id} found no claims in the {language} files of "
                        "this repository",
                    )
                )
    return limits


def _build_map(
    repo: Path,
    scan: ScanResult,
    signals: HistorySignals,
    claims: list[Claim],
) -> RepositoryMap:
    return build_map(repo, scan, signals, claims=claims)


def _payload(
    scan: ScanResult,
    repository_map: RepositoryMap,
    claims: list[Claim],
    coverage_limits: int,
) -> ScanOutput:
    return ScanOutput(
        repo_root=scan.repo_root,
        head_commit=scan.head_commit,
        claims_by_tag={tag: sum(1 for claim in claims if claim.tag == tag) for tag in _TAG_ORDER},
        coverage_limits=coverage_limits,
        files=len(scan.files),
        nodes=len(repository_map.nodes),
        edges=len(repository_map.edges),
        parse_failures=len(scan.parse_failures),
        artifacts=[_LEDGER_RELATIVE, _MAP_RELATIVE],
    )
