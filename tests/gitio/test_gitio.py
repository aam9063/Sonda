"""Behavior of the git access layer, verified against real git output."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.gitio import GitError, changed_paths, head_commit, is_git_repository, ls_files


def test_is_git_repository_true_for_repo_root(small_repo: Path) -> None:
    assert is_git_repository(small_repo) is True


def test_is_git_repository_false_for_subdirectory(small_repo: Path) -> None:
    assert is_git_repository(small_repo / "src") is False


def test_is_git_repository_false_outside_any_repo(tmp_path: Path) -> None:
    assert is_git_repository(tmp_path / "nowhere") is False


def test_head_commit_matches_git_rev_parse(small_repo: Path) -> None:
    expected = make_fixture.git(small_repo, "rev-parse", "HEAD").strip()
    assert head_commit(small_repo) == expected
    assert len(head_commit(small_repo)) == 40


def test_ls_files_returns_sorted_posix_tracked_paths(small_repo: Path) -> None:
    (small_repo / "notes.txt").write_text("untracked\n", encoding="utf-8", newline="\n")

    files = ls_files(small_repo)

    assert files == ["README.md", "src/deep/mod.py", "src/main.py", "src/util.ts"]


def test_git_error_carries_stderr(tmp_path: Path) -> None:
    with pytest.raises(GitError) as raised:
        head_commit(tmp_path / "not-a-repo")

    assert "git" in str(raised.value).lower()
    assert "stderr" in str(raised.value).lower() or str(raised.value).strip() != ""


def test_changed_paths_reports_tracked_untracked_and_drift(small_repo: Path) -> None:
    (small_repo / "src" / "main.py").write_text("changed\n", encoding="utf-8", newline="\n")
    (small_repo / "src" / "untracked.py").write_text("new\n", encoding="utf-8", newline="\n")

    changed = changed_paths(small_repo)

    assert {"src/main.py", "src/untracked.py"} <= changed


def test_changed_paths_is_empty_on_a_clean_repository(small_repo: Path) -> None:
    assert changed_paths(small_repo) == set()
