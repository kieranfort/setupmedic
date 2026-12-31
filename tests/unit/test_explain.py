from __future__ import annotations

import re
import time
from pathlib import Path

import pytest
from tests.support import Machine, copy_fixture, make_venv

from setupmedic.explain.engine import explain
from setupmedic.explain.rules import RULES
from setupmedic.project.detector import inspect_project

CASES = {
    "python.module_not_found": "Traceback (most recent call last):\n  File \"app.py\", line 1\nModuleNotFoundError: No module named 'yaml'",
    "python.circular_import": "ImportError: cannot import name 'db' from partially initialized module 'app' (most likely due to a circular import)",
    "python.cannot_import_name": "ImportError: cannot import name 'escape' from 'jinja2' (/x/jinja2/__init__.py)",
    "python.externally_managed": "error: externally-managed-environment\n\n× This environment is externally managed",
    "python.requires_python": "ERROR: Package 'numpy' requires a different Python: 3.8.10 not in '>=3.10'",
    "python.no_matching_distribution": "ERROR: No matching distribution found for tensorflow",
    "python.resolution_conflict": "ERROR: ResolutionImpossible: for help visit https://pip.pypa.io",
    "python.build_failed": "ERROR: Failed building wheel for psycopg2",
    "python.no_pip": "/usr/bin/python3: No module named pip",
    "python.bad_interpreter": "zsh: /x/.venv/bin/pip: bad interpreter: /x/python3: no such file\nbad interpreter: No such file or directory",
    "python.syntax_version": "SyntaxError: invalid syntax",
    "node.local_module": "Error: Cannot find module './routes/users'",
    "node.module_not_found": "Error: Cannot find module 'express'\nRequire stack:",
    "node.eresolve": "npm error code ERESOLVE\nnpm error ERESOLVE unable to resolve dependency tree",
    "node.engine": "npm warn EBADENGINE Unsupported engine {",
    "node.lock_out_of_sync": "npm error `npm ci` can only install packages when your package.json and package-lock.json are in sync.",
    "node.missing_script": 'npm error Missing script: "start"',
    "node.no_package_json": "npm error enoent Could not read package.json: Error: ENOENT: no such file or directory, open '/x/package.json'",
    "node.binary_missing": "sh: vite: command not found",
    "node.esm": "SyntaxError: Cannot use import statement outside a module",
    "node.openssl": "Error: error:0308010C:digital envelope routines::unsupported",
    "general.command_not_found": "zsh: command not found: pnpm",
    "general.port_in_use": "Error: listen EADDRINUSE: address already in use :::3000",
    "general.npm_permission": "npm error Error: EACCES: permission denied, mkdir '/usr/local/lib/node_modules/typescript'",
    "general.docker_permission": "Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?",
    "general.git_auth": "git@github.com: Permission denied (publickey).",
    "general.not_git_repository": "fatal: not a git repository (or any of the parent directories): .git",
    "general.certificate": "ssl.SSLCertVerificationError: [SSL: CERTIFICATE_VERIFY_FAILED]",
    "general.network": "npm error code ENOTFOUND",
    "general.connection_refused": "Error: connect ECONNREFUSED 127.0.0.1:5432",
    "general.disk_full": "OSError: [Errno 28] No space left on device",
    "general.json_syntax": "npm error code EJSONPARSE",
    "general.permission_denied": "bash: ./deploy.sh: Permission denied",
    "general.no_such_file": "FileNotFoundError: [Errno 2] No such file or directory: 'data.csv'",
}


def test_every_rule_has_an_example() -> None:
    assert set(CASES) == {r.id for r in RULES}


@pytest.mark.parametrize(("rule_id", "text"), CASES.items())
def test_recognises(rule_id: str, text: str, machine: Machine) -> None:
    outcome = explain(text, machine.env)
    assert outcome.recognised and outcome.explanations[0].rule_id == rule_id
    item = outcome.explanations[0]
    assert item.meaning and item.likely_cause and item.why and item.verify and item.next_steps
    assert not re.search(r"\{\w+\}", item.model_dump_json(exclude={"matched"}))


@pytest.mark.parametrize(
    "text", ["hello there", "Segmentation fault (core dumped)", "KeyError: 'x'"]
)
def test_unknown_errors_are_not_guessed(text: str, machine: Machine) -> None:
    outcome = explain(text, machine.env)
    assert not outcome.recognised and outcome.explanations == []


def commands(item) -> list[str]:  # type: ignore[no-untyped-def]
    return [s.command for s in item.verify + item.next_steps if s.command]


def test_import_names_map_to_package_names(machine: Machine) -> None:
    item = explain("ModuleNotFoundError: No module named 'cv2.dnn'", machine.env).explanations[0]
    assert "python -m pip install opencv-python" in commands(item)


@pytest.mark.parametrize(
    "text",
    [
        "ModuleNotFoundError: No module named 'x; rm -rf ~'",
        "Error: Cannot find module 'x$(touch pwned)'",
        "zsh: command not found: x`id`",
        "sh: 1: a&&b: not found",
        'npm error Missing script: "a;id"',
        "ERROR: No matching distribution found for x|sh",
    ],
)
def test_pasted_text_cannot_inject_shell_syntax(text: str, machine: Machine) -> None:
    allowed = {r.id: r for r in RULES}
    for item in explain(text, machine.env).explanations:
        templates = [
            c for _, c in (*allowed[item.rule_id].verify, *allowed[item.rule_id].next_steps) if c
        ]
        for command, template in zip(commands(item), templates, strict=True):
            for character in ";|&$`":
                assert command.count(character) <= template.count(character)


def test_output_is_redacted(machine: Machine) -> None:
    text = f"npm error code ERESOLVE token=ghp_{'a' * 36} {machine.home}/x"
    matched = explain(text, machine.env).explanations[0].matched
    assert "ghp_" not in matched and str(machine.home) not in matched


def test_colour_codes_are_removed(machine: Machine) -> None:
    assert explain("\x1b[31mzsh: command not found: \x1b[1mpnpm\x1b[0m", machine.env).recognised


def test_project_sharpens_the_cause(tmp_path: Path, machine: Machine) -> None:
    app = copy_fixture("python-app", tmp_path / "app")
    text = "ModuleNotFoundError: No module named 'httpx'"

    def cause() -> str:
        return explain(text, machine.env, inspect_project(app)).explanations[0].likely_cause

    assert "no virtual environment" in cause()
    venv = make_venv(app)
    assert "hasn't been installed yet" in cause()
    info = next(venv.glob("lib/*/site-packages")) / "httpx-0.28.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Name: httpx\nVersion: 0.28.0\n\n")
    assert "different Python" in cause()


def test_the_steps_match_the_project(tmp_path: Path, machine: Machine) -> None:
    def commands(app: Path) -> list[str | None]:
        text = "ModuleNotFoundError: No module named 'httpx'"
        found = explain(text, machine.env, inspect_project(app)).explanations[0]
        return [step.command for step in found.next_steps]

    app = copy_fixture("python-app", tmp_path / "app")
    assert commands(app)[0] == "python3 -m venv .venv"
    make_venv(app)
    assert (commands(app)[0] or "").startswith("source .venv/")

    (tmp_path / "uv").mkdir()
    (tmp_path / "uv" / "pyproject.toml").write_text('[project]\nname = "a"\nversion = "1"\n')
    (tmp_path / "uv" / "uv.lock").write_text("version = 1\n")
    assert commands(tmp_path / "uv") == ["uv sync", "uv add httpx"]


def test_standard_library_module_is_not_a_missing_package(tmp_path: Path, machine: Machine) -> None:
    app = copy_fixture("python-app", tmp_path / "app")
    item = explain(
        "No module named x\nModuleNotFoundError: No module named '_tkinter'",
        machine.env,
        inspect_project(app),
    )
    assert "comes with Python" in item.explanations[0].likely_cause


def test_node_project_context(tmp_path: Path, machine: Machine) -> None:
    app = copy_fixture("node-app", tmp_path / "app")
    item = explain(
        "Error: Cannot find module 'react'", machine.env, inspect_project(app)
    ).explanations[0]
    assert "no node_modules" in item.likely_cause


def test_one_enormous_line_is_answered_quickly() -> None:
    start = time.monotonic()
    assert not explain("y" * 200_000).recognised
    assert explain("a." * 90_000 + "\nzsh: command not found: node").recognised
    assert time.monotonic() - start < 10
