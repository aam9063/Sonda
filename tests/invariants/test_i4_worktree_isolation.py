"""I-4: a mission writes only inside its own worktree and never pushes or merges."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.ledger import Ledger
from sonda.sandbox import Sandbox, SandboxViolationError, derive_allowlist
from sonda.scan import detect_stack


def test_every_write_lands_in_the_worktree_and_never_in_the_main_tree(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"))
    worktree = sandbox.create(mission_id="m-1", slug="add-user-phone")

    (worktree / "changed.txt").write_text("mission work\n", encoding="utf-8")

    assert (worktree / "changed.txt").exists()
    assert not (sandbox_repo / "changed.txt").exists()
    assert make_fixture.git(sandbox_repo, "status", "--porcelain", "-uno").strip() == ""


def test_the_main_tree_keeps_its_branch_and_gains_no_staged_change(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"))

    sandbox.create(mission_id="m-1", slug="add-user-phone")
    (sandbox.worktree / "changed.txt").write_text("mission work\n", encoding="utf-8")

    assert make_fixture.git(sandbox_repo, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert make_fixture.git(sandbox_repo, "diff", "--cached", "--name-only").strip() == ""


def test_no_derived_command_can_rewrite_history_or_the_remote(sandbox_repo: Path) -> None:
    forbidden = {("git", "push"), ("git", "merge"), ("git", "reset"), ("git", "rebase")}

    for command in derive_allowlist(detect_stack(sandbox_repo)):
        assert command.argv[:2] not in forbidden
        assert command.argv[0] not in {"git", "sh", "bash", "rm"}


@pytest.mark.parametrize(
    "argv",
    [("git", "push", "origin", "main"), ("git", "reset", "--hard"), ("bash", "-c", "true")],
)
def test_a_mission_cannot_run_a_history_or_shell_command(
    sandbox_repo: Path, tmp_path: Path, argv: tuple[str, ...]
) -> None:
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"))
    sandbox.create(mission_id="m-1", slug="add-user-phone")

    with pytest.raises(SandboxViolationError):
        sandbox.run(argv)


def test_an_absolute_mission_id_is_refused_at_the_invariant_level(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"))

    with pytest.raises(SandboxViolationError):
        sandbox.create(mission_id=str(tmp_path / "escape"), slug="add-user-phone")

    assert not (tmp_path / "escape").exists()
    assert make_fixture.git(sandbox_repo, "branch", "--list", "sonda/add-user-phone").strip() == ""
