from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.system import router
from app.core.config import Settings, get_settings


def test_system_info_returns_stage15e_metadata() -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/system")
    app.dependency_overrides[get_settings] = lambda: Settings(app_stage="stage15e")

    client = TestClient(app)
    response = client.get("/api/v1/system/info")

    assert response.status_code == 200
    assert response.json() == {
        "name": "ForgeBox API",
        "stage": "stage15e",
        "version": "0.1.0",
    }
