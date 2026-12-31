from __future__ import annotations

from devsetup_doctor.reports.document import Report


def render(report: Report) -> str:
    # repair_available is computed from data the report leaves out, so omit it.
    exclude = {"scan": {"findings": {"__all__": {"repair", "repair_available"}}}}
    return report.model_dump_json(indent=2, exclude=exclude) + "\n"
