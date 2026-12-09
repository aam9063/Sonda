from __future__ import annotations

from pathlib import Path

from scripts import make_fixture


def test_two_generations_produce_the_same_history() -> None:
    assert make_fixture.check() == 0


def test_generated_repository_contains_the_trap_cases(tmp_path: Path) -> None:
    target = tmp_path / "repo"

    make_fixture.build(target)

    expected = (
        "app/generated/schema.py",
        "app/routes_custom.py",
        "app/services/user_service.py",
        "web/src/app/users.service.ts",
        ".env",
        ".env.example",
    )
    for relative in expected:
        assert (target / relative).is_file(), f"fixture is missing {relative}"


def test_generated_history_matches_the_declared_commits(tmp_path: Path) -> None:
    target = tmp_path / "repo"

    make_fixture.build(target)

    history = make_fixture.history(target)
    assert len(history) == len(make_fixture.COMMITS)
    assert [entry.split(" ", 1)[1] for entry in history] == [
        commit.message for commit in make_fixture.COMMITS
    ]


def test_generation_leaves_no_dirty_working_tree(tmp_path: Path) -> None:
    target = tmp_path / "repo"

    make_fixture.build(target)

    assert make_fixture.git(target, "status", "--porcelain") == ""
