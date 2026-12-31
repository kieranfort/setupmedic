from __future__ import annotations

from fastapi import APIRouter, HTTPException

from setupmedic.api.deps import Service, selected_project
from setupmedic.api.picker import pick_folder
from setupmedic.api.schemas import PickResult, ProjectRequest
from setupmedic.core.models import Scan, ScanKind
from setupmedic.core.process import CommandRunner
from setupmedic.history.repository import SavedProject
from setupmedic.project.detector import resolve_project
from setupmedic.service import MedicService

router = APIRouter(prefix="/projects", tags=["projects"])


def _add(service: MedicService, raw: str) -> SavedProject:
    path = resolve_project(raw)
    existing = {p.path: p for p in service.repository.list_projects()}
    name = existing[str(path)].name if str(path) in existing else path.name
    service.repository.save_project(str(path), name)
    return next(p for p in service.repository.list_projects() if p.path == str(path))


@router.get("")
def list_projects(service: Service) -> list[SavedProject]:
    return service.repository.list_projects()


@router.post("")
def add_project(body: ProjectRequest, service: Service) -> SavedProject:
    return _add(service, body.path)


@router.post("/pick")
def pick_project(service: Service) -> PickResult:
    available, path = pick_folder(service.environment, CommandRunner())
    return PickResult(project=_add(service, path) if path else None, available=available)


@router.post("/latest-scan")
def latest_scan(body: ProjectRequest, service: Service) -> Scan | None:
    return service.latest_scan(ScanKind.PROJECT, selected_project(service, body.path))


@router.post("/forget", status_code=204)
def forget_project(body: ProjectRequest, service: Service) -> None:
    # Not resolved first: the folder may have been deleted since it was added.
    if not service.repository.forget_project(body.path):
        raise HTTPException(404, "That project isn't in your list.")
