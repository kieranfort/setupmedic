from __future__ import annotations

import re
from collections.abc import Sequence
from html import escape

from devsetup_doctor.core.models import Finding, Status
from devsetup_doctor.reports.document import OUTCOME_LABELS, STATUS_LABELS, Report

_CSS = """
:root{color-scheme:light dark;--bg:#f8f7f4;--panel:#fff;--text:#1d1d1f;--muted:#66656a;
--line:#e5e3dd;--code:#f2f0eb;--red:#b3372f;--amber:#8f5f0c;--green:#2f7547;--grey:#66656a;--blue:#1f63c6}
@media(prefers-color-scheme:dark){:root{--bg:#19191b;--panel:#222225;--text:#ededef;--muted:#a3a2a8;
--line:#343438;--code:#2b2b2f;--red:#ec8077;--amber:#dcaa56;--green:#74bd8c;--grey:#a3a2a8;--blue:#7fb0f5}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif}
main{max-width:760px;margin:0 auto;padding:56px 24px 72px}
h1{font-size:26px;line-height:1.2;letter-spacing:-.018em;margin:0 0 6px}
h2{font-size:17px;letter-spacing:-.008em;margin:44px 0 12px}
h3{font-size:15px;margin:0;font-weight:600}
p{margin:0}a{color:var(--blue)}
.muted{color:var(--muted)}
.counts{display:flex;flex-wrap:wrap;gap:8px 28px;margin:24px 0 0;padding:0;list-style:none}
.counts b{font-size:20px;font-variant-numeric:tabular-nums;margin-right:6px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px}
.finding{padding:18px 20px;margin:0 0 12px;break-inside:avoid}
.finding>*+*{margin-top:10px}
.head{display:flex;gap:16px;justify-content:space-between;align-items:baseline}
.status{font-size:13px;font-weight:600;white-space:nowrap}
.failed{color:var(--red)}.warning{color:var(--amber)}.passed{color:var(--green)}.skipped,.not_applicable{color:var(--grey)}
code,.value{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;overflow-wrap:anywhere}
code{background:var(--code);border-radius:4px;padding:1px 5px}
dl{display:grid;grid-template-columns:minmax(110px,190px) 1fr;gap:5px 16px;margin:0;font-size:14px}
dt{color:var(--muted);overflow-wrap:anywhere}dd{margin:0;overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:9px 16px;border-top:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500;border-top:0}
footer{margin-top:48px;font-size:13px;color:var(--muted)}
@media(max-width:560px){dl{grid-template-columns:1fr;gap:0}dd{margin-bottom:8px}}
@media print{main{padding:0;max-width:none}.panel{border-color:#ccc}}
"""


def _prose(text: str) -> str:
    return re.sub(r"`([^`\n]+)`", r"<code>\1</code>", escape(text))


def _definitions(items: list[tuple[str, str]]) -> str:
    rows = "".join(f'<dt>{escape(k)}</dt><dd class="value">{escape(v)}</dd>' for k, v in items if v)
    return f"<dl>{rows}</dl>" if rows else ""


def _finding(finding: Finding) -> str:
    parts = [
        f'<div class="head"><h3>{_prose(finding.title)}</h3>'
        f'<span class="status {finding.status.value}">{STATUS_LABELS[finding.status]}</span></div>',
        f"<p>{_prose(finding.description)}</p>",
        _definitions([(e.label, e.value) for e in finding.evidence]),
    ]
    if finding.explanation:
        parts.append(f'<p class="muted">{_prose(finding.explanation)}</p>')
    if finding.recommendation:
        parts.append(f"<p><strong>What to do:</strong> {_prose(finding.recommendation)}</p>")
    detail = f"{finding.severity.value.capitalize()} severity, {finding.confidence.value}"
    if finding.docs_url:
        url = escape(finding.docs_url, quote=True)
        detail += f'. <a href="{url}" rel="noreferrer">Documentation</a>'
    parts.append(f'<p class="muted" style="font-size:13px">{detail}</p>')
    return f'<article class="panel finding">{"".join(parts)}</article>'


def _table(headings: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> str:
    head = "".join(f"<th scope='col'>{escape(h)}</th>" for h in headings)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="panel" style="overflow-x:auto"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def render(report: Report) -> str:
    scan, counts = report.scan, report.scan.counts
    subject = scan.project.name if scan.project else "Developer environment"
    system = f"{scan.system.os_name} {scan.system.os_version} ({scan.system.architecture})"
    body = [
        f"<h1>{escape(subject)}</h1>",
        f'<p class="muted">Diagnostic report from {scan.started_at:%d %B %Y, %H:%M} UTC on {escape(system)}</p>',
        '<ul class="counts">'
        f'<li><b class="failed">{counts.failed}</b>failed</li>'
        f'<li><b class="warning">{counts.warning}</b>warnings</li>'
        f'<li><b class="passed">{counts.passed}</b>passed</li>'
        f'<li><b class="skipped">{counts.skipped}</b>skipped</li></ul>',
    ]
    if scan.project:
        project = scan.project
        runtimes = [
            (
                r.runtime,
                (r.actual or "not found")
                + (f", requires {r.requirement}" if r.requirement else ""),
            )
            for r in project.runtimes
        ]
        details = _definitions(
            [
                ("Location", project.path),
                ("Type", ", ".join(project.types + project.partial_types) or "Not recognised"),
                ("Frameworks", ", ".join(project.frameworks)),
                ("Package managers", ", ".join(project.package_managers)),
                *runtimes,
                ("Configuration", ", ".join(f.name for f in project.config_files)),
                ("Dependencies", str(len(project.dependencies))),
            ]
        )
        body.append(f'<h2>Project</h2><div class="panel finding">{details}</div>')
    body.append("<h2>Problems</h2>")
    if scan.problems:
        body += [_finding(f) for f in scan.problems]
    else:
        body.append("<p>No problems were found by the checks that ran.</p>")
    if report.repairs:
        rows = [
            (
                f"{r.created_at:%Y-%m-%d %H:%M}",
                escape(r.title),
                f"{OUTCOME_LABELS[r.outcome]}. {escape(r.message)}",
            )
            for r in report.repairs
        ]
        body.append(
            "<h2>Repairs and verification</h2>" + _table(("Time", "Repair", "Result"), rows)
        )
    others = [f for f in scan.findings if not f.is_problem and f.status != Status.NOT_APPLICABLE]
    if others:
        checks = [
            (
                f'<span class="status {f.status.value}">{STATUS_LABELS[f.status]}</span>',
                _prose(f.title),
            )
            for f in others
        ]
        body.append("<h2>Other checks</h2>" + _table(("Result", "Check"), checks))
    if scan.kind == "system":
        tools = [
            (
                escape(t.name),
                escape(t.version or "unknown"),
                f'<span class="value">{escape(t.path or t.locations[0].path)}</span>',
            )
            for t in scan.tools
            if t.locations
        ]
        if tools:
            body.append("<h2>Tools</h2>" + _table(("Tool", "Version", "Location"), tools))
    privacy = (
        "Usernames, home folders and recognised secrets were removed."
        if report.redacted
        else "Exported without redaction. It may contain personal paths."
    )
    network = "Network checks were used." if scan.network_used else "Network checks were off."
    body.append(f"<footer>Created by {escape(report.generator)}. {privacy} {network}</footer>")
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(subject)}: diagnostic report</title><style>{_CSS}</style></head>"
        f"<body><main>{''.join(body)}</main></body></html>\n"
    )
