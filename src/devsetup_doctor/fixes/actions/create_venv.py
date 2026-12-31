from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path

from devsetup_doctor.core.models import ActionPreview
from devsetup_doctor.fixes.actions.base import ActionError, ActionResult, ApplyContext


@dataclass(frozen=True)
class CreateVenv:
    python: str
    version: str
    target: Path

    @property
    def argv(self) -> list[str]:
        # The standard library's venv module works offline. Isolated mode stops
        # files in the project from being imported in its place.
        return [self.python, "-I", "-m", "venv", str(self.target)]

    def preview(self) -> ActionPreview:
        return ActionPreview(
            type="command",
            summary=f"Create {self.target.name} using Python {self.version}",
            command=self.argv,
            path=str(self.target),
        )

    def state(self) -> str:
        return f"{shlex.join(self.argv)}|exists={self.target.exists()}"

    def apply(self, context: ApplyContext) -> ActionResult:
        if self.target.exists() or self.target.is_symlink():
            raise ActionError(f"{self.target.name} already exists, so nothing was changed.")
        result = context.runner.run(self.argv, timeout=180)
        if result.outcome == "timeout":
            raise ActionError("Creating the environment took too long and was stopped.")
        if not result.ok:
            hint = " The Python installation may be missing its venv component."
            raise ActionError(
                "Python couldn't create the environment."
                + (hint if "ensurepip" in result.text else "")
            )
        return ActionResult(f"Created {self.target.name}.", self.target)
