"""SQLite evidence ledger enforcing the write-time invariants I-1, I-2 and I-8.

The ledger is append-only storage plus write-time enforcement: it never
recomputes evidence. `sonda.verify` owns re-hashing anchors at HEAD (I-3) and
records the outcome through `Ledger.set_freshness`, which accepts only
`fresh`, `stale` and `missing`.

A coverage limit (I-8) records that a search found nothing. It lives in its
own table and is not a claim: it documents the boundary of a search and is
never evidence of absence.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Self

from pydantic import ValidationError

from sonda.models import Anchor, Claim, CoverageLimit, Run

__all__ = ["Ledger", "LedgerViolationError", "reject_absence_statement"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    argv TEXT NOT NULL,
    cwd TEXT NOT NULL,
    exit_code INTEGER NOT NULL,
    stdout_sha256 TEXT NOT NULL,
    stdout_excerpt TEXT NOT NULL,
    stderr_excerpt TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL,
    started_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    statement TEXT NOT NULL,
    tag TEXT NOT NULL,
    basis TEXT NOT NULL,
    freshness TEXT NOT NULL,
    created_at TEXT NOT NULL,
    verified_at TEXT
);
CREATE TABLE IF NOT EXISTS anchors (
    anchor_id INTEGER PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    content_sha256 TEXT NOT NULL,
    commit_sha TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claim_runs (
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES runs(id),
    PRIMARY KEY (claim_id, run_id)
);
CREATE TABLE IF NOT EXISTS coverage_limits (
    limit_id INTEGER PRIMARY KEY,
    scope TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

_BASIS_PREFIXES: tuple[str, ...] = ("rule:", "command:", "llm:")
_FRESHNESS_VALUES: frozenset[str] = frozenset({"fresh", "stale", "missing"})
_ABSENCE_MARKERS: tuple[str, ...] = (
    "absence of",
    "no match",
    "no matches",
    "not found",
    "nothing found",
)


class LedgerViolationError(ValueError):
    """Raised when a write would break an evidence invariant (I-1, I-2, I-8)."""


def _looks_like_absence(statement: str) -> bool:
    lowered = statement.lower()
    return lowered.startswith("no ") or any(marker in lowered for marker in _ABSENCE_MARKERS)


def reject_absence_statement(statement: str) -> None:
    """Reject a statement that reports an empty search as if it were evidence (I-8)."""
    if _looks_like_absence(statement):
        message = (
            f"note claim reports absence: {statement!r} looks like an empty search (I-8); "
            "record a coverage limit instead"
        )
        raise LedgerViolationError(message)


class Ledger:
    """SQLite evidence ledger. Use it as a context manager; the schema is created on open."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._conn: sqlite3.Connection | None = None

    def __enter__(self) -> Self:
        self._connection()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def add_run(self, run: Run) -> None:
        conn = self._connection()
        try:
            conn.execute(
                "INSERT INTO runs (id, argv, cwd, exit_code, stdout_sha256, "
                "stdout_excerpt, stderr_excerpt, duration_ms, started_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run.id,
                    json.dumps(run.argv),
                    run.cwd,
                    run.exit_code,
                    run.stdout_sha256,
                    run.stdout_excerpt,
                    run.stderr_excerpt,
                    run.duration_ms,
                    run.started_at.isoformat(),
                ),
            )
        except sqlite3.IntegrityError as error:
            raise LedgerViolationError(f"run {run.id!r} already exists") from error
        conn.commit()

    def add_claim(self, claim: Claim) -> None:
        if claim.kind == "note":
            reject_absence_statement(claim.statement)
        self._check_basis(claim)
        self._check_evidence(claim)
        conn = self._connection()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO claims (id, kind, statement, tag, basis, freshness, "
                    "created_at, verified_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        claim.id,
                        claim.kind,
                        claim.statement,
                        claim.tag,
                        claim.basis,
                        claim.freshness,
                        claim.created_at.isoformat(),
                        claim.verified_at.isoformat() if claim.verified_at else None,
                    ),
                )
                for anchor in claim.anchors:
                    conn.execute(
                        "INSERT INTO anchors (claim_id, path, start_line, end_line, "
                        "content_sha256, commit_sha) VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            claim.id,
                            anchor.path,
                            anchor.start_line,
                            anchor.end_line,
                            anchor.content_sha256,
                            anchor.commit,
                        ),
                    )
                for run_id in claim.run_ids:
                    conn.execute(
                        "INSERT INTO claim_runs (claim_id, run_id) VALUES (?, ?)",
                        (claim.id, run_id),
                    )
        except sqlite3.IntegrityError as error:
            if "UNIQUE" in str(error) or "PRIMARY KEY" in str(error):
                raise LedgerViolationError(f"claim {claim.id!r} already exists") from error
            message = f"claim {claim.id!r} could not be stored: {error}"
            raise LedgerViolationError(message) from error

    def get_claim(self, claim_id: str) -> Claim | None:
        row = (
            self._connection()
            .execute(
                "SELECT id, kind, statement, tag, basis, freshness, created_at, verified_at "
                "FROM claims WHERE id = ?",
                (claim_id,),
            )
            .fetchone()
        )
        if row is None:
            return None
        anchors = [
            Anchor(path=r[0], start_line=r[1], end_line=r[2], content_sha256=r[3], commit=r[4])
            for r in self._connection().execute(
                "SELECT path, start_line, end_line, content_sha256, commit_sha "
                "FROM anchors WHERE claim_id = ? ORDER BY anchor_id",
                (claim_id,),
            )
        ]
        run_ids = [
            r[0]
            for r in self._connection().execute(
                "SELECT run_id FROM claim_runs WHERE claim_id = ? ORDER BY rowid",
                (claim_id,),
            )
        ]
        record: dict[str, object] = {
            "id": row[0],
            "kind": row[1],
            "statement": row[2],
            "tag": row[3],
            "basis": row[4],
            "freshness": row[5],
            "created_at": row[6],
            "verified_at": row[7],
            "anchors": [anchor.model_dump(mode="json") for anchor in anchors],
            "run_ids": run_ids,
        }
        try:
            claim = Claim.model_validate(record)
            self._check_basis(claim)
            self._check_evidence(claim)
        except (ValidationError, LedgerViolationError) as error:
            message = f"claim {claim_id!r} is corrupt in this ledger: {error}"
            raise LedgerViolationError(message) from error
        return claim

    def list_claims(self) -> list[Claim]:
        claim_ids = [
            r[0]
            for r in self._connection().execute("SELECT id FROM claims ORDER BY created_at, id")
        ]
        claims: list[Claim] = []
        for claim_id in claim_ids:
            claim = self.get_claim(claim_id)
            if claim is not None:
                claims.append(claim)
        return claims

    def list_runs(self) -> list[Run]:
        """Return every recorded command run in insertion order."""
        return [
            Run(
                id=row[0],
                argv=json.loads(row[1]),
                cwd=row[2],
                exit_code=row[3],
                stdout_sha256=row[4],
                stdout_excerpt=row[5],
                stderr_excerpt=row[6],
                duration_ms=row[7],
                started_at=datetime.fromisoformat(row[8]),
            )
            for row in self._connection().execute(
                "SELECT id, argv, cwd, exit_code, stdout_sha256, stdout_excerpt, "
                "stderr_excerpt, duration_ms, started_at FROM runs ORDER BY rowid"
            )
        ]

    def set_freshness(self, claim_id: str, freshness: str) -> None:
        if freshness not in _FRESHNESS_VALUES:
            message = f"invalid freshness {freshness!r}: must be fresh, stale or missing"
            raise LedgerViolationError(message)
        conn = self._connection()
        cursor = conn.execute(
            "UPDATE claims SET freshness = ? WHERE id = ?",
            (freshness, claim_id),
        )
        if cursor.rowcount == 0:
            raise LedgerViolationError(f"unknown claim id {claim_id!r}")
        conn.commit()

    def add_coverage_limit(self, scope: str, reason: str) -> CoverageLimit:
        limit = CoverageLimit(scope=scope, reason=reason, created_at=datetime.now(UTC))
        conn = self._connection()
        conn.execute(
            "INSERT INTO coverage_limits (scope, reason, created_at) VALUES (?, ?, ?)",
            (limit.scope, limit.reason, limit.created_at.isoformat()),
        )
        conn.commit()
        return limit

    def list_coverage_limits(self) -> list[CoverageLimit]:
        return [
            CoverageLimit(scope=r[0], reason=r[1], created_at=datetime.fromisoformat(r[2]))
            for r in self._connection().execute(
                "SELECT scope, reason, created_at FROM coverage_limits ORDER BY limit_id"
            )
        ]

    def export_jsonl(self, path: str | Path) -> None:
        with Path(path).open("w", encoding="utf-8", newline="\n") as stream:
            for claim in self.list_claims():
                record = {"type": "claim", **claim.model_dump(mode="json")}
                stream.write(json.dumps(record, sort_keys=True) + "\n")
            for limit in self.list_coverage_limits():
                record = {"type": "coverage_limit", **limit.model_dump(mode="json")}
                stream.write(json.dumps(record, sort_keys=True) + "\n")

    def _connection(self) -> sqlite3.Connection:
        if self._conn is None:
            conn = sqlite3.connect(self._path)
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript(_SCHEMA)
            self._migrate(conn)
            self._conn = conn
        return self._conn

    def _migrate(self, conn: sqlite3.Connection) -> None:
        """Add columns older ledgers lack, once, as a no-op when they exist."""
        columns = {row[1] for row in conn.execute("PRAGMA table_info(runs)")}
        if "stderr_excerpt" not in columns:
            conn.execute("ALTER TABLE runs ADD COLUMN stderr_excerpt TEXT NOT NULL DEFAULT ''")
            conn.commit()

    def _check_basis(self, claim: Claim) -> None:
        matching = [prefix for prefix in _BASIS_PREFIXES if claim.basis.startswith(prefix)]
        if len(matching) != 1:
            message = (
                f"invalid basis {claim.basis!r}: expected one of rule:<rule_id>, "
                "command:<run_id> or llm:<call_id>"
            )
            raise LedgerViolationError(message)
        prefix = matching[0]
        reference = claim.basis[len(prefix) :]
        if not reference.strip() or reference != reference.strip():
            message = (
                f"invalid basis {claim.basis!r}: {prefix[:-1]} id must not be empty or padded "
                "with whitespace"
            )
            raise LedgerViolationError(message)
        if prefix == "command:" and not self._run_exists(reference):
            message = f"invalid basis {claim.basis!r}: command references unknown run {reference!r}"
            raise LedgerViolationError(message)
        if prefix == "llm:" and claim.tag == "confirmed":
            message = (
                f"invalid basis {claim.basis!r}: confirmed claims cannot have an llm basis (I-1)"
            )
            raise LedgerViolationError(message)

    def _check_evidence(self, claim: Claim) -> None:
        if not claim.anchors and not claim.run_ids:
            message = f"claim {claim.id!r} needs at least one anchor or one run id (I-2)"
            raise LedgerViolationError(message)
        for run_id in claim.run_ids:
            if not self._run_exists(run_id):
                message = f"claim {claim.id!r} references unknown run {run_id!r} (I-2)"
                raise LedgerViolationError(message)

    def _run_exists(self, run_id: str) -> bool:
        row = (
            self._connection()
            .execute(
                "SELECT 1 FROM runs WHERE id = ?",
                (run_id,),
            )
            .fetchone()
        )
        return row is not None
