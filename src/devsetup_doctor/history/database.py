from __future__ import annotations

import contextlib
import os
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path

_SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE scans (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    target TEXT NOT NULL,
    name TEXT NOT NULL,
    started_at TEXT NOT NULL,
    passed INTEGER NOT NULL,
    warning INTEGER NOT NULL,
    failed INTEGER NOT NULL,
    skipped INTEGER NOT NULL,
    new_findings TEXT NOT NULL,
    resolved_findings TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX scans_by_target ON scans (kind, target, started_at DESC);
CREATE TABLE findings (
    scan_id TEXT NOT NULL REFERENCES scans (id) ON DELETE CASCADE,
    finding_id TEXT NOT NULL,
    status TEXT NOT NULL,
    title TEXT NOT NULL
);
CREATE INDEX findings_by_scan ON findings (scan_id);
CREATE TABLE repairs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    project_path TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE projects (
    path TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    types TEXT NOT NULL,
    used_at TEXT NOT NULL
);
CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL);
"""


class Database:
    """One SQLite file, shared by the server's worker threads behind a lock."""

    def __init__(self, path: Path) -> None:
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(path, check_same_thread=False, timeout=10)
        with contextlib.suppress(OSError):
            os.chmod(path, 0o600)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        # Overwrites deleted rows, so cleared history can't be recovered from the file.
        self._connection.execute("PRAGMA secure_delete = ON")
        version = self._connection.execute("PRAGMA user_version").fetchone()[0]
        if version > _SCHEMA_VERSION:
            raise RuntimeError("This history was created by a newer version of DevSetup Doctor.")
        if version == 0:
            self._connection.executescript(
                f"BEGIN;{_SCHEMA}PRAGMA user_version = {_SCHEMA_VERSION};COMMIT;"
            )

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock, self._connection:
            yield self._connection

    def close(self) -> None:
        with self._lock:
            self._connection.close()
