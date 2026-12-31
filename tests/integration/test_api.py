from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.support import Machine, copy_fixture

from devsetup_doctor.api.app import create_app
from devsetup_doctor.api.security import COOKIE
from devsetup_doctor.service import DoctorService

TOKEN = "test-token"
BASE = "http://127.0.0.1:9000"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<title>interface</title>")
    (folder / "assets" / "app.js").write_text("1")
    return folder


@pytest.fixture
def app(isolated_data: Path, machine: Machine, dist: Path):  # type: ignore[no-untyped-def]
    machine.add_python("3.12.4")
    service = DoctorService(environment=machine.env)
    engine = service.engine
    # Real engine, pretend computer.
    service.engine = lambda: _with_runner(engine(), machine)  # type: ignore[method-assign]
    return create_app(service, TOKEN, dist)


def _with_runner(engine, machine: Machine):  # type: ignore[no-untyped-def]
    engine.runner = machine.runner
    return engine


@pytest.fixture
def client(app) -> TestClient:  # type: ignore[no-untyped-def]
    return TestClient(app, base_url=BASE, headers={"X-DevDoctor": "1"}, cookies={COOKIE: TOKEN})


@pytest.fixture
def project(tmp_path: Path, client: TestClient) -> str:
    path = copy_fixture("python-app", tmp_path / "app")
    return str(client.post("/api/projects", json={"path": str(path)}).json()["path"])


def run_scan(client: TestClient, **body: object) -> dict:  # type: ignore[type-arg]
    job = client.post("/api/scans", json=body).json()
    for _ in range(200):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("scan did not finish")


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"headers": {"Host": "evil.example"}}, 403),
        ({"headers": {"Origin": "http://evil.example"}}, 403),
        ({"headers": {"Origin": "http://127.0.0.1:1234"}}, 403),
        ({"headers": {"X-DevDoctor": ""}}, 403),
        ({"cookies": {COOKIE: "wrong"}}, 401),
        ({"cookies": {}}, 401),
    ],
)
def test_requests_from_elsewhere_are_refused(app, changes: dict, status: int) -> None:  # type: ignore[no-untyped-def, type-arg]
    client = TestClient(app, base_url=BASE, cookies=changes.get("cookies", {COOKIE: TOKEN}))
    response = client.get("/api/state", headers={"X-DevDoctor": "1", **changes.get("headers", {})})
    assert response.status_code == status


def test_launch_link_starts_a_session(app) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(app, base_url=BASE)
    assert client.get("/").status_code == 401
    assert client.get("/auth?token=wrong").status_code == 401
    response = client.get(f"/auth?token={TOKEN}", follow_redirects=False)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    page = client.get("/")
    assert "interface" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]


def test_static_files_cannot_escape(client: TestClient, tmp_path: Path) -> None:
    (tmp_path / "secret.txt").write_text("secret")
    assert client.get("/assets/app.js").status_code == 200
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt"):
        response = client.get(path)
        assert response.status_code == 404 and "secret" not in response.text


def test_missing_build_is_explained(isolated_data: Path, tmp_path: Path) -> None:
    app = create_app(DoctorService(), TOKEN, tmp_path / "nothing")
    response = TestClient(app, base_url=BASE).get("/")
    assert response.status_code == 503 and "build_frontend" in response.text


def test_state_and_settings(client: TestClient) -> None:
    state = client.get("/api/state").json()
    assert state["latest_system_scan"] is None and state["projects"] == []
    assert client.patch("/api/settings", json={"theme": "dark"}).json()["theme"] == "dark"
    assert client.get("/api/state").json()["settings"]["theme"] == "dark"
    for bad in ({"theme": "plaid"}, {"unknown": 1}, {"command_timeout": 9999}):
        assert client.patch("/api/settings", json=bad).status_code == 422


def test_system_scan(client: TestClient) -> None:
    job = run_scan(client, kind="system")
    assert job["state"] == "done" and job["scan"]["counts"]["passed"] > 0
    assert client.get("/api/state").json()["latest_system_scan"]["id"] == job["scan"]["id"]


def test_project_scan_repairs_report_and_history(client: TestClient, project: str) -> None:
    assert client.post("/api/projects/latest-scan", json={"path": project}).json() is None
    scan = run_scan(client, kind="project", project_path=project)["scan"]
    assert scan["project"]["name"] == "sample-api"
    plans = client.get(f"/api/scans/{scan['id']}/repairs").json()["plans"]
    assert "create_venv" in [p["kind"] for p in plans]
    report = client.get(f"/api/scans/{scan['id']}/report?format=html")
    assert "attachment" in report.headers["content-disposition"] and project not in report.text
    assert report.headers["content-type"].startswith("text/plain")
    listed = client.get("/api/scans?query=sample").json()
    assert [s["id"] for s in listed] == [scan["id"]]
    assert client.delete(f"/api/scans/{scan['id']}").status_code == 204
    assert client.get(f"/api/scans/{scan['id']}").status_code == 404
    assert client.delete("/api/scans").status_code == 200


def test_only_chosen_folders_can_be_used(client: TestClient, tmp_path: Path) -> None:
    other = str(copy_fixture("node-app", tmp_path / "other"))
    assert (
        client.post("/api/scans", json={"kind": "project", "project_path": other}).status_code
        == 403
    )
    assert client.post("/api/explain", json={"text": "x", "project_path": other}).status_code == 403
    apply = {"project_path": other, "plan_id": "x", "fingerprint": "0" * 64, "approved": True}
    assert client.post("/api/repairs/apply", json=apply).status_code == 403


def test_projects_can_be_forgotten(client: TestClient, project: str) -> None:
    assert client.post("/api/projects/forget", json={"path": project}).status_code == 204
    assert client.get("/api/projects").json() == []
    assert Path(project).exists()


@pytest.mark.parametrize("path", ["", "/no/such/folder", str(Path.home())])
def test_unsuitable_projects_are_refused(client: TestClient, path: str) -> None:
    assert client.post("/api/projects", json={"path": path}).status_code == 422


def test_repairs_need_approval(client: TestClient, project: str) -> None:
    body = {"project_path": project, "plan_id": "create_venv", "fingerprint": "0" * 64}
    assert client.post("/api/repairs/apply", json=body).status_code == 422
    assert client.post("/api/repairs/apply", json={**body, "approved": False}).status_code == 422
    assert client.post("/api/repairs/apply", json={**body, "approved": True}).status_code == 409
    assert not (Path(project) / ".venv").exists()


def test_extra_fields_such_as_commands_are_refused(client: TestClient, project: str) -> None:
    body = {"kind": "project", "project_path": project, "command": "rm -rf /"}
    assert client.post("/api/scans", json=body).status_code == 422


def test_validation_errors_do_not_echo_input(client: TestClient) -> None:
    response = client.post("/api/explain", json={"text": ["my-secret-token"]})
    assert response.status_code == 422 and "my-secret-token" not in response.text


def test_oversized_requests_are_refused(client: TestClient) -> None:
    assert client.post("/api/explain", json={"text": "x" * 2_000_000}).status_code == 413


def test_explain(client: TestClient, project: str) -> None:
    body = {"text": "ModuleNotFoundError: No module named 'httpx'", "project_path": project}
    data = client.post("/api/explain", json=body).json()
    assert data["recognised"] and data["explanations"][0]["context"]


def test_folder_dialog(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = copy_fixture("node-app", tmp_path / "picked")
    target = "devsetup_doctor.api.routes.projects.pick_folder"
    monkeypatch.setattr(target, lambda env, runner: (True, str(path)))
    assert client.post("/api/projects/pick").json()["project"]["name"] == "picked"
    monkeypatch.setattr(target, lambda env, runner: (True, None))
    assert client.post("/api/projects/pick").json() == {"project": None, "available": True}


def test_checks_are_listed(client: TestClient) -> None:
    checks = client.get("/api/checks").json()
    assert {"id", "title", "category", "scope", "network"} == set(checks[0])


def test_unknown_addresses(client: TestClient) -> None:
    assert client.get("/api/nothing").status_code == 404
    assert client.get("/nothing").status_code == 404
