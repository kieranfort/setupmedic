from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.support import copy_fixture
from typer.testing import CliRunner

from devsetup_doctor import __version__, cli

runner = CliRunner()


def run(*args: str, stdin: str | None = None):  # type: ignore[no-untyped-def]
    return runner.invoke(cli.app, list(args), input=stdin)


@pytest.fixture
def broken(repository: Path) -> str:
    (repository / "requirements.txt").write_text("flask\n")
    return str(repository)


def test_welcome_help_and_version() -> None:
    assert "devdoctor rescue" in run().stdout
    for command in (
        "scan",
        "project",
        "rescue",
        "explain",
        "fix",
        "report",
        "history",
        "ui",
        "version",
    ):
        assert run(command, "--help").exit_code == 0
        assert command in run("--help").stdout
    assert __version__ in run("version").stdout
    assert json.loads(run("version", "--json").stdout)["version"] == __version__


def test_scan_json_then_history(tmp_path: Path) -> None:
    done = run("scan", "--json")
    data = json.loads(done.stdout)
    assert done.exit_code == (1 if data["counts"]["failed"] else 0)
    assert json.loads(run("history", "--json").stdout)[0]["id"] == data["id"]
    assert run("history", "--clear", "--yes").exit_code == 0
    assert "No scans yet" in run("history").stdout


def test_project_exit_code_and_modes(broken: str) -> None:
    normal = run("project", broken)
    assert normal.exit_code == 1 and "no virtual environment" in normal.stdout
    quiet, verbose = run("project", broken, "-q").stdout, run("project", broken, "-v").stdout
    assert len(quiet) < len(normal.stdout) < len(verbose)


def test_bad_path_is_a_usage_error() -> None:
    done = run("project", "/no/such/folder")
    assert done.exit_code == 2 and "doesn't exist" in done.stderr


def test_rescue_changes_nothing_without_a_terminal(broken: str) -> None:
    before = sorted(p.name for p in Path(broken).iterdir())
    done = run("rescue", broken)
    assert done.exit_code == 1 and "Nothing was changed" in done.stdout
    assert sorted(p.name for p in Path(broken).iterdir()) == before
    data = json.loads(run("rescue", broken, "--json").stdout)
    assert data["scan"]["groups"] and data["repairs"]


def test_fix_needs_approval_then_works_and_undoes(broken: str) -> None:
    ignore = Path(broken) / ".gitignore"
    ignore.write_text("*.log\n")
    listed = json.loads(run("fix", broken, "--json").stdout)
    plan_id = next(p["id"] for p in listed if p["kind"] == "gitignore_add")
    assert run("fix", broken, "--apply", plan_id, "--dry-run").exit_code == 0
    assert run("fix", broken, "--apply", plan_id).exit_code == 3
    assert ignore.read_text() == "*.log\n"
    done = run("fix", broken, "--apply", plan_id, "--yes", "--json")
    record = json.loads(done.stdout)
    assert done.exit_code == 0 and record["outcome"] == "verified"
    assert run("fix", "--undo", record["id"]).exit_code == 0
    assert ignore.read_text() == "*.log\n"
    assert run("fix", broken, "--apply", "nonsense", "--yes").exit_code == 3


def test_explain_from_argument_and_input() -> None:
    assert "express" in run("explain", "Error: Cannot find module 'express'").stdout
    piped = run("explain", "--json", stdin="zsh: command not found: pnpm\n")
    assert json.loads(piped.stdout)["recognised"] is True
    assert run("explain", "nothing recognisable").exit_code == 1
    assert run("explain", stdin="").exit_code == 2


def test_report_formats_and_overwriting(tmp_path: Path) -> None:
    project = str(copy_fixture("node-app", tmp_path / "app"))
    target = tmp_path / "report.html"
    assert run("report", project, "-f", "html", "-o", str(target)).exit_code == 0
    assert target.read_text(encoding="utf-8").startswith("<!doctype html>")
    assert run("report", project, "-o", str(target)).exit_code == 2
    assert run("report", project, "-o", str(target), "--force").exit_code == 0
    assert project not in run("report", project).stdout
    assert (
        json.loads(run("report", project, "-f", "json", "--no-redact").stdout)["redacted"] is False
    )
