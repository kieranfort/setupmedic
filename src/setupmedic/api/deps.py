from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from setupmedic.api.jobs import JobManager
from setupmedic.project.detector import resolve_project
from setupmedic.service import MedicService


def get_service(request: Request) -> MedicService:
    service: MedicService = request.app.state.service
    return service


def get_jobs(request: Request) -> JobManager:
    jobs: JobManager = request.app.state.jobs
    return jobs


Service = Annotated[MedicService, Depends(get_service)]
Jobs = Annotated[JobManager, Depends(get_jobs)]


def selected_project(service: MedicService, raw: str) -> str:
    """The real path of a folder, provided the user has already chosen it."""
    path = str(resolve_project(raw))
    if not service.repository.has_project(path):
        raise HTTPException(403, "Add this project before using it.")
    return path
