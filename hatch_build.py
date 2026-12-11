"""Hatchling build hook that bundles the compiled UI into the wheel.

``uvx sonda open`` serves the radar without Node on the user's machine, so the
wheel must carry ``ui/dist`` inside the package at ``sonda/api/static/``, the
path ``sonda.api`` looks at beside its module. The hook is packaging glue, not
product code: it runs only during wheel builds and never ships in the wheel.

Building the UI requires Node 24 with pnpm. Machines without pnpm stay quiet
when ``ui/dist`` is already built (a stale build is served as is) and fail with
the missing prerequisite named otherwise. Editable installs (``uv sync``) never
touch pnpm: only the ``wheel`` target triggers the hook's work.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from shlex import join
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

STATIC_DESTINATION = "sonda/api/static"
UI_BUILD_DIR = "ui/dist"
UI_BUILD_INDEX = "index.html"
UI_SOURCE_DIR = "ui/src"
UI_BUILD_COMMAND = ["pnpm", "-C", "ui", "build"]


def ui_build_is_fresh(root: Path) -> bool:
    """Tell whether ``ui/dist`` exists and is not older than ``ui/src``."""
    index = root / UI_BUILD_DIR / UI_BUILD_INDEX
    if not index.is_file():
        return False
    sources = root / UI_SOURCE_DIR
    if not sources.is_dir():
        return True
    source_times = [path.stat().st_mtime for path in sources.rglob("*") if path.is_file()]
    if not source_times:
        return True
    return index.stat().st_mtime >= max(source_times)


def ensure_built_ui(root: Path) -> Path:
    """Return the built UI directory, rebuilding it with pnpm when stale or missing."""
    build_dir = root / UI_BUILD_DIR
    if ui_build_is_fresh(root):
        return build_dir
    pnpm = shutil.which(UI_BUILD_COMMAND[0])
    if pnpm is None:
        if (build_dir / UI_BUILD_INDEX).is_file():
            return build_dir
        message = (
            f"{UI_BUILD_DIR}/{UI_BUILD_INDEX} is missing and pnpm is not on PATH: "
            f"run `{join(UI_BUILD_COMMAND)}` first "
            "(building the UI requires Node 24 with pnpm)"
        )
        raise RuntimeError(message)
    subprocess.run(  # noqa: S603 - build hook runs the project's own pinned pnpm build
        [pnpm, *UI_BUILD_COMMAND[1:]],
        cwd=root,
        check=True,
    )
    return build_dir


def compute_force_include(root: Path) -> dict[str, str]:
    """Return the hatchling wheel entries that place the UI inside the API package."""
    return {str((root / UI_BUILD_DIR).resolve()): STATIC_DESTINATION}


class SondaUIBuildHook(BuildHookInterface):
    """Force ``ui/dist`` into the wheel at ``sonda/api/static/``."""

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if self.target_name != "wheel" or build_data.get("editable"):
            return
        ensure_built_ui(Path(self.root))
        build_data["force_include"].update(compute_force_include(Path(self.root)))
