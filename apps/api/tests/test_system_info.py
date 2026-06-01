from fastapi.testclient import TestClient


def test_system_info_returns_stage8_metadata(client: TestClient) -> None:
    response = client.get("/api/v1/system/info")

    assert response.status_code == 200
    assert response.json() == {
        "name": "ForgeBox API",
        "stage": "stage8",
        "version": "0.1.0",
    }
