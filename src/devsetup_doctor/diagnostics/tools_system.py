from __future__ import annotations

import re
from collections.abc import Iterable

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.models import (
    Category,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    ToolState,
    Topic,
)
from devsetup_doctor.core.process import is_elevated
from devsetup_doctor.core.registry import Check, check


@check(
    "system.platform",
    "Operating system",
    category=Category.SYSTEM,
    topic=Topic.TOOLING,
    scope=ScanKind.SYSTEM,
)
def platform(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    info = ctx.env.system_info()
    supported = info.os != "other"
    yield c.finding(
        Status.PASSED if supported else Status.WARNING,
        f"{info.os_name} {info.os_version}" if supported else "Unsupported operating system",
        "This operating system is supported."
        if supported
        else "Results may be incomplete on this system.",
        severity=Severity.INFO if supported else Severity.LOW,
        evidence=[
            ("Version", info.os_version),
            ("Architecture", info.architecture),
            ("Shell", info.shell or "Not detected"),
        ],
    )


@check(
    "system.privileges",
    "Running as a normal user",
    category=Category.SYSTEM,
    topic=Topic.SECURITY,
    scope=ScanKind.SYSTEM,
)
def privileges(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    if is_elevated():
        yield c.finding(
            Status.WARNING,
            "Running with administrator rights",
            "DevSetup Doctor doesn't need them, and repairs are turned off while it has them.",
            severity=Severity.MEDIUM,
            evidence=[("Elevated", "yes")],
            explanation="Files created as an administrator can't be changed later by your account.",
            recommendation="Start DevSetup Doctor again from a normal terminal.",
        )
        return
    yield c.finding(
        Status.PASSED,
        "Running as a normal user",
        "No administrator rights are in use.",
        evidence=[("Elevated", "no")],
    )


@check(
    "tools.working",
    "Installed tools start",
    category=Category.TOOLS,
    topic=Topic.TOOLING,
    scope=ScanKind.SYSTEM,
)
def working(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    broken = [t for t in ctx.tools.values() if t.state == ToolState.BROKEN and t.id != "node"]
    for tool in broken:
        yield c.finding(
            Status.WARNING,
            f"{tool.name} is on PATH but doesn't work",
            tool.note or "It didn't report a version.",
            key=tool.id,
            severity=Severity.MEDIUM,
            evidence=[("Executable", tool.path or "")],
            explanation="The installation may be incomplete, or something it needs was removed.",
            recommendation=f"Reinstall {tool.name}, or remove it from PATH if you don't use it.",
            docs_url=tool.homepage,
            repair=RepairHint(kind="reinstall_tool", params={"tool": tool.id}),
        )
    if not broken:
        ok = [t.name for t in ctx.tools.values() if t.state == ToolState.INSTALLED]
        yield c.finding(
            Status.PASSED if ok else Status.SKIPPED,
            "Every installed tool starts" if ok else "No tools to test",
            "Each one reported its version." if ok else "No supported tools were found on PATH.",
            evidence=[("Tested", ", ".join(ok))] if ok else [],
        )


@check(
    "tools.docker_running",
    "Docker is running",
    category=Category.TOOLS,
    topic=Topic.TOOLING,
    scope=ScanKind.SYSTEM,
)
def docker_running(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    docker = ctx.tools["docker"]
    if docker.state != ToolState.INSTALLED or not docker.path:
        yield c.finding(
            Status.NOT_APPLICABLE, "Docker isn't available", "There is no working Docker command."
        )
        return
    result = ctx.runner.run([docker.path, "version", "--format", "{{.Server.Version}}"])
    if result.ok and re.match(r"\d", result.stdout.strip()):
        yield c.finding(
            Status.PASSED,
            "Docker is running",
            "The Docker engine answered.",
            evidence=[("Engine version", result.stdout.strip())],
        )
        return
    if result.outcome == "timeout":
        yield c.finding(
            Status.SKIPPED,
            "Docker didn't answer in time",
            "It may still be starting, so there is no result either way.",
        )
        return
    yield c.finding(
        Status.WARNING,
        "Docker is installed but not running",
        "Docker commands fail until its engine is started.",
        severity=Severity.LOW,
        evidence=[("Docker command", docker.path), ("Engine", "no response")],
        explanation="The docker command only talks to a background service that does the work.",
        recommendation="Start Docker when you need containers.",
        docs_url="https://docs.docker.com/engine/daemon/start/",
        repair=RepairHint(kind="start_docker"),
    )


@check(
    "git.installed",
    "Git is installed",
    category=Category.GIT,
    topic=Topic.VERSION_CONTROL,
    scope=ScanKind.SYSTEM,
)
def git_installed(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    git = ctx.tools["git"]
    if git.state == ToolState.INSTALLED:
        yield c.finding(
            Status.PASSED,
            f"Git {git.version} works",
            "The git command starts correctly.",
            evidence=[("Executable", git.path)],
        )
    elif git.state == ToolState.NOT_FOUND:
        yield c.finding(
            Status.WARNING,
            "Git isn't installed",
            "Most projects and package managers expect Git to be available.",
            severity=Severity.MEDIUM,
            evidence=[("Searched", "PATH and common install locations")],
            explanation="Without Git you can't clone projects or install packages from repositories.",
            recommendation="Install Git.",
            docs_url=git.homepage,
            repair=RepairHint(kind="install_tool", params={"tool": "git"}),
        )
    else:
        yield c.finding(Status.SKIPPED, c.title, "Covered by the tool and PATH checks.")


@check(
    "git.identity",
    "Git knows who you are",
    category=Category.GIT,
    topic=Topic.VERSION_CONTROL,
    scope=ScanKind.SYSTEM,
)
def git_identity(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    git = ctx.tools["git"]
    if git.state != ToolState.INSTALLED or not git.path:
        yield c.finding(Status.NOT_APPLICABLE, c.title, "Git isn't available.")
        return
    # Only whether a value exists is kept; the name and email are discarded.
    present = {
        key: ctx.runner.run([git.path, "config", "--global", "--get", key]).ok
        for key in ("user.name", "user.email")
    }
    evidence = [(key, "set" if value else "not set") for key, value in present.items()]
    if all(present.values()):
        yield c.finding(
            Status.PASSED,
            "Git has a name and email set",
            "Commits can be created. The values aren't shown or stored.",
            evidence=evidence,
        )
        return
    yield c.finding(
        Status.WARNING,
        "Git doesn't have your name and email",
        "Creating a commit will fail with “Please tell me who you are”.",
        severity=Severity.LOW,
        evidence=evidence,
        explanation="Git records an author on every commit. Individual projects can override it.",
        recommendation="Set your name and email once for all projects.",
        docs_url="https://git-scm.com/book/en/v2/Getting-Started-First-Time-Git-Setup",
        repair=RepairHint(kind="git_identity"),
    )
