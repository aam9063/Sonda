"""The logic of ``sonda open``: scan when needed, then serve the local API.

The Typer command stays a thin wrapper in :mod:`sonda.cli`; this module takes
plain arguments so tests can call the logic without the CLI. The scan reuses
:func:`sonda.cli.scan.run_scan`, so ``open`` never duplicates it, and the
server binds only to the loopback host the API factory accepts.
"""

from __future__ import annotations

import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from pydantic import BaseModel

from sonda.api import DEFAULT_HOST, DEFAULT_PORT, create_app, resolve_static_dir
from sonda.cli.errors import CliError
from sonda.cli.scan import run_scan

__all__ = ["OpenPlan", "build_server", "prepare_open", "serve"]

_BROWSER_START_TIMEOUT_S = 10.0
_BROWSER_POLL_INTERVAL_S = 0.1


class OpenPlan(BaseModel):
    """What ``sonda open`` will serve once it starts the local server."""

    repo_root: str
    url: str


def prepare_open(repo: Path, *, port: int = DEFAULT_PORT, ui_dir: Path | None = None) -> OpenPlan:
    """Scan ``repo`` when its ledger or map is missing and return the serving plan.

    Raises :class:`sonda.cli.errors.CliError` when ``repo`` is not a git
    repository, through the same scan logic ``sonda scan`` uses, and when
    ``ui_dir`` is set but has no ``index.html``.
    """
    root = Path(repo).resolve()
    _require_ui_dir(ui_dir)
    _scan_when_needed(root)
    return OpenPlan(repo_root=root.as_posix(), url=_url(port))


def build_server(
    repo: Path, *, port: int = DEFAULT_PORT, ui_dir: Path | None = None
) -> uvicorn.Server:
    """Build the uvicorn server for ``repo`` on the loopback host."""
    root = Path(repo).resolve()
    application = create_app(root, host=DEFAULT_HOST, port=port, ui_dir=ui_dir)
    config = uvicorn.Config(application, host=DEFAULT_HOST, port=port, log_level="info")
    return uvicorn.Server(config)


def serve(
    repo: Path, *, port: int = DEFAULT_PORT, open_browser: bool = True, ui_dir: Path | None = None
) -> int:
    """Serve the local API and UI until interrupted; returns the process exit code.

    Ctrl+C stops the server and the process exits 0.
    """
    url = _url(port)
    server = build_server(repo, port=port, ui_dir=ui_dir)
    if open_browser:
        _open_browser_when_serving(server, url)
    try:
        server.run()
    except KeyboardInterrupt:
        return 0
    return 0


def _url(port: int) -> str:
    return f"http://{DEFAULT_HOST}:{port}/"


def _scan_when_needed(root: Path) -> None:
    ledger = root / ".sonda" / "ledger.sqlite3"
    map_path = root / ".sonda" / "map.json"
    if not ledger.is_file() or not map_path.is_file():
        run_scan(root)


def _require_ui_dir(ui_dir: Path | None) -> None:
    try:
        resolve_static_dir(ui_dir)
    except ValueError as error:
        raise CliError(str(error)) from error


def _open_browser_when_serving(server: uvicorn.Server, url: str) -> None:
    def launch() -> None:
        deadline = time.monotonic() + _BROWSER_START_TIMEOUT_S
        while time.monotonic() < deadline and not server.started:
            time.sleep(_BROWSER_POLL_INTERVAL_S)
        webbrowser.open(url)

    threading.Thread(target=launch, name="sonda-browser", daemon=True).start()
