from fastapi.testclient import TestClient

from app.main import app
from app.api.v1.health import get_database_status


def test_live_health_returns_ok() -> None:
    client = TestClient(app)

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_health_returns_ok_when_database_is_connected() -> None:
    client = TestClient(app)
    app.dependency_overrides[get_database_status] = lambda: True

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}
    app.dependency_overrides.clear()


def test_ready_health_returns_service_unavailable_when_database_is_not_connected() -> None:
    client = TestClient(app)
    app.dependency_overrides[get_database_status] = lambda: False

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "disconnected"}
    app.dependency_overrides.clear()

