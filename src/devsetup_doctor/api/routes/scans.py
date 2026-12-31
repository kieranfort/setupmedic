from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from devsetup_doctor.api.deps import Jobs, Service, selected_project
from devsetup_doctor.api.schemas import Job, Message, RepairPlans, ScanRequest
from devsetup_doctor.core.models import Scan, ScanKind
from devsetup_doctor.history.repository import ScanSummary
from devsetup_doctor.reports import EXTENSIONS, ReportFormat

router = APIRouter(tags=["scans"])

_MEDIA = {
    ReportFormat.JSON: "application/json",
    ReportFormat.MARKDOWN: "text/markdown",
    # Sent as plain text so a report can never run as a page from this address.
    ReportFormat.HTML: "text/plain",
}


@router.post("/scans", status_code=202)
def start_scan(body: ScanRequest, service: Service, jobs: Jobs) -> Job:
    if body.kind == ScanKind.PROJECT:
        if not body.project_path:
            raise HTTPException(422, "Choose a project to scan.")
        return jobs.start(body.kind, selected_project(service, body.project_path))
    return jobs.start(body.kind, None)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, jobs: Jobs) -> Job:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "That scan isn't running.")
    return job


@router.get("/scans")
def list_scans(
    service: Service,
    kind: ScanKind | None = None,
    query: Annotated[str, Query(max_length=200)] = "",
    problems_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ScanSummary]:
    return service.repository.list_scans(
        kind=kind, query=query, problems_only=problems_only, limit=limit, offset=offset
    )


@router.delete("/scans")
def clear_history(service: Service) -> Message:
    count = service.clear_history()
    return Message(message=f"Deleted {count} {'scan' if count == 1 else 'scans'}.")


@router.get("/scans/{scan_id}")
def get_scan(scan_id: str, service: Service) -> Scan:
    return service.get_scan(scan_id)


@router.delete("/scans/{scan_id}", status_code=204)
def delete_scan(scan_id: str, service: Service) -> None:
    service.delete_scan(scan_id)


@router.get("/scans/{scan_id}/repairs")
def repair_plans(scan_id: str, service: Service) -> RepairPlans:
    return RepairPlans(plans=service.repair_plans(service.get_scan(scan_id)))


@router.get("/scans/{scan_id}/report")
def report(
    scan_id: str, service: Service, format: ReportFormat, redact: bool | None = None
) -> Response:
    scan = service.get_scan(scan_id)
    name = f"devdoctor-{scan.kind.value}-{scan.started_at:%Y%m%d-%H%M}.{EXTENSIONS[format]}"
    return Response(
        service.report(scan, format, redact=redact),
        media_type=_MEDIA[format],
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
