from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from devsetup_doctor.core.models import ActionPreview
from devsetup_doctor.core.process import CommandRunner


class ActionError(Exception):
    """The action was refused or failed. The message is safe to show."""


@dataclass(frozen=True)
class ApplyContext:
    runner: CommandRunner
    backup_dir: Path


@dataclass(frozen=True)
class ActionResult:
    message: str
    target: Path
    backup: Path | None = None
    result_hash: str | None = None


class Action(Protocol):
    """Something DevSetup Doctor is able to do after the user approves it."""

    def preview(self) -> ActionPreview: ...

    def state(self) -> str:
        """Describes what the action depends on, so stale previews are caught."""
        ...

    def apply(self, context: ApplyContext) -> ActionResult: ...
