from __future__ import annotations

import sys
from pathlib import Path

import pytest
from tests.support import TIMEOUT, Machine, evidence, find, python_reply, result

from devsetup_doctor.core.models import Category, ScanKind, Severity, Status, Topic
from devsetup_doctor.core.registry import Registry, check, registry


def tool(scan, tool_id):  # type: ignore[no-untyped-def]
    return next(t for t in scan.tools if t.id == tool_id)


def test_empty_machine_reports_nothing_as_installed(scan) -> None:
    s = scan()
    assert all(t.state == "not_found" for t in s.tools)
    assert find(s, "python.installed").status == Status.WARNING
    assert find(s, "node.installed").status == Status.NOT_APPLICABLE
    assert find(s, "git.installed").status == Status.WARNING
    # Nothing was tested, so nothing may claim to have passed.
    assert find(s, "tools.working").status == Status.SKIPPED


def test_detects_versions_and_locations(machine: Machine, scan) -> None:
    path = machine.add_python("3.13.1")
    machine.add_node("22.12.0")
    machine.add("go", "go version go1.23.4 linux/amd64")
    machine.add("java", result(stderr='openjdk version "21.0.5" 2024-10-15'))
    machine.add("rustc", "rustc 1.83.0 (90b35a623 2024-11-26)")
    machine.add("docker", "Docker version 27.4.0, build bde2b89")
    s = scan()
    assert (tool(s, "python").version, tool(s, "python").path) == ("3.13.1", str(path))
    assert tool(s, "node").version == "22.12.0"
    assert tool(s, "go").version == "1.23.4"
    assert tool(s, "java").version == "21.0.5"
    assert tool(s, "rust").version == "1.83.0"
    assert tool(s, "docker").version == "27.4.0"


def test_hanging_and_failing_tools_are_broken(machine: Machine, scan) -> None:
    machine.add("uv", TIMEOUT)
    machine.add("poetry", result("Traceback", code=1))
    s = scan()
    assert tool(s, "uv").state == tool(s, "poetry").state == "broken"
    assert find(s, "tools.working:uv").status == Status.WARNING
    assert "exit code 1" in find(s, "tools.working:poetry").description


def test_mac_java_placeholder_is_not_java(machine: Machine, scan) -> None:
    machine.add("java", result("Unable to locate a Java Runtime.", code=1))
    assert tool(scan(), "java").state == "not_found"


def test_tool_outside_path(machine: Machine, scan) -> None:
    hidden = machine.home / ".local" / "bin"
    machine.add("uv", "uv 0.9.0", hidden)
    machine.env.bin_dirs = (hidden,)
    s = scan()
    assert tool(s, "uv").state == "not_on_path"
    f = find(s, "path.unreachable:uv")
    assert f.status == Status.WARNING and f.repair and f.repair.kind == "path_add"


def test_first_match_on_path_is_selected(machine: Machine, scan) -> None:
    second = machine.root / "second"
    first = machine.add("git", "git version 2.50.0")
    machine.add("git", "git version 2.30.0", second)
    machine.set_path(machine.bin, second)
    s = scan()
    f = find(s, "path.duplicates:git")
    assert evidence(f)["Runs"] == f"{first} (2.50.0)"
    assert "2.30.0" in evidence(f)["Hidden by it"]


@pytest.mark.skipif(sys.platform == "win32", reason="needs symbolic links")
def test_links_to_one_install_are_not_duplicates(machine: Machine, scan) -> None:
    second = machine.root / "second"
    second.mkdir()
    (second / "git").symlink_to(machine.add("git", "git version 2.50.0"))
    machine.set_path(machine.bin, second)
    assert find(scan(), "path.duplicates").status == Status.PASSED


def test_malformed_and_stale_path_entries(machine: Machine, scan) -> None:
    gone = machine.bin.parent / "gone"
    machine.set_path(machine.bin, "~/bin", "relative/bin", "", gone, machine.bin)
    s = scan()
    bad = [e.value for e in find(s, "path.entries:malformed").evidence]
    assert {"~/bin", "relative/bin"} <= set(bad) and len(bad) == 3
    stale = find(s, "path.entries:stale").evidence
    assert "Listed more than once" in [e.label for e in stale]
    assert str(gone) in [e.value for e in stale]


def test_empty_path(machine: Machine, scan) -> None:
    machine.set_path()
    assert find(scan(), "path.entries").status == Status.FAILED


def test_end_of_life_python_suggests_installed_replacement(machine: Machine, scan) -> None:
    machine.add_python("3.8.10")
    machine.add_python("3.13.1", "python3.13")
    f = find(scan(), "python.lifecycle")
    assert f.status == Status.WARNING
    assert "3.13.1" in f.recommendation and f.repair and f.repair.kind == "switch_python"


def test_unknown_release_is_skipped_not_passed(machine: Machine, scan) -> None:
    machine.add_python("3.99.0")
    machine.add_node("99.0.0")
    s = scan()
    assert find(s, "python.lifecycle").status == Status.SKIPPED
    assert find(s, "node.lifecycle").status == Status.SKIPPED


def test_pip_for_another_python(machine: Machine, scan) -> None:
    machine.add_python("3.13.1")
    machine.add("pip3", "pip 24.3 from /usr/lib/python3/site-packages/pip (python 3.11)")
    f = find(scan(), "python.pip")
    assert f.status == Status.WARNING and "3.11, not 3.13" in f.title


def test_python_names_that_disagree(machine: Machine, scan) -> None:
    machine.add_python("3.13.1", "python3")
    machine.add_python("3.10.2", "python")
    assert find(scan(), "python.command").status == Status.WARNING


def test_broken_active_environment(machine: Machine, scan) -> None:
    machine.env.virtual_env = str(machine.root / "deleted")
    assert find(scan(), "python.active_environment").status == Status.FAILED


def test_node_without_npm(machine: Machine, scan) -> None:
    machine.add_node("22.12.0", npm=None)
    f = find(scan(), "node.installed")
    assert f.status == Status.WARNING and "npm" in f.title


def test_git_identity_never_records_values(machine: Machine, scan) -> None:
    def git(args: tuple[str, ...]) -> str:
        return "git version 2.50.0" if "--version" in args else "Ada Secret <ada@example.com>"

    machine.add("git", git)
    s = scan()
    assert find(s, "git.identity").status == Status.PASSED
    assert "Ada" not in s.model_dump_json() and "ada@example.com" not in s.model_dump_json()


def test_docker_not_running(machine: Machine, scan) -> None:
    machine.add(
        "docker", lambda a: "Docker version 27.4.0" if a[1] == "--version" else result(code=1)
    )
    assert find(scan(), "tools.docker_running").status == Status.WARNING


def test_macos_app_without_shell_command(machine: Machine, scan) -> None:
    import plistlib

    contents = machine.root / "Applications" / "Zed.app" / "Contents"
    contents.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "0.180.0"}))
    machine.env.os = "macos"
    machine.env.app_dirs = (machine.root / "Applications",)
    if sys.platform == "win32":
        pytest.skip("macOS path rules")
    zed = tool(scan(), "zed")
    assert (zed.state, zed.version) == ("not_on_path", "0.180.0")


def test_versions_from_version_managers_are_found(machine: Machine, scan) -> None:
    machine.add_node("16.20.0")
    (machine.home / ".nvm" / "versions" / "node" / "v26.1.0").mkdir(parents=True)
    f = find(scan(), "node.lifecycle")
    assert "26.1.0" in f.recommendation


def test_disabled_checks_do_not_run(scan) -> None:
    s = scan(disabled_checks=["git", "python.pip"])
    assert not [f for f in s.findings if f.category == Category.GIT or f.check_id == "python.pip"]


def test_a_crashing_check_is_skipped_and_hides_nothing(machine: Machine) -> None:
    from devsetup_doctor.core.engine import DiagnosticEngine

    checks = Registry()
    common = {"category": Category.SYSTEM, "topic": Topic.TOOLING, "scope": ScanKind.SYSTEM}

    @check("test.crash", "Crash", into=checks, **common)
    def crash(c, ctx):  # type: ignore[no-untyped-def]
        raise RuntimeError("contains a secret value")

    @check("test.fine", "Fine", into=checks, **common)
    def fine(c, ctx):  # type: ignore[no-untyped-def]
        yield c.finding(Status.PASSED, "Fine", "")

    s = DiagnosticEngine(environment=machine.env, runner=machine.runner, registry=checks).scan()
    assert find(s, "test.crash").status == Status.SKIPPED
    assert find(s, "test.fine").status == Status.PASSED
    assert "secret value" not in s.model_dump_json()


def test_registry_rejects_duplicates_and_is_documented() -> None:
    assert len({c.id for c in registry}) == len(registry) > 25
    matrix = (Path(__file__).parents[2] / "docs" / "diagnostics.md").read_text(encoding="utf-8")
    assert [c.id for c in registry if f"`{c.id}`" not in matrix] == []


def test_problems_explain_themselves(machine: Machine, scan) -> None:
    machine.add_python("3.8.10")
    machine.add_node("16.0.0")
    machine.set_path(machine.bin, "~/bin", "/no/such/folder")
    for f in scan().problems:
        assert f.explanation and f.recommendation and f.evidence, f.id
        assert f.severity in Severity


def test_python_probe_uses_isolated_mode(machine: Machine, scan) -> None:
    machine.add("python3", lambda a: python_reply("3.13.1") if "-c" in a else "Python 3.13.1")
    scan()
    probes = [c for c in machine.runner.calls if "-c" in c and "python" in Path(c[0]).name]
    assert probes and all(c[1] == "-I" for c in probes)
