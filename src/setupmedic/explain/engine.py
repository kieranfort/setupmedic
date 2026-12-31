"""Matches pasted errors against known patterns. Works entirely offline."""

from __future__ import annotations

import re
import sys

from packaging.utils import canonicalize_name

from setupmedic.core.environment import Environment
from setupmedic.core.models import (
    Confidence,
    Evidence,
    ExplainResult,
    Explanation,
    RepairStep,
)
from setupmedic.core.redact import Redactor
from setupmedic.explain.models import Rule, Step
from setupmedic.explain.rules import RULES
from setupmedic.fixes.guidance import activate_command
from setupmedic.project.facts import ProjectFacts

MAX_INPUT = 200_000
_MAX_LINE = 2_000
_MAX_RESULTS = 3
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_ORDER = {Confidence.CONFIRMED: 0, Confidence.PROBABLE: 1, Confidence.POSSIBLE: 2}

# Packages whose import name differs from the name you install.
_DISTRIBUTIONS = {
    "bs4": "beautifulsoup4",
    "cv2": "opencv-python",
    "crypto": "pycryptodome",
    "dateutil": "python-dateutil",
    "docx": "python-docx",
    "dotenv": "python-dotenv",
    "fitz": "PyMuPDF",
    "git": "GitPython",
    "jose": "python-jose",
    "jwt": "PyJWT",
    "magic": "python-magic",
    "mysqldb": "mysqlclient",
    "pil": "Pillow",
    "psycopg2": "psycopg2-binary",
    "rest_framework": "djangorestframework",
    "serial": "pyserial",
    "skimage": "scikit-image",
    "sklearn": "scikit-learn",
    "slugify": "python-slugify",
    "telegram": "python-telegram-bot",
    "yaml": "PyYAML",
}


def distribution_for(module: str) -> str:
    top = module.split(".")[0]
    return _DISTRIBUTIONS.get(top.lower(), top)


def _values(rule: Rule, match: re.Match[str], env: Environment) -> dict[str, str]:
    values = dict(rule.defaults)
    values.update({k: v for k, v in match.groupdict().items() if v})
    windows = env.os == "windows"
    if (
        "module" in values
        and "package" not in match.groupdict()
        and values["module"] != rule.defaults.get("module")
    ):
        values["package"] = distribution_for(values["module"])
    port = values.get("port", "PORT")
    values.update(
        python="python" if windows else "python3",
        activate=activate_command(env),
        locate="where.exe" if windows else "command -v",
        port_command=f"netstat -ano | findstr :{port}"
        if windows
        else f"lsof -nP -iTCP:{port} -sTCP:LISTEN",
    )
    return values


def _fill(text: str, values: dict[str, str]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), text)


def _steps(steps: tuple[Step, ...], values: dict[str, str]) -> list[RepairStep]:
    return [
        RepairStep(title=_fill(title, values), command=_fill(command, values) if command else None)
        for title, command in steps
    ]


def _project_context(
    rule: Rule, values: dict[str, str], facts: ProjectFacts
) -> tuple[list[Evidence], str | None]:
    """What the selected project says about this error: (evidence, sharper cause)."""
    evidence: list[Evidence] = []
    if rule.id == "python.module_not_found" and facts.python:
        module, package = values["module"].split(".")[0], values["package"]
        if module in sys.stdlib_module_names:
            return (
                [Evidence(label=module, value="Part of Python's standard library")],
                f"`{module}` comes with Python, so your Python installation is incomplete or is a version that doesn't include it.",
            )
        key = canonicalize_name(package)
        sources = [d.source for d in facts.python.dependencies if canonicalize_name(d.name) == key]
        venv = facts.python.venv
        installed = venv.packages.get(key) if venv and venv.usable else None
        evidence += [
            Evidence(label="Listed in the project", value=", ".join(sources) or "No"),
            Evidence(
                label="Project environment",
                value="None found"
                if not venv
                else venv.name
                if venv.usable
                else f"{venv.name} (broken)",
            ),
            Evidence(label="Installed there", value=installed.version if installed else "No"),
        ]
        if installed and venv:
            cause = f"`{package}` is installed in {venv.name}, so the program was run with a different Python."
        elif venv and not venv.usable:
            cause = (
                f"The project's environment ({venv.name}) is broken, so its packages can't be used."
            )
        elif not venv and facts.python.manager == "pip":
            cause = "The project has no virtual environment, so its packages have probably never been installed."
        elif sources:
            cause = f"The project lists `{package}`, but it hasn't been installed yet."
        else:
            cause = (
                f"The project doesn't list `{package}` as a requirement, so it was never installed."
            )
        return evidence, cause
    if rule.id == "node.module_not_found" and facts.node:
        name = values["package"]
        declared = next((d for d in facts.node.dependencies if d.name == name), None)
        present = (facts.root / "node_modules" / name / "package.json").is_file()
        evidence += [
            Evidence(label="Listed in package.json", value=declared.spec if declared else "No"),
            Evidence(label="In node_modules", value="Yes" if present else "No"),
        ]
        if not facts.node.has_node_modules:
            cause = "The project's packages haven't been installed. There's no node_modules folder."
        elif declared and not present:
            cause = f"package.json lists `{name}`, but it hasn't been installed yet."
        elif not declared and not present:
            cause = f"`{name}` isn't listed in package.json, so it was never installed."
        else:
            return evidence, None
        return evidence, cause
    if rule.id in ("node.binary_missing", "node.eresolve", "node.engine") and facts.node:
        evidence += [
            Evidence(
                label="node_modules",
                value="Present" if facts.node.has_node_modules else "Not found",
            ),
            *(Evidence(label=c.source, value=c.spec) for c in facts.node.constraints),
        ]
    return evidence, None


# How each manager installs what's listed, and adds something that isn't.
_MANAGERS = {
    "uv": ("uv sync", "uv add"),
    "poetry": ("poetry install", "poetry add"),
    "pdm": ("pdm install", "pdm add"),
}


def _fixes(
    rule: Rule, values: dict[str, str], env: Environment, facts: ProjectFacts | None
) -> tuple[Step, ...]:
    """The rule's steps, adjusted to what the project actually has."""
    if rule.id != "python.module_not_found" or not facts or not facts.python:
        return rule.next_steps
    if commands := _MANAGERS.get(facts.python.manager.lower()):
        install, add = commands
        return (
            ("Install the project's packages", install),
            ("If it's still missing, add it to the project", f"{add} {{package}}"),
        )
    venv = facts.python.venv
    if not venv:
        return (("Create a virtual environment", "{python} -m venv .venv"), *rule.next_steps)
    if not venv.usable:
        return (
            ("Repair the broken environment first. Fixes has the steps", None),
            *rule.next_steps,
        )
    values["activate"] = activate_command(env, venv.name)
    return rule.next_steps


def explain(
    text: str, env: Environment | None = None, facts: ProjectFacts | None = None
) -> ExplainResult:
    env = env or Environment.current()
    # Errors are usually at the end, so keep the end when input is too long.
    text = _ANSI.sub("", text[-MAX_INPUT:]).replace("\r\n", "\n")
    # Matching slows down with the square of a line's length.
    text = "\n".join(line[:_MAX_LINE] for line in text.split("\n"))
    if not text.strip():
        return ExplainResult(recognised=False, message="Paste an error message to explain.")

    matches = [(rule, match) for rule in RULES if (match := rule.search(text))]
    hidden = {rule_id for rule, _ in matches for rule_id in rule.supersedes}
    matches = [(rule, match) for rule, match in matches if rule.id not in hidden]
    matches.sort(key=lambda item: (_ORDER[item[0].confidence], item[1].start()))

    redactor = Redactor.for_environment(env)
    explanations = []
    for rule, match in matches[:_MAX_RESULTS]:
        values = _values(rule, match, env)
        evidence, cause = _project_context(rule, values, facts) if facts else ([], None)
        start = text.rfind("\n", 0, match.start()) + 1
        end = text.find("\n", match.end())
        line = text[start : end if end != -1 else None].strip()
        explanations.append(
            Explanation(
                rule_id=rule.id,
                title=_fill(rule.title, values),
                confidence=rule.confidence,
                matched=redactor.text(line)[:400],
                meaning=_fill(rule.meaning, values),
                likely_cause=cause or _fill(rule.likely_cause, values),
                why=_fill(rule.why, values),
                verify=_steps(rule.verify, values),
                next_steps=_steps(_fixes(rule, values, env, facts), values),
                context=evidence,
                docs_url=rule.docs_url,
            )
        )
    if not explanations:
        return ExplainResult(
            recognised=False,
            message=(
                "This error isn't one SetupMedic knows, so it won't guess. Try including the "
                "last 20 lines of output, or scan the project to look for problems directly."
            ),
        )
    count = len(explanations)
    return ExplainResult(
        recognised=True,
        message="Recognised this error." if count == 1 else f"Recognised {count} errors.",
        explanations=explanations,
    )
