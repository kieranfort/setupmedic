"""Runs checks and assembles a scan. Knows nothing about any user interface."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from devsetup_doctor import diagnostics
from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.environment import Environment
from devsetup_doctor.core.models import (
    SEVERITY_ORDER,
    Finding,
    ProblemGroup,
    Scan,
    ScanKind,
    Status,
    Topic,
    utcnow,
)
from devsetup_doctor.core.process import CommandRunner
from devsetup_doctor.core.registry import Check, Registry
from devsetup_doctor.core.settings import Settings
from devsetup_doctor.project.detector import inspect_project, project_info

# (message, completed, total)
Progress = Callable[[str, int, int], None]

# In the order they should be fixed: a broken manifest hides everything after
# it, and dependencies cannot be installed before there is an environment.
_TOPICS: dict[Topic, tuple[str, str]] = {
    Topic.SECURITY: (
        "Security",
        "These expose secrets or known vulnerabilities, so they come before anything else.",
    ),
    Topic.CONFIGURATION: (
        "Project configuration",
        "Tools read these files first. Problems here can cause every later step to fail.",
    ),
    Topic.RUNTIME: (
        "Language runtime",
        "The project needs a language version that isn't the one being used.",
    ),
    Topic.ENVIRONMENT: (
        "Isolated environment",
        "The project needs its own environment before its packages can be installed.",
    ),
    Topic.DEPENDENCIES: (
        "Dependencies",
        "Packages the project imports are missing, or are the wrong version.",
    ),
    Topic.TOOLING: ("Tools and PATH", "Commands this setup relies on can't be used as expected."),
    Topic.VERSION_CONTROL: (
        "Version control",
        "These won't stop the project running, but they affect what gets committed.",
    ),
}
_TOPIC_ORDER = {topic: i for i, topic in enumerate(_TOPICS)}
_STATUS_ORDER = {
    Status.FAILED: 0,
    Status.WARNING: 1,
    Status.PASSED: 2,
    Status.SKIPPED: 3,
    Status.NOT_APPLICABLE: 4,
}


def prioritise(findings: list[Finding]) -> list[Finding]:
    return sorted(
        findings,
        key=lambda f: (
            _STATUS_ORDER[f.status],
            SEVERITY_ORDER[f.severity],
            _TOPIC_ORDER[f.topic],
            f.id,
        ),
    )


def group_problems(findings: list[Finding]) -> list[ProblemGroup]:
    groups: list[ProblemGroup] = []
    for topic, (title, summary) in _TOPICS.items():
        ids = [f.id for f in findings if f.is_problem and f.topic == topic]
        if ids:
            groups.append(ProblemGroup(topic=topic, title=title, summary=summary, finding_ids=ids))
    return groups


def _run_check(check: Check, context: ScanContext) -> list[Finding]:
    if check.network and not context.allow_network:
        return [
            check.finding(
                Status.SKIPPED,
                check.title,
                "Skipped because network checks are turned off.",
                recommendation="Turn on network checks in Settings to include this check.",
            )
        ]
    try:
        return list(check.run(context))
    except Exception as exc:
        # One faulty check must not hide the results of the others. Only the
        # exception type is shown: messages can contain file contents.
        return [
            check.finding(
                Status.SKIPPED,
                check.title,
                "This check could not be completed, so there is no result either way.",
                evidence=[("Internal error", type(exc).__name__)],
            )
        ]


class DiagnosticEngine:
    def __init__(
        self,
        settings: Settings | None = None,
        environment: Environment | None = None,
        runner: CommandRunner | None = None,
        registry: Registry | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.environment = environment or Environment.current()
        self.runner = runner or CommandRunner(
            self.environment.path, timeout=self.settings.command_timeout
        )
        self.registry = registry or diagnostics.load()

    def context(self, project: Path | None = None) -> ScanContext:
        return ScanContext(
            env=self.environment,
            runner=self.runner,
            project=inspect_project(project) if project else None,
            allow_network=self.settings.network_checks,
        )

    def scan(self, project: Path | None = None, progress: Progress | None = None) -> Scan:
        return self.run(project, progress)[0]

    def run(
        self, project: Path | None = None, progress: Progress | None = None
    ) -> tuple[Scan, ScanContext]:
        """Like ``scan``, but keeps the context that repair planning needs."""
        kind = ScanKind.PROJECT if project else ScanKind.SYSTEM
        report = progress or (lambda message, done, total: None)
        checks = self.registry.select(kind, self.settings.disabled_checks)
        total = len(checks) + 1
        started = utcnow()

        report("Reading the project" if project else "Looking for developer tools", 0, total)
        context = self.context(project)
        # A project scan only looks at the tools that project uses.
        tools = [] if project else context.tools.probe_all()

        findings: list[Finding] = []
        for index, item in enumerate(checks, start=1):
            report(item.title, index, total)
            findings.extend(_run_check(item, context))
        findings = prioritise(findings)
        report("Finishing", total, total)

        scan = Scan(
            kind=kind,
            started_at=started,
            finished_at=utcnow(),
            system=self.environment.system_info(),
            tools=tools,
            project=project_info(context) if project else None,
            findings=findings,
            groups=group_problems(findings),
            network_used=self.settings.network_checks and any(c.network for c in checks),
        )
        return scan, context
