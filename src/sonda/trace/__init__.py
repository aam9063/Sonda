"""One flight from an entry point to persistence, with the confidence of every hop.

A hop is ``confirmed`` when the map carries the edge that took it (an import or a route claim).
A hop that only dependency injection, a decorator or a variable can explain is ``inferred`` and
carries the reason, because `BRIEF.md` 5 draws those hops discontinuous and `BRIEF.md` 6.3 I-1
forbids presenting them as confirmed.
"""

from __future__ import annotations

import re
from collections import deque
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from sonda.graph import RepositoryMap
from sonda.models import Claim

__all__ = ["Hop", "TracePath", "trace_path"]

TraceConfidence = Literal["confirmed", "inferred"]

_PERSISTENCE_SEGMENTS = frozenset(
    {"repositories", "repository", "storage", "persistence", "db", "database", "models"}
)
_PERSISTENCE_TEXT = ("sqlite3", "sqlalchemy", "sqlmodel", "session(", "create_engine")
_DEPENDS = re.compile(r"Depends\(\s*(?P<factory>[A-Za-z_][\w.]*)")


class Hop(BaseModel):
    """One step of the flight, from the node it leaves to the node it reaches."""

    node: str
    edge_kind: str
    confidence: TraceConfidence
    reason: str = ""


class TracePath(BaseModel):
    """The path from an entry point to persistence, or the hops reached before a dead end."""

    entry: str
    hops: list[Hop] = Field(default_factory=list[Hop])
    reaches_persistence: bool = False
    reason: str = ""


def trace_path(
    repo: Path,
    map: RepositoryMap,
    entry: str,
    *,
    claims: list[Claim] | None = None,
) -> TracePath:
    """Trace ``entry`` (a route, a command or a node id) to persistence."""
    root = Path(repo)
    start = _resolve_entry(map, entry, claims)
    if start is None:
        return TracePath(entry=entry, reason=f"cannot resolve entry: {entry}")

    neighbours: dict[str, list[tuple[str, str]]] = {}
    for edge in map.edges:
        if edge.kind in ("import", "route"):
            neighbours.setdefault(edge.src, []).append((edge.dst, edge.kind))
    for source in neighbours:
        neighbours[source].sort()

    queue: deque[list[tuple[str, str]]] = deque([[(start, "start")]])
    seen = {start}
    while queue:
        path = queue.popleft()
        current = path[-1][0]
        if _is_persistence(root, current):
            return TracePath(
                entry=entry,
                hops=_hops(root, path),
                reaches_persistence=True,
            )
        for destination, kind in neighbours.get(current, []):
            if destination in seen:
                continue
            seen.add(destination)
            queue.append([*path, (destination, kind)])

    return TracePath(
        entry=entry,
        hops=_hops(root, [(start, "start")]),
        reason="no path to persistence from this entry",
    )


def _resolve_entry(map: RepositoryMap, entry: str, claims: list[Claim] | None) -> str | None:
    wanted = entry.strip().lower()
    for claim in claims or []:
        if claim.kind != "entry_point":
            continue
        if wanted in claim.statement.lower():
            for anchor in claim.anchors:
                return anchor.path
    for node in map.nodes:
        if node.id == entry:
            return node.id
    return None


def _hops(root: Path, steps: list[tuple[str, str]]) -> list[Hop]:
    hops: list[Hop] = []
    previous: str | None = None
    for node, kind in steps:
        confidence: TraceConfidence = "confirmed"
        reason = ""
        if kind == "start":
            reason = "entry point"
        elif previous is not None:
            factory = _injected_factory(root, previous, node)
            if factory is not None:
                confidence = "inferred"
                reason = f"reached through dependency injection: Depends({factory})"
        hops.append(Hop(node=node, edge_kind=kind, confidence=confidence, reason=reason))
        previous = node
    return hops


def _injected_factory(root: Path, source: str, destination: str) -> str | None:
    """Return the injected factory name when the source wires the destination through Depends."""
    text = _read(root / source)
    if text is None or "Depends(" not in text:
        return None
    stem = Path(destination).stem
    for match in _DEPENDS.finditer(text):
        factory = match.group("factory")
        if factory == stem or factory.endswith(f"_{stem}"):
            return factory
    return None


def _is_persistence(root: Path, node: str) -> bool:
    """A node persists when its path names a storage layer or its text talks to a database."""
    parts = {part.lower() for part in Path(node).parts[:-1]}
    if parts & _PERSISTENCE_SEGMENTS:
        return True
    if Path(node).stem.lower() in _PERSISTENCE_SEGMENTS:
        return True
    text = _read(root / node)
    if text is None:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in _PERSISTENCE_TEXT)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
