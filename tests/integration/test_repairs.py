from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from tests.support import Machine, copy_fixture, find, make_venv

from devsetup_doctor.core.engine import DiagnosticEngine
from devsetup_doctor.core.models import RepairOutcome, Status
from devsetup_doctor.core.settings import Settings
from devsetup_doctor.fixes.planner import plan_repairs
from devsetup_doctor.service import DoctorService, RepairRefused


@pytest.fixture
def service(isolated_data: Path) -> DoctorService:
    """Uses this computer's real tools, because repairs must really work."""
    return DoctorService()


@pytest.fixture
def python_repo(repository: Path) -> Path:
    (repository / "requirements.txt").write_text("flask\n")
    return repository


def plan(service: DoctorService, project: Path, kind: str):  # type: ignore[no-untyped-def]
    scan = service.scan_project(project)
    return next(p for p in service.repair_plans(scan) if p.kind == kind)


def test_gitignore_preview_apply_verify_and_undo(service: DoctorService, python_repo: Path) -> None:
    ignore = python_repo / ".gitignore"
    ignore.write_bytes(b"*.log\r\n")
    p = plan(service, python_repo, "gitignore_add")
    assert p.automatic and "+.venv/" in (p.actions[0].diff or "")
    assert ignore.read_bytes() == b"*.log\r\n"

    dry = service.apply_repair(str(python_repo), p.id, p.fingerprint, dry_run=True)
    assert dry.record.outcome == RepairOutcome.DRY_RUN and ignore.read_bytes() == b"*.log\r\n"

    done = service.apply_repair(str(python_repo), p.id, p.fingerprint)
    assert done.record.outcome == RepairOutcome.VERIFIED
    assert ignore.read_bytes().startswith(b"*.log\r\n") and b".venv/\r\n" in ignore.read_bytes()
    assert Path(done.record.backup_path or "").read_bytes() == b"*.log\r\n"

    undone = service.undo_repair(done.record.id)
    assert undone.outcome == RepairOutcome.UNDONE and ignore.read_bytes() == b"*.log\r\n"
    with pytest.raises(RepairRefused):
        service.undo_repair(done.record.id)


def test_undo_refuses_to_lose_later_edits(service: DoctorService, python_repo: Path) -> None:
    ignore = python_repo / ".gitignore"
    ignore.write_text("*.log\n")
    p = plan(service, python_repo, "gitignore_add")
    done = service.apply_repair(str(python_repo), p.id, p.fingerprint)
    ignore.write_text(ignore.read_text() + "mine\n")
    with pytest.raises(RepairRefused):
        service.undo_repair(done.record.id)
    assert "mine" in ignore.read_text()


def test_stale_preview_is_refused(service: DoctorService, python_repo: Path) -> None:
    p = plan(service, python_repo, "gitignore_add")
    (python_repo / ".gitignore").write_text("changed\n")
    with pytest.raises(RepairRefused, match="changed after you saw the preview"):
        service.apply_repair(str(python_repo), p.id, p.fingerprint)
    assert (python_repo / ".gitignore").read_text() == "changed\n"


def test_wrong_fingerprint_unknown_and_manual_plans_are_refused(
    service: DoctorService, python_repo: Path
) -> None:
    p = plan(service, python_repo, "gitignore_add")
    for plan_id, fingerprint in ((p.id, "0" * 64), ("nonsense", p.fingerprint)):
        with pytest.raises(RepairRefused):
            service.apply_repair(str(python_repo), plan_id, fingerprint)
    assert not (python_repo / ".gitignore").exists()


def test_administrators_cannot_repair(
    service: DoctorService, python_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = plan(service, python_repo, "gitignore_add")
    monkeypatch.setattr("devsetup_doctor.service.is_elevated", lambda: True)
    with pytest.raises(RepairRefused, match="administrator"):
        service.apply_repair(str(python_repo), p.id, p.fingerprint)


def test_creates_a_working_environment(service: DoctorService, python_repo: Path) -> None:
    # A file with a standard library name must not be picked up by Python.
    (python_repo / "venv.py").write_text("raise SystemExit('the project was executed')")
    p = plan(service, python_repo, "create_venv")
    assert p.automatic
    done = service.apply_repair(str(python_repo), p.id, p.fingerprint)
    assert done.record.outcome == RepairOutcome.VERIFIED, done.record.message
    assert done.scan and find(done.scan, "project.python.venv").status == Status.PASSED
    python = ".venv/Scripts/python.exe" if sys.platform == "win32" else ".venv/bin/python"
    subprocess.run([python_repo / python, "-c", "import sys"], check=True)
    # The packages still aren't installed, and the new scan says so.
    assert find(done.scan, "project.python.dependencies:missing").status == Status.FAILED


def test_failed_action_is_recorded(service: DoctorService, python_repo: Path, monkeypatch) -> None:
    from devsetup_doctor.fixes.actions.create_venv import CreateVenv

    p = plan(service, python_repo, "create_venv")
    monkeypatch.setattr(
        CreateVenv, "argv", property(lambda self: [self.python, "-c", "raise SystemExit(1)"])
    )
    # Changing the command also changes the fingerprint, so preview it again.
    p = plan(service, python_repo, "create_venv")
    done = service.apply_repair(str(python_repo), p.id, p.fingerprint)
    assert done.record.outcome == RepairOutcome.FAILED and done.scan is None
    assert service.repository.list_repairs()[0].outcome == RepairOutcome.FAILED


def plans_for(machine: Machine, project: Path | None):  # type: ignore[no-untyped-def]
    scan, context = DiagnosticEngine(Settings(), machine.env, machine.runner).run(project)
    return scan, {p.plan.kind: p.plan for p in plan_repairs(scan, context)}


def test_every_problem_with_a_repair_gets_a_complete_plan(tmp_path: Path, machine: Machine) -> None:
    machine.add_python("3.8.1")
    machine.add_node("16.0.0")
    app = copy_fixture("python-app", tmp_path / "app")
    for extra in copy_fixture("node-app", tmp_path / "node").iterdir():
        extra.rename(app / extra.name)
    (app / ".env.example").write_text("")
    (app / "yarn.lock").write_text("")
    (app / "Dockerfile").write_text("")
    (app / "requirements.txt").write_text("httpx==0.1\n")
    make_venv(app, version="3.8.1")
    for target in (app, None):
        scan, plans = plans_for(machine, target)
        covered = {f for p in plans.values() for f in p.finding_ids}
        assert {f.id for f in scan.problems if f.repair} <= covered
        for p in plans.values():
            assert p.explanation and p.consequences and p.reversibility and p.verification
            assert bool(p.actions) != bool(p.steps), p.id
            assert p.automatic == bool(p.fingerprint)
            for step in p.steps:
                assert not (step.command or "").startswith("sudo rm")


def test_node_from_homebrew_is_not_offered_through_nvm(tmp_path: Path, machine: Machine) -> None:
    other = machine.root / "homebrew"
    machine.add_node("18.0.0")
    machine.add("node", "v26.1.0", other)
    machine.set_path(machine.bin, other)
    (machine.home / ".nvm").mkdir()
    app = copy_fixture("node-app", tmp_path / "app")
    _, plans = plans_for(machine, app)
    commands = [s.command or "" for s in plans["switch_node"].steps]
    assert not any(c.startswith("nvm") for c in commands)
    assert any(
        str(other) in c or str(other) in s.detail
        for c, s in zip(commands, plans["switch_node"].steps, strict=True)
    )


def test_pinned_version_file_is_repaired(tmp_path: Path, machine: Machine) -> None:
    machine.add_python("3.12.4")
    app = copy_fixture("python-app", tmp_path / "app")
    (app / ".python-version").write_text("3.9\n")
    _, plans = plans_for(machine, app)
    assert "+3.12" in (plans["pin_version_file"].actions[0].diff or "")


def test_history_can_be_turned_off(service: DoctorService, python_repo: Path) -> None:
    service.update_settings({"history_enabled": False})
    scan = service.scan_project(python_repo)
    assert service.repository.list_scans() == [] and service.get_scan(scan.id) == scan


def test_clearing_history_removes_backups(service: DoctorService, python_repo: Path) -> None:
    (python_repo / ".gitignore").write_text("x\n")
    p = plan(service, python_repo, "gitignore_add")
    done = service.apply_repair(str(python_repo), p.id, p.fingerprint)
    backup = Path(done.record.backup_path or "")
    assert backup.exists()
    service.clear_history()
    assert not backup.exists() and service.repository.list_repairs() == []
