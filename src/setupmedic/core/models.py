"""The shared vocabulary of the application.

The CLI, the HTTP API, the reports and the history store all exchange these
models, so a finding means exactly the same thing wherever it is shown.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field


def utcnow() -> datetime:
    return datetime.now(UTC)


def _shorten(limit: int) -> AfterValidator:
    """Project files can hold text of any length, and all of it gets displayed."""
    return AfterValidator(lambda text: text if len(text) <= limit else f"{text[: limit - 1]}…")


Line = Annotated[str, _shorten(300)]


class Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Status(StrEnum):
    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"
    SKIPPED = "skipped"
    NOT_APPLICABLE = "not_applicable"


PROBLEM_STATUSES = frozenset({Status.WARNING, Status.FAILED})


class Severity(StrEnum):
    """How much a problem matters if it is real."""

    CRITICAL = "critical"  # Secrets exposed, or known-vulnerable code.
    HIGH = "high"  # The project will not run.
    MEDIUM = "medium"  # Likely to cause failures or confusion.
    LOW = "low"  # Worth tidying up.
    INFO = "info"  # Context only.


SEVERITY_ORDER: dict[Severity, int] = {s: i for i, s in enumerate(Severity)}


class Confidence(StrEnum):
    CONFIRMED = "confirmed"  # Directly observed.
    PROBABLE = "probable"  # The most likely reading of the evidence.
    POSSIBLE = "possible"  # Worth investigating; other explanations exist.


class Category(StrEnum):
    SYSTEM = "system"
    PATH = "path"
    PYTHON = "python"
    NODE = "node"
    GIT = "git"
    TOOLS = "tools"
    PROJECT = "project"
    SECURITY = "security"


class Topic(StrEnum):
    """Groups related findings by the underlying cause in a rescue."""

    CONFIGURATION = "configuration"
    RUNTIME = "runtime"
    ENVIRONMENT = "environment"
    DEPENDENCIES = "dependencies"
    TOOLING = "tooling"
    SECURITY = "security"
    VERSION_CONTROL = "version_control"


class Evidence(Model):
    label: Line
    value: Annotated[str, _shorten(1000)]


class RepairHint(Model):
    """Tells the repair planner which plan applies, and to what."""

    kind: str
    params: dict[str, Any] = Field(default_factory=dict)


class Finding(Model):
    id: str
    check_id: str
    category: Category
    topic: Topic
    title: Line
    description: Annotated[str, _shorten(1000)]
    status: Status
    severity: Severity = Severity.INFO
    confidence: Confidence = Confidence.CONFIRMED
    evidence: list[Evidence] = Field(default_factory=list)
    explanation: str = ""
    recommendation: str = ""
    docs_url: str | None = None
    repair: RepairHint | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def repair_available(self) -> bool:
        return self.repair is not None

    @property
    def is_problem(self) -> bool:
        return self.status in PROBLEM_STATUSES


class Counts(Model):
    passed: int = 0
    warning: int = 0
    failed: int = 0
    skipped: int = 0
    not_applicable: int = 0

    @classmethod
    def of(cls, findings: list[Finding]) -> Counts:
        counts = cls()
        for finding in findings:
            setattr(counts, finding.status.value, getattr(counts, finding.status.value) + 1)
        return counts


class ToolGroup(StrEnum):
    LANGUAGES = "languages"
    PYTHON_TOOLS = "python_tools"
    NODE_TOOLS = "node_tools"
    DEVELOPER_TOOLS = "developer_tools"
    EDITORS = "editors"


class ToolState(StrEnum):
    INSTALLED = "installed"
    NOT_ON_PATH = "not_on_path"
    BROKEN = "broken"
    NOT_FOUND = "not_found"


class ToolLocation(Model):
    path: str
    version: str | None = None
    selected: bool = False


class ToolInfo(Model):
    id: str
    name: str
    group: ToolGroup
    state: ToolState
    version: str | None = None
    path: str | None = None
    locations: list[ToolLocation] = Field(default_factory=list)
    note: str | None = None
    homepage: str | None = None
    version_output: str = Field(default="", exclude=True)


class SystemInfo(Model):
    os: Literal["macos", "windows", "linux", "other"]
    os_name: str
    os_version: str
    architecture: str
    shell: str | None = None


class ConfigFile(Model):
    name: str
    ecosystem: str
    valid: bool | None = None  # None: recognised by name, contents not checked.
    error: str | None = None


class Dependency(Model):
    name: Line
    spec: Line = ""
    group: str = "main"
    source: str = ""
    installed: str | None = None


class RuntimeRequirement(Model):
    runtime: str
    requirement: Line
    source: str
    actual: str | None = None
    satisfied: bool | None = None


class ProjectInfo(Model):
    name: Annotated[str, _shorten(80)]
    path: str
    types: list[str] = Field(default_factory=list)
    partial_types: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    package_managers: list[str] = Field(default_factory=list)
    runtimes: list[RuntimeRequirement] = Field(default_factory=list)
    config_files: list[ConfigFile] = Field(default_factory=list)
    dependencies: list[Dependency] = Field(default_factory=list)
    subprojects: list[str] = Field(default_factory=list)


class ProblemGroup(Model):
    topic: Topic
    title: str
    summary: str
    finding_ids: list[str]


class ScanKind(StrEnum):
    SYSTEM = "system"
    PROJECT = "project"


class Scan(Model):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    kind: ScanKind
    started_at: datetime
    finished_at: datetime
    system: SystemInfo
    tools: list[ToolInfo] = Field(default_factory=list)
    project: ProjectInfo | None = None
    findings: list[Finding] = Field(default_factory=list)
    groups: list[ProblemGroup] = Field(default_factory=list)
    network_used: bool = False

    @computed_field  # type: ignore[prop-decorator]
    @property
    def counts(self) -> Counts:
        return Counts.of(self.findings)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def duration_ms(self) -> int:
        return int((self.finished_at - self.started_at).total_seconds() * 1000)

    @property
    def problems(self) -> list[Finding]:
        return [f for f in self.findings if f.is_problem]


class ActionPreview(Model):
    type: Literal["command", "file"]
    summary: str
    command: list[str] | None = None
    path: str | None = None
    diff: str | None = None


class RepairStep(Model):
    title: str
    detail: str = ""
    command: str | None = None


class RepairPlan(Model):
    id: str
    kind: str
    title: str
    problem: str
    finding_ids: list[str]
    explanation: str
    automatic: bool
    actions: list[ActionPreview] = Field(default_factory=list)
    steps: list[RepairStep] = Field(default_factory=list)
    affected: list[str] = Field(default_factory=list)
    consequences: str
    reversible: bool
    reversibility: str
    verification: str
    # Hash of the exact actions previewed. Applying needs the same value back,
    # so nothing can run that the user has not seen.
    fingerprint: str = ""


class RepairOutcome(StrEnum):
    DRY_RUN = "dry_run"
    VERIFIED = "verified"
    NOT_VERIFIED = "not_verified"
    FAILED = "failed"
    UNDONE = "undone"


class RepairRecord(Model):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    created_at: datetime = Field(default_factory=utcnow)
    plan_id: str
    title: str
    project_path: str
    actions: list[str]
    outcome: RepairOutcome
    message: str
    verification: list[Evidence] = Field(default_factory=list)
    backup_path: str | None = None
    target_path: str | None = None
    result_hash: str | None = None
    can_undo: bool = False
    scan_id: str | None = None


class Explanation(Model):
    rule_id: str
    title: str
    confidence: Confidence
    matched: str
    meaning: str
    likely_cause: str
    why: str
    verify: list[RepairStep]
    next_steps: list[RepairStep]
    context: list[Evidence] = Field(default_factory=list)
    docs_url: str | None = None


class ExplainResult(Model):
    recognised: bool
    message: str
    explanations: list[Explanation] = Field(default_factory=list)
