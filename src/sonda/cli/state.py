"""Shared state for the read-only commands: the map and the claims of a scanned repository.

`sonda impact` and `sonda trace` never scan and never write. They read what `sonda scan` left in
`.sonda/` and, when the map is missing but the ledger exists, they build the map in memory.
"""

from __future__ import annotations

from pathlib import Path

from sonda import gitio
from sonda.cli.errors import CliError
from sonda.graph import RepositoryMap, build_map
from sonda.history import analyze_history
from sonda.ledger import Ledger
from sonda.models import Claim
from sonda.scan import scan_repository

__all__ = ["load_state"]

_LEDGER_RELATIVE = ".sonda/ledger.sqlite3"
_MAP_RELATIVE = ".sonda/map.json"


def load_state(repo: Path) -> tuple[Path, RepositoryMap, list[Claim]]:
    """Return the resolved root, the map and the claims of a repository already scanned."""
    root = repo.resolve()
    if not gitio.is_git_repository(root):
        raise CliError(f"not a git repository: {repo}")
    ledger_path = root / _LEDGER_RELATIVE
    if not ledger_path.is_file():
        raise CliError(f"no ledger at {ledger_path}; run sonda scan first")
    with Ledger(ledger_path) as ledger:
        claims = ledger.list_claims()
    map_path = root / _MAP_RELATIVE
    if map_path.is_file():
        repository_map = RepositoryMap.model_validate_json(map_path.read_text(encoding="utf-8"))
    else:
        repository_map = build_map(
            root, scan_repository(root), analyze_history(root), claims=claims
        )
    return root, repository_map, claims
