from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING

from devsetup_doctor.core.environment import Environment
from devsetup_doctor.core.process import CommandRunner

if TYPE_CHECKING:
    from devsetup_doctor.probes.runtimes import NodeRuntime, PythonRuntime
    from devsetup_doctor.probes.tools import ToolSet
    from devsetup_doctor.project.facts import ProjectFacts


@dataclass
class ScanContext:
    """Everything a check may look at. Expensive probes run once, on first use."""

    env: Environment
    runner: CommandRunner
    project: ProjectFacts | None = None
    allow_network: bool = False

    @cached_property
    def tools(self) -> ToolSet:
        from devsetup_doctor.probes.tools import ToolSet

        return ToolSet(self.env, self.runner)

    @cached_property
    def pythons(self) -> list[PythonRuntime]:
        from devsetup_doctor.probes.runtimes import find_pythons

        return find_pythons(self.env, self.runner)

    @cached_property
    def default_python(self) -> PythonRuntime | None:
        return next((p for p in self.pythons if p.default), None)

    @cached_property
    def nodes(self) -> list[NodeRuntime]:
        from devsetup_doctor.probes.runtimes import find_nodes

        return find_nodes(self.env, self.tools["node"])

    @property
    def node_version(self) -> str | None:
        node = self.tools["node"]
        return node.version if node.path else None

    @property
    def facts(self) -> ProjectFacts:
        if self.project is None:
            raise RuntimeError("This check needs a project")
        return self.project
