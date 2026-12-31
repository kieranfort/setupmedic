"""Project files can contain text of any length. It has to stay displayable."""

from __future__ import annotations

from setupmedic.core.models import Dependency, Evidence, ProjectInfo


def test_long_project_text_is_shortened() -> None:
    long = "x" * 100_000
    assert len(ProjectInfo(name=long, path="/p").name) == 80
    assert len(Dependency(name=long, spec=long).spec) == 300
    assert Evidence(label="Found", value=long).value.endswith("…")
    assert Evidence(label="Found", value="3.12").value == "3.12"
