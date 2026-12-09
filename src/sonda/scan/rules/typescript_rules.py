"""Deterministic TypeScript and Angular rules emitting ``confirmed`` claims.

Rules consume the repository scan (`sonda.scan`) and the shared claim models;
every claim is anchored to exact source lines hashed with the capture
convention so ``verify`` can re-check it at HEAD (I-3). A hop the rules can
see but cannot resolve deterministically (a route path built from a variable,
a component reached only through Angular DI) produces no claim: inferred hops
belong to ``trace`` (BRIEF.md 11). A rule that finds nothing emits nothing.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path

import tree_sitter
import tree_sitter_typescript

from sonda.models import Anchor, Claim, ClaimKind
from sonda.scan import ScanResult, capture_hash, read_text

__all__ = ["find_typescript_claims"]

_PARSER = tree_sitter.Parser(tree_sitter.Language(tree_sitter_typescript.language_typescript()))

_DECORATOR_NAMES = {"Component": "ts:angular-component", "Injectable": "ts:angular-service"}
_ENTRY_TRIGGERS = ("listen", "createServer", "main", "bootstrapApplication")
_ENTRY_TRIGGER_PATTERN = re.compile(r"\b(listen|createServer|main|bootstrapApplication)\(")
_SPEC_SUFFIXES = (".spec.ts", ".test.ts")
_TEST_HOOKS = frozenset({"describe", "it"})

_ROUTE = "ts:angular-route"
_COMPONENT = "ts:angular-component"
_SERVICE = "ts:angular-service"
_ENTRY = "ts:exported-entry"
_TEST_LOCATION = "ts:test-location"

_ENTRY_LABELS = {"function_declaration": "function", "lexical_declaration": "const arrow function"}


def find_typescript_claims(repo: Path, scan: ScanResult, *, now: datetime) -> list[Claim]:
    """Emit the confirmed TypeScript and Angular claims of a scanned repository.

    Only files the scan reports as parseable, non-generated TypeScript are
    examined; claims are sorted by path and then anchor start line.
    """
    claims: list[Claim] = []
    for info in scan.files:
        if info.language != "typescript" or info.generated or info.parse_failed:
            continue
        try:
            text = read_text(Path(repo) / info.path)
        except OSError:
            return []
        except ValueError:
            continue
        root = _PARSER.parse(text.encode("utf-8")).root_node
        if _has_errors(root):
            continue
        claims.extend(_file_claims(repo, scan, info.path, text, root, now))
    claims.sort(key=lambda claim: (claim.anchors[0].path, claim.anchors[0].start_line, claim.id))
    return claims


def _file_claims(
    repo: Path, scan: ScanResult, path: str, text: str, root: tree_sitter.Node, now: datetime
) -> list[Claim]:
    return [
        *_route_claims(repo, scan, path, root, now),
        *_decorated_class_claims(repo, scan, path, root, now),
        *_entry_claims(repo, scan, path, text, root, now),
        *_test_location_claims(repo, scan, path, root, now),
    ]


def _route_claims(
    repo: Path, scan: ScanResult, path: str, root: tree_sitter.Node, now: datetime
) -> list[Claim]:
    claims: list[Claim] = []
    for array in _iter_nodes(root, "array"):
        for element in array.named_children:
            route_path = _string_pair_value(element, "path")
            component = _identifier_pair_value(element, "component")
            if route_path is None or component is None:
                continue
            start_line, end_line = _line_range(element)
            claims.append(
                _claim(
                    repo,
                    scan,
                    _ROUTE,
                    path,
                    start_line,
                    end_line,
                    f'Angular route "{route_path}" renders {component}',
                    "entry_point",
                    now,
                )
            )
    return claims


def _decorated_class_claims(
    repo: Path, scan: ScanResult, path: str, root: tree_sitter.Node, now: datetime
) -> list[Claim]:
    claims: list[Claim] = []
    for class_node in _iter_nodes(root, "class_declaration"):
        decorator = _class_decorator(class_node)
        if decorator is None:
            continue
        rule_id = _DECORATOR_NAMES.get(_decorator_name(decorator))
        if rule_id is None:
            continue
        name = _class_name(class_node)
        if name is None:
            continue
        statement = f"Angular injectable service {name}"
        if rule_id == _COMPONENT:
            selector = _selector(decorator)
            statement = (
                f'Angular component {name} with selector "{selector}"'
                if selector is not None
                else f"Angular component {name}"
            )
        start_line, _ = _line_range(decorator)
        _, end_line = _line_range(class_node)
        claims.append(
            _claim(repo, scan, rule_id, path, start_line, end_line, statement, "entry_point", now)
        )
    return claims


def _entry_claims(
    repo: Path,
    scan: ScanResult,
    path: str,
    text: str,
    root: tree_sitter.Node,
    now: datetime,
) -> list[Claim]:
    for top_level in root.named_children:
        if top_level.type != "export_statement":
            continue
        for declaration in (
            child for child in top_level.named_children if child.type in _ENTRY_LABELS
        ):
            target = _entry_target(declaration)
            if target is None:
                continue
            body, name_node = target
            trigger = _first_trigger(text[body.start_byte : body.end_byte])
            if trigger is None:
                continue
            start_line, end_line = _line_range(declaration)
            label = _ENTRY_LABELS[declaration.type]
            statement = (
                f'Entry point: exported {label} "{_node_text(name_node)}" references "{trigger}("'
            )
            return [
                _claim(
                    repo, scan, _ENTRY, path, start_line, end_line, statement, "entry_point", now
                )
            ]
    return []


def _entry_target(
    declaration: tree_sitter.Node,
) -> tuple[tree_sitter.Node, tree_sitter.Node] | None:
    """The body a trigger must appear in and the declaration's name node.

    The trigger must be in the body, never in the signature, so an exported
    function named ``main`` is only an entry point when its body calls one.
    """
    if declaration.type == "function_declaration":
        blocks = [child for child in declaration.named_children if child.type == "statement_block"]
        names = [child for child in declaration.named_children if child.type == "identifier"]
        if len(blocks) == 1 and len(names) == 1:
            return blocks[0], names[0]
        return None
    if not _has_child(declaration, "const"):
        return None
    for declarator in declaration.named_children:
        if declarator.type != "variable_declarator":
            continue
        arrows = [child for child in declarator.named_children if child.type == "arrow_function"]
        names = [child for child in declarator.named_children if child.type == "identifier"]
        if len(arrows) == 1 and len(names) == 1:
            return arrows[0], names[0]
    return None


def _first_trigger(body_text: str) -> str | None:
    matches = [
        (match.start(), match.group(1)) for match in _ENTRY_TRIGGER_PATTERN.finditer(body_text)
    ]
    if not matches:
        return None
    return min(matches, key=lambda match: (match[0], _ENTRY_TRIGGERS.index(match[1])))[1]


def _test_location_claims(
    repo: Path,
    scan: ScanResult,
    path: str,
    root: tree_sitter.Node,
    now: datetime,
) -> list[Claim]:
    if not path.endswith(_SPEC_SUFFIXES):
        return []
    for call in _iter_nodes(root, "call_expression"):
        callee = call.named_children[0] if call.named_children else None
        if callee is None or callee.type != "identifier":
            continue
        if _node_text(callee) not in _TEST_HOOKS:
            continue
        start_line, end_line = _line_range(callee)
        return [
            _claim(
                repo,
                scan,
                _TEST_LOCATION,
                path,
                start_line,
                end_line,
                f"Test location: first test case at line {start_line}",
                "test_location",
                now,
            )
        ]
    return []


def _claim(
    repo: Path,
    scan: ScanResult,
    rule_id: str,
    path: str,
    start_line: int,
    end_line: int,
    statement: str,
    kind: ClaimKind,
    now: datetime,
) -> Claim:
    seed = f"{rule_id}:{path}:{start_line}:{statement}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    anchor = Anchor(
        path=path,
        start_line=start_line,
        end_line=end_line,
        content_sha256=capture_hash(repo, path, start_line, end_line),
        commit=scan.head_commit,
    )
    return Claim(
        id=f"ts-{digest[:16]}",
        kind=kind,
        statement=statement,
        tag="confirmed",
        basis=f"rule:{rule_id}",
        anchors=[anchor],
        freshness="fresh",
        created_at=now,
    )


def _iter_nodes(root: tree_sitter.Node, node_type: str) -> list[tree_sitter.Node]:
    found: list[tree_sitter.Node] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == node_type:
            found.append(node)
        stack.extend(reversed(node.children))
    return found


def _has_errors(root: tree_sitter.Node) -> bool:
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "ERROR" or node.is_missing:
            return True
        stack.extend(node.children)
    return False


def _has_child(node: tree_sitter.Node, child_type: str) -> bool:
    return any(child.type == child_type for child in node.children)


def _line_range(node: tree_sitter.Node) -> tuple[int, int]:
    return node.start_point[0] + 1, node.end_point[0] + 1


def _node_text(node: tree_sitter.Node) -> str:
    if node.text is None:
        raise ValueError("node has no source text")
    return node.text.decode("utf-8")


def _string_pair_value(node: tree_sitter.Node, key: str) -> str | None:
    pair = _pair(node, key)
    if pair is None:
        return None
    value = pair.named_children[-1] if pair.named_children else None
    if value is None or value.type != "string":
        return None
    fragments = [child for child in value.named_children if child.type == "string_fragment"]
    if len(fragments) != 1:
        return None
    return _node_text(fragments[0])


def _identifier_pair_value(node: tree_sitter.Node, key: str) -> str | None:
    pair = _pair(node, key)
    if pair is None:
        return None
    value = pair.named_children[-1] if pair.named_children else None
    if value is None or value.type != "identifier":
        return None
    return _node_text(value)


def _pair(node: tree_sitter.Node, key: str) -> tree_sitter.Node | None:
    if node.type != "object":
        return None
    for pair in node.named_children:
        if pair.type != "pair" or not pair.named_children:
            continue
        name = pair.named_children[0]
        if name.type == "property_identifier" and _node_text(name) == key:
            return pair
    return None


def _class_decorator(class_node: tree_sitter.Node) -> tree_sitter.Node | None:
    if class_node.parent is None:
        return None
    siblings = class_node.parent.named_children
    index = siblings.index(class_node)
    for sibling in reversed(siblings[:index]):
        if sibling.type != "decorator":
            continue
        name = _decorator_name(sibling)
        if name in _DECORATOR_NAMES:
            return sibling
    return None


def _decorator_name(decorator: tree_sitter.Node) -> str:
    for child in decorator.named_children:
        if child.type == "call_expression":
            callees = [c for c in child.named_children if c.type == "identifier"]
            if len(callees) == 1:
                return _node_text(callees[0])
        if child.type == "identifier":
            return _node_text(child)
    return ""


def _class_name(class_node: tree_sitter.Node) -> str | None:
    names = [child for child in class_node.named_children if child.type == "type_identifier"]
    if len(names) != 1:
        return None
    return _node_text(names[0])


def _selector(decorator: tree_sitter.Node) -> str | None:
    for call in (child for child in decorator.named_children if child.type == "call_expression"):
        arguments = [child for child in call.named_children if child.type == "arguments"]
        if len(arguments) != 1:
            continue
        for child in arguments[0].named_children:
            if child.type != "object":
                continue
            selector = _string_pair_value(child, "selector")
            if selector is not None:
                return selector
    return None
