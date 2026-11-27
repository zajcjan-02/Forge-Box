from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.system import SystemInfoResponse

router = APIRouter()


@router.get("/info", response_model=SystemInfoResponse)
def get_system_info(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SystemInfoResponse:
    return SystemInfoResponse(
        name=settings.app_name,
        stage=settings.app_stage,
        version=settings.app_version,
    )

