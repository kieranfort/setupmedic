"""Background scans, so the interface can show progress."""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict

from devsetup_doctor.api.schemas import Job
from devsetup_doctor.core.models import ScanKind, utcnow
from devsetup_doctor.project.detector import InvalidProject
from devsetup_doctor.service import DoctorService

_KEPT = 30


class JobManager:
    def __init__(self, service: DoctorService) -> None:
        self._service = service
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()

    def start(self, kind: ScanKind, project_path: str | None) -> Job:
        with self._lock:
            # A repeated click joins the scan that is already running.
            for job in self._jobs.values():
                if job.state == "running" and (job.kind, job.project_path) == (kind, project_path):
                    return job.model_copy()
            job = Job(
                id=uuid.uuid4().hex,
                kind=kind,
                project_path=project_path,
                state="running",
                message="Starting",
                completed=0,
                total=0,
                started_at=utcnow(),
            )
            self._jobs[job.id] = job
            for old in [j.id for j in self._jobs.values() if j.state != "running"][:-_KEPT]:
                del self._jobs[old]
            snapshot = job.model_copy()
        threading.Thread(target=self._run, args=(job,), daemon=True, name="scan").start()
        return snapshot

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy() if job else None

    def _update(self, job: Job, **changes: object) -> None:
        with self._lock:
            for name, value in changes.items():
                setattr(job, name, value)

    def _run(self, job: Job) -> None:
        def progress(message: str, completed: int, total: int) -> None:
            self._update(job, message=message, completed=completed, total=total)

        try:
            if job.kind == ScanKind.PROJECT and job.project_path:
                scan = self._service.scan_project(job.project_path, progress)
            else:
                scan = self._service.scan_system(progress)
            self._update(job, state="done", scan=scan)
        except InvalidProject as exc:
            self._update(job, state="failed", error=str(exc))
        except Exception as exc:
            self._update(
                job, state="failed", error=f"The scan stopped unexpectedly ({type(exc).__name__})."
            )
