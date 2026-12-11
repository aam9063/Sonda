"""The logic of ``sonda report``: the evidence landing report in Markdown and HTML.

The Typer command stays a thin wrapper in :mod:`sonda.cli`; this module takes
plain arguments so tests can call the logic without the CLI. It reads the
ledger and the map that ``sonda scan`` left in ``.sonda/`` and renders only
``fresh`` claims, with ``inferred`` claims visibly marked.
"""

from __future__ import annotations

from pathlib import Path

from sonda.cli.errors import CliError
from sonda.graph import RepositoryMap
from sonda.ledger import Ledger
from sonda.models import ClaimTag
from sonda.report import ReportOutput, fresh_claims, render_html, render_markdown

__all__ = ["run_report"]

_LEDGER_RELATIVE = ".sonda/ledger.sqlite3"
_MAP_RELATIVE = ".sonda/map.json"
_MARKDOWN_RELATIVE = ".sonda/report.md"
_HTML_RELATIVE = ".sonda/report.html"
_TAG_ORDER: tuple[ClaimTag, ...] = ("confirmed", "inferred", "unverified")


def run_report(repo: Path, *, use_llm: bool = False) -> ReportOutput:
    """Render the landing report of ``repo`` and return the payload.

    Only ``fresh`` claims are shown; ``inferred`` claims are visibly marked in
    both formats. ``use_llm`` is accepted for surface parity and does nothing:
    the report is rendered entirely from the ledger. Raises :class:`CliError`
    when there is no ledger.
    """
    root = repo.resolve()
    ledger_path = root / _LEDGER_RELATIVE
    if not ledger_path.is_file():
        raise CliError(f"no ledger at {ledger_path}; run sonda scan first")
    map_path = root / _MAP_RELATIVE
    repository_map: RepositoryMap | None = None
    if map_path.is_file():
        repository_map = RepositoryMap.model_validate_json(map_path.read_text(encoding="utf-8"))
    with Ledger(ledger_path) as ledger:
        claims = ledger.list_claims()
    fresh = fresh_claims(claims)
    excluded = len(claims) - len(fresh)
    markdown = render_markdown(fresh, repository_map, excluded=excluded)
    page = render_html(fresh, repository_map, excluded=excluded)
    (root / _MARKDOWN_RELATIVE).write_text(markdown, encoding="utf-8", newline="\n")
    (root / _HTML_RELATIVE).write_text(page, encoding="utf-8", newline="\n")
    return ReportOutput(
        repo_root=str(root),
        head_commit=repository_map.head_commit if repository_map else "",
        claims_total=len(claims),
        claims_fresh=len(fresh),
        fresh_by_tag={tag: sum(1 for claim in fresh if claim.tag == tag) for tag in _TAG_ORDER},
        excluded=excluded,
    )
