"""The hatch build hook maps the built UI into the installed API package."""

from __future__ import annotations

import importlib.util
import os
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def install_hatchling_stub() -> None:
    """Register a minimal ``hatchling`` stand-in so the hook loads outside a build env.

    The build backend only exists in uv's build isolation, so tests stub the base
    class; the real hook integration is proven by ``uv build --wheel`` in CI.
    """
    if "hatchling.builders.hooks.plugin.interface" in sys.modules:
        return
    hatchling = types.ModuleType("hatchling")
    builders = types.ModuleType("hatchling.builders")
    hooks = types.ModuleType("hatchling.builders.hooks")
    plugin = types.ModuleType("hatchling.builders.hooks.plugin")
    interface = types.ModuleType("hatchling.builders.hooks.plugin.interface")
    interface.__dict__["BuildHookInterface"] = type("BuildHookInterface", (), {})
    hatchling.builders = builders  # type: ignore[attr-defined]
    builders.hooks = hooks  # type: ignore[attr-defined]
    hooks.plugin = plugin  # type: ignore[attr-defined]
    plugin.interface = interface  # type: ignore[attr-defined]
    sys.modules.update(
        {
            "hatchling": hatchling,
            "hatchling.builders": builders,
            "hatchling.builders.hooks": hooks,
            "hatchling.builders.hooks.plugin": plugin,
            "hatchling.builders.hooks.plugin.interface": interface,
        }
    )


install_hatchling_stub()


def hatch_build() -> Any:
    """Load the repository-root build hook script by path."""
    spec = importlib.util.spec_from_file_location("hatch_build", ROOT / "hatch_build.py")
    assert spec is not None, "hatch_build.py spec not found"
    assert spec.loader is not None, "hatch_build.py loader not found"
    module = importlib.util.module_from_spec(spec)
    sys.modules["hatch_build"] = module
    spec.loader.exec_module(module)
    return module


def make_built_ui(root: Path) -> Path:
    """Create a temporary ``ui/dist`` like ``pnpm -C ui build`` leaves it."""
    dist = root / "ui" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>radar</body></html>\n", encoding="utf-8")
    (dist / "assets" / "radar.js").write_text("console.log('radar');\n", encoding="utf-8")
    return dist


def test_force_include_maps_the_built_ui_into_the_api_package(tmp_path: Path) -> None:
    dist = make_built_ui(tmp_path)

    entries = hatch_build().compute_force_include(tmp_path)

    assert entries == {str(dist): "sonda/api/static"}


def test_every_ui_file_is_mapped_beside_the_api_module(tmp_path: Path) -> None:
    dist = make_built_ui(tmp_path)

    entries = hatch_build().compute_force_include(tmp_path)

    destination = Path(next(iter(entries.values())))
    files = sorted(path.relative_to(dist) for path in dist.rglob("*") if path.is_file())
    mapped = [(destination / relative).as_posix() for relative in files]
    assert mapped == [
        "sonda/api/static/assets/radar.js",
        "sonda/api/static/index.html",
    ]


def without_pnpm(name: str) -> str | None:
    return None if name == "pnpm" else name


def test_missing_ui_build_names_the_missing_prerequisite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", without_pnpm)

    with pytest.raises(RuntimeError, match=r"pnpm -C ui build"):
        hatch_build().ensure_built_ui(tmp_path)


def test_fresh_ui_does_not_require_rebuild(tmp_path: Path) -> None:
    make_built_ui(tmp_path)

    assert hatch_build().ui_build_is_fresh(tmp_path) is True


def test_missing_ui_requires_rebuild(tmp_path: Path) -> None:
    assert hatch_build().ui_build_is_fresh(tmp_path) is False


def test_ui_older_than_its_sources_requires_rebuild(tmp_path: Path) -> None:
    dist = make_built_ui(tmp_path)
    index = dist / "index.html"
    source = tmp_path / "ui" / "src" / "radar.tsx"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("export const radar = 1;\n", encoding="utf-8")
    older = index.stat().st_mtime - 60
    os.utime(index, (older, older))

    assert hatch_build().ui_build_is_fresh(tmp_path) is False


def test_editable_builds_never_touch_the_ui(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = hatch_build()

    def fail(root: Path) -> Path:
        raise AssertionError(f"editable build tried to build the UI from {root}")

    monkeypatch.setattr(module, "ensure_built_ui", fail)
    build_data: dict[str, Any] = {"force_include": {}}
    editable = SimpleNamespace(target_name="editable", root=str(tmp_path))

    module.SondaUIBuildHook.initialize(editable, "standard", build_data)

    assert build_data["force_include"] == {}


def test_wheel_builds_force_the_ui_into_the_api_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = hatch_build()
    dist = make_built_ui(tmp_path)

    def provide_dist(root: Path) -> Path:
        return dist

    monkeypatch.setattr(module, "ensure_built_ui", provide_dist)
    build_data: dict[str, Any] = {"force_include": {}}
    wheel = SimpleNamespace(target_name="wheel", root=str(tmp_path))

    module.SondaUIBuildHook.initialize(wheel, "standard", build_data)

    assert build_data["force_include"] == {str(dist): "sonda/api/static"}


def test_an_empty_source_tree_leaves_a_present_build_fresh(tmp_path: Path) -> None:
    """A checkout with no UI sources must not crash the freshness check."""
    (tmp_path / "ui" / "dist").mkdir(parents=True)
    (tmp_path / "ui" / "dist" / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (tmp_path / "ui" / "src").mkdir(parents=True)

    assert hatch_build().ui_build_is_fresh(tmp_path) is True


def test_the_hook_skips_editable_builds() -> None:
    """An editable install is a developer loop and must never run pnpm."""
    module = hatch_build()
    hook = module.SondaUIBuildHook.__new__(module.SondaUIBuildHook)
    hook.__dict__["target_name"] = "wheel"
    hook.__dict__["root"] = str(ROOT)
    called: list[bool] = []

    def record_build(root: Path) -> Path:
        called.append(True)
        return root

    module.ensure_built_ui = record_build

    build_data: dict[str, Any] = {"editable": True, "force_include": {}}
    hook.initialize("0.1.0", build_data)

    assert called == []
    assert build_data["force_include"] == {}
