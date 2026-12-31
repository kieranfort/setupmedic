from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from devsetup_doctor.core.models import RepairPlan, RepairRecord, Scan, ScanKind, SystemInfo
from devsetup_doctor.core.settings import Settings
from devsetup_doctor.history.repository import SavedProject


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ScanRequest(Request):
    kind: ScanKind
    project_path: str | None = Field(default=None, max_length=4096)


class ProjectRequest(Request):
    path: str = Field(min_length=1, max_length=4096)


class ExplainRequest(Request):
    text: str = Field(min_length=1, max_length=200_000)
    project_path: str | None = Field(default=None, max_length=4096)


class ApplyRequest(Request):
    project_path: str = Field(min_length=1, max_length=4096)
    plan_id: str = Field(min_length=1, max_length=400)
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    # Has to be sent as true: approving a repair is never the default.
    approved: Literal[True]


class SettingsUpdate(Request):
    model_config = ConfigDict(extra="allow")


class AppState(BaseModel):
    version: str
    system: SystemInfo
    settings: Settings
    projects: list[SavedProject]
    latest_system_scan: Scan | None
    can_repair: bool
    data_dir: str


class CheckInfo(BaseModel):
    id: str
    title: str
    category: str
    scope: ScanKind
    network: bool


class Job(BaseModel):
    id: str
    kind: ScanKind
    project_path: str | None
    state: Literal["running", "done", "failed"]
    message: str
    completed: int
    total: int
    started_at: datetime
    scan: Scan | None = None
    error: str | None = None


class PickResult(BaseModel):
    project: SavedProject | None
    available: bool


class ApplyResponse(BaseModel):
    record: RepairRecord
    scan: Scan | None


class RepairPlans(BaseModel):
    plans: list[RepairPlan]


class Message(BaseModel):
    message: str
