"""Dependency graph over scanned files: nodes, edges, rings and risk.

The map is plain pydantic data (BRIEF 6.2) built from a scan plus history
signals. Imports resolve only to tracked files: an unresolved import produces
no edge, never a guess (BRIEF 11). Rings and risk are heuristics; this module
never produces a confirmed claim, so ``ring_claim_id`` stays empty and edge
``claim_id`` is only set on route edges, which mirror a caller-provided claim.

``scan`` and ``history`` are accepted structurally (protocols) because the
layering contract keeps the modules of one layer independent of each other.
"""

from __future__ import annotations

import ast
import json
import posixpath
import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Protocol

import tree_sitter
import tree_sitter_typescript
from pydantic import BaseModel, Field

from sonda.models import Claim, Edge, Node, Ring

__all__ = ["RepositoryMap", "build_map", "write_map"]

_CHURN_SATURATION_LINES = 50
_FAN_IN_SATURATION = 5
_RISK_CHURN_WEIGHT = 0.5
_RISK_FAN_IN_WEIGHT = 0.3
_RISK_COVERAGE_WEIGHT = 0.2

_ENTRY_STEMS = frozenset(
    {"main", "app", "server", "manage", "wsgi", "asgi", "cli", "index", "bootstrap", "__main__"}
)
_ENTRY_SUFFIXES = frozenset({".py", ".ts", ".tsx", ".mts"})

_TS_IMPORT_NODES = frozenset({"import_statement", "export_statement"})
_SPECIFIER_EXTENSIONS = (".ts", ".tsx", ".mts", ".cts")
_MENTIONED_PATH = re.compile(r"[A-Za-z0-9_.\-/]+\.(?:py|ts|tsx|mts|cts)")

_TS_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_typescript())
_TSX_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_tsx())
_TS_PARSER = tree_sitter.Parser(_TS_LANGUAGE)
_TSX_PARSER = tree_sitter.Parser(_TSX_LANGUAGE)

_RING_LEVELS: dict[int, Ring] = {1: 1, 2: 2, 3: 3, 4: 4}


class _CoChangePair(Protocol):
    """Structural view of one co-change pair from ``sonda.history``."""

    a: str
    b: str
    count: int


class _HistorySignalsView(Protocol):
    """Structural view of ``sonda.history.analyze_history`` output."""

    @property
    def churn(self) -> Mapping[str, int]: ...

    @property
    def cochange(self) -> Sequence[_CoChangePair]: ...

    @property
    def owners(self) -> Mapping[str, Sequence[str]]: ...


class _FileInfoView(Protocol):
    """Structural view of one scanned file."""

    @property
    def path(self) -> str: ...

    @property
    def language(self) -> str: ...


class _ScanResultView(Protocol):
    """Structural view of ``sonda.scan.scan_repository`` output."""

    @property
    def repo_root(self) -> str: ...

    @property
    def head_commit(self) -> str: ...

    @property
    def files(self) -> Sequence[_FileInfoView]: ...


class RepositoryMap(BaseModel):
    """The deterministic map of a repository, written to ``map.json``."""

    root: str
    head_commit: str
    nodes: list[Node] = Field(default_factory=list[Node])
    edges: list[Edge] = Field(default_factory=list[Edge])


def build_map(
    repo: Path,
    scan: _ScanResultView,
    history: _HistorySignalsView,
    claims: list[Claim] | None = None,
) -> RepositoryMap:
    """Build the repository map from a scan and its history signals.

    Rings are a heuristic, not evidence: ring 1 holds the entry points, either
    the files anchored by ``entry_point`` claims or, when no claims are given,
    files whose stem looks like a main/app/server module. Ring ``k + 1`` holds
    the files one import hop further from the entry points, which covers both
    files importing a ring-``k`` file and files imported by one. Everything
    else is ring 4. ``ring_claim_id`` stays empty; rings are the caller's
    ``inferred`` claims to record.

    ``risk_score`` stays within ``[0, 1]``::

        0.5 * min(churn_90d / 50, 1)       # churn pressure
      + 0.3 * min(import fan-in / 5, 1)    # how much depends on the file
      + 0.2 * (1 if no test covers the file else 0)

    ``route`` edges mirror a route claim (a rule id mentioning a route or URL)
    anchored on a file that also has import edges; without a resolvable import
    there is no route edge.
    """
    languages = {info.path: info.language for info in scan.files}
    tracked = set(languages)
    import_pairs = _import_edges(repo, tracked, languages)
    covers_pairs = _covers_edges(repo, tracked, import_pairs)
    distances = _import_distances(tracked, import_pairs, claims)
    fan_in = Counter(dst for _, dst in import_pairs)
    covered = {dst for _, dst in covers_pairs}
    nodes = [
        Node(
            id=path,
            path=path,
            lang=languages[path],
            ring=_RING_LEVELS[distances[path]],
            ring_claim_id="",
            churn_90d=history.churn.get(path, 0),
            owners=list(history.owners.get(path, [])),
            risk_score=_risk_score(history.churn.get(path, 0), fan_in[path], path in covered),
        )
        for path in sorted(tracked)
    ]
    edges: list[Edge] = [
        *(
            Edge(src=src, dst=dst, kind="import", weight=1.0, claim_id="")
            for src, dst in sorted(import_pairs)
        ),
        *(
            Edge(src=pair.a, dst=pair.b, kind="cochange", weight=float(pair.count), claim_id="")
            for pair in history.cochange
        ),
        *(
            Edge(src=src, dst=dst, kind="covers", weight=1.0, claim_id="")
            for src, dst in sorted(covers_pairs)
        ),
        *_route_edges(claims, import_pairs),
    ]
    unique = {(edge.kind, edge.src, edge.dst, edge.claim_id): edge for edge in edges}
    return RepositoryMap(
        root=scan.repo_root,
        head_commit=scan.head_commit,
        nodes=nodes,
        edges=sorted(
            unique.values(),
            key=lambda edge: (edge.kind, edge.src, edge.dst, edge.claim_id),
        ),
    )


def write_map(map: RepositoryMap, path: Path) -> None:
    """Write ``map.json``: sorted keys, a trailing newline, byte-stable across runs."""
    payload = json.dumps(map.model_dump(mode="json"), sort_keys=True, indent=2)
    path.write_text(f"{payload}\n", encoding="utf-8", newline="\n")


def _import_edges(
    repo: Path, tracked: set[str], languages: Mapping[str, str]
) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for path in sorted(tracked):
        source_path = repo / path
        language = languages[path]
        if language == "python":
            targets = _python_imports(source_path, path, tracked)
        elif language == "typescript":
            targets = _typescript_imports(source_path, path, tracked)
        else:
            continue
        pairs.update((path, target) for target in targets if target != path)
    return pairs


def _python_imports(source_path: Path, importer: str, tracked: set[str]) -> set[str]:
    try:
        tree = ast.parse(_read_source(source_path))
    except SyntaxError:
        return set()
    resolved: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                resolved |= _resolve_python_module(alias.name, importer, 0, tracked)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            candidates = [module] if module else []
            candidates.extend(
                f"{module}.{alias.name}" if module else alias.name for alias in node.names
            )
            for candidate in candidates:
                resolved |= _resolve_python_module(candidate, importer, node.level, tracked)
    return resolved


def _resolve_python_module(module: str, importer: str, level: int, tracked: set[str]) -> set[str]:
    if not module:
        return set()
    if level:
        package_parts = [part for part in posixpath.dirname(importer).split("/") if part]
        for _ in range(level - 1):
            if package_parts:
                package_parts.pop()
        relative = "/".join([*package_parts, *module.split(".")])
    else:
        relative = module.replace(".", "/")
    candidates = (f"{relative}.py", f"{relative}/__init__.py")
    return {candidate for candidate in candidates if candidate in tracked}


def _typescript_imports(source_path: Path, importer: str, tracked: set[str]) -> set[str]:
    tree = _parser_for(source_path).parse(_read_bytes(source_path))
    resolved: set[str] = set()
    for node in _walk_nodes(tree.root_node):
        if node.type not in _TS_IMPORT_NODES:
            continue
        clause = node.child_by_field_name("source")
        if clause is None or clause.type != "string":
            continue
        raw = clause.text
        if raw is None:
            continue
        specifier = _unquote(raw.decode("utf-8"))
        resolved |= _resolve_typescript_specifier(specifier, importer, tracked)
    return resolved


def _parser_for(source_path: Path) -> tree_sitter.Parser:
    return _TSX_PARSER if source_path.suffix == ".tsx" else _TS_PARSER


def _walk_nodes(root: tree_sitter.Node) -> Iterator[tree_sitter.Node]:
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.children))


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        return text[1:-1]
    return text


def _resolve_typescript_specifier(specifier: str, importer: str, tracked: set[str]) -> set[str]:
    if not specifier.startswith("."):
        return set()
    base = posixpath.normpath(posixpath.join(posixpath.dirname(importer), specifier))
    candidates = (
        base,
        *(f"{base}{extension}" for extension in _SPECIFIER_EXTENSIONS),
        f"{base}/index.ts",
        f"{base}/index.tsx",
    )
    return {candidate for candidate in candidates if candidate in tracked}


def _covers_edges(
    repo: Path, tracked: set[str], import_pairs: set[tuple[str, str]]
) -> set[tuple[str, str]]:
    test_paths = {path for path in tracked if _is_test_path(path)}
    pairs = {(src, dst) for src, dst in import_pairs if src in test_paths}
    for test_path in sorted(test_paths):
        text = _read_source(repo / test_path)
        mentioned = {candidate.removeprefix("./") for candidate in _MENTIONED_PATH.findall(text)}
        pairs |= {(test_path, path) for path in mentioned if path in tracked and path != test_path}
    return pairs


def _is_test_path(path: str) -> bool:
    name = Path(path).name
    if name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py":
        return True
    if ".spec." in name or ".test." in name:
        return True
    return any(part in {"tests", "test", "__tests__"} for part in Path(path).parts[:-1])


def _import_distances(
    tracked: set[str],
    import_pairs: set[tuple[str, str]],
    claims: list[Claim] | None,
) -> dict[str, int]:
    distances = {path: 4 for path in tracked}
    if claims is None:
        entries = {path for path in tracked if _looks_like_entry_point(path)}
    else:
        entries = {
            anchor.path
            for claim in claims
            if claim.kind == "entry_point"
            for anchor in claim.anchors
        } & tracked
    for path in entries:
        distances[path] = 1
    neighbours: dict[str, set[str]] = defaultdict(set)
    for src, dst in import_pairs:
        neighbours[src].add(dst)
        neighbours[dst].add(src)
    assigned = set(entries)
    frontier = sorted(entries)
    distance = 1
    while frontier and distance < 4:
        distance += 1
        next_frontier: list[str] = []
        for node in frontier:
            for neighbour in sorted(neighbours[node]):
                if neighbour not in assigned:
                    assigned.add(neighbour)
                    distances[neighbour] = distance
                    next_frontier.append(neighbour)
        frontier = next_frontier
    return distances


def _looks_like_entry_point(path: str) -> bool:
    file = Path(path)
    return file.suffix in _ENTRY_SUFFIXES and file.stem in _ENTRY_STEMS


def _route_edges(claims: list[Claim] | None, import_pairs: set[tuple[str, str]]) -> list[Edge]:
    if not claims:
        return []
    edges: list[Edge] = []
    route_claims = sorted(
        (claim for claim in claims if claim.kind == "entry_point" and _is_route_basis(claim.basis)),
        key=lambda claim: claim.id,
    )
    for claim in route_claims:
        for anchor_path in sorted({anchor.path for anchor in claim.anchors}):
            targets = sorted(dst for src, dst in import_pairs if src == anchor_path)
            edges.extend(
                Edge(src=anchor_path, dst=dst, kind="route", weight=1.0, claim_id=claim.id)
                for dst in targets
            )
    return edges


def _is_route_basis(basis: str) -> bool:
    rule = basis.removeprefix("rule:")
    return rule != basis and ("route" in rule or "url" in rule)


def _risk_score(churn: int, fan_in: int, covered: bool) -> float:
    churn_component = min(churn / _CHURN_SATURATION_LINES, 1.0)
    fan_in_component = min(fan_in / _FAN_IN_SATURATION, 1.0)
    coverage_component = 0.0 if covered else 1.0
    return (
        _RISK_CHURN_WEIGHT * churn_component
        + _RISK_FAN_IN_WEIGHT * fan_in_component
        + _RISK_COVERAGE_WEIGHT * coverage_component
    )


def _read_source(path: Path) -> str:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            return stream.read()
    except (OSError, ValueError):
        return ""


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        return b""
