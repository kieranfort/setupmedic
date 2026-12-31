from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from devsetup_doctor.api.jobs import JobManager
from devsetup_doctor.project.detector import resolve_project
from devsetup_doctor.service import DoctorService


def get_service(request: Request) -> DoctorService:
    service: DoctorService = request.app.state.service
    return service


def get_jobs(request: Request) -> JobManager:
    jobs: JobManager = request.app.state.jobs
    return jobs


Service = Annotated[DoctorService, Depends(get_service)]
Jobs = Annotated[JobManager, Depends(get_jobs)]


def selected_project(service: DoctorService, raw: str) -> str:
    """The real path of a folder, provided the user has already chosen it."""
    path = str(resolve_project(raw))
    if not service.repository.has_project(path):
        raise HTTPException(403, "Add this project before using it.")
    return path
