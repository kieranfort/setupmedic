from __future__ import annotations

from fastapi import APIRouter

from devsetup_doctor.api.deps import Service, selected_project
from devsetup_doctor.api.schemas import ApplyRequest, ApplyResponse, ExplainRequest
from devsetup_doctor.core.models import ExplainResult, RepairRecord

router = APIRouter(tags=["repairs"])


@router.get("/repairs")
def list_repairs(service: Service) -> list[RepairRecord]:
    return service.repository.list_repairs()


@router.post("/repairs/apply")
def apply_repair(body: ApplyRequest, service: Service) -> ApplyResponse:
    path = selected_project(service, body.project_path)
    result = service.apply_repair(path, body.plan_id, body.fingerprint)
    return ApplyResponse(record=result.record, scan=result.scan)


@router.post("/repairs/{repair_id}/undo")
def undo_repair(repair_id: str, service: Service) -> RepairRecord:
    return service.undo_repair(repair_id)


@router.post("/explain")
def explain(body: ExplainRequest, service: Service) -> ExplainResult:
    project = selected_project(service, body.project_path) if body.project_path else None
    return service.explain(body.text, project)
