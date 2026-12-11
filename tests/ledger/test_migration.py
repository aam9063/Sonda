"""The ledger opens evidence written by its previous schema, by migrating once.

A ledger without the ``stderr_excerpt`` column must still open and read: old
evidence keeps its value, and the missing excerpt reads as empty. The column
is added in place, once, and a ledger that already has it opens untouched.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from sonda.ledger import Ledger
from sonda.models import Run

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

_OLD_RUNS_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    argv TEXT NOT NULL,
    cwd TEXT NOT NULL,
    exit_code INTEGER NOT NULL,
    stdout_sha256 TEXT NOT NULL,
    stdout_excerpt TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    started_at TEXT NOT NULL
);
"""


def _old_run_row(run_id: str, stdout_excerpt: str) -> tuple[object, ...]:
    return (
        run_id,
        '["pytest", "-q"]',
        "/repo",
        0,
        sha256(stdout_excerpt.encode("utf-8")).hexdigest(),
        stdout_excerpt,
        120,
        NOW.isoformat(),
    )


def _write_old_ledger(path: Path, rows: list[tuple[object, ...]]) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(_OLD_RUNS_SCHEMA)
        conn.executemany(
            "INSERT INTO runs (id, argv, cwd, exit_code, stdout_sha256, "
            "stdout_excerpt, duration_ms, started_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
    finally:
        conn.close()


def test_a_ledger_without_the_stderr_column_still_opens_and_reads(tmp_path: Path) -> None:
    path = tmp_path / "ledger.sqlite3"
    _write_old_ledger(path, [_old_run_row("run-1", "3 passed in 0.12s")])

    with Ledger(path) as ledger:
        stored = ledger.list_runs()

    assert len(stored) == 1
    assert stored[0].id == "run-1"
    assert stored[0].stdout_excerpt == "3 passed in 0.12s"
    assert stored[0].stderr_excerpt == ""


def test_the_migrated_ledger_accepts_runs_with_stderr(tmp_path: Path) -> None:
    path = tmp_path / "ledger.sqlite3"
    _write_old_ledger(path, [_old_run_row("run-1", "3 passed in 0.12s")])
    newer = Run(
        id="run-2",
        argv=["pnpm", "test"],
        cwd="/repo",
        exit_code=1,
        stdout_sha256=sha256(b"").hexdigest(),
        stdout_excerpt="",
        stderr_excerpt="cache directory is missing",
        duration_ms=30,
        started_at=NOW,
    )

    with Ledger(path) as ledger:
        ledger.add_run(newer)
        stored = ledger.list_runs()

    assert [run.id for run in stored] == ["run-1", "run-2"]
    assert stored[1].stderr_excerpt == "cache directory is missing"


def test_a_run_payload_without_the_stderr_field_still_deserializes(
    make_run: Callable[..., Run],
) -> None:
    payload = make_run().model_dump()
    payload.pop("stderr_excerpt", None)

    loaded = Run.model_validate(payload)

    assert loaded.stderr_excerpt == ""
