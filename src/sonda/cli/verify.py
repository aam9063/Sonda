"""The logic of ``sonda verify``: re-hash anchors, the report and the CI gate.

The Typer command stays a thin wrapper in :mod:`sonda.cli`; this module takes
plain arguments so tests can call the logic without the CLI. Git runs only
through :mod:`sonda.gitio`, which owns every git subprocess in the package.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from sonda import gitio
from sonda.cli.errors import CliError
from sonda.ledger import Ledger
from sonda.verify import VerifyReport, verify_ledger

__all__ = ["VerifyOutcome", "run_verify"]


class VerifyOutcome(BaseModel):
    """The verification report plus the CI gate verdict when ``ci`` was asked."""

    report: VerifyReport
    should_fail_ci: bool | None = Field(default=None)


def run_verify(
    repo: Path,
    *,
    ci: bool = False,
    base_ref: str = "HEAD",
    use_llm: bool = False,
) -> VerifyOutcome:
    """Verify the ledger of ``repo`` at HEAD and return the report.

    ``base_ref`` is the git ref the CI gate compares the worktree against;
    the three-dot ``<base>...HEAD`` form is deliberately not used.
    ``use_llm`` is accepted for surface parity and does nothing in M1: no LLM
    module is wired yet. Raises :class:`CliError` when there is no ledger,
    ``repo`` is not a git repository, or ``base_ref`` cannot be resolved.
    """
    root = repo.resolve()
    ledger_path = root / ".sonda" / "ledger.sqlite3"
    if not ledger_path.is_file():
        raise CliError(f"no ledger at {ledger_path}; run sonda scan first")
    if not gitio.is_git_repository(root):
        raise CliError(f"not a git repository: {repo}")
    with Ledger(ledger_path) as ledger:
        report = verify_ledger(root, ledger)
    should_fail: bool | None = None
    if ci:
        try:
            changed = gitio.changed_paths(root, base_ref)
        except gitio.GitError as error:
            raise CliError(f"cannot compare against {base_ref!r}: {error}") from error
        should_fail = report.should_fail_ci(changed)
    return VerifyOutcome(report=report, should_fail_ci=should_fail)
