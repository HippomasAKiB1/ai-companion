import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["stage"] == "production"

def test_get_tasks_empty():
    response = client.get("/api/user-tasks/test_user")
    assert response.status_code == 200
    assert "tasks" in response.json()
