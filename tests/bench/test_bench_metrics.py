"""``sonda bench`` metrics: entry-point precision, recall, scan time, skipping.

Truth rows follow the ``bench/<name>/truth.yaml`` shape: ``file``, ``statement``
and a ``source`` citation for every row. The tests measure local fixture
repositories only; no network and no real checkout is involved.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from scripts import make_fixture
from sonda import gitio
from sonda.cli.bench import run_bench
from sonda.cli.errors import CliError

MINI_FILES: dict[str, str] = {
    "pyproject.toml": (
        "[project]\n"
        'name = "mini"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.11"\n'
        'dependencies = ["fastapi>=0.115"]\n'
    ),
    "README.md": "# mini\n\nA tiny FastAPI service used by the bench tests.\n",
    "app/__init__.py": "",
    "app/main.py": (
        "from fastapi import FastAPI\n"
        "\n"
        "app = FastAPI()\n"
        "\n"
        "\n"
        '@app.get("/health")\n'
        "def health() -> dict[str, str]:\n"
        '    return {"status": "ok"}\n'
    ),
    "app/utils.py": "def helper() -> int:\n    return 1\n",
}

TRUTH_WITH_ONE_MATCH = """\
entry_points:
  - file: app/main.py
    statement: FastAPI route GET /health
    source: https://bench.invalid/mini/blob/<commit>/app/main.py#L8
  - file: app/absent.py
    statement: FastAPI route GET /absent
    source: https://bench.invalid/mini/blob/<commit>/app/absent.py#L3
  - file: app/main.py
    statement: FastAPI route GET /wrong
    source: https://bench.invalid/mini/blob/<commit>/app/main.py#L9
"""

TRUTH_ROW_WITHOUT_SOURCE = """\
entry_points:
  - file: app/main.py
    statement: FastAPI route GET /health
"""

PAYLOAD_KEYS = {
    "name",
    "head_commit",
    "entry_points_scanned",
    "entry_points_truth",
    "matched",
    "precision",
    "recall",
    "scan_time_seconds",
    "skipped",
}


def build_repo(repo: Path) -> Path:
    repo.mkdir(parents=True, exist_ok=True)
    make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
    for relative, content in MINI_FILES.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    make_fixture.git(repo, "add", "--all")
    make_fixture.git(repo, "commit", "--quiet", "--message", "init", date="2026-01-01")
    return repo


def make_bench(
    tmp_path: Path,
    repos: list[Path],
    truth: dict[str, str],
    *,
    cache_dir: str = "cache",
    populate_cache: bool = True,
    overrides: dict[str, dict[str, str]] | None = None,
) -> Path:
    """Write a bench directory with ``repos.yaml`` and truth files under ``tmp_path``."""
    bench = tmp_path / "bench"
    cache = tmp_path / cache_dir
    cache.mkdir(parents=True, exist_ok=True)
    overrides = overrides or {}
    entries: list[dict[str, str]] = []
    for repo in repos:
        name = repo.name
        entry = {
            "name": name,
            "url": f"https://bench.invalid/{name}.git",
            "commit": gitio.head_commit(repo),
            "license": "MIT",
            "license_evidence": f"https://bench.invalid/{name}/LICENSE",
            "stacks": "python",
            "why": "test fixture",
            "truth": f"bench/{name}/truth.yaml",
        }
        entry.update(overrides.get(name, {}))
        entries.append(entry)
        if populate_cache:
            shutil.copytree(repo, cache / name)
    document = {"repos": entries}
    bench.mkdir(parents=True, exist_ok=True)
    (bench / "repos.yaml").write_text(yaml.safe_dump(document), encoding="utf-8")
    for name, text in truth.items():
        directory = bench / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "truth.yaml").write_text(text, encoding="utf-8", newline="\n")
    return bench / "repos.yaml"


def test_precision_and_recall_count_exact_file_and_statement_matches(tmp_path: Path) -> None:
    repo = build_repo(tmp_path / "repos" / "mini")
    config = make_bench(tmp_path, [repo], {"mini": TRUTH_WITH_ONE_MATCH})

    output = run_bench(config, cache_dir=tmp_path / "cache")

    assert len(output.repos) == 1
    row = output.repos[0]
    assert row.name == "mini"
    assert row.head_commit == gitio.head_commit(repo)
    assert row.entry_points_scanned == 1
    assert row.entry_points_truth == 3
    assert row.matched == 1
    assert row.precision == 1.0
    assert row.recall == pytest.approx(1 / 3)
    assert row.skipped is None


def test_a_repo_without_truth_is_skipped_with_a_reason_and_no_fabricated_ratio(
    tmp_path: Path,
) -> None:
    with_truth = build_repo(tmp_path / "repos" / "mini")
    without_truth = build_repo(tmp_path / "repos" / "uncovered")
    config = make_bench(tmp_path, [with_truth, without_truth], {"mini": TRUTH_WITH_ONE_MATCH})

    output = run_bench(config, cache_dir=tmp_path / "cache")

    rows = {row.name: row for row in output.repos}
    assert rows["mini"].skipped is None
    skipped = rows["uncovered"]
    assert skipped.skipped is not None
    assert "truth" in skipped.skipped
    assert skipped.precision is None
    assert skipped.recall is None
    assert skipped.scan_time_seconds is None
    assert skipped.entry_points_scanned == 0
    assert skipped.entry_points_truth == 0
    assert skipped.matched == 0
    assert skipped.head_commit == gitio.head_commit(without_truth)


def test_scan_time_is_measured_wall_clock_above_zero(tmp_path: Path) -> None:
    repo = build_repo(tmp_path / "repos" / "mini")
    config = make_bench(tmp_path, [repo], {"mini": TRUTH_WITH_ONE_MATCH})

    output = run_bench(config, cache_dir=tmp_path / "cache")

    row = output.repos[0]
    assert row.scan_time_seconds is not None
    assert row.scan_time_seconds > 0.0


def test_run_bench_measures_in_memory_and_writes_no_artifacts(tmp_path: Path) -> None:
    repo = build_repo(tmp_path / "repos" / "mini")
    config = make_bench(tmp_path, [repo], {"mini": TRUTH_WITH_ONE_MATCH})

    run_bench(config, cache_dir=tmp_path / "cache")

    assert not (tmp_path / "cache" / "mini" / ".sonda").exists()


def test_the_json_payload_exposes_one_row_per_repository_with_the_documented_keys(
    tmp_path: Path,
) -> None:
    repo = build_repo(tmp_path / "repos" / "mini")
    config = make_bench(tmp_path, [repo], {"mini": TRUTH_WITH_ONE_MATCH})

    output = run_bench(config, cache_dir=tmp_path / "cache")

    payload = json.loads(output.model_dump_json())
    assert set(payload) == {"repos"}
    assert set(payload["repos"][0]) == PAYLOAD_KEYS


def test_a_truth_row_without_a_source_citation_is_not_truth(tmp_path: Path) -> None:
    repo = build_repo(tmp_path / "repos" / "mini")
    config = make_bench(tmp_path, [repo], {"mini": TRUTH_ROW_WITHOUT_SOURCE})

    with pytest.raises(CliError, match="source"):
        run_bench(config, cache_dir=tmp_path / "cache")


def test_clone_repository_checks_out_the_pinned_commit(tmp_path: Path) -> None:
    origin = build_repo(tmp_path / "origins" / "mini")
    destination = tmp_path / "cache" / "mini"
    commit = gitio.head_commit(origin)

    gitio.clone_repository(origin.as_posix(), destination, commit=commit)

    assert gitio.head_commit(destination) == commit
    assert (destination / "app" / "main.py").is_file()


def test_clone_repository_fails_loudly_on_an_unknown_commit(tmp_path: Path) -> None:
    origin = build_repo(tmp_path / "origins" / "mini")
    destination = tmp_path / "cache" / "mini"

    with pytest.raises(gitio.GitError):
        gitio.clone_repository(origin.as_posix(), destination, commit="0" * 40)


def test_run_bench_with_fetch_measures_the_pinned_checkout(tmp_path: Path) -> None:
    origin = build_repo(tmp_path / "origins" / "mini")
    config = make_bench(
        tmp_path,
        [origin],
        {"mini": TRUTH_WITH_ONE_MATCH},
        cache_dir="fetched",
        populate_cache=False,
        overrides={"mini": {"url": origin.as_posix()}},
    )

    output = run_bench(config, fetch=True, cache_dir=tmp_path / "fetched")

    row = output.repos[0]
    assert row.skipped is None
    assert row.head_commit == gitio.head_commit(origin)
    assert row.entry_points_scanned == 1
    assert (tmp_path / "fetched" / "mini" / "app" / "main.py").is_file()


def test_run_bench_with_fetch_fails_loudly_on_a_commit_that_does_not_exist(
    tmp_path: Path,
) -> None:
    origin = build_repo(tmp_path / "origins" / "mini")
    config = make_bench(
        tmp_path,
        [origin],
        {"mini": TRUTH_WITH_ONE_MATCH},
        cache_dir="fetched",
        populate_cache=False,
        overrides={"mini": {"url": origin.as_posix(), "commit": "0" * 40}},
    )

    with pytest.raises(CliError):
        run_bench(config, fetch=True, cache_dir=tmp_path / "fetched")


def test_run_bench_without_fetch_refuses_a_missing_cached_checkout(tmp_path: Path) -> None:
    repo = build_repo(tmp_path / "repos" / "mini")
    config = make_bench(
        tmp_path,
        [repo],
        {"mini": TRUTH_WITH_ONE_MATCH},
        cache_dir="fetched",
        populate_cache=False,
    )

    with pytest.raises(CliError, match="--fetch"):
        run_bench(config, cache_dir=tmp_path / "fetched")


def test_run_bench_without_fetch_refuses_a_cached_checkout_at_the_wrong_commit(
    tmp_path: Path,
) -> None:
    repo = build_repo(tmp_path / "repos" / "mini")
    config = make_bench(tmp_path, [repo], {"mini": TRUTH_WITH_ONE_MATCH})
    drifted = tmp_path / "cache" / "mini"
    make_fixture.git(drifted, "commit", "--quiet", "--allow-empty", "--message", "drift")

    with pytest.raises(CliError, match="--fetch"):
        run_bench(config, cache_dir=tmp_path / "cache")
