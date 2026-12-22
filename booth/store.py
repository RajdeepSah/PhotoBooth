"""What the booth remembers across restarts: print jobs, supplies and settings
the driver changes. No photos: those are only ever kept in memory.
"""

from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    number INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    created REAL NOT NULL,
    finished REAL,
    layout TEXT NOT NULL,
    copies INTEGER NOT NULL,
    printed INTEGER NOT NULL DEFAULT 0,
    attempt INTEGER NOT NULL DEFAULT 1,
    state TEXT NOT NULL DEFAULT 'waiting'
) STRICT;
CREATE TABLE IF NOT EXISTS prints (time REAL NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS facts (name TEXT PRIMARY KEY, value REAL NOT NULL) STRICT;
"""


@dataclass(frozen=True)
class Job:
    """One picture to be printed some number of times."""

    id: str
    created: float
    finished: float | None
    layout: str
    copies: int
    printed: int
    attempt: int
    state: str  # waiting, done, cancelled, or lost (its picture went with a power cut)

    @property
    def sheet_name(self) -> str:
        """Names the sheet being printed, so that it can be found again after a crash."""
        return f"{self.id}-{self.printed + 1}-{self.attempt}"


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    # -- jobs ----------------------------------------------------------------

    def add_job(self, layout: str, copies: int) -> Job:
        job_id = secrets.token_hex(4)
        with self._db:
            self._db.execute("INSERT INTO jobs (id, created, layout, copies) VALUES (?, ?, ?, ?)",
                             (job_id, time.time(), layout, copies))
        return self.job(job_id)

    def job(self, job_id: str) -> Job | None:
        jobs = self._jobs("WHERE id = ?", job_id)
        return jobs[0] if jobs else None

    def waiting_jobs(self) -> list[Job]:
        return self._jobs("WHERE state = 'waiting' ORDER BY number")

    def recent_jobs(self, limit: int = 12) -> list[Job]:
        return self._jobs("ORDER BY number DESC LIMIT ?", limit)

    def _jobs(self, where: str, *values: object) -> list[Job]:
        rows = self._db.execute(
            "SELECT id, created, finished, layout, copies, printed, attempt, state "
            f"FROM jobs {where}", values)
        return [Job(**dict(row)) for row in rows]

    def sheet_printed(self, job: Job) -> None:
        """Count a finished sheet: against the job, the supplies and the day's total."""
        now = time.time()
        with self._db:
            self._db.execute(
                "UPDATE jobs SET printed = printed + 1, attempt = 1, "
                "state = CASE WHEN printed + 1 >= copies THEN 'done' ELSE state END, "
                "finished = CASE WHEN printed + 1 >= copies THEN ? ELSE finished END WHERE id = ?",
                (now, job.id))
            self._db.execute("INSERT INTO prints (time) VALUES (?)", (now,))
            self._use_sheet()

    def sheet_spoiled(self) -> None:
        with self._db:
            self._use_sheet()

    def _use_sheet(self) -> None:
        self._db.execute("UPDATE facts SET value = max(value - 1, 0) WHERE name IN ('paper', 'ink')")

    def try_sheet_again(self, job: Job) -> None:
        with self._db:
            self._db.execute("UPDATE jobs SET attempt = attempt + 1 WHERE id = ?", (job.id,))

    def finish_job(self, job: Job, state: str) -> None:
        with self._db:
            self._db.execute("UPDATE jobs SET state = ?, finished = ? WHERE id = ?", (state, time.time(), job.id))

    def print_one_more(self, job: Job) -> None:
        with self._db:
            self._db.execute("UPDATE jobs SET copies = printed + 1, state = 'waiting', finished = NULL, "
                             "attempt = attempt + 1 WHERE id = ?", (job.id,))

    def prints_since(self, when: float) -> int:
        return self._db.execute("SELECT count(*) FROM prints WHERE time >= ?", (when,)).fetchone()[0]

    # -- single values -------------------------------------------------------

    def set_default(self, name: str, value: float) -> None:
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO facts VALUES (?, ?)", (name, value))

    def get(self, name: str) -> float:
        return self._db.execute("SELECT value FROM facts WHERE name = ?", (name,)).fetchone()[0]

    def set(self, name: str, value: float) -> None:
        with self._db:
            self._db.execute("INSERT INTO facts VALUES (?, ?) "
                             "ON CONFLICT (name) DO UPDATE SET value = excluded.value", (name, value))
