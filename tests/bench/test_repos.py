from __future__ import annotations

import re
from pathlib import Path
from typing import cast

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
REPOS_YAML = REPO_ROOT / "bench" / "repos.yaml"
REQUIRED_KEYS = (
    "name",
    "url",
    "commit",
    "commit_date",
    "license",
    "license_evidence",
    "stacks",
    "why",
    "truth",
)
ALLOWED_LICENSES = {"MIT", "Apache-2.0", "BSD-3-Clause"}
SHA = re.compile(r"^[0-9a-f]{40}$")


def repositories() -> list[dict[str, object]]:
    """Read bench/repos.yaml, narrowing the untyped YAML boundary once."""
    document = cast("dict[str, object]", yaml.safe_load(REPOS_YAML.read_text(encoding="utf-8")))
    entries = cast("list[dict[str, object]]", document["repos"])
    return entries


def each_repository() -> list[dict[str, object]]:
    return repositories()


def stacks_of(repository: dict[str, object]) -> set[str]:
    stacks = cast("list[object]", repository["stacks"])
    return {str(stack) for stack in stacks}


def test_the_bench_declares_both_candidate_repositories() -> None:
    assert len(repositories()) == 2


@pytest.mark.parametrize("repository", each_repository(), ids=lambda repo: str(repo["name"]))
def test_repository_declares_every_required_field(repository: dict[str, object]) -> None:
    missing = [key for key in REQUIRED_KEYS if key not in repository]

    assert missing == []


@pytest.mark.parametrize("repository", each_repository(), ids=lambda repo: str(repo["name"]))
def test_repository_is_pinned_to_a_commit(repository: dict[str, object]) -> None:
    commit = repository["commit"]

    assert isinstance(commit, str)
    assert SHA.match(commit), f"{commit} is not a full commit id"


@pytest.mark.parametrize("repository", each_repository(), ids=lambda repo: str(repo["name"]))
def test_repository_license_is_verified_at_the_pinned_commit(
    repository: dict[str, object],
) -> None:
    license_id = repository["license"]
    evidence = repository["license_evidence"]
    commit = repository["commit"]

    assert isinstance(license_id, str)
    assert license_id in ALLOWED_LICENSES, f"{license_id} is not an accepted license id"
    assert isinstance(evidence, str)
    assert isinstance(commit, str)
    assert evidence.startswith("https://")
    assert commit in evidence, "license evidence must point at the pinned commit"


@pytest.mark.parametrize("repository", each_repository(), ids=lambda repo: str(repo["name"]))
def test_ground_truth_lives_under_the_bench_directory(
    repository: dict[str, object],
) -> None:
    truth = repository["truth"]
    name = repository["name"]

    assert isinstance(truth, str)
    assert isinstance(name, str)
    assert truth == f"bench/{name}/truth.yaml"


@pytest.mark.parametrize("repository", each_repository(), ids=lambda repo: str(repo["name"]))
def test_repository_declares_the_stacks_it_covers(repository: dict[str, object]) -> None:
    stacks = cast("list[object]", repository["stacks"])

    assert stacks
    assert stacks_of(repository) <= {"python", "typescript"}


def test_the_two_repositories_cover_python_and_typescript() -> None:
    covered = {stack for repo in repositories() for stack in stacks_of(repo)}

    assert covered == {"python", "typescript"}
