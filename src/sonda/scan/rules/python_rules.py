"""Deterministic Python rules that emit ``confirmed`` claims from a completed scan.

Every rule works only on what the scanner already produced: the tracked file
list, the generated-code split and the parse status come from
``sonda.scan.ScanResult``, and anchor hashes come from
``sonda.scan.capture_hash`` so they match what ``verify`` re-computes at HEAD
(I-3). Scanned code is never imported or executed: each file is parsed with
``ast`` and a file that cannot be parsed yields no claims. A rule that finds
nothing returns nothing; coverage limits belong to the caller that owns the
ledger (I-8).
"""

from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

from sonda.models import Anchor, Claim, ClaimKind
from sonda.scan import ScanResult, capture_hash, read_text

__all__ = ["find_python_claims"]

_FASTAPI = "fastapi"
_FLASK = "flask"
_TYPER = "typer"
_CLICK = "click"

_HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "trace"})
_ROUTE_DECORATOR_ATTRS = _HTTP_METHODS | {
    "route",
    "api_route",
    "websocket",
    "on_event",
    "add_api_route",
}
_CLI_DECORATOR_ATTRS = frozenset({"command", "group"})
_BUILTIN_DECORATORS = frozenset({"staticmethod", "classmethod", "property"})
_EXCLUDED_DECORATOR_MODULES = frozenset({"functools", "pytest"})
_FRAMEWORK_CONSTRUCTORS = {
    "APIRouter": _FASTAPI,
    "FastAPI": _FASTAPI,
    "Flask": _FLASK,
    "Blueprint": _FLASK,
    "Typer": _TYPER,
    "Group": _CLICK,
}


@dataclass(frozen=True)
class _FrameworkObject:
    """A module-level variable assigned from a framework constructor."""

    framework: str
    prefix: str


def _single(claim: Claim | None) -> list[Claim]:
    return [claim] if claim is not None else []


def find_python_claims(repo: Path, scan: ScanResult, *, now: datetime) -> list[Claim]:
    """Run every Python rule over a scan and return the claims it can anchor exactly.

    Claims are sorted by path and start line; two runs over the same repository
    and the same ``now`` produce identical ids and payloads.
    """
    repo = Path(repo)
    claims: list[Claim] = []
    for info in scan.files:
        if info.language != "python" or info.generated or info.parse_failed:
            continue
        claims.extend(_file_claims(repo, info.path, scan.head_commit, now))
    claims.sort(
        key=lambda claim: (claim.anchors[0].path, claim.anchors[0].start_line, claim.statement)
    )
    return claims


def _file_claims(repo: Path, path: str, commit: str, now: datetime) -> list[Claim]:
    try:
        text = read_text(repo / path)
        tree = ast.parse(text)
    except OSError:
        return []
    except SyntaxError:
        return []
    except ValueError:
        return []
    routers, imports, has_urlpatterns = _module_names(tree)
    claims: list[Claim] = []
    for statement in tree.body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            for decorator in statement.decorator_list:
                claims.extend(
                    _decorator_claims(
                        tree, decorator, statement, path, routers, imports, repo, commit, now
                    )
                )
    claims.extend(_django_claims(tree, has_urlpatterns, path, repo, commit, now))
    claims.extend(_argparse_claims(tree, path, repo, commit, now))
    test_claim = _test_location_claim(tree, path, repo, commit, now)
    if test_claim is not None:
        claims.append(test_claim)
    return claims


def _module_names(
    tree: ast.Module,
) -> tuple[dict[str, _FrameworkObject], dict[str, str], bool]:
    """Map variable names to framework objects and imports, plus the ``urlpatterns`` flag."""
    routers: dict[str, _FrameworkObject] = {}
    imports: dict[str, str] = {}
    has_urlpatterns = False
    for statement in tree.body:
        if isinstance(statement, ast.Import):
            for alias in statement.names:
                imports[alias.asname or alias.name] = alias.name
        elif isinstance(statement, ast.ImportFrom):
            if statement.module:
                for alias in statement.names:
                    imports[alias.asname or alias.name] = f"{statement.module}.{alias.name}"
        elif isinstance(statement, ast.Assign | ast.AnnAssign):
            value = statement.value
            if value is None:
                continue
            for name in _assigned_names(statement):
                if name == "urlpatterns":
                    has_urlpatterns = True
                framework = _framework_constructor(value)
                if framework is not None:
                    routers[name] = framework
    return routers, imports, has_urlpatterns


def _assigned_names(statement: ast.Assign | ast.AnnAssign) -> list[str]:
    if isinstance(statement, ast.AnnAssign):
        name = _name_of(statement.target)
        return [name] if name else []
    if len(statement.targets) == 1:
        name = _name_of(statement.targets[0])
        return [name] if name else []
    return []


def _name_of(node: ast.expr) -> str | None:
    return node.id if isinstance(node, ast.Name) else None


def _framework_constructor(value: ast.expr) -> _FrameworkObject | None:
    if not isinstance(value, ast.Call):
        return None
    dotted = _dotted(value.func)
    if dotted is None:
        return None
    framework = _FRAMEWORK_CONSTRUCTORS.get(dotted.split(".")[-1])
    if framework is None:
        return None
    prefix = _keyword_string(value, "prefix") or ""
    return _FrameworkObject(framework=framework, prefix=prefix)


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted(node.value)
        if parent is not None:
            return f"{parent}.{node.attr}"
    return None


def _keyword_string(call: ast.Call, name: str) -> str | None:
    for keyword in call.keywords:
        if keyword.arg == name and isinstance(keyword.value, ast.Constant):
            if isinstance(keyword.value.value, str):
                return keyword.value.value
    return None


def _root_module(dotted: str | None, imports: dict[str, str]) -> str | None:
    if dotted is None:
        return None
    if dotted in imports:
        return imports[dotted].split(".")[0]
    return dotted.split(".")[0]


def _decorator_claims(
    tree: ast.Module,
    decorator: ast.expr,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    path: str,
    routers: dict[str, _FrameworkObject],
    imports: dict[str, str],
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    if isinstance(decorator, ast.Call):
        return _called_decorator_claims(
            tree, decorator, function, path, routers, imports, repo, commit, now
        )
    return _bare_decorator_claims(
        tree, decorator, function, path, routers, imports, repo, commit, now
    )


def _called_decorator_claims(
    tree: ast.Module,
    decorator: ast.Call,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    path: str,
    routers: dict[str, _FrameworkObject],
    imports: dict[str, str],
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    decorated = _decorated_range(decorator, function)
    if decorated is None:
        return []
    if isinstance(decorator.func, ast.Attribute):
        attribute = decorator.func.attr
        base = _dotted(decorator.func.value)
        framework = routers.get(base) if base is not None else None
        if framework is not None:
            if framework.framework == _FASTAPI:
                return _fastapi_route_claims(
                    framework.prefix, attribute, decorator, decorated, path, repo, commit, now
                )
            if framework.framework == _FLASK:
                return _flask_route_claims(attribute, decorator, decorated, path, repo, commit, now)
            if framework.framework in (_TYPER, _CLICK) and attribute in _CLI_DECORATOR_ATTRS:
                return _cli_claims(attribute, function, decorated, path, repo, commit, now)
            return []
        module = _root_module(base, imports)
        if module in (_TYPER, _CLICK) and attribute in _CLI_DECORATOR_ATTRS:
            return _cli_claims(attribute, function, decorated, path, repo, commit, now)
        if attribute in _ROUTE_DECORATOR_ATTRS or module in _EXCLUDED_DECORATOR_MODULES:
            return []
        return _custom_decorator_claims(
            tree, decorator, function, decorated, path, routers, repo, commit, now
        )
    if isinstance(decorator.func, ast.Name):
        source = imports.get(decorator.func.id)
        if source is not None:
            module = source.split(".")[0]
            attribute = source.split(".")[-1]
            if module in (_TYPER, _CLICK) and attribute in _CLI_DECORATOR_ATTRS:
                return _cli_claims(attribute, function, decorated, path, repo, commit, now)
            if module in _EXCLUDED_DECORATOR_MODULES:
                return []
        return _custom_decorator_claims(
            tree, decorator, function, decorated, path, routers, repo, commit, now
        )
    return []


def _bare_decorator_claims(
    tree: ast.Module,
    decorator: ast.expr,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    path: str,
    routers: dict[str, _FrameworkObject],
    imports: dict[str, str],
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    decorated = _decorated_range(decorator, function)
    if decorated is None:
        return []
    if isinstance(decorator, ast.Name):
        if decorator.id in _BUILTIN_DECORATORS:
            return []
        source = imports.get(decorator.id)
        if source is not None:
            module = source.split(".")[0]
            attribute = source.split(".")[-1]
            if module in (_TYPER, _CLICK) and attribute in _CLI_DECORATOR_ATTRS:
                return _cli_claims(attribute, function, decorated, path, repo, commit, now)
            if module in _EXCLUDED_DECORATOR_MODULES:
                return []
        return _custom_decorator_claims(
            tree, decorator, function, decorated, path, routers, repo, commit, now
        )
    if isinstance(decorator, ast.Attribute):
        module = _root_module(_dotted(decorator), imports)
        if module in _EXCLUDED_DECORATOR_MODULES:
            return []
        base = _dotted(decorator.value)
        framework = routers.get(base) if base is not None else None
        cli_target = (framework is not None and framework.framework in (_TYPER, _CLICK)) or (
            module in (_TYPER, _CLICK)
        )
        if cli_target and decorator.attr in _CLI_DECORATOR_ATTRS:
            return _cli_claims(decorator.attr, function, decorated, path, repo, commit, now)
        if decorator.attr in _ROUTE_DECORATOR_ATTRS:
            return []
        return _custom_decorator_claims(
            tree, decorator, function, decorated, path, routers, repo, commit, now
        )
    return []


def _fastapi_route_claims(
    prefix: str,
    attribute: str,
    decorator: ast.Call,
    decorated: tuple[int, int],
    path: str,
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    route_path = _first_string(decorator)
    if attribute in _HTTP_METHODS and route_path is not None:
        statement = f"FastAPI route {attribute.upper()} {_join(prefix, route_path)}"
        return _single(
            _claim(
                "py:fastapi-route", "entry_point", statement, path, *decorated, repo, commit, now
            )
        )
    if attribute != "api_route":
        return []
    claims: list[Claim] = []
    for method in _methods_list(decorator):
        statement = f"FastAPI route {method.upper()} {_join(prefix, route_path or '')}"
        claim = _claim(
            "py:fastapi-route", "entry_point", statement, path, *decorated, repo, commit, now
        )
        if claim is not None:
            claims.append(claim)
    return claims


def _flask_route_claims(
    attribute: str,
    decorator: ast.Call,
    decorated: tuple[int, int],
    path: str,
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    if attribute != "route" and attribute not in _HTTP_METHODS:
        return []
    route_path = _first_string(decorator)
    if route_path is None:
        return []
    methods = _methods_list(decorator) if attribute == "route" else [attribute.upper()]
    if not methods:
        methods = ["GET"]
    claims: list[Claim] = []
    for method in methods:
        statement = f"Flask route {method.upper()} {route_path}"
        claim = _claim(
            "py:flask-route", "entry_point", statement, path, *decorated, repo, commit, now
        )
        if claim is not None:
            claims.append(claim)
    return claims


def _cli_claims(
    attribute: str,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    decorated: tuple[int, int],
    path: str,
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    label = "CLI command" if attribute == "command" else "CLI group"
    return _single(
        _claim(
            "py:cli-command",
            "entry_point",
            f"{label} {function.name}",
            path,
            *decorated,
            repo,
            commit,
            now,
        )
    )


def _custom_decorator_claims(
    tree: ast.Module,
    decorator: ast.expr,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    decorated: tuple[int, int],
    path: str,
    routers: dict[str, _FrameworkObject],
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    if not _returns_dict_or_response(function):
        return []
    route_path = _decorator_path(decorator)
    if route_path is None:
        statement = f"Custom decorated route {function.name}"
    else:
        prefix, method = _decorator_factory_route(tree, decorator, function, routers)
        if prefix is None:
            statement = f"Custom decorated route {route_path}"
        else:
            statement = f"Custom decorated route {method.upper()} {_join(prefix, route_path)}"
    return _single(
        _claim(
            "py:custom-route-decorator",
            "entry_point",
            statement,
            path,
            *decorated,
            repo,
            commit,
            now,
        )
    )


def _decorator_path(decorator: ast.expr) -> str | None:
    if isinstance(decorator, ast.Call) and decorator.args:
        argument = decorator.args[0]
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
            return argument.value
    return None


def _decorator_factory_name(decorator: ast.expr, function_name: str) -> str | None:
    if isinstance(decorator, ast.Call):
        if isinstance(decorator.func, ast.Name):
            return decorator.func.id
        if isinstance(decorator.func, ast.Attribute):
            return decorator.func.attr
        return None
    if isinstance(decorator, ast.Name):
        return decorator.id
    if isinstance(decorator, ast.Attribute):
        return decorator.attr
    return None


def _decorator_factory_route(
    tree: ast.Module,
    decorator: ast.expr,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    routers: dict[str, _FrameworkObject],
) -> tuple[str | None, str]:
    """Find the router prefix and HTTP method a same-module decorator factory applies."""
    factory_name = _decorator_factory_name(decorator, function.name)
    if factory_name is None or factory_name == function.name:
        return None, "GET"
    for statement in tree.body:
        if not (isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef)):
            continue
        if statement.name != factory_name:
            continue
        for node in ast.walk(statement):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr not in _HTTP_METHODS:
                continue
            base = _dotted(node.func.value)
            framework = routers.get(base) if base is not None else None
            if framework is None or framework.framework not in (_FASTAPI, _FLASK):
                continue
            return framework.prefix, node.func.attr.upper()
    return None, "GET"


def _returns_dict_or_response(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    if function.returns is not None and _is_dict_or_response_annotation(function.returns):
        return True
    for node in ast.walk(function):
        if not isinstance(node, ast.Return) or node.value is None:
            continue
        if isinstance(node.value, ast.Dict):
            return True
        if isinstance(node.value, ast.Call) and _ends_with_response(node.value.func):
            return True
    return False


def _is_dict_or_response_annotation(annotation: ast.expr) -> bool:
    if isinstance(annotation, ast.Subscript):
        value = annotation.value
        return isinstance(value, ast.Name) and value.id == "dict"
    return _ends_with_response(annotation)


def _ends_with_response(node: ast.expr) -> bool:
    dotted = _dotted(node)
    if dotted is None:
        return False
    return dotted.split(".")[-1].endswith("Response")


def _join(prefix: str, path: str) -> str:
    if not prefix:
        return path
    if path.startswith("/"):
        return prefix + path
    return f"{prefix}/{path}"


def _first_string(call: ast.Call) -> str | None:
    if not call.args:
        return None
    argument = call.args[0]
    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        return argument.value
    return None


def _methods_list(call: ast.Call) -> list[str]:
    for keyword in call.keywords:
        if keyword.arg != "methods" or not isinstance(keyword.value, ast.List):
            continue
        methods = [
            element.value
            for element in keyword.value.elts
            if isinstance(element, ast.Constant) and isinstance(element.value, str)
        ]
        if methods:
            return methods
    return []


def _django_claims(
    tree: ast.Module,
    has_urlpatterns: bool,
    path: str,
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    if not has_urlpatterns:
        return []
    claims: list[Claim] = []
    for node in ast.walk(tree):
        claim = _django_claim(node, path, repo, commit, now)
        if claim is not None:
            claims.append(claim)
    return claims


def _django_claim(
    node: ast.AST,
    path: str,
    repo: Path,
    commit: str,
    now: datetime,
) -> Claim | None:
    if not isinstance(node, ast.Call):
        return None
    if not isinstance(node.func, ast.Name | ast.Attribute):
        return None
    name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
    if name not in ("path", "re_path") or not node.args:
        return None
    pattern = node.args[0]
    if not isinstance(pattern, ast.Constant) or not isinstance(pattern.value, str):
        return None
    lines = _lines_of(node)
    if lines is None:
        return None
    return _claim(
        "py:django-url",
        "entry_point",
        f"Django URL {pattern.value}",
        path,
        *lines,
        repo,
        commit,
        now,
    )


def _argparse_claims(
    tree: ast.Module,
    path: str,
    repo: Path,
    commit: str,
    now: datetime,
) -> list[Claim]:
    claims: list[Claim] = []
    seen: set[int] = set()
    for statement in tree.body:
        if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
            continue
        name = _name_of(statement.targets[0])
        if name is None or not isinstance(statement.value, ast.Call):
            continue
        if not _is_argument_parser(statement.value):
            continue
        lines = _lines_of(statement.value)
        if lines is None:
            continue
        claim = _claim(
            "py:cli-command",
            "entry_point",
            f"CLI argument parser {name}",
            path,
            *lines,
            repo,
            commit,
            now,
        )
        if claim is not None:
            claims.append(claim)
        seen.add(id(statement.value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and id(node) not in seen and _is_argument_parser(node):
            lines = _lines_of(node)
            if lines is None:
                continue
            claim = _claim(
                "py:cli-command",
                "entry_point",
                "CLI argument parser",
                path,
                *lines,
                repo,
                commit,
                now,
            )
            if claim is not None:
                claims.append(claim)
            seen.add(id(node))
    return claims


def _is_argument_parser(call: ast.Call) -> bool:
    if isinstance(call.func, ast.Name):
        return call.func.id == "ArgumentParser"
    return isinstance(call.func, ast.Attribute) and call.func.attr == "ArgumentParser"


def _test_location_claim(
    tree: ast.Module,
    path: str,
    repo: Path,
    commit: str,
    now: datetime,
) -> Claim | None:
    parts = PurePosixPath(path).parts
    is_test_file = (len(parts) > 0 and parts[-1].startswith("test_")) or "tests" in parts
    if not is_test_file:
        return None
    first = _first_test_definition(tree)
    if first is None:
        return None
    lines = _lines_of(first)
    if lines is None:
        return None
    return _claim(
        "py:test-location",
        "test_location",
        f"pytest test file {path}",
        path,
        *lines,
        repo,
        commit,
        now,
    )


def _first_test_definition(tree: ast.Module) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    candidates = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test_")
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda node: node.lineno)


def _lines_of(node: ast.AST) -> tuple[int, int] | None:
    start_line = getattr(node, "lineno", None)
    end_line = getattr(node, "end_lineno", None)
    if isinstance(start_line, int) and isinstance(end_line, int) and end_line >= start_line:
        return start_line, end_line
    return None


def _decorated_range(
    decorator: ast.expr, function: ast.FunctionDef | ast.AsyncFunctionDef
) -> tuple[int, int] | None:
    """The decorator line through the last line of the decorated ``def``."""
    function_lines = _lines_of(function)
    decorator_lines = _lines_of(decorator)
    if function_lines is None or decorator_lines is None:
        return None
    return min(decorator_lines[0], function_lines[0]), function_lines[1]


def _claim(
    rule_id: str,
    kind: ClaimKind,
    statement: str,
    path: str,
    start_line: int,
    end_line: int,
    repo: Path,
    commit: str,
    now: datetime,
) -> Claim | None:
    try:
        digest = capture_hash(repo, path, start_line, end_line)
    except OSError:
        return None
    except ValueError:
        return None
    identity = hashlib.sha256(f"{rule_id}:{path}:{start_line}:{statement}".encode()).hexdigest()[
        :16
    ]
    anchor = Anchor(
        path=path,
        start_line=start_line,
        end_line=end_line,
        content_sha256=digest,
        commit=commit,
    )
    return Claim(
        id=f"py-{identity}",
        kind=kind,
        statement=statement,
        tag="confirmed",
        basis=f"rule:{rule_id}",
        anchors=[anchor],
        freshness="fresh",
        created_at=now,
    )
