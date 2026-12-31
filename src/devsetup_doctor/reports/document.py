from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from devsetup_doctor import __version__
from devsetup_doctor.core.models import Model, RepairOutcome, RepairRecord, Scan, Status, utcnow
from devsetup_doctor.core.redact import Redactor


class ReportFormat(StrEnum):
    JSON = "json"
    MARKDOWN = "markdown"
    HTML = "html"


EXTENSIONS = {ReportFormat.JSON: "json", ReportFormat.MARKDOWN: "md", ReportFormat.HTML: "html"}
STATUS_LABELS = {
    Status.FAILED: "Failed",
    Status.WARNING: "Warning",
    Status.PASSED: "Passed",
    Status.SKIPPED: "Skipped",
    Status.NOT_APPLICABLE: "Not applicable",
}
OUTCOME_LABELS = {
    RepairOutcome.VERIFIED: "Fixed and verified",
    RepairOutcome.NOT_VERIFIED: "Changed, but not verified",
    RepairOutcome.FAILED: "Failed",
    RepairOutcome.UNDONE: "Undone",
    RepairOutcome.DRY_RUN: "Preview only",
}


class Report(Model):
    """Everything a report contains. Renderers only change its appearance."""

    schema_version: int = 1
    generated_at: datetime
    generator: str
    redacted: bool
    scan: Scan
    repairs: list[RepairRecord]


def build_report(scan: Scan, repairs: list[RepairRecord], redactor: Redactor | None) -> Report:
    data = {
        "generated_at": utcnow(),
        "generator": f"DevSetup Doctor {__version__}",
        "redacted": redactor is not None,
    }
    scan_data = scan.model_dump(mode="json")
    repair_data = [r.model_dump(mode="json") for r in repairs]
    # Internal planning data and backup locations are of no use to a reader.
    for finding in scan_data["findings"]:
        finding["repair"] = None
    for repair in repair_data:
        repair["backup_path"] = repair["result_hash"] = None
    if redactor:
        scan_data, repair_data = redactor.data(scan_data), redactor.data(repair_data)
    return Report(**data, scan=scan_data, repairs=repair_data)
