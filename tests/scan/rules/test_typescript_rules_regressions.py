"""Regression tests for defects found on the TypeScript rules by the native review."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from scripts import make_fixture
from sonda.scan import scan_repository
from sonda.scan.rules.typescript_rules import find_typescript_claims

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def repository(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    for relative, content in files.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "init", date="2026-01-01")
    return repo


def test_an_entry_point_survives_non_ascii_source_before_it(tmp_path: Path) -> None:
    source = (
        "// Servidor del gremio: atención en español, ñandú y pingüino.\n"
        "// Segunda línea con acentos: á é í ó ú.\n"
        "export function start(): void {\n"
        "  createServer().listen(3000);\n"
        "}\n"
    )
    repo = repository(tmp_path, {"web/src/main.ts": source})

    claims = find_typescript_claims(repo, scan_repository(repo), now=NOW)

    assert [claim.basis for claim in claims] == ["rule:ts:exported-entry"]
    assert claims[0].statement.endswith('references "createServer("')


def test_a_component_selector_with_accents_is_reported_exactly(tmp_path: Path) -> None:
    source = (
        "import { Component } from '@angular/core';\n"
        "\n"
        "@Component({\n"
        "  selector: 'app-añejo',\n"
        "  template: '<p>añejo</p>',\n"
        "})\n"
        "export class AniejoComponent {}\n"
    )
    repo = repository(tmp_path, {"web/src/app/aniejo.component.ts": source})

    claims = find_typescript_claims(repo, scan_repository(repo), now=NOW)

    component = next(claim for claim in claims if claim.basis == "rule:ts:angular-component")
    assert 'selector "app-añejo"' in component.statement
