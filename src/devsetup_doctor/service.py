"""The application's use cases. The CLI and the API are thin layers over this."""

from __future__ import annotations

import contextlib
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.engine import DiagnosticEngine, Progress
from devsetup_doctor.core.environment import Environment
from devsetup_doctor.core.models import (
    ExplainResult,
    RepairOutcome,
    RepairPlan,
    RepairRecord,
    Scan,
    ScanKind,
)
from devsetup_doctor.core.process import CommandRunner, is_elevated
from devsetup_doctor.core.redact import Redactor
from devsetup_doctor.core.settings import Settings, data_dir
from devsetup_doctor.explain.engine import explain
from devsetup_doctor.fixes.actions.base import ActionError, ActionResult, ApplyContext
from devsetup_doctor.fixes.actions.edit_file import file_hash, write_atomically
from devsetup_doctor.fixes.planner import PreparedPlan, plan_repairs
from devsetup_doctor.fixes.verifier import verify
from devsetup_doctor.history.database import Database
from devsetup_doctor.history.repository import Repository, scan_target
from devsetup_doctor.project.detector import inspect_project, resolve_project
from devsetup_doctor.reports import ReportFormat, build_report, render

_REMEMBERED_SCANS = 20


class NotFound(Exception):
    pass


class RepairRefused(Exception):
    """The repair can't go ahead. The message is safe to show."""


@dataclass(frozen=True)
class RepairResult:
    record: RepairRecord
    scan: Scan | None


class DoctorService:
    def __init__(
        self, directory: Path | None = None, environment: Environment | None = None
    ) -> None:
        self.directory = directory or data_dir()
        self.repository = Repository(Database(self.directory / "devdoctor.db"))
        self._environment = environment
        self._recent: OrderedDict[str, tuple[Scan, ScanContext | None]] = OrderedDict()
        self._lock = threading.Lock()
        self._repair_lock = threading.Lock()
        self._enforce_retention(self.settings)

    @property
    def environment(self) -> Environment:
        return self._environment or Environment.current()

    # Settings

    @property
    def settings(self) -> Settings:
        return self.repository.load_settings()

    def update_settings(self, changes: dict[str, object]) -> Settings:
        settings = Settings.model_validate({**self.settings.model_dump(), **changes})
        self.repository.save_settings(settings)
        self._enforce_retention(settings)
        return settings

    def _enforce_retention(self, settings: Settings) -> None:
        for record in self.repository.apply_retention(settings.history_retention_days):
            self._delete_backup(record)

    # Scans

    def engine(self) -> DiagnosticEngine:
        return DiagnosticEngine(self.settings, self.environment)

    def scan_system(self, progress: Progress | None = None) -> Scan:
        return self._scan(None, progress)

    def scan_project(self, path: str | Path, progress: Progress | None = None) -> Scan:
        return self._scan(resolve_project(path), progress)

    def _scan(self, project: Path | None, progress: Progress | None = None) -> Scan:
        settings = self.settings
        scan, context = self.engine().run(project, progress)
        with self._lock:
            self._recent[scan.id] = (scan, context)
            while len(self._recent) > _REMEMBERED_SCANS:
                self._recent.popitem(last=False)
        if scan.project:
            self.repository.save_project(scan.project.path, scan.project.name, scan.project)
        if settings.history_enabled:
            self.repository.save_scan(scan)
            self._enforce_retention(settings)
        return scan

    def get_scan(self, scan_id: str) -> Scan:
        with self._lock:
            recent = self._recent.get(scan_id)
        scan = recent[0] if recent else self.repository.get_scan(scan_id)
        if scan is None:
            raise NotFound("That scan is no longer in your history.")
        return scan

    def latest_scan(self, kind: ScanKind, target: str = "") -> Scan | None:
        with self._lock:
            for scan, _ in reversed(self._recent.values()):
                if scan.kind == kind and scan_target(scan) == target:
                    return scan
        return self.repository.latest_scan(kind, target)

    def delete_scan(self, scan_id: str) -> None:
        with self._lock:
            known = self._recent.pop(scan_id, None)
        if not self.repository.delete_scan(scan_id) and known is None:
            raise NotFound("That scan is no longer in your history.")

    def clear_history(self) -> int:
        for record in self.repository.list_repairs(limit=100_000):
            self._delete_backup(record)
        with self._lock:
            self._recent.clear()
        return self.repository.clear()

    # Repairs

    def _prepared(self, scan: Scan) -> list[PreparedPlan]:
        with self._lock:
            recent = self._recent.get(scan.id)
        context = recent[1] if recent else None
        if context is None:
            root = resolve_project(scan.project.path) if scan.project else None
            context = self.engine().context(root)
        return plan_repairs(scan, context)

    def repair_plans(self, scan: Scan) -> list[RepairPlan]:
        return [p.plan for p in self._prepared(scan)]

    def apply_repair(
        self, project_path: str, plan_id: str, fingerprint: str, *, dry_run: bool = False
    ) -> RepairResult:
        """Carry out an approved plan, then scan again to see whether it worked.

        The plan is rebuilt from the project as it is now. It only runs if it
        still matches the fingerprint of the preview the user approved.
        """
        root = resolve_project(project_path)
        if is_elevated():
            raise RepairRefused("Repairs are turned off while running as an administrator.")
        if not self._repair_lock.acquire(blocking=False):
            raise RepairRefused("Another repair is still running. Wait for it to finish.")
        try:
            scan, context = self.engine().run(root)
            prepared = next((p for p in plan_repairs(scan, context) if p.plan.id == plan_id), None)
            if prepared is None:
                raise RepairRefused(
                    "This repair is no longer needed. Scan again to see the latest."
                )
            plan = prepared.plan
            if not plan.automatic:
                raise RepairRefused("This repair has to be done by hand. Follow the steps shown.")
            if plan.fingerprint != fingerprint:
                raise RepairRefused(
                    "The project changed after you saw the preview, so nothing was done. Review the "
                    "updated preview and approve it again."
                )
            record = RepairRecord(
                plan_id=plan.id,
                title=plan.title,
                project_path=str(root),
                actions=[a.summary for a in plan.actions],
                outcome=RepairOutcome.DRY_RUN,
                message="Preview only. Nothing was changed.",
            )
            if dry_run:
                return RepairResult(record, None)
            return self._apply(prepared, record, root)
        finally:
            self._repair_lock.release()

    def _apply(self, prepared: PreparedPlan, record: RepairRecord, root: Path) -> RepairResult:
        apply_context = ApplyContext(
            runner=CommandRunner(self.environment.path), backup_dir=self.directory / "backups"
        )
        result: ActionResult | None = None
        try:
            for action in prepared.actions:
                result = action.apply(apply_context)
        except (ActionError, OSError, UnicodeDecodeError) as exc:
            record.outcome = RepairOutcome.FAILED
            record.message = (
                str(exc) if isinstance(exc, ActionError) else "The file couldn't be changed."
            )
            self.repository.save_repair(record)
            return RepairResult(record, None)
        if result:
            record.target_path = str(result.target)
            record.backup_path = str(result.backup) if result.backup else None
            record.result_hash = result.result_hash
            record.can_undo = result.backup is not None
        # Saved before verifying, so the log is complete even if the scan fails.
        record.outcome = RepairOutcome.NOT_VERIFIED
        record.message = "The change was made, but it hasn't been verified."
        self.repository.save_repair(record)
        after = self._scan(root)
        record.outcome, record.message, record.verification = verify(prepared.plan, after)
        record.scan_id = after.id
        self.repository.save_repair(record)
        return RepairResult(record, after)

    def undo_repair(self, repair_id: str) -> RepairRecord:
        record = self.repository.get_repair(repair_id)
        if record is None:
            raise NotFound("That repair is no longer in your history.")
        if not record.can_undo or not record.backup_path or not record.target_path:
            raise RepairRefused("This repair can't be undone automatically.")
        with self._repair_lock:
            target, backup = Path(record.target_path), Path(record.backup_path)
            if target.is_symlink() or file_hash(target) != record.result_hash:
                raise RepairRefused(
                    f"{target.name} has been edited since the repair, so it wasn't replaced. "
                    f"The original is saved at {backup}."
                )
            try:
                write_atomically(target, backup.read_bytes())
            except OSError as exc:
                raise RepairRefused("The backup couldn't be restored.") from exc
            record.can_undo = False
            record.outcome = RepairOutcome.UNDONE
            record.message = f"{target.name} was restored from its backup."
            self.repository.save_repair(record)
        return record

    def _delete_backup(self, record: RepairRecord) -> None:
        if record.backup_path:
            backup = Path(record.backup_path)
            if backup.parent == self.directory / "backups":
                with contextlib.suppress(OSError):
                    backup.unlink()

    # Everything else

    def explain(self, text: str, project_path: str | None = None) -> ExplainResult:
        facts = inspect_project(resolve_project(project_path)) if project_path else None
        return explain(text, self.environment, facts)

    def report(self, scan: Scan, format: ReportFormat, *, redact: bool | None = None) -> str:
        should_redact = self.settings.redact_reports if redact is None else redact
        path = scan.project.path if scan.project else None
        redactor = Redactor.for_environment(self.environment, path) if should_redact else None
        repairs = self.repository.list_repairs(path) if path else []
        return render(build_report(scan, repairs, redactor), format)
