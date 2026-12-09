"""Git subprocess wrapper with parsed output.

Thin, typed access to git for the rest of the engine. Every call runs git
with fixed argv, no shell, capturing output in text mode with ``cwd`` set to
the repository. A failing command raises :class:`GitError` carrying git's
stderr; callers never see return codes.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

__all__ = ["GitError", "head_commit", "is_git_repository", "ls_files"]


class GitError(RuntimeError):
    """A git command failed; the message carries the command and git's stderr."""


def _run_git(repo: Path, *args: str) -> str:
    if not repo.is_dir():
        raise GitError(f"git {args[0]} failed: {repo} is not an existing directory")
    executable = "git"  # resolved from PATH like the user would run it (S607)
    try:
        completed = subprocess.run(  # noqa: S603  # fixed argv, no shell, git only (AGENTS.md 5.1)
            [executable, *args],
            cwd=repo,
            check=False,
            capture_output=True,
            encoding="utf-8",
        )
    except OSError as error:
        raise GitError(f"git {args[0]} failed: could not run git in {repo}: {error}") from error
    if completed.returncode != 0:
        stderr = completed.stderr.strip()
        raise GitError(f"git {args[0]} failed: {stderr}")
    return completed.stdout


def is_git_repository(repo: Path) -> bool:
    """Return whether ``repo`` is the top level of a git working tree."""
    try:
        toplevel = _run_git(repo, "rev-parse", "--show-toplevel").strip()
    except GitError:
        return False
    return Path(toplevel).resolve() == repo.resolve()


def head_commit(repo: Path) -> str:
    """Return the full SHA of the current HEAD commit."""
    return _run_git(repo, "rev-parse", "HEAD").strip()


def ls_files(repo: Path) -> list[str]:
    """Return tracked paths, repository-relative with forward slashes, sorted."""
    output = _run_git(repo, "ls-files", "-z")
    return sorted(entry for entry in output.split("\x00") if entry)
