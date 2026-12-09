from __future__ import annotations

from pathlib import Path

from scripts.check_text import find_violations, target_files


def test_em_dash_is_rejected(tmp_path: Path) -> None:
    document = tmp_path / "doc.md"
    document.write_text("hola \u2014 chau\n", encoding="utf-8")

    assert find_violations([document], tmp_path) == ["doc.md:1: em dash is not allowed"]


def test_en_dash_is_rejected(tmp_path: Path) -> None:
    document = tmp_path / "doc.md"
    document.write_text("linea 1\nrango 3\u20135\n", encoding="utf-8")

    assert find_violations([document], tmp_path) == ["doc.md:2: en dash is not allowed"]


def test_plain_hyphen_is_allowed(tmp_path: Path) -> None:
    document = tmp_path / "doc.md"
    document.write_text("un guion - y otro -\n", encoding="utf-8")

    assert find_violations([document], tmp_path) == []


def test_repository_documents_pass() -> None:
    checked = target_files()

    assert checked, "the repository must have documents in scope"
    assert find_violations(checked) == []
