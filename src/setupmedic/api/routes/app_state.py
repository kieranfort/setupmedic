from __future__ import annotations

from fastapi import APIRouter

from setupmedic import __version__, diagnostics
from setupmedic.api.deps import Service
from setupmedic.api.schemas import AppState, CheckInfo, SettingsUpdate
from setupmedic.core.models import ScanKind
from setupmedic.core.process import is_elevated
from setupmedic.core.settings import Settings

router = APIRouter(tags=["app"])


@router.get("/state")
def state(service: Service) -> AppState:
    return AppState(
        version=__version__,
        system=service.environment.system_info(),
        settings=service.settings,
        projects=service.repository.list_projects(),
        latest_system_scan=service.latest_scan(ScanKind.SYSTEM),
        can_repair=not is_elevated(),
        data_dir=str(service.directory),
    )


@router.patch("/settings")
def update_settings(changes: SettingsUpdate, service: Service) -> Settings:
    return service.update_settings(changes.model_extra or {})


@router.get("/checks")
def checks() -> list[CheckInfo]:
    return [
        CheckInfo(
            id=c.id, title=c.title, category=c.category.value, scope=c.scope, network=c.network
        )
        for c in diagnostics.load()
    ]
