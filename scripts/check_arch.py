"""Structural checks that ruff cannot express as a simple rule.

Run with `uv run python scripts/check_arch.py`. Exits non-zero on any violation.
Each check maps to a hard constraint in AGENTS.md section 5.1.
"""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_ROOT = REPO_ROOT / "src" / "sonda"
COMMENT_SCAN_ROOTS = (REPO_ROOT / "src", REPO_ROOT / "tests", REPO_ROOT / "scripts")

STDLIB_OWNERS: dict[str, frozenset[str]] = {
    "sqlite3": frozenset({"ledger"}),
    "subprocess": frozenset({"gitio", "sandbox"}),
}

LLM_CLIENT_MODULES: frozenset[str] = frozenset({"anthropic", "openai"})
LLM_MODULE = "llm"

FORBIDDEN_BUILTINS: frozenset[str] = frozenset({"eval", "exec"})
FORBIDDEN_MODULES: frozenset[str] = frozenset({"pickle"})

NARRATING_COMMENT = re.compile(
    r"\b(albert|chatgpt|as we discussed|before this change|historically|"
    r"i changed|old code|previously|used to|we used to)\b",
    re.IGNORECASE,
)
ISSUE_TODO = re.compile(r"^todo\(\#[0-9]+\)", re.IGNORECASE)
SUPPRESSION = re.compile(r"^(noqa|eslint-disable)\b")
SUPPRESSION_REASON = re.compile(r"^(noqa|eslint-disable)[^#]*#\s*\S")


class Violations:
    """Collects findings so one run reports every violation, not only the first."""

    def __init__(self, root: Path = REPO_ROOT) -> None:
        self.items: list[str] = []
        self._root = root

    def add(self, path: Path, line: int, rule: str, message: str) -> None:
        try:
            shown = path.relative_to(self._root).as_posix()
        except ValueError:
            shown = path.as_posix()
        self.items.append(f"{shown}:{line}: [{rule}] {message}")


def owner_module(path: Path, package_root: Path = PACKAGE_ROOT) -> str:
    """Return the top-level module directory owning a file inside the package."""
    relative = path.relative_to(package_root)
    return "" if len(relative.parts) == 1 else relative.parts[0]


def imported_names(node: ast.AST) -> list[tuple[str, int]]:
    """Return (module name, line) for every import in the module."""
    names: list[tuple[str, int]] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Import):
            names.extend((alias.name.split(".")[0], child.lineno) for alias in child.names)
        elif isinstance(child, ast.ImportFrom) and child.module and child.level == 0:
            names.append((child.module.split(".")[0], child.lineno))
    return names


def check_imports(
    tree: ast.AST,
    path: Path,
    findings: Violations,
    package_root: Path = PACKAGE_ROOT,
) -> None:
    module = owner_module(path, package_root)
    for name, line in imported_names(tree):
        if name in FORBIDDEN_MODULES:
            findings.add(path, line, "forbidden-import", f"importing {name} is not allowed")
        if name in STDLIB_OWNERS and module not in STDLIB_OWNERS[name]:
            owners = ", ".join(sorted(STDLIB_OWNERS[name]))
            findings.add(
                path,
                line,
                "module-ownership",
                f"only {owners} may import {name}",
            )
        if name in LLM_CLIENT_MODULES and module != LLM_MODULE:
            findings.add(
                path,
                line,
                "module-ownership",
                f"only sonda.{LLM_MODULE} may import the LLM client {name}",
            )


def check_calls(tree: ast.AST, path: Path, findings: Violations) -> None:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_BUILTINS:
            findings.add(path, node.lineno, "forbidden-call", f"{node.func.id}() is not allowed")
        if not isinstance(node.func, ast.Attribute):
            continue
        target = node.func.value
        if not isinstance(target, ast.Name):
            continue
        if target.id == "os" and node.func.attr == "system":
            findings.add(path, node.lineno, "forbidden-call", "os.system() is not allowed")
        if node.func.attr in {"run", "call", "check_call", "check_output", "Popen"}:
            for keyword in node.keywords:
                if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant):
                    if keyword.value.value is True:
                        findings.add(
                            path,
                            node.lineno,
                            "forbidden-call",
                            "subprocess with shell=True is not allowed",
                        )


def check_comments(path: Path, findings: Violations) -> None:
    source = path.read_text(encoding="utf-8")
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError as error:  # pragma: no cover - defensive
        findings.add(path, 1, "tokenize", str(error))
        return
    for token in tokens:
        if token.type != tokenize.COMMENT:
            continue
        text = token.string.lstrip("#").strip()
        if SUPPRESSION.match(text):
            if not SUPPRESSION_REASON.match(text):
                findings.add(
                    path,
                    token.start[0],
                    "suppression-reason",
                    "a suppression comment needs a one-line reason after a second #",
                )
            continue
        if text.lower().startswith("todo"):
            if not ISSUE_TODO.match(text):
                findings.add(
                    path,
                    token.start[0],
                    "comment-history",
                    "use TODO(#issue) so the task stays traceable",
                )
            continue
        if NARRATING_COMMENT.search(text):
            findings.add(
                path,
                token.start[0],
                "comment-history",
                "comments must explain the code, not the conversation or its history",
            )


def check_file(
    path: Path,
    findings: Violations,
    package_root: Path = PACKAGE_ROOT,
) -> None:
    """Apply the import and call checks to one Python source file."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as error:
        findings.add(path, error.lineno or 1, "syntax-error", error.msg)
        return
    check_imports(tree, path, findings, package_root)
    check_calls(tree, path, findings)


def python_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(path for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def main() -> int:
    findings = Violations()

    package_files = python_files(PACKAGE_ROOT)
    if not package_files:
        findings.add(PACKAGE_ROOT, 1, "missing-package", "no Python sources under src/sonda")

    for path in package_files:
        check_file(path, findings)

    for root in COMMENT_SCAN_ROOTS:
        for path in python_files(root):
            check_comments(path, findings)

    if findings.items:
        print("\n".join(findings.items))
        print(f"\n{len(findings.items)} architecture violation(s)")
        return 1

    print(f"architecture ok: {len(package_files)} module(s) checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
