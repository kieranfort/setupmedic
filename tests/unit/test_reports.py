from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.support import Machine, copy_fixture

from devsetup_doctor.core.models import Evidence, RepairOutcome, RepairRecord
from devsetup_doctor.core.redact import Redactor
from devsetup_doctor.reports import ReportFormat, build_report, render


@pytest.fixture
def scanned(tmp_path: Path, machine: Machine, scan):  # type: ignore[no-untyped-def]
    machine.add_python("3.12.4")
    return scan(copy_fixture("python-app", tmp_path / "home" / "ada" / "app"))


@pytest.mark.parametrize("format", list(ReportFormat))
def test_contents_and_redaction(scanned, tmp_path: Path, format: ReportFormat) -> None:
    home = str(tmp_path / "home" / "ada")
    record = RepairRecord(
        plan_id="p",
        title="Create a virtual environment",
        project_path=scanned.project.path,
        actions=[],
        outcome=RepairOutcome.VERIFIED,
        message=f"Created {home}/app/.venv",
        backup_path=f"{home}/backup",
    )
    private = render(
        build_report(scanned, [record], Redactor(home, "ada", scanned.project.path)), format
    )
    assert home not in private and "sample-api" in private
    assert "no virtual environment" in private and "Create a virtual environment" in private
    assert "3.12.4" in private
    full = render(build_report(scanned, [], None), format)
    path = (
        json.dumps(scanned.project.path)[1:-1]
        if format == ReportFormat.JSON
        else scanned.project.path
    )
    assert path in full


def test_json_is_valid_and_versioned(scanned) -> None:
    data = json.loads(render(build_report(scanned, [], None), ReportFormat.JSON))
    assert data["schema_version"] == 1
    assert data["scan"]["counts"]["failed"] == scanned.counts.failed
    assert "repair" not in data["scan"]["findings"][0]


def test_hostile_text_is_escaped(scanned) -> None:
    attack = "<script>alert(1)</script>"
    finding = scanned.problems[0]
    finding.title = attack
    finding.evidence = [Evidence(label=attack, value=f"``` {attack} |")]
    page = render(build_report(scanned, [], None), ReportFormat.HTML)
    assert "<script" not in page and "&lt;script&gt;" in page
    markdown = render(build_report(scanned, [], None), ReportFormat.MARKDOWN)
    assert f"### {attack}" not in markdown
    assert "```` ``` <script>" in markdown  # A longer fence keeps it inside the code span.
