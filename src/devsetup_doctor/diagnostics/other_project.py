from __future__ import annotations

from collections.abc import Iterable

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.models import (
    Category,
    Confidence,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    ToolState,
    Topic,
)
from devsetup_doctor.core.registry import Check, check
from devsetup_doctor.diagnostics.common import listing, plural
from devsetup_doctor.project.analyzers.other import RUNTIME_TOOLS
from devsetup_doctor.project.detector import python_satisfies
from devsetup_doctor.project.facts import describe_spec


@check(
    "project.detected",
    "Project type",
    category=Category.PROJECT,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def detected(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    facts = ctx.facts
    kinds = facts.types + facts.partial_types
    if kinds:
        yield c.finding(
            Status.PASSED,
            f"{listing(kinds)} project",
            "Identified from its configuration files.",
            evidence=[(f.ecosystem, f.name) for f in facts.config_files[:20]],
        )
        return
    yield c.finding(
        Status.WARNING,
        "No recognised project files",
        "This folder doesn't contain a supported project at its top level.",
        severity=Severity.LOW,
        confidence=Confidence.PROBABLE,
        evidence=[("Possible projects inside", name) for name in facts.subprojects]
        or [("Looked for", "pyproject.toml, requirements.txt, package.json and similar")],
        explanation="Diagnostics start from files such as package.json or pyproject.toml.",
        recommendation="Scan one of the folders listed here instead."
        if facts.subprojects
        else "Choose the folder that contains the project's configuration files.",
    )


@check(
    "project.config",
    "Configuration files are valid",
    category=Category.PROJECT,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def config(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    files = ctx.facts.config_files
    if not files:
        return
    broken = [f for f in files if f.error]
    for item in broken:
        yield c.finding(
            Status.FAILED,
            f"{item.name} has an error",
            item.error or "It can't be read.",
            key=item.name,
            severity=Severity.HIGH,
            evidence=[("File", item.name), ("Problem", item.error or "")],
            explanation=f"Tools that read {item.name} will stop here, before doing anything else.",
            recommendation="Correct the file at the place shown, then scan again.",
            repair=RepairHint(kind="fix_config", params={"file": item.name, "error": item.error}),
        )
    if not broken:
        yield c.finding(
            Status.PASSED,
            "Configuration files can be read",
            "The files that were parsed contain no syntax errors.",
            evidence=[("Files", listing((f.name for f in files), 12))],
        )


@check(
    "project.env_file",
    "Environment file is present",
    category=Category.PROJECT,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def env_file(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    facts = ctx.facts
    if not facts.env_templates:
        return
    if facts.env_files:
        yield c.finding(
            Status.PASSED,
            "An environment file is present",
            "Its contents weren't read.",
            evidence=[("Found", listing(facts.env_files)), ("Template", facts.env_templates[0])],
        )
        return
    yield c.finding(
        Status.WARNING,
        "The project may need a .env file",
        f"There's a {facts.env_templates[0]} template, but no .env file.",
        severity=Severity.MEDIUM,
        confidence=Confidence.POSSIBLE,
        evidence=[("Template", facts.env_templates[0]), (".env", "Not found")],
        explanation="Projects include a template to show which settings you need to provide. "
        "Missing settings often cause errors on startup.",
        recommendation="Copy the template to .env and fill in your own values.",
        repair=RepairHint(kind="create_env_file", params={"template": facts.env_templates[0]}),
    )


@check(
    "project.runtime",
    "Other required tools are installed",
    category=Category.PROJECT,
    topic=Topic.RUNTIME,
    scope=ScanKind.PROJECT,
)
def runtime(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    for kind in ctx.facts.partial_types:
        tool = ctx.tools[RUNTIME_TOOLS[kind]]
        required = ctx.facts.constraints.get(tool.id)
        source = next(f.name for f in ctx.facts.config_files if f.ecosystem == kind)
        # A Dockerfile often sits beside a project that also runs without Docker.
        optional = kind == "Docker"
        evidence: list[tuple[str, object]] = [("Detected from", source)]
        if tool.state != ToolState.INSTALLED:
            yield c.finding(
                Status.WARNING if optional else Status.FAILED,
                f"{tool.name} isn't available",
                f"The project has {source}, which needs {tool.name}.",
                key=tool.id,
                severity=Severity.LOW if optional else Severity.HIGH,
                confidence=Confidence.POSSIBLE if optional else Confidence.CONFIRMED,
                evidence=[*evidence, ("Status", tool.note or "Not found")],
                explanation=f"{tool.name} is needed to build or run this part of the project.",
                recommendation=f"Install {tool.name}{' if you plan to use containers' if optional else ''}.",
                docs_url=tool.homepage,
                repair=RepairHint(kind="install_tool", params={"tool": tool.id}),
            )
            continue
        evidence.append(("Installed", tool.version or "unknown"))
        if required and tool.version and python_satisfies(tool.version, required.spec) is False:
            yield c.finding(
                Status.FAILED,
                f"{tool.name} {tool.version} is too old",
                f"{required.source} asks for {describe_spec(required.spec)}.",
                key=tool.id,
                severity=Severity.HIGH,
                evidence=[*evidence, ("Required", required.spec)],
                explanation="The project uses features that were added in a later version.",
                recommendation=f"Update {tool.name}.",
                docs_url=tool.homepage,
                repair=RepairHint(kind="install_tool", params={"tool": tool.id}),
            )
            continue
        yield c.finding(
            Status.PASSED,
            f"{tool.name} {tool.version} is installed",
            f"Only basic checks are available for {kind} projects.",
            key=tool.id,
            evidence=evidence,
        )


@check(
    "project.nested",
    "Projects inside this folder",
    category=Category.PROJECT,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def nested(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    facts = ctx.facts
    if not facts.subprojects or not facts.types + facts.partial_types:
        return
    yield c.finding(
        Status.NOT_APPLICABLE,
        f"{plural(len(facts.subprojects), 'more project')} inside this folder",
        "They weren't included in this scan. Scan them separately to check them.",
        evidence=[("Folder", name) for name in facts.subprojects],
    )
