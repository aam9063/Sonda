"""Local FastAPI surface bound to 127.0.0.1.

Read-only in M2 except ``POST /api/verify``, which persists only the freshness
of the ledger's claims. A ``GET`` never writes: the map is served from
``map.json`` when it matches the repository's current HEAD, otherwise it is
rebuilt in memory from the ledger or the scan rules. Nothing here imports or
executes code from the scanned repository.
"""

from __future__ import annotations

import ipaddress
import threading
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from sonda import gitio
from sonda.graph import RepositoryMap, build_map
from sonda.history import analyze_history
from sonda.impact import ImpactReport, impact_of
from sonda.ledger import Ledger
from sonda.models import Claim, Freshness
from sonda.scan import scan_repository
from sonda.scan.rules import find_claims
from sonda.trace import TracePath, trace_path
from sonda.verify import VerifyReport, verify_ledger

__all__ = ["DEFAULT_HOST", "DEFAULT_PORT", "VerifyResponse", "create_app", "resolve_static_dir"]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7777

_LEDGER_RELATIVE = Path(".sonda") / "ledger.sqlite3"
_MAP_RELATIVE = Path(".sonda") / "map.json"
_FRESHNESS_ORDER: tuple[Freshness, ...] = ("fresh", "stale", "missing")
_LOOPBACK_HOSTNAMES = frozenset({"localhost"})
_STATIC_DIR = Path(__file__).resolve().parent / "static"

_FALLBACK_PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Sonda</title></head>
<body>
<h1>Sonda</h1>
<p>The radar UI is not built yet. The local JSON API is available:</p>
<ul>
<li>GET /api/map</li>
<li>GET /api/claims?node=&lt;path&gt;</li>
<li>POST /api/verify</li>
</ul>
</body>
</html>
"""


class VerifyResponse(BaseModel):
    """The verification report plus one count per freshness value.

    The response shape is composed here because :mod:`sonda.models` is the
    bottom layer and cannot reference :mod:`sonda.verify`; no existing model
    was modified.
    """

    report: VerifyReport
    freshness_counts: dict[Freshness, int] = Field(default_factory=dict[Freshness, int])


def create_app(
    repo: Path, *, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, ui_dir: Path | None = None
) -> FastAPI:
    """Build the API application for ``repo`` on a loopback ``host`` and ``port``.

    ``ui_dir`` serves that directory as the UI instead of the packaged static
    files, for development and the e2e suite. Raises ``ValueError`` when
    ``host`` is not a loopback address, ``repo`` is not a git repository, or
    ``ui_dir`` is set but has no ``index.html``; the local API never binds a
    non-loopback host.
    """
    _require_loopback(host)
    root = Path(repo).resolve()
    if not gitio.is_git_repository(root):
        raise ValueError(f"not a git repository: {repo}")
    app = FastAPI(title="Sonda", version=_version())
    cache_lock = threading.Lock()
    cache: dict[str, tuple[RepositoryMap, list[Claim]]] = {}

    def current_state() -> tuple[RepositoryMap, list[Claim]]:
        head = gitio.head_commit(root)
        with cache_lock:
            hit = cache.get(head)
        if hit is not None:
            return hit
        ledger_path = root / _LEDGER_RELATIVE
        if ledger_path.is_file():
            claims = _ledger_claims(ledger_path)
            repository_map = _read_current_map(root / _MAP_RELATIVE, head)
            if repository_map is None:
                repository_map = _build_map(root, claims)
        else:
            scan = scan_repository(root)
            claims = find_claims(root, scan, now=datetime.now(UTC))
            repository_map = build_map(root, scan, analyze_history(root), claims=claims)
        with cache_lock:
            cache.clear()
            cache[head] = (repository_map, claims)
        return repository_map, claims

    @app.get("/api/map", response_model=RepositoryMap)
    def get_map() -> RepositoryMap:
        repository_map, _ = current_state()
        return repository_map

    @app.get("/api/claims", response_model=list[Claim])
    def get_claims(node: str | None = None) -> list[Claim]:
        _, claims = current_state()
        if node is None:
            return claims
        return [claim for claim in claims if any(anchor.path == node for anchor in claim.anchors)]

    @app.post("/api/verify", response_model=VerifyResponse)
    def verify_claims() -> VerifyResponse:
        ledger_path = root / _LEDGER_RELATIVE
        if not ledger_path.is_file():
            raise HTTPException(
                status_code=404, detail=f"no ledger at {ledger_path}; run sonda scan first"
            )
        with Ledger(ledger_path) as ledger:
            report = verify_ledger(root, ledger)
        with cache_lock:
            cache.clear()
        counts = Counter(check.freshness for check in report.claims)
        return VerifyResponse(
            report=report,
            freshness_counts={freshness: counts[freshness] for freshness in _FRESHNESS_ORDER},
        )

    @app.get("/api/impact", response_model=ImpactReport)
    def get_impact(target: str) -> ImpactReport:
        repository_map, _ = current_state()
        return impact_of(repository_map, target)

    @app.get("/api/trace", response_model=TracePath)
    def get_trace(entry: str) -> TracePath:
        repository_map, claims = current_state()
        return trace_path(root, repository_map, entry, claims=claims)

    static_dir = resolve_static_dir(ui_dir)
    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")
    else:

        @app.get("/", include_in_schema=False, response_class=HTMLResponse)
        def index() -> Response:
            return HTMLResponse(_FALLBACK_PAGE)

    return app


def resolve_static_dir(ui_dir: Path | None) -> Path | None:
    """Return the directory served as the UI: the explicit one, else the packaged one.

    An explicit ``ui_dir`` must contain ``index.html``; otherwise the API would
    silently fall back to the placeholder page while a developer believes the
    UI is being served.
    """
    if ui_dir is None:
        return _STATIC_DIR if _static_index().is_file() else None
    resolved = Path(ui_dir).resolve()
    if not (resolved / "index.html").is_file():
        raise ValueError(f"the UI directory {resolved.as_posix()} has no index.html")
    return resolved


def _require_loopback(host: str) -> None:
    loopback = _is_loopback(host)
    if not loopback:
        message = (
            f"host {host!r} is not a loopback address: the local API binds only to {DEFAULT_HOST}"
        )
        raise ValueError(message)


def _is_loopback(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host in _LOOPBACK_HOSTNAMES
    return address.is_loopback


def _static_index() -> Path:
    return _STATIC_DIR / "index.html"


def _version() -> str:
    try:
        return version("sonda")
    except PackageNotFoundError:
        return "0.0.0"


def _ledger_claims(ledger_path: Path) -> list[Claim]:
    with Ledger(ledger_path) as ledger:
        return ledger.list_claims()


def _read_current_map(map_path: Path, head: str) -> RepositoryMap | None:
    try:
        served = RepositoryMap.model_validate_json(map_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if served.head_commit != head:
        return None
    return served


def _build_map(root: Path, claims: list[Claim]) -> RepositoryMap:
    scan = scan_repository(root)
    return build_map(root, scan, analyze_history(root), claims=claims)
