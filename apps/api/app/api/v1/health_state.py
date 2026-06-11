from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.health import HealthSnapshotRead
from app.services.health_service import (
    DEFAULT_HEALTH_SNAPSHOTS_LIMIT,
    get_latest_target_health,
    list_health_snapshots,
)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/snapshots", response_model=list[HealthSnapshotRead])
def list_health_snapshots_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    target_type: str | None = None,
    target_id: UUID | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    source: str | None = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_HEALTH_SNAPSHOTS_LIMIT,
) -> list[HealthSnapshotRead]:
    try:
        return list_health_snapshots(
            db,
            target_type=target_type,
            target_id=target_id,
            status=status_filter,
            source=source,
            limit=limit,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/targets/{target_type}/{target_id}/latest", response_model=HealthSnapshotRead)
def get_latest_target_health_endpoint(
    target_type: str,
    target_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> HealthSnapshotRead:
    try:
        return get_latest_target_health(
            db,
            target_type=target_type,
            target_id=target_id,
        )
    except Exception as exc:
        raise_job_api_error(exc)
