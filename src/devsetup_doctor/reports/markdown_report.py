from __future__ import annotations

import re

from devsetup_doctor.core.models import Finding, Status
from devsetup_doctor.reports.document import OUTCOME_LABELS, STATUS_LABELS, Report


def _escape(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", text.replace("\n", " "))


def _code(text: str) -> str:
    """Inline code that survives backticks and pipes in the value."""
    text = text.replace("\n", " ")
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if longest else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _prose(text: str) -> str:
    """Our own sentences keep their `code` spans; anything else is escaped."""
    parts = re.split(r"(`[^`\n]+`)", text)
    return "".join(p if p.startswith("`") and len(p) > 2 else _escape(p) for p in parts)


def _finding(finding: Finding) -> list[str]:
    lines = [
        f"### {_prose(finding.title)}",
        "",
        f"**{STATUS_LABELS[finding.status]}**, {finding.severity.value} severity, "
        f"{finding.confidence.value}",
        "",
        _prose(finding.description),
        "",
    ]
    lines += [f"- {_escape(e.label)}: {_code(e.value)}" for e in finding.evidence]
    if finding.evidence:
        lines.append("")
    if finding.explanation:
        lines += [f"**Why it matters:** {_prose(finding.explanation)}", ""]
    if finding.recommendation:
        lines += [f"**What to do:** {_prose(finding.recommendation)}", ""]
    if finding.docs_url:
        lines += [f"More information: <{finding.docs_url}>", ""]
    return lines


def render(report: Report) -> str:
    scan, counts = report.scan, report.scan.counts
    subject = scan.project.name if scan.project else "Developer environment"
    lines = [
        f"# {_escape(subject)}: diagnostic report",
        "",
        f"- Scanned: {scan.started_at:%Y-%m-%d %H:%M} UTC",
        f"- System: {_escape(f'{scan.system.os_name} {scan.system.os_version}')} "
        f"({_escape(scan.system.architecture)})",
        f"- Results: {counts.failed} failed, {counts.warning} warnings, {counts.passed} passed, "
        f"{counts.skipped} skipped",
        f"- Network checks: {'used' if scan.network_used else 'off'}",
        "",
    ]
    if scan.project:
        project = scan.project
        kinds = ", ".join(project.types + project.partial_types) or "Not recognised"
        lines += [
            "## Project",
            "",
            f"- Location: {_code(project.path)}",
            f"- Type: {_escape(kinds)}",
        ]
        if project.frameworks:
            lines.append(f"- Frameworks: {_escape(', '.join(project.frameworks))}")
        if project.package_managers:
            lines.append(f"- Package managers: {_escape(', '.join(project.package_managers))}")
        for item in project.runtimes:
            required = f", requires {_code(item.requirement)}" if item.requirement else ""
            lines.append(
                f"- {_escape(item.runtime)}: {_escape(item.actual or 'not found')}{required}"
            )
        lines.append("")
    if scan.problems:
        lines += ["## Problems", ""]
        for finding in scan.problems:
            lines += _finding(finding)
    else:
        lines += ["## Problems", "", "No problems were found by the checks that ran.", ""]
    if report.repairs:
        lines += ["## Repairs and verification", ""]
        for repair in report.repairs:
            lines.append(
                f"- {repair.created_at:%Y-%m-%d %H:%M} UTC, {_escape(repair.title)}: "
                f"**{OUTCOME_LABELS[repair.outcome]}**. {_escape(repair.message)}"
            )
        lines.append("")
    others = [f for f in scan.findings if not f.is_problem and f.status != Status.NOT_APPLICABLE]
    if others:
        lines += ["## Other checks", "", "| Result | Check |", "| --- | --- |"]
        lines += [f"| {STATUS_LABELS[f.status]} | {_prose(f.title)} |" for f in others]
        lines.append("")
    if scan.kind == "system":
        lines += ["## Tools", "", "| Tool | Version | Location |", "| --- | --- | --- |"]
        for tool in scan.tools:
            if tool.locations:
                where = tool.path or tool.locations[0].path
                lines.append(
                    f"| {tool.name} | {_escape(tool.version or 'unknown')} | {_code(where)} |"
                )
        lines.append("")
    privacy = (
        "Usernames, home folders and recognised secrets were removed."
        if report.redacted
        else "This report was exported without redaction and may contain personal paths."
    )
    lines += ["---", "", f"Created by {report.generator}. {privacy}", ""]
    return "\n".join(lines)
