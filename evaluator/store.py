"""SQLite storage for graded runs."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .models import CriterionScore, GradeResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id               INTEGER PRIMARY KEY,
    task_id          TEXT NOT NULL,
    agent            TEXT NOT NULL,
    task_fingerprint TEXT NOT NULL,
    graded_at        TEXT NOT NULL,
    resolved         INTEGER NOT NULL CHECK (resolved IN (0, 1)),
    score            REAL NOT NULL CHECK (score BETWEEN 0 AND 100),
    available        REAL NOT NULL CHECK (available BETWEEN 0 AND 100),
    reviewer         TEXT,
    review_notes     TEXT NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS runs_by_task_agent ON runs (task_id, agent, id);

CREATE TABLE IF NOT EXISTS criterion_scores (
    run_id    INTEGER NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    criterion TEXT NOT NULL,
    name      TEXT NOT NULL,
    weight    REAL NOT NULL CHECK (weight > 0),
    fraction  REAL CHECK (fraction BETWEEN 0 AND 1),
    evidence  TEXT NOT NULL CHECK (json_valid(evidence)),
    PRIMARY KEY (run_id, criterion)
) STRICT, WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS test_outcomes (
    run_id  INTEGER NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    test    TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('passed', 'failed', 'missing')),
    PRIMARY KEY (run_id, test)
) STRICT, WITHOUT ROWID;
"""


class ResultStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:  # one transaction: a run is stored completely or not at all
                yield db
        finally:
            db.close()

    def save(self, result: GradeResult) -> int:
        with self._connect() as db:
            run_id = db.execute(
                "INSERT INTO runs (task_id, agent, task_fingerprint, graded_at, resolved, score,"
                " available, reviewer, review_notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    result.task_id,
                    result.agent,
                    result.task_fingerprint,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    int(result.resolved),
                    result.score,
                    result.available,
                    result.reviewer,
                    result.review_notes,
                ),
            ).lastrowid
            db.executemany(
                "INSERT INTO criterion_scores VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (run_id, i, c.id, c.name, c.weight, c.fraction, json.dumps(c.evidence))
                    for i, c in enumerate(result.criteria)
                ],
            )
            db.executemany(
                "INSERT INTO test_outcomes VALUES (?, ?, ?)",
                [(run_id, test, outcome) for test, outcome in result.tests.items()],
            )
        return run_id

    def latest(self) -> list[GradeResult]:
        """The most recent grade of each (task, agent) pair."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM runs WHERE id IN (SELECT max(id) FROM runs GROUP BY task_id, agent)"
                " ORDER BY task_id, agent"
            ).fetchall()
            return [self._load(db, row) for row in rows]

    @staticmethod
    def _load(db: sqlite3.Connection, row: sqlite3.Row) -> GradeResult:
        criteria = db.execute(
            "SELECT * FROM criterion_scores WHERE run_id = ? ORDER BY position", (row["id"],)
        )
        tests = db.execute(
            "SELECT test, outcome FROM test_outcomes WHERE run_id = ? ORDER BY test", (row["id"],)
        )
        return GradeResult(
            task_id=row["task_id"],
            agent=row["agent"],
            task_fingerprint=row["task_fingerprint"],
            resolved=bool(row["resolved"]),
            criteria=[
                CriterionScore(
                    id=c["criterion"],
                    name=c["name"],
                    weight=c["weight"],
                    fraction=c["fraction"],
                    evidence=json.loads(c["evidence"]),
                )
                for c in criteria
            ],
            tests={t["test"]: t["outcome"] for t in tests},
            reviewer=row["reviewer"],
            review_notes=row["review_notes"],
        )
