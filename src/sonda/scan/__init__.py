"""Deterministic repository scan: stack detection, parsing, generated-code split.

The scanner never imports or executes anything from the scanned repository;
manifests are parsed as data (``tomllib`` for ``pyproject.toml``, a pydantic
model for the ``package.json`` dependency sections) and sources are parsed
with tree-sitter. File content is
read with the capture convention shared with ``verify``: UTF-8 without a BOM
(``utf-8-sig``) and newlines left untouched (``newline=""``), hashed through
``sonda.models.hash_lines``.
"""

from __future__ import annotations

import itertools
import os
import re
import tomllib
from pathlib import Path
from typing import Literal

import tree_sitter
import tree_sitter_python
import tree_sitter_typescript
from pydantic import BaseModel, Field

from sonda import gitio
from sonda.models import hash_lines

__all__ = [
    "FileInfo",
    "Language",
    "ParseFailure",
    "ScanResult",
    "StackDetection",
    "capture_hash",
    "detect_stack",
    "scan_repository",
]

Language = Literal["python", "typescript", "other"]

_CAPTURE_ENCODING = "utf-8-sig"
_MANIFEST_NAMES = frozenset({"pyproject.toml", "package.json", "angular.json"})
_WALK_SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv"})
_TYPESCRIPT_SUFFIXES = frozenset({".ts", ".tsx", ".mts", ".cts"})
_GENERATED_DIR_SEGMENT = "generated"
_GENERATED_MARKER = re.compile(r"generated\b.*do not edit", re.IGNORECASE | re.DOTALL)
_MARKER_LINES = 10

_PY_TOP_LEVEL_DEFINITIONS = frozenset(
    {"function_definition", "class_definition", "decorated_definition"}
)
_TS_TOP_LEVEL_DEFINITIONS = frozenset(
    {
        "function_declaration",
        "class_declaration",
        "abstract_class_declaration",
        "generator_function_declaration",
        "enum_declaration",
        "interface_declaration",
    }
)


class _PackageManifest(BaseModel):
    """Manifest fields the scanner reads, data only; unknown keys are ignored."""

    dependencies: dict[str, str] = Field(default_factory=dict[str, str])
    dev_dependencies: dict[str, str] = Field(
        default_factory=dict[str, str], alias="devDependencies"
    )


_PY_LANGUAGE = tree_sitter.Language(tree_sitter_python.language())
_TS_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_typescript())
_TSX_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_tsx())
_PY_PARSER = tree_sitter.Parser(_PY_LANGUAGE)
_TS_PARSER = tree_sitter.Parser(_TS_LANGUAGE)
_TSX_PARSER = tree_sitter.Parser(_TSX_LANGUAGE)


class StackDetection(BaseModel):
    """Manifest-based stack of a repository.

    ``python`` means a parseable ``pyproject.toml`` exists, ``angular`` means
    ``angular.json`` exists or a package manifest declares an ``@angular/*``
    dependency, and ``typescript`` means Angular, a ``typescript`` dependency
    or any TypeScript source file. ``angular_workspace`` is true only when
    ``angular.json`` exists: depending on Angular is not owning its CLI, so
    only a workspace can supply an Angular test target. ``manifests`` lists the
    manifest paths that were found, sorted, repository-relative.
    """

    python: bool
    typescript: bool
    angular: bool
    angular_workspace: bool = False
    manifests: list[str] = Field(default_factory=list[str])


class FileInfo(BaseModel):
    """One tracked file as the scanner saw it."""

    path: str  # repository-relative, forward slashes
    language: Language
    generated: bool
    top_level_definitions: int = 0
    parse_failed: bool = False


class ParseFailure(BaseModel):
    """A source file tree-sitter could not fully parse."""

    path: str
    reason: str


class ScanResult(BaseModel):
    """Deterministic scan of a repository at a commit.

    Two scans of the same repository produce identical ``model_dump(mode="json")``
    payloads: paths are sorted, no wall-clock fields, and the only absolute
    path is ``repo_root`` exactly as it was given.
    """

    repo_root: str
    head_commit: str
    stack: StackDetection
    files: list[FileInfo] = Field(default_factory=list[FileInfo])
    parse_failures: list[ParseFailure] = Field(default_factory=list[ParseFailure])


def capture_hash(repo: Path, relpath: str, start_line: int, end_line: int) -> str:
    """Hash the exact lines ``start_line`` to ``end_line`` of a repository file.

    Reads with the capture convention (``utf-8-sig``, ``newline=""``) so the
    hash matches what ``verify`` re-computes at HEAD (I-3).
    """
    root = Path(repo).resolve()
    target = (root / relpath).resolve()
    if not target.is_relative_to(root):
        message = f"path escapes the repository root: {relpath}"
        raise ValueError(message)
    text = read_text(target)
    return hash_lines(text, start_line, end_line)


def read_text(path: Path) -> str:
    """Read a repository file with the capture convention: BOM-aware, raw newlines."""
    with path.open("r", encoding=_CAPTURE_ENCODING, newline="") as stream:
        return stream.read()


def detect_stack(repo: Path, paths: list[str] | None = None) -> StackDetection:
    """Detect languages and Angular usage from manifests.

    ``paths`` are repository-relative paths to consider, typically the tracked
    list; when they are omitted the directory tree is walked, which also sees
    untracked files. ``scan_repository`` always passes the tracked list, so the
    two surfaces cannot disagree about the same repository.
    """
    if paths is not None:
        return _detect_stack_from_manifests(repo, _manifests_under(paths), _has_typescript(paths))
    manifests: list[str] = []
    has_typescript_source = False
    for directory, subdirectories, filenames in os.walk(repo):
        subdirectories[:] = sorted(name for name in subdirectories if name not in _WALK_SKIP_DIRS)
        for filename in sorted(filenames):
            relative = (Path(directory) / filename).relative_to(repo).as_posix()
            if Path(filename).name in _MANIFEST_NAMES:
                manifests.append(relative)
            elif Path(filename).suffix in _TYPESCRIPT_SUFFIXES:
                has_typescript_source = True
    manifests.sort()
    return _detect_stack_from_manifests(repo, manifests, has_typescript_source)


def _detect_stack_from_manifests(
    repo: Path, manifests: list[str], has_typescript_source: bool
) -> StackDetection:
    python = False
    angular = False
    angular_workspace = False
    typescript_dependency = False
    for manifest in manifests:
        name = Path(manifest).name
        if name == "pyproject.toml":
            python = python or _parses_as_python_project(repo / manifest)
        elif name == "package.json":
            dependencies = _package_dependencies(repo / manifest)
            angular = angular or any(key.startswith("@angular/") for key in dependencies)
            typescript_dependency = typescript_dependency or "typescript" in dependencies
        elif name == "angular.json":
            angular = True
            angular_workspace = True
    typescript = typescript_dependency or angular or has_typescript_source
    return StackDetection(
        python=python,
        typescript=typescript,
        angular=angular,
        angular_workspace=angular_workspace,
        manifests=manifests,
    )


def _parses_as_python_project(path: Path) -> bool:
    try:
        tomllib.loads(read_text(path))
    except OSError:
        return False
    except ValueError:
        return False
    return True


def _package_dependencies(path: Path) -> dict[str, str]:
    try:
        manifest = _PackageManifest.model_validate_json(read_text(path))
    except OSError:
        return {}
    except ValueError:
        return {}
    return manifest.dependencies | manifest.dev_dependencies


def scan_repository(repo: Path) -> ScanResult:
    """Scan a git repository into a deterministic, JSON-serializable result."""
    if not gitio.is_git_repository(repo):
        raise gitio.GitError(f"not a git repository: {repo}")
    tracked = gitio.ls_files(repo)
    head = gitio.head_commit(repo)
    stack = detect_stack(repo, tracked)
    files: list[FileInfo] = []
    parse_failures: list[ParseFailure] = []
    for relative in tracked:
        language = _classify(relative)
        generated = _is_generated(repo, relative)
        definitions = 0
        parse_failed = False
        if language in ("python", "typescript"):
            definitions, failure = _parse_file(repo / relative, language)
            if failure is not None:
                parse_failed = True
                parse_failures.append(ParseFailure(path=relative, reason=failure))
        files.append(
            FileInfo(
                path=relative,
                language=language,
                generated=generated,
                top_level_definitions=definitions,
                parse_failed=parse_failed,
            )
        )
    return ScanResult(
        repo_root=repo.as_posix(),
        head_commit=head,
        stack=stack,
        files=files,
        parse_failures=parse_failures,
    )


def _manifests_under(paths: list[str]) -> list[str]:
    return sorted(
        path
        for path in paths
        if Path(path).name in _MANIFEST_NAMES
        and not _WALK_SKIP_DIRS.intersection(Path(path).parts[:-1])
    )


def _has_typescript(paths: list[str]) -> bool:
    return any(Path(path).suffix in _TYPESCRIPT_SUFFIXES for path in paths)


def _classify(relative: str) -> Language:
    suffix = Path(relative).suffix
    if suffix == ".py":
        return "python"
    if suffix in _TYPESCRIPT_SUFFIXES:
        return "typescript"
    return "other"


def _is_generated(repo: Path, relative: str) -> bool:
    if _GENERATED_DIR_SEGMENT in Path(relative).parts:
        return True
    return _GENERATED_MARKER.search(_first_lines(repo / relative)) is not None


def _first_lines(path: Path, count: int = _MARKER_LINES) -> str:
    try:
        with path.open("r", encoding=_CAPTURE_ENCODING, newline="") as stream:
            return "".join(itertools.islice(stream, count))
    except OSError:
        return ""
    except ValueError:
        return ""


def _parser_for(path: Path, language: Language) -> tree_sitter.Parser:
    if language == "typescript" and path.suffix == ".tsx":
        return _TSX_PARSER
    return _PARSERS[language]


def _parse_file(path: Path, language: Language) -> tuple[int, str | None]:
    try:
        source = path.read_bytes()
    except OSError as error:
        return 0, f"file could not be read: {error}"
    tree = _parser_for(path, language).parse(source)
    root = tree.root_node
    definitions = _count_top_level(root, language)
    if any(node.type == "ERROR" or node.is_missing for node in _walk(root)):
        return definitions, "tree-sitter reported syntax errors"
    return definitions, None


def _walk(root: tree_sitter.Node) -> list[tree_sitter.Node]:
    stack = [root]
    visited: list[tree_sitter.Node] = []
    while stack:
        node = stack.pop()
        visited.append(node)
        stack.extend(reversed(node.children))
    return visited


def _count_top_level(root: tree_sitter.Node, language: Language) -> int:
    if language == "python":
        return sum(child.type in _PY_TOP_LEVEL_DEFINITIONS for child in root.children)
    count = 0
    for child in root.children:
        if child.type == "export_statement":
            count += sum(nested.type in _TS_TOP_LEVEL_DEFINITIONS for nested in child.children)
        elif child.type in _TS_TOP_LEVEL_DEFINITIONS:
            count += 1
    return count


_PARSERS: dict[Language, tree_sitter.Parser] = {
    "python": _PY_PARSER,
    "typescript": _TS_PARSER,
}
