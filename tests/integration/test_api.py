from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from src.api.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health_check_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


def test_audit_trigger_and_metrics_flow(client, monkeypatch):
    dispatched = []
    monkeypatch.setattr(
        "src.api.routes.audits.execute_audit_workflow_task",
        SimpleNamespace(delay=lambda *args: dispatched.append(args)),
    )

    # 1. Trigger Audit
    res = client.post("/api/v1/audits/trigger", json={
        "repo_path": ".",
        "repo_name": "test/api-repo"
    })
    assert res.status_code == 200
    audit_id = res.json()["audit_session_id"]
    assert audit_id is not None
    assert dispatched == [(audit_id, ".", "test/api-repo", None)]

    # 2. Query Audit Status
    res_get = client.get(f"/api/v1/audits/{audit_id}")
    assert res_get.status_code == 200
    assert res_get.json()["id"] == audit_id

    # 3. List Repositories
    res_repos = client.get("/api/v1/repositories/")
    assert res_repos.status_code == 200
    assert len(res_repos.json()) >= 1

    # 4. Check Metrics
    res_metrics = client.get("/api/v1/metrics/")
    assert res_metrics.status_code == 200
    assert "total_audits_evaluated" in res_metrics.json()
