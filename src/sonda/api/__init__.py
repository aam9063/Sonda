"""Local FastAPI surface bound to 127.0.0.1.

Read-only except ``POST /api/verify``, which persists only the freshness of the
ledger's claims, and the mission surfaces: ``POST /api/missions`` walks a
mission up to its ``until`` target or approval gate, ``GET
/api/missions/{id}/events`` streams every transition as it happens, and
``POST /api/missions/{id}/approve`` is the one human gate (I-9) and
``POST /api/missions/{id}/discard`` is the way out of a mission without a
model. A ``GET``
never writes: the map is served from ``map.json`` when it matches the
repository's current HEAD, otherwise it is rebuilt in memory from the ledger or
the scan rules. Nothing here imports or executes code from the scanned
repository.
"""

from __future__ import annotations

import ipaddress
import os
import threading
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from sonda import gitio
from sonda.graph import RepositoryMap, build_map
from sonda.history import analyze_history
from sonda.impact import ImpactReport, impact_of
from sonda.ledger import Ledger
from sonda.llm import MODEL_VARIABLE, LlmClient, LlmUnavailableError, provider_from_environment
from sonda.missions import Mission, MissionError, MissionEvent, MissionRunner, MissionUntil
from sonda.models import Claim, Freshness, Node
from sonda.scan import scan_repository
from sonda.scan.rules import find_claims
from sonda.trace import TracePath, trace_path
from sonda.verify import VerifyReport, verify_ledger

__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "NodeExplanation",
    "TourStop",
    "VerifyResponse",
    "create_app",
    "resolve_static_dir",
]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7777

_LEDGER_RELATIVE = Path(".sonda") / "ledger.sqlite3"
_MAP_RELATIVE = Path(".sonda") / "map.json"
_FRESHNESS_ORDER: tuple[Freshness, ...] = ("fresh", "stale", "missing")
_LOOPBACK_HOSTNAMES = frozenset({"localhost"})
_STATIC_DIR = Path(__file__).resolve().parent / "static"
_DEFAULT_MODEL = "gpt-4o-mini"
_STREAM_POLL_S = 0.1
_STREAM_GRACE_S = 0.05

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


class MissionStartRequest(BaseModel):
    """The body of ``POST /api/missions``: one intent and how far the mission may run."""

    intent: str = Field(min_length=1)
    until: MissionUntil = "receipt"


class VerifyResponse(BaseModel):
    """The verification report plus one count per freshness value.

    The response shape is composed here because :mod:`sonda.models` is the
    bottom layer and cannot reference :mod:`sonda.verify`; no existing model
    was modified.
    """

    report: VerifyReport
    freshness_counts: dict[Freshness, int] = Field(default_factory=dict[Freshness, int])


class TourStop(BaseModel):
    """One stop of the first-day tour, backed only by confirmed evidence.

    ``claims`` holds the confirmed, fresh claims that prove the stop; the
    hottest-zone stop carries no claims and names the node through ``node_id``
    instead, because churn is a metric, not a claim.
    """

    id: str
    title: str
    text: str
    node_id: str = ""
    claims: list[Claim] = Field(default_factory=list[Claim])


class NodeExplanation(BaseModel):
    """A model explanation of one node, always ``inferred`` (I-1).

    ``basis`` names the ``llm:<call_id>`` that produced it, and ``tag`` is fixed
    to ``inferred``: a model never confirms anything.
    """

    node: str
    text: str
    tag: str = "inferred"
    basis: str


class _ExplanationAnswer(BaseModel):
    """The validated JSON shape the model must answer for a node explanation."""

    text: str


_TOUR_CLAIM_STOPS: tuple[tuple[str, str, str, str], ...] = (
    (
        "entry-points",
        "entry_point",
        "Entry points",
        "Where requests and commands enter the system.",
    ),
    ("state", "persistence", "Where state lives", "How the system reaches persistence."),
    ("tests", "test_location", "How tests run", "Where the test suite lives."),
    ("maintainer", "owner", "Who maintains it", "The owners of the changed zones."),
)


def _tour_stops(repository_map: RepositoryMap, claims: list[Claim]) -> list[TourStop]:
    """The five first-day stops, each backed only by confirmed, fresh evidence."""
    confirmed = [
        claim for claim in claims if claim.tag == "confirmed" and claim.freshness == "fresh"
    ]
    by_kind: dict[str, list[Claim]] = {}
    for claim in confirmed:
        by_kind.setdefault(claim.kind, []).append(claim)
    stops = [
        TourStop(id=stop_id, title=title, text=text, claims=by_kind.get(kind, []))
        for stop_id, kind, title, text in _TOUR_CLAIM_STOPS
    ]
    hottest = _hottest_node(repository_map)
    stops.append(
        TourStop(
            id="hottest",
            title="The hottest zone",
            text=(
                f"{hottest.path} changed {hottest.churn_90d} times in the window "
                f"and carries risk {hottest.risk_score:.2f}."
            )
            if hottest is not None
            else "No node has churn data yet.",
            node_id=hottest.id if hottest is not None else "",
        )
    )
    return stops


def _hottest_node(repository_map: RepositoryMap) -> Node | None:
    """The node with the highest churn, the most-changed zone right now."""
    if not repository_map.nodes:
        return None
    return max(repository_map.nodes, key=lambda node: (node.churn_90d, node.risk_score))


def _mission_settled(mission: Mission) -> bool:
    """True when no step is running or waiting, so the mission emits no more events unasked."""
    return not any(step.state in ("running", "waiting_approval") for step in mission.steps)


class _MissionHub:
    """The events emitted by this app's missions, shared with the SSE stream.

    The runner emits synchronously from the request that walks the mission, so
    the hub appends under one lock and wakes every waiting stream. A mission is
    marked settled only when the request that walked it returns, which is after
    its last emission: a stream never closes ahead of an event.
    """

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._events: dict[str, list[MissionEvent]] = {}
        self._settled: set[str] = set()

    def emit(self, event: MissionEvent) -> None:
        with self._condition:
            self._events.setdefault(event.mission_id, []).append(event)
            self._condition.notify_all()

    def attach(self, mission: Mission) -> None:
        """Record what the request that walked the mission returned, settled or not."""
        with self._condition:
            if _mission_settled(mission):
                self._settled.add(mission.id)
            self._condition.notify_all()

    def snapshot(self, mission_id: str) -> tuple[list[MissionEvent], bool]:
        """The events emitted so far, and whether the mission emits no more."""
        with self._condition:
            return list(self._events.get(mission_id, [])), mission_id in self._settled

    def wait(self, timeout: float) -> None:
        with self._condition:
            self._condition.wait(timeout)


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

    @app.get("/api/tour", response_model=list[TourStop])
    def get_tour() -> list[TourStop]:
        repository_map, claims = current_state()
        return _tour_stops(repository_map, claims)

    @app.get("/api/explain", response_model=NodeExplanation)
    def explain_node(node: str) -> NodeExplanation:
        _, claims = current_state()
        node_claims = [
            claim
            for claim in claims
            if claim.tag == "confirmed"
            and claim.freshness == "fresh"
            and any(anchor.path == node for anchor in claim.anchors)
        ]
        if not node_claims:
            raise HTTPException(status_code=404, detail=f"no confirmed claims for {node}")
        statements = "\n".join(f"- {claim.statement}" for claim in node_claims)
        prompt = (
            f"Explain this file of a repository:\n{node}\n\n"
            "It has these confirmed claims:\n"
            f"{statements}\n\n"
            "In one short paragraph, explain what the file does and why it matters. "
            'Answer with json: {"text": "the explanation"}'
        )
        answer = _llm_client().complete_structured(prompt, _ExplanationAnswer)
        return NodeExplanation(
            node=node,
            text=answer.value.text,
            basis=f"llm:{answer.call_id}",
        )

    hub = _MissionHub()
    gate_lock = threading.Lock()

    def _llm_client() -> LlmClient:
        """The model client for one request, built from the environment."""
        try:
            provider = provider_from_environment()
        except LlmUnavailableError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return LlmClient(provider=provider, model=os.environ.get(MODEL_VARIABLE, _DEFAULT_MODEL))

    def _mission_reader() -> MissionRunner:
        """A runner for reads only: its ledger stays unopened, so a GET writes nothing."""
        return MissionRunner(root, ledger=Ledger(root / _LEDGER_RELATIVE), llm=None, emit=None)

    def _known_mission(mission_id: str) -> Mission:
        """The mission record, or 404 when no such mission exists."""
        try:
            known = _mission_reader().get(mission_id)
        except MissionError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error
        if known is None:
            raise HTTPException(status_code=404, detail=f"unknown mission {mission_id}")
        return known

    @app.post("/api/missions", response_model=Mission)
    def start_mission(payload: MissionStartRequest) -> Mission:
        llm = _llm_client()
        (root / _LEDGER_RELATIVE).parent.mkdir(exist_ok=True)
        with Ledger(root / _LEDGER_RELATIVE) as ledger:
            runner = MissionRunner(root, ledger=ledger, llm=llm, emit=hub.emit)
            mission = runner.start(payload.intent, until=payload.until)
        hub.attach(mission)
        return mission

    @app.get("/api/missions/{mission_id}/events")
    def stream_mission_events(mission_id: str) -> StreamingResponse:
        _known_mission(mission_id)
        reader = _mission_reader()

        def settled_on_disk() -> bool:
            """Whether a mission this app never walked has already finished."""
            try:
                mission = reader.get(mission_id)
            except MissionError:
                return True
            return mission is not None and _mission_settled(mission)

        def generate() -> Iterator[str]:
            index = 0
            while True:
                events, settled = hub.snapshot(mission_id)
                for event in events[index:]:
                    index += 1
                    yield f"data: {event.model_dump_json()}\n\n"
                if settled:
                    return
                if settled_on_disk():
                    # The runner persists a transition before it emits it, so a
                    # just-finished mission may hold one unappended event.
                    hub.wait(_STREAM_GRACE_S)
                    events, settled = hub.snapshot(mission_id)
                    for event in events[index:]:
                        index += 1
                        yield f"data: {event.model_dump_json()}\n\n"
                    if settled or settled_on_disk():
                        return
                # The poll is bounded and every iteration yields at least one
                # line, so a disconnecting client can cancel the stream and no
                # next() call blocks forever.
                hub.wait(_STREAM_POLL_S)
                yield ": keepalive\n\n"

        return StreamingResponse(generate(), media_type="text/event-stream")

    @app.post("/api/missions/{mission_id}/approve", response_model=Mission)
    def approve_mission(mission_id: str) -> Mission:
        _known_mission(mission_id)
        llm = _llm_client()
        (root / _LEDGER_RELATIVE).parent.mkdir(exist_ok=True)
        # One gate is crossed once (I-9): every approval builds its own runner and
        # reads the record from disk, so without this lock two approvals racing the
        # same mission both find the gate open and both walk the proposal.
        with gate_lock, Ledger(root / _LEDGER_RELATIVE) as ledger:
            runner = MissionRunner(root, ledger=ledger, llm=llm, emit=hub.emit)
            try:
                mission = runner.approve(mission_id)
            except MissionError as error:
                raise HTTPException(status_code=409, detail=str(error)) from error
        hub.attach(mission)
        return mission

    @app.post("/api/missions/{mission_id}/discard", response_model=Mission)
    def discard_mission(mission_id: str) -> Mission:
        _known_mission(mission_id)
        # A mission is left without a model: backing out must never depend on a
        # provider being configured, and discard asks the model nothing.
        with gate_lock, Ledger(root / _LEDGER_RELATIVE) as ledger:
            runner = MissionRunner(root, ledger=ledger, llm=None, emit=hub.emit)
            try:
                mission = runner.discard(mission_id)
            except MissionError as error:
                raise HTTPException(status_code=409, detail=str(error)) from error
        hub.attach(mission)
        return mission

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
        return version("sonda-cli")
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
