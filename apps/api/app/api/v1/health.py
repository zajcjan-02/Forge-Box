from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.db.session import database_is_ready

router = APIRouter(prefix="/health", tags=["health"])


def get_database_status() -> bool:
    return database_is_ready()


@router.get("/live")
def live_health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready_health(database_connected: bool = Depends(get_database_status)) -> dict[str, str]:
    if not database_connected:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "disconnected"},
        )

    return {"status": "ok", "database": "connected"}
