"""Reads JavaScript and TypeScript project files."""

from __future__ import annotations

import json
import re
from typing import Any

from devsetup_doctor.core.models import Dependency
from devsetup_doctor.project.facts import Constraint, NodeProject, ProjectFacts
from devsetup_doctor.project.files import UnsafeFile

LOCKFILES = {
    "package-lock.json": "npm",
    "npm-shrinkwrap.json": "npm",
    "yarn.lock": "Yarn",
    "pnpm-lock.yaml": "pnpm",
    "bun.lock": "Bun",
    "bun.lockb": "Bun",
}
MARKERS = ("package.json", *LOCKFILES, ".nvmrc", ".node-version", "tsconfig.json")
FRAMEWORKS = {
    "next": "Next.js",
    "react": "React",
    "nuxt": "Nuxt",
    "vue": "Vue",
    "@sveltejs/kit": "SvelteKit",
    "svelte": "Svelte",
    "@angular/core": "Angular",
    "astro": "Astro",
    "vite": "Vite",
    "express": "Express",
}
_SECTIONS = (
    ("dependencies", "main"),
    ("devDependencies", "dev"),
    ("optionalDependencies", "optional"),
)
_PACKAGE_NAME = re.compile(r"^(?:@[\w.~-]+/)?[\w.~-]+$")
_MANAGER_NAMES = {"npm": "npm", "yarn": "Yarn", "pnpm": "pnpm", "bun": "Bun"}


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _load(facts: ProjectFacts, name: str) -> dict[str, Any]:
    data = json.loads(facts.files.read(name))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def _describe(exc: Exception) -> str:
    if isinstance(exc, json.JSONDecodeError):
        return f"Invalid JSON on line {exc.lineno}, column {exc.colno}"
    if isinstance(exc, UnicodeDecodeError):
        return "The file is not valid UTF-8 text"
    if isinstance(exc, RecursionError):
        return "The file is nested too deeply"
    if isinstance(exc, UnsafeFile | ValueError):
        return str(exc)
    return "The file could not be read"


def _read_manifest(facts: ProjectFacts, node: NodeProject) -> None:
    data = node.manifest = _load(facts, "package.json")
    if isinstance(data.get("name"), str) and data["name"]:
        facts.name = data["name"]
    engine = _mapping(data.get("engines")).get("node")
    if isinstance(engine, str):
        node.constraints.append(Constraint(engine, "package.json"))
    declared = data.get("packageManager")
    if isinstance(declared, str) and declared:
        node.declared_manager = declared.split("+")[0]
    for section, group in _SECTIONS:
        value = data.get(section, {})
        if not isinstance(value, dict):
            raise ValueError(f"'{section}' must be an object")
        for name, spec in value.items():
            if not _PACKAGE_NAME.match(name) or not isinstance(spec, str):
                raise ValueError(f"'{section}' contains an invalid entry")
            node.dependencies.append(
                Dependency(
                    name=name,
                    spec=re.sub(r"(\w+://)[^/\s@]+@", r"\1", spec),
                    group=group,
                    source="package.json",
                )
            )


def _read_version_file(facts: ProjectFacts, node: NodeProject, name: str) -> None:
    text = facts.files.read(name).strip()
    first = text.splitlines()[0].split("#")[0].strip() if text else ""
    if not first:
        raise ValueError("The file is empty")
    if re.match(r"^v?\d+(\.\d+){0,2}$", first):
        node.constraints.append(Constraint(first.lstrip("v"), name))
    elif not re.match(r"^(lts/[\w*-]+|node|stable|system|latest)$", first, re.IGNORECASE):
        raise ValueError("Expected a version such as 22 or lts/*")


def _read_package_lock(facts: ProjectFacts, node: NodeProject, name: str) -> None:
    data = _load(facts, name)
    root = _mapping(_mapping(data.get("packages")).get(""))
    if root:
        node.lock_root = {
            dep: str(spec)
            for section, _ in _SECTIONS
            for dep, spec in _mapping(root.get(section)).items()
        }


def _read_installed(facts: ProjectFacts, node: NodeProject) -> None:
    for dependency in node.dependencies:
        name = f"node_modules/{dependency.name}/package.json"
        try:
            # pnpm links packages into its own store, which stays in the project.
            manifest = _load(facts, name)
        except (OSError, ValueError, UnsafeFile, RecursionError):
            continue
        node.installed[dependency.name] = {
            "version": str(manifest.get("version", "")),
            "engines": _mapping(manifest.get("engines")),
            "peerDependencies": _mapping(manifest.get("peerDependencies")),
            "peerDependenciesMeta": _mapping(manifest.get("peerDependenciesMeta")),
        }


def analyze(facts: ProjectFacts) -> None:
    present = [name for name in MARKERS if facts.files.exists(name)]
    if not set(present) - {"tsconfig.json"}:
        return
    node = facts.node = NodeProject()
    for name in present:
        try:
            if name == "package.json":
                _read_manifest(facts, node)
            elif name in (".nvmrc", ".node-version"):
                _read_version_file(facts, node, name)
            elif name in LOCKFILES:
                node.lockfiles.append(name)
                if LOCKFILES[name] == "npm":
                    _read_package_lock(facts, node, name)
            facts.record(name, "Node.js")
        except (OSError, ValueError, UnsafeFile, RecursionError) as exc:
            facts.record(name, "Node.js", _describe(exc))

    names = {d.name for d in node.dependencies}
    typescript = "typescript" in names or "tsconfig.json" in present
    facts.types.append("TypeScript" if typescript else "JavaScript")
    facts.frameworks += [label for key, label in FRAMEWORKS.items() if key in names]

    if node.declared_manager:
        key = node.declared_manager.split("@")[0].lower()
        node.manager = _MANAGER_NAMES.get(key, key)
        node.manager_evidence = "packageManager in package.json"
    elif node.lockfiles:
        node.manager, node.manager_evidence = LOCKFILES[node.lockfiles[0]], node.lockfiles[0]
    else:
        node.manager_evidence = "No lockfile or packageManager field"

    node.has_node_modules = (facts.root / "node_modules").is_dir()
    node.uses_pnp = facts.files.exists(".pnp.cjs")
    node.in_workspace = not node.has_node_modules and any(
        (parent / "node_modules").is_dir() and (parent / "package.json").is_file()
        for parent in list(facts.root.parents)[:3]
    )
    if node.has_node_modules:
        _read_installed(facts, node)
