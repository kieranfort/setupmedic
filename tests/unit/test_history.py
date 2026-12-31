from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from devsetup_doctor.core.models import (
    Category,
    Finding,
    ProjectInfo,
    Scan,
    ScanKind,
    Status,
    SystemInfo,
    Topic,
    utcnow,
)
from devsetup_doctor.core.settings import Settings
from devsetup_doctor.history.database import Database
from devsetup_doctor.history.repository import Repository


@pytest.fixture
def repo(tmp_path: Path) -> Repository:
    return Repository(Database(tmp_path / "test.db"))


def finding(check_id: str, status: Status, key: str | None = None) -> Finding:
    return Finding(
        id=f"{check_id}:{key}" if key else check_id,
        check_id=check_id,
        category=Category.PYTHON,
        topic=Topic.RUNTIME,
        title=f"Title {check_id} {key or ''} 100%",
        description="",
        status=status,
    )


def make(*findings: Finding, project: str | None = None, age_days: int = 0) -> Scan:
    when = utcnow() - timedelta(days=age_days)
    return Scan(
        kind=ScanKind.PROJECT if project else ScanKind.SYSTEM,
        started_at=when,
        finished_at=when,
        system=SystemInfo(os="linux", os_name="Linux", os_version="1", architecture="x"),
        project=ProjectInfo(name=Path(project).name, path=project) if project else None,
        findings=list(findings),
    )


def test_round_trip_and_persistence(tmp_path: Path) -> None:
    scan = make(finding("a", Status.FAILED))
    first = Database(tmp_path / "h.db")
    Repository(first).save_scan(scan)
    Repository(first).save_settings(Settings(theme="dark"))
    first.close()
    again = Repository(Database(tmp_path / "h.db"))
    assert again.get_scan(scan.id) == scan
    assert again.load_settings().theme == "dark"


def test_new_and_resolved(repo: Repository) -> None:
    F, P, S = Status.FAILED, Status.PASSED, Status.SKIPPED
    repo.save_scan(
        make(
            finding("a", F),
            finding("b", F),
            finding("c", F, "x"),
            finding("d", F),
            project="/p",
            age_days=1,
        )
    )
    repo.save_scan(make(finding("a", P), finding("b", S), finding("c", F, "y"), project="/p"))
    latest = repo.list_scans()[0]
    # b was skipped and d didn't run, so neither is known to be fixed.
    assert [r.id for r in latest.resolved_findings] == ["a", "c:x"]
    assert [n.id for n in latest.new_findings] == ["c:y"]


def test_targets_are_compared_separately(repo: Repository) -> None:
    repo.save_scan(make(finding("a", Status.FAILED), project="/one"))
    repo.save_scan(make(finding("a", Status.PASSED), project="/two"))
    assert repo.list_scans()[0].resolved_findings == []


def test_search_and_filters(repo: Repository) -> None:
    repo.save_scan(make(finding("alpha", Status.FAILED), project="/work/shop"))
    repo.save_scan(make(finding("beta", Status.PASSED)))
    assert [s.name for s in repo.list_scans(query="SHOP")] == ["shop"]
    assert [s.name for s in repo.list_scans(query="alpha")] == ["shop"]
    assert len(repo.list_scans(query="100%")) == 1
    assert repo.list_scans(query="_%_nothing") == []
    assert repo.list_scans(query="'; DROP TABLE scans; --") == []
    assert len(repo.list_scans(kind=ScanKind.SYSTEM)) == 1
    assert len(repo.list_scans(problems_only=True)) == 1


def test_retention_and_clear(repo: Repository) -> None:
    repo.save_scan(make(age_days=100))
    repo.save_scan(make(age_days=1))
    repo.apply_retention(0)
    assert len(repo.list_scans()) == 2
    repo.apply_retention(30)
    assert len(repo.list_scans()) == 1
    assert repo.clear() == 1 and repo.list_scans() == []


def test_damaged_settings_fall_back_to_defaults(repo: Repository) -> None:
    with repo._db.transaction() as tx:
        tx.execute('INSERT INTO settings VALUES (1, \'{"theme": "plaid"}\')')
    assert repo.load_settings() == Settings()


def test_private_defaults() -> None:
    settings = Settings()
    assert settings.redact_reports and not settings.network_checks
