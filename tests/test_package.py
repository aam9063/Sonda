from __future__ import annotations

import importlib
import pkgutil

import pytest

import sonda

MODULES = (
    "api",
    "cli",
    "gitio",
    "graph",
    "history",
    "impact",
    "ledger",
    "llm",
    "mcp",
    "missions",
    "models",
    "report",
    "sandbox",
    "scan",
    "scan.rules",
    "trace",
    "verify",
)


@pytest.mark.parametrize("name", MODULES)
def test_module_from_the_brief_is_importable(name: str) -> None:
    module = importlib.import_module(f"sonda.{name}")

    assert module.__doc__, f"sonda.{name} must document its responsibility"


def test_package_exposes_every_top_level_module() -> None:
    discovered = {info.name for info in pkgutil.iter_modules(sonda.__path__) if info.ispkg}

    assert discovered == {name.split(".")[0] for name in MODULES}
