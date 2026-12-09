"""The history entry point: a deterministic, JSON-serializable analysis payload."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

from sonda.history import CoChange, analyze_history

DaysAgo = Callable[[int], date]
NewRepo = Callable[..., Path]
CommitFiles = Callable[..., str]


def test_analyze_history_is_deterministic_and_records_the_window(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(repo, "ancient", days_ago(200), {"src/old.py": "o\n"})
    commit_files(repo, "recent", days_ago(10), {"src/new.py": "n\nx\n"})
    reference = days_ago(0)

    first = analyze_history(repo, since_days=90, reference_date=reference)
    second = analyze_history(repo, since_days=90, reference_date=reference)

    assert first == second
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.window_start == reference - timedelta(days=90)
    assert first.commit_count == 1
    assert first.churn == {"src/new.py": 2}
    assert first.owners == {"src/new.py": ["Fixture Shop"]}
    assert first.cochange == []


def test_analyze_history_defaults_the_reference_to_today(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(repo, "only", days_ago(10), {"src/new.py": "n\n"})

    result = analyze_history(repo, since_days=90)

    assert result.window_start == date.today() - timedelta(days=90)
    assert result.commit_count == 1


def test_analyze_history_collects_cochange_across_commits(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(repo, "first", days_ago(20), {"src/a.py": "a\n", "src/b.py": "b\n"})
    commit_files(repo, "second", days_ago(10), {"src/a.py": "a2\n", "src/b.py": "b2\n"})

    result = analyze_history(repo, since_days=90, reference_date=days_ago(0))

    assert result.cochange == [CoChange(a="src/a.py", b="src/b.py", count=2)]
    assert result.commit_count == 2
    assert result.churn == {"src/a.py": 3, "src/b.py": 3}


def test_analyze_history_payload_is_json_serializable(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(repo, "only", days_ago(10), {"src/new.py": "n\n"})

    payload = analyze_history(repo, since_days=90, reference_date=days_ago(0)).model_dump(
        mode="json"
    )

    assert set(payload) == {"churn", "cochange", "owners", "commit_count", "window_start"}
    assert isinstance(payload["window_start"], str)
