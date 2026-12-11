"""Behavior of the mission sandbox: worktree isolation (I-4) and command bounds (I-5)."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from tests import support_repos

from scripts import make_fixture
from sonda.ledger import Ledger
from sonda.sandbox import (
    TIMEOUT_EXIT_CODE,
    AllowedCommand,
    Sandbox,
    SandboxError,
    SandboxViolationError,
    derive_allowlist,
)
from sonda.scan import StackDetection, detect_stack


def _sandbox(repo: Path, tmp_path: Path) -> Sandbox:
    return Sandbox(repo, ledger=Ledger(tmp_path / "ledger.sqlite"))


def _branch_of(path: Path) -> str:
    return make_fixture.git(path, "rev-parse", "--abbrev-ref", "HEAD").strip()


def _runs(tmp_path: Path) -> list[str]:
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        return [run.id for run in ledger.list_runs()]


def test_worktree_lives_on_its_own_sonda_branch(sandbox_repo: Path, tmp_path: Path) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)

    worktree = sandbox.create(mission_id="m1", slug="add-user-phone")

    assert sandbox.branch == "sonda/add-user-phone"
    assert worktree.is_dir()
    assert _branch_of(worktree) == "sonda/add-user-phone"


def test_creating_a_worktree_leaves_the_main_tree_on_its_branch(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)

    sandbox.create(mission_id="m1", slug="add-user-phone")

    assert _branch_of(sandbox_repo) == "main"
    assert sandbox_repo.joinpath(".sonda").is_dir()


def test_writes_inside_the_worktree_never_reach_the_main_tree(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)
    worktree = sandbox.create(mission_id="m1", slug="add-user-phone")

    (worktree / "src" / "pkg" / "added.py").write_text("VALUE = 2\n", encoding="utf-8")

    assert not (sandbox_repo / "src" / "pkg" / "added.py").exists()


def test_remove_deletes_the_worktree_and_keeps_the_branch(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)
    worktree = sandbox.create(mission_id="m1", slug="add-user-phone")

    sandbox.remove()

    assert not worktree.exists()
    assert "sonda/add-user-phone" in make_fixture.git(
        sandbox_repo, "branch", "--list", "sonda/add-user-phone"
    )


def test_allowlist_is_derived_from_the_detected_python_stack(sandbox_repo: Path) -> None:
    allowlist = derive_allowlist(detect_stack(sandbox_repo))

    assert ("pytest",) in {command.argv for command in allowlist}


def test_allowlist_offers_the_typescript_test_command(tmp_path: Path) -> None:
    repo = tmp_path / "ts"
    repo.mkdir()
    (repo / "package.json").write_text('{"devDependencies": {"typescript": "5.0.0"}}\n')
    (repo / "ui").mkdir()
    (repo / "ui" / "package.json").write_text('{"scripts": {"test": "vitest"}}\n')

    allowlist = derive_allowlist(detect_stack(repo))

    assert (
        "pnpm",
        "-C",
        "ui",
        "--config.verify-deps-before-run=false",
        "test",
    ) in {command.argv for command in allowlist}


@pytest.mark.parametrize(
    ("detection", "expected_argv"),
    [
        (
            StackDetection(python=False, typescript=True, angular=True, manifests=["package.json"]),
            ("pnpm", "--config.verify-deps-before-run=false", "test"),
        ),
        (
            StackDetection(
                python=False, typescript=True, angular=True, manifests=["web/package.json"]
            ),
            ("pnpm", "-C", "web", "--config.verify-deps-before-run=false", "test"),
        ),
        (
            StackDetection(
                python=False,
                typescript=True,
                angular=True,
                angular_workspace=True,
                manifests=["web/package.json"],
            ),
            (
                "pnpm",
                "-C",
                "web",
                "--config.verify-deps-before-run=false",
                "exec",
                "ng",
                "test",
                "--watch=false",
            ),
        ),
    ],
)
def test_every_pnpm_derived_command_carries_the_no_install_lever(
    detection: StackDetection, expected_argv: tuple[str, ...]
) -> None:
    """A pnpm script run must never install or fetch from a foreign worktree.

    pnpm's pre-run dependency check installs missing packages before a script,
    writing ``node_modules`` and reaching the network (I-4, I-5). The derived
    command disables that check, so the run is the declared command alone.
    """

    assert expected_argv in {command.argv for command in derive_allowlist(detection)}


def test_the_fixture_derived_test_command_runs_without_installing(tmp_path: Path) -> None:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    sandbox = _sandbox(repo, tmp_path)
    worktree = sandbox.create(mission_id="m1", slug="fixture-no-install")
    commands = {command.key: command for command in derive_allowlist(detect_stack(worktree))}

    run = sandbox.run(commands["pnpm-test"].argv)

    assert run.exit_code == 0
    assert list(worktree.rglob("node_modules")) == []
    assert list(worktree.rglob("pnpm-lock.yaml")) == []
    assert list(repo.rglob("node_modules")) == []
    assert list(repo.rglob("pnpm-lock.yaml")) == []
    assert _runs(tmp_path) == [run.id]


def test_a_missing_dependency_fails_legibly_instead_of_fetching(tmp_path: Path) -> None:
    """A run whose package is absent fails and installs nothing.

    The module error itself goes to stderr, which a `Run` does not record, so
    the recorded excerpt is asserted at the level the sandbox can show: the
    failed lifecycle marker of the declared `test` script.
    """
    package = json.dumps(
        {
            "name": "needs-install",
            "version": "0.1.0",
            "dependencies": {"ms": "^2.1.3"},
            "scripts": {"test": "node -e \"require('ms'); console.log('deps present')\""},
        },
        indent=2,
    )
    repo = support_repos.build_repo(tmp_path / "needs-install", {"web/package.json": package})
    sandbox = _sandbox(repo, tmp_path)
    worktree = sandbox.create(mission_id="m1", slug="no-install")
    commands = {command.key: command for command in derive_allowlist(detect_stack(worktree))}

    run = sandbox.run(commands["pnpm-test"].argv)

    assert run.exit_code != 0
    assert list(worktree.rglob("node_modules")) == []
    assert "ELIFECYCLE" in run.stdout_excerpt
    assert _runs(tmp_path) == [run.id]


@pytest.mark.parametrize(
    "argv",
    [("git", "push"), ("git", "merge", "main"), ("rm", "-rf", "/"), ("sh", "-c", "echo hi")],
)
def test_commands_outside_the_allowlist_are_refused_and_never_run(
    sandbox_repo: Path, tmp_path: Path, argv: tuple[str, ...]
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)
    sandbox.create(mission_id="m1", slug="add-user-phone")

    with pytest.raises(SandboxViolationError):
        sandbox.run(argv)

    assert _runs(tmp_path) == []


def test_no_allowlist_entry_can_push_or_merge(sandbox_repo: Path) -> None:
    for command in derive_allowlist(detect_stack(sandbox_repo)):
        assert command.argv[:2] != ("git", "push")
        assert command.argv[:2] != ("git", "merge")


def test_an_allowed_command_is_recorded_as_a_run(sandbox_repo: Path, tmp_path: Path) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)
    worktree = sandbox.create(mission_id="m1", slug="add-user-phone")

    run = sandbox.run(("pytest",))

    assert run.exit_code == 0
    assert run.argv == ["pytest"]
    assert Path(run.cwd) == worktree
    assert run.duration_ms >= 0
    assert _runs(tmp_path) == [run.id]


def test_a_failing_command_is_recorded_and_marked_by_its_exit_code(
    failing_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(failing_repo, tmp_path)
    sandbox.create(mission_id="m1", slug="add-user-phone")

    run = sandbox.run(("pytest",))

    assert run.exit_code != 0
    assert _runs(tmp_path) == [run.id]


def test_a_command_that_outlives_the_timeout_is_killed_and_recorded(
    slow_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(slow_repo, tmp_path)
    sandbox.create(mission_id="m1", slug="add-user-phone")

    run = sandbox.run(("pytest",), timeout_s=0.5)

    assert run.exit_code == TIMEOUT_EXIT_CODE
    assert run.duration_ms < 30_000
    assert _runs(tmp_path) == [run.id]


def test_run_before_create_is_refused(sandbox_repo: Path, tmp_path: Path) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)

    with pytest.raises(SandboxViolationError):
        sandbox.run(("pytest",))


def test_the_recorded_excerpt_never_carries_a_secret(leaky_repo: Path, tmp_path: Path) -> None:
    sandbox = _sandbox(leaky_repo, tmp_path)
    sandbox.create(mission_id="m1", slug="add-user-phone")

    run = sandbox.run(("pytest",))

    assert "ghp_0123456789abcdefghijklmnopqrstuvwxyz" not in run.stdout_excerpt
    assert "[redacted:github-token]" in run.stdout_excerpt


def test_the_stored_excerpt_is_redacted_in_the_ledger(leaky_repo: Path, tmp_path: Path) -> None:
    sandbox = _sandbox(leaky_repo, tmp_path)
    sandbox.create(mission_id="m1", slug="add-user-phone")
    sandbox.run(("pytest",))

    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        stored = ledger.list_runs()

    assert len(stored) == 1
    assert "ghp_0123456789abcdefghijklmnopqrstuvwxyz" not in stored[0].stdout_excerpt


def test_create_refuses_a_mission_id_that_leaves_the_repo(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)

    with pytest.raises(SandboxViolationError):
        sandbox.create(mission_id="../../../escape", slug="add-user-phone")


def test_create_refuses_an_absolute_mission_id(sandbox_repo: Path, tmp_path: Path) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)

    with pytest.raises(SandboxViolationError):
        sandbox.create(mission_id=str(tmp_path / "escape"), slug="add-user-phone")


def test_create_refuses_a_slug_that_is_not_a_branch_name(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)

    with pytest.raises(SandboxViolationError):
        sandbox.create(mission_id="m1", slug="--force")


def test_create_refuses_a_worktree_path_redirected_by_a_symlink(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    (sandbox_repo / ".sonda").mkdir()
    try:
        (sandbox_repo / ".sonda" / "missions").symlink_to(tmp_path, target_is_directory=True)
    except OSError:  # pragma: no cover - needs a privilege this platform may not grant
        pytest.skip("symlinks are not permitted here")
    sandbox = _sandbox(sandbox_repo, tmp_path)

    with pytest.raises(SandboxViolationError):
        sandbox.create(mission_id="m-1", slug="add-user-phone")


def test_the_created_worktree_stays_inside_the_repo(sandbox_repo: Path, tmp_path: Path) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)

    worktree = sandbox.create(mission_id="m-1", slug="add-user-phone")

    assert worktree.resolve().is_relative_to(sandbox_repo.resolve())


def test_a_run_leaves_no_bytecode_that_could_mask_a_later_edit(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)
    worktree = sandbox.create(mission_id="m1", slug="add-user-phone")

    sandbox.run(("pytest",))

    assert list(worktree.rglob("__pycache__")) == []
    assert list(worktree.rglob("*.pyc")) == []


def test_a_second_run_sees_an_edit_made_in_the_same_second(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    sandbox = _sandbox(sandbox_repo, tmp_path)
    worktree = sandbox.create(mission_id="m1", slug="add-user-phone")
    (worktree / "tests" / "test_value.py").write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "\n"
        "from pkg import VALUE  # noqa: E402\n"
        "\n"
        "\n"
        "def test_value() -> None:\n"
        "    assert VALUE == 1\n",
        encoding="utf-8",
        newline="\n",
    )
    assert sandbox.run(("pytest",)).exit_code == 0

    (worktree / "src" / "pkg" / "__init__.py").write_text("VALUE = 2\n", encoding="utf-8")

    assert sandbox.run(("pytest",)).exit_code != 0


def test_adopt_takes_over_an_existing_worktree(sandbox_repo: Path, tmp_path: Path) -> None:
    created = _sandbox(sandbox_repo, tmp_path)
    worktree = created.create(mission_id="m1", slug="add-user-phone")
    reloaded = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"))

    reloaded.adopt(worktree, "sonda/add-user-phone")

    assert reloaded.worktree == worktree.resolve()
    assert reloaded.run(("pytest",)).cwd == str(worktree.resolve())


@pytest.mark.parametrize(
    ("relative", "branch"),
    [("outside", "sonda/x"), ("m1/worktree", "feature/x")],
)
def test_adopt_refuses_a_worktree_or_branch_it_does_not_own(
    sandbox_repo: Path, tmp_path: Path, relative: str, branch: str
) -> None:
    created = _sandbox(sandbox_repo, tmp_path)
    created.create(mission_id="m1", slug="add-user-phone")
    reloaded = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"))
    target = sandbox_repo / relative if relative == "outside" else created.worktree

    with pytest.raises(SandboxViolationError):
        reloaded.adopt(target, branch)


def test_adopt_refuses_a_directory_that_is_not_a_linked_worktree(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    plain = sandbox_repo / ".sonda" / "missions" / "m9"
    plain.mkdir(parents=True)
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"))

    with pytest.raises(SandboxViolationError):
        sandbox.adopt(plain, "sonda/plain-dir")


def _shim(directory: Path, name: str) -> None:
    """Write an executable ``name`` into ``directory`` that exits 0."""
    if os.name == "nt":
        (directory / f"{name}.cmd").write_text("@exit /b 0\r\n", encoding="utf-8")
        return
    script = directory / name
    script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    script.chmod(0o755)


def _shim_printing_stderr(directory: Path, name: str, line: str, *, exit_code: int = 1) -> None:
    """Write an executable ``name`` into ``directory`` that prints ``line`` on stderr."""
    if os.name == "nt":
        (directory / f"{name}.cmd").write_text(
            f"@echo {line}>&2\r\n@exit /b {exit_code}\r\n",
            encoding="utf-8",
        )
        return
    script = directory / name
    script.write_text(f'#!/bin/sh\necho "{line}" >&2\nexit {exit_code}\n', encoding="utf-8")
    script.chmod(0o755)


def test_a_command_found_on_path_runs(
    sandbox_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shims = tmp_path / "shims"
    shims.mkdir()
    _shim(shims, "sonda-probe")
    monkeypatch.setenv("PATH", f"{shims}{os.pathsep}{os.environ['PATH']}")
    command = AllowedCommand(key="probe", argv=("sonda-probe",), reason="a probe outside the repo")
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"), allowlist=[command])
    sandbox.create(mission_id="m1", slug="path-resolution")

    assert sandbox.run(("sonda-probe",)).exit_code == 0


def test_a_command_missing_from_path_reports_its_own_name(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    command = AllowedCommand(key="ghost", argv=("sonda-ghost",), reason="a probe outside the repo")
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"), allowlist=[command])
    sandbox.create(mission_id="m1", slug="ghost-command")

    with pytest.raises(SandboxError) as raised:
        sandbox.run(("sonda-ghost",))

    assert "sonda-ghost" in str(raised.value)


def test_a_repository_cannot_shadow_an_allowlisted_command(
    sandbox_repo: Path, tmp_path: Path
) -> None:
    command = AllowedCommand(key="ghost", argv=("sonda-shadowed",), reason="a command off PATH")
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"), allowlist=[command])
    worktree = sandbox.create(mission_id="m1", slug="shadowed-command")
    # CreateProcess appends .exe when the name carries no extension and searches
    # the current directory, which is the scanned repository's worktree, so a
    # real executable planted there is what the hole needs.
    planted = worktree / ("sonda-shadowed.exe" if os.name == "nt" else "sonda-shadowed")
    shutil.copy2(sys.executable, planted)
    if os.name != "nt":
        planted.chmod(0o755)

    with pytest.raises(SandboxError) as raised:
        sandbox.run(("sonda-shadowed",))

    assert "sonda-shadowed" in str(raised.value)
    with Ledger(tmp_path / "ledger.sqlite") as ledger:
        assert ledger.list_runs() == []


def test_a_command_that_prints_only_to_stderr_records_its_excerpt(
    sandbox_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure that never touches stdout still carries what it said."""
    shims = tmp_path / "shims"
    shims.mkdir()
    _shim_printing_stderr(shims, "sonda-stderr-probe", "cache directory is missing")
    monkeypatch.setenv("PATH", f"{shims}{os.pathsep}{os.environ['PATH']}")
    command = AllowedCommand(
        key="stderr-probe",
        argv=("sonda-stderr-probe",),
        reason="a probe that fails only on stderr",
    )
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"), allowlist=[command])
    sandbox.create(mission_id="m1", slug="stderr-probe")

    run = sandbox.run(("sonda-stderr-probe",))

    assert run.exit_code == 1
    assert run.stdout_excerpt == ""
    assert "cache directory is missing" in run.stderr_excerpt


def test_a_secret_printed_to_stderr_is_redacted_in_its_excerpt(
    sandbox_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing a command prints on stderr reaches the ledger raw (I-7)."""
    shims = tmp_path / "shims"
    shims.mkdir()
    _shim_printing_stderr(
        shims, "sonda-leaky-probe", "token ghp_0123456789abcdefghijklmnopqrstuvwxyz"
    )
    monkeypatch.setenv("PATH", f"{shims}{os.pathsep}{os.environ['PATH']}")
    command = AllowedCommand(
        key="leaky-probe",
        argv=("sonda-leaky-probe",),
        reason="a probe that prints a credential on stderr",
    )
    sandbox = Sandbox(sandbox_repo, ledger=Ledger(tmp_path / "ledger.sqlite"), allowlist=[command])
    sandbox.create(mission_id="m1", slug="leaky-stderr")

    run = sandbox.run(("sonda-leaky-probe",))

    assert "ghp_0123456789abcdefghijklmnopqrstuvwxyz" not in run.stderr_excerpt
    assert "[redacted:github-token]" in run.stderr_excerpt


def test_an_angular_dependency_alone_does_not_get_the_cli_command() -> None:
    """Depending on Angular is not owning an Angular CLI workspace.

    A manifest that lists `@angular/*` but ships no `angular.json` has no `ng`
    to run, so the derived command is the test script the manifest declares.
    """
    dependency_only = StackDetection(
        python=False, typescript=True, angular=True, manifests=["web/package.json"]
    )
    workspace = StackDetection(
        python=False,
        typescript=True,
        angular=True,
        angular_workspace=True,
        manifests=["web/package.json"],
    )

    dependency_keys = list(command.key for command in derive_allowlist(dependency_only))
    workspace_keys = list(command.key for command in derive_allowlist(workspace))

    assert dependency_keys == ["pnpm-test"]
    assert workspace_keys == ["ng-test"]
