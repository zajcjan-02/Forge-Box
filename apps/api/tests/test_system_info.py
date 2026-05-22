from fastapi.testclient import TestClient

from app.main import app


def test_system_info_returns_stage0_metadata() -> None:
    client = TestClient(app)

    response = client.get("/api/v1/system/info")

    assert response.status_code == 200
    assert response.json() == {
        "name": "ForgeBox API",
        "stage": "stage0",
        "version": "0.1.0",
    }

