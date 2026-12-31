from devsetup_doctor.reports import html_report, json_report, markdown_report
from devsetup_doctor.reports.document import EXTENSIONS, Report, ReportFormat, build_report

__all__ = ["EXTENSIONS", "Report", "ReportFormat", "build_report", "render"]


def render(report: Report, format: ReportFormat) -> str:
    renderers = {
        ReportFormat.JSON: json_report.render,
        ReportFormat.MARKDOWN: markdown_report.render,
        ReportFormat.HTML: html_report.render,
    }
    return renderers[format](report)
