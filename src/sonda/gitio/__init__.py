"""Git subprocess wrapper with parsed output.

Thin, typed access to git for the rest of the engine. Every call runs git
with fixed argv, no shell, capturing output in text mode with ``cwd`` set to
the repository. A failing command raises :class:`GitError` carrying git's
stderr; callers never see return codes.
"""

from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

__all__ = [
    "CommitStat",
    "FileStat",
    "GitError",
    "add_worktree",
    "changed_paths",
    "clone_repository",
    "current_branch",
    "head_commit",
    "is_git_repository",
    "list_worktrees",
    "log_numstat",
    "ls_files",
    "remove_worktree",
]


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


def clone_repository(url: str, destination: Path, *, commit: str) -> None:
    """Clone ``url`` into ``destination`` and check out the pinned ``commit``.

    The clone uses ``--no-checkout`` and then checks out the pinned commit, so
    a URL that cannot deliver that commit fails here instead of leaving a
    wrong checkout behind. The caller is responsible for not reusing an
    existing ``destination``: when it exists the clone refuses to overwrite it.
    """
    if destination.exists():
        raise GitError(f"clone destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    _run_git(Path("."), "clone", "--quiet", "--no-checkout", url, str(destination))
    try:
        _run_git(destination, "checkout", "--quiet", "--detach", commit)
    except GitError:
        raise GitError(
            f"pinned commit {commit} not found in {url}; refusing to measure the wrong checkout"
        ) from None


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


def changed_paths(repo: Path, base_ref: str = "HEAD") -> set[str]:
    """Repository-relative paths with worktree changes or drift from ``base_ref``.

    The union of ``git status --porcelain`` (tracked modifications and untracked
    files) and ``git diff --name-only <base_ref>``. Renames contribute the new
    path, so a caller matching anchors by path never sees the old one.
    """
    status = _run_git(repo, "-c", "core.quotepath=false", "status", "--porcelain", "-z")
    diff = _run_git(repo, "-c", "core.quotepath=false", "diff", "--name-only", "-z", base_ref)
    changed: set[str] = set()
    entries = status.split("\x00")
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        changed.add(entry[3:])
        if entry[0] in {"R", "C"}:
            index += 1
    changed.update(path for path in diff.split("\x00") if path)
    return changed


def current_branch(repo: Path) -> str:
    """Return the checked out branch name of the working tree at ``repo``."""
    return _run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()


def add_worktree(repo: Path, path: Path, branch: str, start: str = "HEAD") -> None:
    """Check ``branch`` out into a new linked worktree at ``path``.

    The branch is created from ``start``, so the main working tree keeps its own
    branch and index untouched.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    _run_git(repo, "worktree", "add", "--quiet", "-b", branch, str(path), start)


def remove_worktree(repo: Path, path: Path) -> None:
    """Remove the linked worktree at ``path``, keeping its branch."""
    _run_git(repo, "worktree", "remove", "--force", str(path))


def list_worktrees(repo: Path) -> list[Path]:
    """Return the paths of every worktree linked to ``repo``, main one included."""
    output = _run_git(repo, "worktree", "list", "--porcelain")
    paths: list[Path] = []
    for line in output.splitlines():
        if line.startswith("worktree "):
            paths.append(Path(line.removeprefix("worktree ")))
    return paths


def ls_files(repo: Path) -> list[str]:
    """Return tracked paths, repository-relative with forward slashes, sorted."""
    output = _run_git(repo, "ls-files", "-z")
    return sorted(entry for entry in output.split("\x00") if entry)


class FileStat(BaseModel):
    """One file touched by a commit, exactly as ``git log --numstat`` reported it."""

    path: str
    added: int
    deleted: int
    binary: bool


class CommitStat(BaseModel):
    """One commit with its per-file line counts, in the order git reported them."""

    commit: str
    author: str
    author_email: str
    committed_at: datetime
    files: list[FileStat] = Field(default_factory=list[FileStat])


_LOG_RECORD_SEPARATOR = "\x1e"
_LOG_FIELD_SEPARATOR = "\x1f"
_LOG_FORMAT = (
    # The record separator opens every record, so a split on it yields one chunk per commit.
    "%x1e%x1f%H%x1f%an%x1f%ae%x1f%cI%x1f%P"
)


def log_numstat(repo: Path, since_days: int) -> list[CommitStat]:
    """Return the commit log with added/deleted lines per file, newest commit first.

    Git's ``--since`` is an approximate expression whose boundary moves with
    the time of day, so the query asks for one extra day and callers filter
    ``committed_at`` exactly in Python. An empty repository returns ``[]``;
    merge commits are skipped and binary files carry ``binary=True`` with zero
    counts.
    """
    if not is_git_repository(repo):
        raise GitError(f"not a git repository: {repo}")
    try:
        _run_git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    except GitError:
        return []
    output = _run_git(
        repo,
        "-c",
        "core.quotepath=false",
        "log",
        "--numstat",
        "--no-renames",
        f"--since={since_days + 1} days ago",
        f"--format={_LOG_FORMAT}",
    )
    commits: list[CommitStat] = []
    for record in output.split(_LOG_RECORD_SEPARATOR):
        lines = record.splitlines()
        fields = lines[0].split(_LOG_FIELD_SEPARATOR) if lines else []
        if len(fields) != 6 or not fields[1]:
            continue
        _, commit_id, author, author_email, committed_at_raw, parents = fields
        if len(parents.split()) > 1:
            continue
        commits.append(
            CommitStat(
                commit=commit_id,
                author=author,
                author_email=author_email,
                committed_at=datetime.fromisoformat(committed_at_raw),
                files=_parse_numstat(lines[1:]),
            )
        )
    return commits


def _parse_numstat(lines: list[str]) -> list[FileStat]:
    files: list[FileStat] = []
    for line in lines:
        if not line.strip():
            continue
        columns = line.split("\t", 2)
        if len(columns) != 3:
            continue
        added_raw, deleted_raw, path = columns
        binary = added_raw == "-" or deleted_raw == "-"
        files.append(
            FileStat(
                path=path,
                added=0 if binary else int(added_raw),
                deleted=0 if binary else int(deleted_raw),
                binary=binary,
            )
        )
    return files
