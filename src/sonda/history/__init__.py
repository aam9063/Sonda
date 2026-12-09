"""Git history signals: churn, co-change and current owners per path.

Pure analysis over :class:`sonda.gitio.CommitStat`; the module never runs git
beyond what :func:`sonda.gitio.log_numstat` provides. Every payload is
deterministic for an explicit reference date: ``window_start`` is derived from
the requested window and no wall-clock timestamp is stored in the output.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

from pydantic import BaseModel

from sonda import gitio

__all__ = [
    "CoChange",
    "HistorySignals",
    "analyze_history",
    "churn",
    "cochange",
    "owners",
]

_FETCH_SLACK_DAYS = 60


class CoChange(BaseModel):
    """Two paths that changed in the same commit, stored with ``a < b``."""

    a: str
    b: str
    count: int


class HistorySignals(BaseModel):
    """Deterministic history analysis of one repository window."""

    churn: dict[str, int]
    cochange: list[CoChange]
    owners: dict[str, list[str]]
    commit_count: int
    window_start: date


def churn(repo: Path, since_days: int = 90) -> dict[str, int]:
    """Added plus deleted lines per tracked path inside the window ending today."""
    window_start = _window_start(since_days)
    commits = _commits_in_window(gitio.log_numstat(repo, since_days), window_start)
    return _churn_from(commits)


def cochange(commits: list[gitio.CommitStat], minimum: int = 2) -> list[CoChange]:
    """Pairs of paths changed in the same commit at least ``minimum`` times.

    The list is sorted by count descending then by paths, so any input
    ordering yields the same output.
    """
    counts: dict[tuple[str, str], int] = {}
    for record in commits:
        paths = sorted({change.path for change in record.files})
        for first, second in combinations(paths, 2):
            counts[(first, second)] = counts.get((first, second), 0) + 1
    pairs = sorted(
        ((a, b, count) for (a, b), count in counts.items() if count >= minimum),
        key=lambda pair: (-pair[2], pair[0], pair[1]),
    )
    return [CoChange(a=a, b=b, count=count) for a, b, count in pairs]


def owners(
    commits: list[gitio.CommitStat],
    recent_days: int = 90,
    reference_date: date | None = None,
) -> dict[str, list[str]]:
    """Authors who touched each path inside the recent window, most frequent first.

    The window ends at ``reference_date``, defaulting to the newest commit in
    ``commits``, so the result does not depend on the wall clock. An author is
    identified by email and displayed by name; ties are broken by email.
    """
    if not commits:
        return {}
    newest = max(record.committed_at for record in commits).date()
    window_end = reference_date if reference_date is not None else newest
    window_start = window_end - timedelta(days=recent_days)
    touches: dict[str, dict[str, int]] = {}
    names: dict[str, str] = {}
    for record in commits:
        if record.committed_at.date() < window_start:
            continue
        names.setdefault(record.author_email, record.author)
        for change in record.files:
            per_author = touches.setdefault(change.path, {})
            per_author[record.author_email] = per_author.get(record.author_email, 0) + 1
    return {
        path: [
            names[email]
            for email, _ in sorted(per_author.items(), key=lambda item: (-item[1], item[0]))
        ]
        for path, per_author in sorted(touches.items())
    }


def analyze_history(
    repo: Path,
    since_days: int = 90,
    reference_date: date | None = None,
) -> HistorySignals:
    """Churn, co-change, owners and commit count for the window ending at ``reference_date``.

    ``reference_date`` defaults to today; passing an explicit date pins the
    whole payload, ``window_start`` included. ``window_start`` is the first
    day of the window, derived from the filter, never a stored wall-clock
    value.
    """
    window_start = _window_start(since_days, reference_date)
    commits = _commits_in_window(_fetch_commits(repo, since_days, reference_date), window_start)
    window_end = reference_date if reference_date is not None else date.today()
    return HistorySignals(
        churn=_churn_from(commits),
        cochange=cochange(commits),
        owners=owners(commits, recent_days=since_days, reference_date=window_end),
        commit_count=len(commits),
        window_start=window_start,
    )


def _window_start(since_days: int, reference_date: date | None = None) -> date:
    anchor = reference_date if reference_date is not None else date.today()
    return anchor - timedelta(days=since_days)


def _fetch_commits(
    repo: Path, since_days: int, reference_date: date | None
) -> list[gitio.CommitStat]:
    if reference_date is None:
        return gitio.log_numstat(repo, since_days)
    # Widen the git-side prefilter so it cannot cut into the requested window
    # whatever today's date is; the exact filter below stays authoritative.
    gap = max((date.today() - reference_date).days, 0)
    return gitio.log_numstat(repo, since_days + gap + _FETCH_SLACK_DAYS)


def _commits_in_window(
    commits: list[gitio.CommitStat], window_start: date
) -> list[gitio.CommitStat]:
    return [record for record in commits if record.committed_at.date() >= window_start]


def _churn_from(commits: list[gitio.CommitStat]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for record in commits:
        for change in record.files:
            if change.binary:
                continue
            totals[change.path] = totals.get(change.path, 0) + change.added + change.deleted
    return dict(sorted(totals.items()))
