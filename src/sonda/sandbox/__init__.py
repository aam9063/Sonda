"""Isolated worktree where a mission runs commands of the target repository.

Two invariants live here. I-4: every write of a mission happens inside its own
linked git worktree, on a `sonda/<slug>` branch, and the main working tree keeps
its branch and index. I-5: only commands derived from the detected stack may run,
always with a timeout, and every execution is recorded as a `Run` before the
caller sees the result.

The playbook for the sandbox is deliberately narrow. It creates a worktree,
runs allowlisted commands inside it, records each run in the ledger, and removes
the worktree on request. It never pushes, merges, or touches the main tree.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess  # runs allowlisted commands of the target repo (AGENTS.md 5.1)
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field

from sonda.gitio import add_worktree, remove_worktree
from sonda.ledger import Ledger
from sonda.models import Run
from sonda.models.redact import redact
from sonda.scan import StackDetection, detect_stack

__all__ = [
    "EXCERPT_LIMIT",
    "TIMEOUT_EXIT_CODE",
    "AllowedCommand",
    "Sandbox",
    "SandboxError",
    "SandboxViolationError",
    "derive_allowlist",
    "slugify",
]

TIMEOUT_EXIT_CODE = 124
"""Exit code a run gets when the timeout killed it, like the coreutils `timeout`."""

EXCERPT_LIMIT = 65_536
"""How much of a run's stdout is stored after redaction.

The excerpt of a run is the second channel behind the behaviour diff, so it
must hold a whole honest suite's verbose outcome lines, not their first
screen. The ledger's integrity check stays on `stdout_sha256`, which always
covers the full output; raising this bound only widens what is stored, never
what is proven.
"""
_NO_BYTECODE = {"PYTHONDONTWRITEBYTECODE": "1"}
"""Environment every run inherits.

A cached `.pyc` records its source mtime in whole seconds, so a source rewritten
within the same second as the run that produced it is silently ignored and the
suite passes against code it never loaded. A run must see the tree as it is.
"""
_REDACT_WINDOW = EXCERPT_LIMIT
"""How much of a run's captured output is scanned for secrets before an excerpt is taken.

Redacting is done on a bounded prefix instead of the whole stream, for stdout
and for stderr alike: no secret is longer than this window, and no byte past
the excerpt limit is ever stored. The window and the excerpt limit coincide,
so every stored byte was scanned.
"""
_SLUG_LIMIT = 40
_SLUG_FALLBACK = "mission"
_SLUG_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*")

_NO_PNPM_INSTALL = "--config.verify-deps-before-run=false"
"""Config that keeps a pnpm run or exec from installing anything.

pnpm's pre-run dependency check installs missing packages before a script, which
resolves against the registry and has been observed writing `node_modules` and
`pnpm-lock.yaml`, sometimes into the main tree the worktree was cut from (I-4,
I-5). Disabling the check leaves the run the declared command alone: it passes
when dependencies are already present and fails with the command's own error
when they are not. `--offline` is refused by `pnpm run` outright and
`--frozen-lockfile` would still fetch missing packages.
"""

_MISSION_ID_ERROR = (
    "the mission id must not be empty and must be a single plain "
    "path segment: no path separators and no '..'"
)
_SLUG_ERROR = (
    "the slug must match [a-z0-9][a-z0-9-]* so the mission branch is "
    "sonda/<slug>: it may not contain separators, options or a ref name"
)
_CONTAINMENT_ERROR = (
    "the mission worktree path resolves outside the repository, so creating "
    "it would break isolation (I-4); check for symlinks under .sonda"
)

_ALLOWLIST_ERROR = "a mission only runs commands derived from the detected stack"


class SandboxError(RuntimeError):
    """A sandbox operation failed, for example because git refused a worktree."""


class SandboxViolationError(SandboxError):
    """A requested command would break I-4 or I-5, so it never runs."""


class AllowedCommand(BaseModel):
    """One command the sandbox may run for a detected stack."""

    key: str
    argv: tuple[str, ...] = Field(min_length=1)
    reason: str


def slugify(intent: str) -> str:
    """Return a branch-safe slug of ``intent``, or ``mission`` when nothing is left."""
    lowered = re.sub(r"[^a-z0-9]+", "-", intent.lower()).strip("-")
    return lowered[:_SLUG_LIMIT] or _SLUG_FALLBACK


def derive_allowlist(detection: StackDetection) -> list[AllowedCommand]:
    """Return the commands the detected stack allows, in a stable order.

    The list is derived from manifests alone: a Python project runs its test
    suite with `pytest`, a TypeScript project with the `test` script of its
    manifest, and an Angular project with its own test target. Every pnpm
    command carries `--config.verify-deps-before-run=false`, so a script run
    can never install dependencies or reach the network (I-4, I-5). Nothing
    that changes the repository's history or its remote is ever included (I-4).
    """
    commands: list[AllowedCommand] = []
    if detection.python:
        commands.append(
            AllowedCommand(
                key="pytest",
                argv=("pytest",),
                reason="pyproject.toml declares a Python project",
            )
        )
    for manifest in detection.manifests:
        if not manifest.endswith("package.json"):
            continue
        package_dir = manifest.removesuffix("package.json").rstrip("/")
        prefix: tuple[str, ...] = ("pnpm", "-C", package_dir) if package_dir else ("pnpm",)
        pnpm = (*prefix, _NO_PNPM_INSTALL)
        # The Angular CLI exists only in an Angular workspace. A manifest that
        # merely depends on `@angular/*` has no `ng` to run, so it falls back to
        # the test script it declares.
        if detection.angular_workspace:
            commands.append(
                AllowedCommand(
                    key="ng-test",
                    argv=(*pnpm, "exec", "ng", "test", "--watch=false"),
                    reason=f"{manifest} declares an Angular project",
                )
            )
        else:
            commands.append(
                AllowedCommand(
                    key="pnpm-test",
                    argv=(*pnpm, "test"),
                    reason=f"{manifest} has no Angular workspace, so its own script is asked",
                )
            )
    return commands


class Sandbox:
    """A mission's linked worktree and the bounded runner that executes in it.

    The ledger is required, not optional: every run has to be recorded before the
    caller sees it (I-5), so a sandbox that cannot record must not exist.
    """

    def __init__(
        self,
        repo: Path,
        *,
        ledger: Ledger,
        allowlist: Sequence[AllowedCommand] | None = None,
    ) -> None:
        self._repo = Path(repo)
        self._ledger = ledger
        self._allowlist = list(allowlist) if allowlist is not None else None
        self._worktree: Path | None = None
        self._branch: str | None = None

    @property
    def repo(self) -> Path:
        """The main working tree the sandbox borrows a worktree from."""
        return self._repo

    @property
    def worktree(self) -> Path:
        """The linked worktree, once created."""
        if self._worktree is None:
            message = "the sandbox has no worktree yet: call create() first"
            raise SandboxViolationError(message)
        return self._worktree

    @property
    def branch(self) -> str:
        """The `sonda/<slug>` branch checked out in the worktree."""
        if self._branch is None:
            message = "the sandbox has no worktree yet: call create() first"
            raise SandboxViolationError(message)
        return self._branch

    def allowlist(self) -> list[AllowedCommand]:
        """Return the allowed commands, deriving them on first use."""
        if self._allowlist is None:
            self._allowlist = derive_allowlist(self._detection())
        return list(self._allowlist)

    def _detection(self) -> StackDetection:
        return detect_stack(self.worktree if self._worktree is not None else self._repo)

    def create(self, *, mission_id: str, slug: str) -> Path:
        """Create the worktree at `<repo>/.sonda/missions/<mission_id>/worktree`."""
        if self._worktree is not None:
            message = f"the sandbox already owns the worktree at {self._worktree}"
            raise SandboxViolationError(message)
        self._validate_mission_id(mission_id)
        self._validate_slug(slug)
        root = self._repo.resolve()
        worktree = (root / ".sonda" / "missions" / mission_id / "worktree").resolve()
        if not worktree.is_relative_to(root):
            raise SandboxViolationError(_CONTAINMENT_ERROR)
        branch = f"sonda/{slug}"
        try:
            add_worktree(self._repo, worktree, branch)
        except Exception as error:
            raise SandboxError(f"could not create worktree for {branch}: {error}") from error
        self._worktree = worktree
        self._branch = branch
        return worktree

    def _validate_mission_id(self, mission_id: str) -> None:
        """Refuse any mission id that is not one plain path segment.

        The structural check below resolves the final path and would already
        catch an escaping id; this validation exists for a clear message and as
        defence in depth (I-4).
        """
        if (
            not mission_id
            or Path(mission_id).is_absolute()
            or "/" in mission_id
            or "\\" in mission_id
            or ".." in mission_id
        ):
            raise SandboxViolationError(_MISSION_ID_ERROR)

    def _validate_slug(self, slug: str) -> None:
        """Refuse any slug that is not a plain branch segment of `sonda/<slug>`."""
        if _SLUG_PATTERN.fullmatch(slug) is None:
            raise SandboxViolationError(_SLUG_ERROR)

    def adopt(self, worktree: Path, branch: str) -> None:
        """Take over a worktree that already exists, as a reloaded mission does.

        The caller owns proving that ``worktree`` belongs to this repository; the
        sandbox proves the rest by refusing a path outside it and a branch that is
        not a ``sonda/`` segment.
        """
        if self._worktree is not None:
            message = f"the sandbox already owns the worktree at {self._worktree}"
            raise SandboxViolationError(message)
        resolved = Path(worktree).resolve()
        root = self._repo.resolve()
        if not resolved.is_relative_to(root):
            raise SandboxViolationError(_CONTAINMENT_ERROR)
        if not (resolved / ".git").exists():
            message = f"{worktree} is not a linked worktree of {self._repo}"
            raise SandboxViolationError(message)
        if not branch.startswith("sonda/"):
            raise SandboxViolationError(_SLUG_ERROR)
        self._worktree = resolved
        self._branch = branch

    def run(self, argv: Sequence[str], *, timeout_s: float = 120.0) -> Run:
        """Run one allowlisted command in the worktree and record it as a `Run`.

        A non-zero exit is normal and reported through `Run.exit_code`; a timeout
        kills the command and reports `TIMEOUT_EXIT_CODE`. Either way the run is
        written to the ledger before it is returned (I-5).
        """
        if self._worktree is None:
            message = "the sandbox has no worktree yet: call create() first"
            raise SandboxViolationError(message)
        if timeout_s <= 0:
            message = f"timeout_s must be positive, got {timeout_s}"
            raise SandboxViolationError(message)
        command = self._matching_command(argv)
        if command is None:
            message = f"{list(argv)} is not allowlisted: {_ALLOWLIST_ERROR}"
            raise SandboxViolationError(message)

        return self._execute(list(command.argv), timeout_s)

    def _matching_command(self, argv: Sequence[str]) -> AllowedCommand | None:
        requested = tuple(argv)
        for command in self.allowlist():
            if command.argv == requested:
                return command
        return None

    def _execute(self, argv: list[str], timeout_s: float) -> Run:
        started_at = datetime.now(UTC)
        monotonic = time.monotonic()
        executable = _resolve_executable(argv[0])
        if executable is None:
            raise SandboxError(f"could not run {argv[0]}: it is not on PATH")
        try:
            completed = subprocess.run(  # noqa: S603  # fixed argv, no shell (AGENTS.md 5.1)
                [executable, *argv[1:]],
                cwd=self.worktree,
                env={**os.environ, **_NO_BYTECODE},
                check=False,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
            )
            exit_code = completed.returncode
            stdout = completed.stdout
            stderr = completed.stderr
        except subprocess.TimeoutExpired as expired:
            exit_code = TIMEOUT_EXIT_CODE
            stdout = _decode(expired.stdout)
            stderr = _decode(expired.stderr)
        except OSError as error:
            raise SandboxError(f"could not run {argv[0]}: {error}") from error
        duration_ms = int((time.monotonic() - monotonic) * 1_000)
        run = Run(
            id=uuid4().hex,
            argv=argv,
            cwd=str(self.worktree),
            exit_code=exit_code,
            stdout_sha256=hashlib.sha256(stdout.encode("utf-8")).hexdigest(),
            stdout_excerpt=redact(stdout[:_REDACT_WINDOW])[:EXCERPT_LIMIT],
            stderr_excerpt=redact(stderr[:_REDACT_WINDOW])[:EXCERPT_LIMIT],
            duration_ms=duration_ms,
            started_at=started_at,
        )
        self._ledger.add_run(run)
        return run

    def remove(self) -> None:
        """Remove the worktree, keeping the branch that holds the mission's work."""
        if self._worktree is None:
            return
        try:
            remove_worktree(self._repo, self._worktree)
        except Exception as error:
            raise SandboxError(f"could not remove worktree {self._worktree}: {error}") from error
        self._worktree = None
        self._branch = None


def _decode(raw: bytes | str | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    return raw.decode("utf-8", errors="replace")


def _resolve_executable(executable: str) -> str | None:
    """The binary to run for an allowlisted command, or None when it is missing.

    ``CreateProcess`` resolves only names that already carry an executable
    extension, so a bare ``pnpm`` fails with ``WinError 2`` while ``pnpm.CMD``
    works. ``shutil.which`` applies ``PATHEXT`` and finds the shim.

    A bare name that resolves to nothing returns ``None`` instead of being
    handed to the OS: ``CreateProcess`` searches the current directory, which is
    the scanned repository's worktree, so passing it through would let a foreign
    repository shadow an allowlisted command with its own executable (I-4).
    A name carrying a separator is returned unchanged, because the allowlist
    approved that exact path.
    """
    if os.path.basename(executable) != executable:
        return executable
    return shutil.which(executable)
