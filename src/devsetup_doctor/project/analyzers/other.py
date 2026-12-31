"""Basic recognition for ecosystems without deep diagnostics."""

from __future__ import annotations

import json
import re
import tomllib

from devsetup_doctor.project.facts import Constraint, ProjectFacts
from devsetup_doctor.project.files import UnsafeFile

_NAMED = {
    "Go": ("go.mod",),
    "Rust": ("Cargo.toml",),
    "Java": ("pom.xml", "build.gradle", "build.gradle.kts"),
    "Docker": (
        "Dockerfile",
        "compose.yaml",
        "compose.yml",
        "docker-compose.yml",
        "docker-compose.yaml",
    ),
    ".NET": ("global.json",),
}
RUNTIME_TOOLS = {"Go": "go", "Rust": "rust", "Java": "java", "Docker": "docker", ".NET": "dotnet"}


def analyze(facts: ProjectFacts) -> None:
    for kind, names in _NAMED.items():
        present = [name for name in names if facts.files.exists(name)]
        if kind == ".NET":
            present += sorted(
                p.name
                for ext in ("sln", "slnx", "csproj", "fsproj")
                for p in facts.root.glob(f"*.{ext}")
            )[:5]
        if not present:
            continue
        facts.partial_types.append(kind)
        for name in present:
            error: str | None = None
            try:
                if name == "go.mod":
                    text = facts.files.read(name)
                    version = re.search(r"^go\s+(\d+\.\d+(?:\.\d+)?)", text, re.MULTILINE)
                    if version:
                        facts.constraints["go"] = Constraint(f">={version[1]}", name)
                elif name == "Cargo.toml":
                    package = tomllib.loads(facts.files.read(name)).get("package")
                    rust = package.get("rust-version") if isinstance(package, dict) else None
                    if isinstance(rust, str):
                        facts.constraints["rust"] = Constraint(f">={rust}", name)
                elif name == "global.json":
                    json.loads(facts.files.read(name))
            except tomllib.TOMLDecodeError as exc:
                where = re.search(r"\(at .*\)", str(exc))
                error = f"Invalid TOML {where.group(0) if where else ''}".strip()
            except json.JSONDecodeError as exc:
                error = f"Invalid JSON on line {exc.lineno}, column {exc.colno}"
            except (OSError, UnsafeFile, UnicodeDecodeError):
                error = "The file could not be read"
            facts.record(name, kind, error)
