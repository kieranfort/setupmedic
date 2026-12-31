"""How the CLI looks: the same restraint and wording as the interface."""

from __future__ import annotations

import re

from rich.console import Console, Group, RenderableType
from rich.padding import Padding
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from rich.theme import Theme

from devsetup_doctor.core.models import (
    Counts,
    Explanation,
    Finding,
    RepairOutcome,
    RepairPlan,
    RepairRecord,
    RepairStep,
    Scan,
    Status,
    ToolState,
)
from devsetup_doctor.reports.document import OUTCOME_LABELS

THEME = Theme(
    {
        "ok": "green",
        "warn": "yellow",
        "bad": "red",
        "accent": "blue",
        "muted": "bright_black",
        "code": "cyan",
        "heading": "bold",
    }
)
MARKS = {
    Status.PASSED: ("✓", "ok"),
    Status.WARNING: ("!", "warn"),
    Status.FAILED: ("✕", "bad"),
    Status.SKIPPED: ("–", "muted"),
    Status.NOT_APPLICABLE: ("·", "muted"),
}


def prose(text: str, style: str = "") -> Text:
    """Our sentences mark commands with backticks."""
    result = Text(style=style)
    for index, part in enumerate(re.split(r"`([^`\n]+)`", text)):
        result.append(part, style="code" if index % 2 else None)
    return result


def counts_line(counts: Counts) -> Text:
    parts = [
        (counts.failed, "failed", "bad"),
        (counts.warning, "warning" if counts.warning == 1 else "warnings", "warn"),
        (counts.passed, "passed", "ok"),
        (counts.skipped, "skipped", "muted"),
    ]
    text = Text()
    for count, label, style in parts:
        if text:
            text.append("   ")
        text.append(str(count), style=f"bold {style}" if count else "muted")
        text.append(f" {label}", style="muted")
    return text


def _facts(rows: list[tuple[str, str]]) -> Table:
    table = Table.grid(padding=(0, 2))
    table.add_column(style="muted", max_width=30)
    table.add_column(overflow="fold")
    for label, value in rows:
        table.add_row(Text(label), Text(value))
    return table


def finding(item: Finding, verbose: bool = False) -> RenderableType:
    mark, style = MARKS[item.status]
    title = Text(f"{mark} ", style=style)
    title.append_text(prose(item.title, "default bold" if item.is_problem else "default"))
    if not item.is_problem and not verbose:
        return title
    body: list[RenderableType] = [prose(item.description)]
    if item.is_problem and item.confidence != "confirmed":
        body.append(Text(f"{item.confidence.value.capitalize()} cause", style="muted"))
    if item.evidence:
        limit = len(item.evidence) if verbose else 4
        body.append(_facts([(e.label, e.value) for e in item.evidence[:limit]]))
        if len(item.evidence) > limit:
            body.append(Text(f"{len(item.evidence) - limit} more with --verbose", style="muted"))
    if verbose and item.explanation:
        body.append(prose(item.explanation, "muted"))
    if item.recommendation:
        body.append(Text("→ ", style="accent").append_text(prose(item.recommendation, "default")))
    if verbose:
        body.append(Text(f"{item.id}, {item.severity.value} severity", style="muted"))
        if item.docs_url:
            body.append(Text(item.docs_url, style="muted"))
    return Group(title, Padding(Group(*body), (0, 0, 1, 2), expand=False))


def scan(console: Console, item: Scan, *, verbose: bool, quiet: bool) -> None:
    if item.project and not quiet:
        project = item.project
        kinds = ", ".join(project.types + project.partial_types + project.frameworks)
        rows = [("Location", project.path), ("Type", kinds or "Not recognised")]
        for runtime in project.runtimes:
            need = f", needs {runtime.requirement}" if runtime.requirement else ""
            rows.append((runtime.runtime, (runtime.actual or "not found") + need))
        if project.package_managers:
            rows.append(("Packages", ", ".join(project.package_managers)))
        console.print(Text(project.name, style="heading"))
        console.print(_facts(rows))
        console.print()
    if item.kind == "system" and not quiet:
        system = item.system
        console.print(
            Text(f"{system.os_name} {system.os_version}", style="heading").append(
                f"  {system.architecture}, {system.shell or 'unknown shell'}",
                style="not bold muted",
            )
        )
        table = Table.grid(padding=(0, 3))
        for tool in item.tools:
            if tool.state == ToolState.NOT_FOUND:
                continue
            where = tool.path or (tool.locations[0].path if tool.locations else "")
            table.add_row(
                Text(tool.name),
                Text(
                    tool.version or "unknown",
                    style="ok" if tool.state == ToolState.INSTALLED else "warn",
                ),
                Text(where, style="muted", overflow="fold"),
            )
        console.print(table)
        absent = [t.name for t in item.tools if t.state == ToolState.NOT_FOUND]
        if absent:
            console.print(Text("Not installed: " + ", ".join(absent), style="muted"))
        console.print()
    by_id = {f.id: f for f in item.findings}
    for group in item.groups:
        if not quiet:
            console.print(Text(group.title, style="heading"))
        for finding_id in group.finding_ids:
            if quiet:
                mark, style = MARKS[by_id[finding_id].status]
                line = Text(f"{mark} ", style=style)
                console.print(line.append_text(prose(by_id[finding_id].title, "default")))
            else:
                console.print(
                    Padding(finding(by_id[finding_id], verbose), (0, 0, 0, 1), expand=False)
                )
    if not quiet:
        rest = [f for f in item.findings if not f.is_problem]
        if verbose and rest:
            console.print(Text("Other checks", style="heading"))
            for other in rest:
                console.print(Padding(finding(other, True), (0, 0, 0, 1), expand=False))
        if not item.problems:
            console.print(Text("No problems were found by the checks that ran.", style="ok"))
            console.print()
    console.print(counts_line(item.counts))


def steps(items: list[RepairStep]) -> RenderableType:
    lines: list[RenderableType] = []
    for index, step in enumerate(items, start=1):
        lines.append(Text(f"{index}. ", style="muted").append_text(prose(step.title, "default")))
        if step.detail:
            lines.append(Padding(prose(step.detail, "muted"), (0, 0, 0, 3), expand=False))
        if step.command:
            lines.append(Padding(Text(step.command, style="code"), (0, 0, 0, 3), expand=False))
    return Group(*lines)


def plan(item: RepairPlan, *, full: bool = True) -> RenderableType:
    label = "Can be done for you" if item.automatic else "Steps for you to follow"
    title = Text(item.title, style="bold").append(f"  {label}", style="not bold muted")
    if not full:
        return title
    body: list[RenderableType] = [
        Text("Fixes: ", style="muted").append_text(prose(item.problem, "default")),
        prose(item.explanation),
    ]
    for action in item.actions:
        body.append(Text(""))
        if action.command:
            body.append(Text(" ".join(action.command), style="code"))
        if action.diff:
            body.append(Syntax(action.diff, "diff", theme="ansi_dark", background_color="default"))
    if item.steps:
        body += [Text(""), steps(item.steps)]
    body += [
        Text(""),
        _facts(
            [
                ("Changes", ", ".join(item.affected) or "Nothing in the project"),
                ("Effect", item.consequences),
                ("To undo", item.reversibility),
                ("Check", item.verification),
            ]
        ),
        Text(f"ID: {item.id}", style="muted"),
    ]
    return Group(title, Padding(Group(*body), (0, 0, 1, 2), expand=False))


def repair_result(item: RepairRecord) -> RenderableType:
    style = {RepairOutcome.VERIFIED: "ok", RepairOutcome.FAILED: "bad"}.get(item.outcome, "warn")
    lines: list[RenderableType] = [
        Text(OUTCOME_LABELS[item.outcome], style=f"bold {style}"),
        Text(item.message),
    ]
    if item.verification:
        lines.append(_facts([(e.value, e.label) for e in item.verification]))
    if item.can_undo:
        lines.append(Text(f"Undo with: devdoctor fix --undo {item.id}", style="muted"))
    return Group(*lines)


def explanation(item: Explanation) -> RenderableType:
    certainty = {
        "confirmed": "Known error",
        "probable": "Likely match",
        "possible": "Possible match",
    }[item.confidence.value]
    parts: list[RenderableType] = [
        prose(item.title, "bold"),
        Text(f"{certainty}: {item.matched}", style="muted", overflow="fold"),
        Text(""),
        prose(item.meaning),
        Text(""),
        Text("Likely cause", style="heading"),
        prose(item.likely_cause),
        prose(item.why, "muted"),
    ]
    if item.context:
        parts.append(_facts([(e.label, e.value) for e in item.context]))
    parts += [Text(""), Text("Check that this is the cause", style="heading"), steps(item.verify)]
    parts += [Text(""), Text("Fix it", style="heading"), steps(item.next_steps)]
    if item.docs_url:
        parts += [Text(""), Text(item.docs_url, style="muted")]
    return Group(*parts)
