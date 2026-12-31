"""Starts the real server in its own process and follows a whole rescue."""

from __future__ import annotations

import re
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

# The same start-up as `devdoctor`, but treated as a normal user. CI's Windows
# machines run as administrator, where repairs are refused.
_START = """
from devsetup_doctor.core import process
process.is_elevated = lambda: False
from devsetup_doctor.cli import main
main()
"""


@pytest.fixture
def launch_link() -> Iterator[str]:
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", _START, "ui", "--no-browser"],
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdout
    try:
        for line in process.stdout:
            if found := re.search(r"http://127\.0\.0\.1:\d+/auth\?token=\S+", line):
                yield found.group(0)
                break
        else:
            raise AssertionError("The server didn't print its link")
    finally:
        process.terminate()
        process.wait(timeout=15)


def test_rescue_through_the_running_server(launch_link: str, repository: Path) -> None:
    (repository / "requirements.txt").write_text("flask\n")
    base = launch_link.split("/auth")[0]
    with httpx.Client(base_url=base, headers={"X-DevDoctor": "1"}, timeout=90) as client:
        assert client.get("/api/state").status_code == 401
        assert client.get(launch_link).status_code == 303
        path = client.post("/api/projects", json={"path": str(repository)}).json()["path"]

        job = client.post("/api/scans", json={"kind": "project", "project_path": path}).json()
        while job["state"] == "running":
            time.sleep(0.1)
            job = client.get(f"/api/jobs/{job['id']}").json()
        scan = job["scan"]
        assert scan["counts"]["failed"] >= 1

        plans = client.get(f"/api/scans/{scan['id']}/repairs").json()["plans"]
        plan = next(p for p in plans if p["kind"] == "create_venv")
        done = client.post(
            "/api/repairs/apply",
            json={
                "project_path": path,
                "plan_id": plan["id"],
                "fingerprint": plan["fingerprint"],
                "approved": True,
            },
        ).json()
        assert done["record"]["outcome"] == "verified"
        assert (repository / ".venv" / "pyvenv.cfg").exists()

        history = client.get("/api/scans").json()
        assert "project.python.venv" in [r["id"] for r in history[0]["resolved_findings"]]


def test_server_is_only_reachable_from_this_computer(launch_link: str) -> None:
    port = int(launch_link.split(":")[2].split("/")[0])
    try:
        address = socket.gethostbyname(socket.gethostname())
    except OSError:
        pytest.skip("This computer has no network address")
    if address.startswith("127."):
        pytest.skip("This computer has no network address")
    with pytest.raises(OSError):
        socket.create_connection((address, port), timeout=2).close()
