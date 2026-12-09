"""Rejects em dashes and en dashes in the documents and UI strings that ship.

Run with `uv run python scripts/check_text.py`. Exits non-zero on any violation.
Scope is the one declared in AGENTS.md section 5.1: the brief, docs, ODD feature
documents and the UI translation files.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = {"\u2014": "em dash", "\u2013": "en dash"}
TARGETS = ("BRIEF.md", "docs", "odd", "ui/src/i18n")


def target_files() -> list[Path]:
    files: list[Path] = []
    for target in TARGETS:
        path = REPO_ROOT / target
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            files.extend(
                candidate
                for candidate in sorted(path.rglob("*"))
                if candidate.is_file() and candidate.suffix in {".md", ".json"}
            )
    return files


def find_violations(
    files: Sequence[Path],
    root: Path = REPO_ROOT,
) -> list[str]:
    """Return one message per forbidden character found in `files`."""
    findings: list[str] = []
    for path in files:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for character, name in FORBIDDEN.items():
                if character in line:
                    try:
                        shown = path.relative_to(root).as_posix()
                    except ValueError:
                        shown = path.as_posix()
                    findings.append(f"{shown}:{number}: {name} is not allowed")
    return findings


def main() -> int:
    files = target_files()
    findings = find_violations(files)

    if findings:
        print("\n".join(findings))
        print(f"\n{len(findings)} text violation(s)")
        return 1

    print(f"text ok: {len(files)} file(s) checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
