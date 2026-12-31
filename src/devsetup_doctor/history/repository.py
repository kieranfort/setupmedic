from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta

from pydantic import ValidationError

from devsetup_doctor.core.models import (
    Counts,
    Finding,
    Model,
    ProjectInfo,
    RepairRecord,
    Scan,
    ScanKind,
    Status,
    utcnow,
)
from devsetup_doctor.core.settings import Settings
from devsetup_doctor.history.database import Database


class FindingRef(Model):
    id: str
    title: str


class ScanSummary(Model):
    id: str
    kind: ScanKind
    target: str
    name: str
    started_at: datetime
    counts: Counts
    new_findings: list[FindingRef]
    resolved_findings: list[FindingRef]


class SavedProject(Model):
    path: str
    name: str
    types: list[str]
    used_at: datetime


def scan_target(scan: Scan) -> str:
    return scan.project.path if scan.project else ""


def _is_resolved(previous: Finding, scan: Scan) -> bool:
    """A problem is resolved only if its check ran again and didn't report it."""
    related = [f for f in scan.findings if f.check_id == previous.check_id]
    exact = next((f for f in related if f.id == previous.id), None)
    if exact:
        return exact.status in (Status.PASSED, Status.NOT_APPLICABLE)
    return bool(related) and all(f.status != Status.SKIPPED for f in related)


def compare(previous: Scan | None, scan: Scan) -> tuple[list[FindingRef], list[FindingRef]]:
    """(newly appeared, resolved) problems relative to an earlier scan."""
    if previous is None:
        return [], []
    before = {f.id for f in previous.problems}
    new = [FindingRef(id=f.id, title=f.title) for f in scan.problems if f.id not in before]
    resolved = [
        FindingRef(id=f.id, title=f.title) for f in previous.problems if _is_resolved(f, scan)
    ]
    return new, resolved


def _summary(row: sqlite3.Row) -> ScanSummary:
    return ScanSummary(
        id=row["id"],
        kind=row["kind"],
        target=row["target"],
        name=row["name"],
        started_at=row["started_at"],
        counts=Counts(
            passed=row["passed"],
            warning=row["warning"],
            failed=row["failed"],
            skipped=row["skipped"],
        ),
        new_findings=json.loads(row["new_findings"]),
        resolved_findings=json.loads(row["resolved_findings"]),
    )


class Repository:
    def __init__(self, database: Database) -> None:
        self._db = database

    # Settings

    def load_settings(self) -> Settings:
        with self._db.transaction() as tx:
            row = tx.execute("SELECT payload FROM settings WHERE id = 1").fetchone()
        try:
            return Settings.model_validate_json(row["payload"]) if row else Settings()
        except ValidationError:
            return Settings()

    def save_settings(self, settings: Settings) -> None:
        with self._db.transaction() as tx:
            tx.execute(
                "INSERT INTO settings (id, payload) VALUES (1, ?) "
                "ON CONFLICT (id) DO UPDATE SET payload = excluded.payload",
                (settings.model_dump_json(),),
            )

    # Scans

    def save_scan(self, scan: Scan) -> None:
        target = scan_target(scan)
        new, resolved = compare(self.latest_scan(scan.kind, target), scan)
        counts = scan.counts
        with self._db.transaction() as tx:
            tx.execute(
                "INSERT INTO scans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    scan.id,
                    scan.kind.value,
                    target,
                    scan.project.name if scan.project else "Environment",
                    scan.started_at.isoformat(),
                    counts.passed,
                    counts.warning,
                    counts.failed,
                    counts.skipped,
                    json.dumps([r.model_dump() for r in new]),
                    json.dumps([r.model_dump() for r in resolved]),
                    scan.model_dump_json(),
                ),
            )
            tx.executemany(
                "INSERT INTO findings VALUES (?, ?, ?, ?)",
                [(scan.id, f.id, f.status.value, f.title) for f in scan.problems],
            )

    def get_scan(self, scan_id: str) -> Scan | None:
        with self._db.transaction() as tx:
            row = tx.execute("SELECT payload FROM scans WHERE id = ?", (scan_id,)).fetchone()
        return Scan.model_validate_json(row["payload"]) if row else None

    def latest_scan(self, kind: ScanKind, target: str = "") -> Scan | None:
        with self._db.transaction() as tx:
            row = tx.execute(
                "SELECT payload FROM scans WHERE kind = ? AND target = ? "
                "ORDER BY started_at DESC LIMIT 1",
                (kind.value, target),
            ).fetchone()
        return Scan.model_validate_json(row["payload"]) if row else None

    def list_scans(
        self,
        *,
        kind: ScanKind | None = None,
        query: str = "",
        problems_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ScanSummary]:
        where, values = ["1 = 1"], list[object]()
        if kind:
            where.append("kind = ?")
            values.append(kind.value)
        if problems_only:
            where.append("(failed > 0 OR warning > 0)")
        if query.strip():
            escaped = query.strip()
            for character in "\\%_":
                escaped = escaped.replace(character, "\\" + character)
            pattern = f"%{escaped}%"
            where.append(
                "(name LIKE ? ESCAPE '\\' OR target LIKE ? ESCAPE '\\' OR id IN "
                "(SELECT scan_id FROM findings WHERE title LIKE ? ESCAPE '\\'))"
            )
            values += [pattern] * 3
        sql = (
            f"SELECT * FROM scans WHERE {' AND '.join(where)} "  # noqa: S608 - fixed clauses
            "ORDER BY started_at DESC LIMIT ? OFFSET ?"
        )
        with self._db.transaction() as tx:
            rows = tx.execute(sql, (*values, limit, offset)).fetchall()
        return [_summary(row) for row in rows]

    def delete_scan(self, scan_id: str) -> bool:
        with self._db.transaction() as tx:
            return tx.execute("DELETE FROM scans WHERE id = ?", (scan_id,)).rowcount > 0

    def clear(self) -> int:
        with self._db.transaction() as tx:
            count = tx.execute("DELETE FROM scans").rowcount
            tx.execute("DELETE FROM repairs")
        return count

    def apply_retention(self, days: int) -> list[RepairRecord]:
        """Delete old entries. Returns removed repairs so backups can go too."""
        if days <= 0:
            return []
        cutoff = (utcnow() - timedelta(days=days)).isoformat()
        with self._db.transaction() as tx:
            tx.execute("DELETE FROM scans WHERE started_at < ?", (cutoff,))
            rows = tx.execute(
                "SELECT payload FROM repairs WHERE created_at < ?", (cutoff,)
            ).fetchall()
            tx.execute("DELETE FROM repairs WHERE created_at < ?", (cutoff,))
        return [RepairRecord.model_validate_json(row["payload"]) for row in rows]

    # Repairs

    def save_repair(self, record: RepairRecord) -> None:
        with self._db.transaction() as tx:
            tx.execute(
                "INSERT INTO repairs VALUES (?, ?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET payload = excluded.payload",
                (
                    record.id,
                    record.created_at.isoformat(),
                    record.project_path,
                    record.model_dump_json(),
                ),
            )

    def get_repair(self, repair_id: str) -> RepairRecord | None:
        with self._db.transaction() as tx:
            row = tx.execute("SELECT payload FROM repairs WHERE id = ?", (repair_id,)).fetchone()
        return RepairRecord.model_validate_json(row["payload"]) if row else None

    def list_repairs(self, project_path: str | None = None, limit: int = 100) -> list[RepairRecord]:
        with self._db.transaction() as tx:
            rows = tx.execute(
                "SELECT payload FROM repairs WHERE ? IS NULL OR project_path = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (project_path, project_path, limit),
            ).fetchall()
        return [RepairRecord.model_validate_json(row["payload"]) for row in rows]

    # Projects

    def save_project(self, path: str, name: str, info: ProjectInfo | None = None) -> None:
        types = json.dumps(info.types + info.partial_types if info else [])
        with self._db.transaction() as tx:
            tx.execute(
                "INSERT INTO projects VALUES (?, ?, ?, ?) ON CONFLICT (path) DO UPDATE SET "
                "name = excluded.name, used_at = excluded.used_at, "
                "types = CASE WHEN ? THEN excluded.types ELSE projects.types END",
                (path, name, types, utcnow().isoformat(), info is not None),
            )

    def list_projects(self) -> list[SavedProject]:
        with self._db.transaction() as tx:
            rows = tx.execute("SELECT * FROM projects ORDER BY used_at DESC LIMIT 100").fetchall()
        return [
            SavedProject(
                path=r["path"], name=r["name"], types=json.loads(r["types"]), used_at=r["used_at"]
            )
            for r in rows
        ]

    def has_project(self, path: str) -> bool:
        with self._db.transaction() as tx:
            return bool(tx.execute("SELECT 1 FROM projects WHERE path = ?", (path,)).fetchone())

    def forget_project(self, path: str) -> bool:
        with self._db.transaction() as tx:
            return tx.execute("DELETE FROM projects WHERE path = ?", (path,)).rowcount > 0
