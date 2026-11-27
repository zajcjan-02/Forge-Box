from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db_session
from app.schemas.node import NodeHostInfoEnvelope, NodeHostInfoRead, NodeMetricSnapshotRead, NodeRead
from app.services.local_node import (
    DEFAULT_METRICS_LIMIT,
    get_latest_node_metrics,
    get_recent_node_metrics,
    refresh_local_node_metrics,
)
from app.services.node_details import get_node_read, get_node_record, list_node_reads
from app.services.node_host_info import get_node_host_info, refresh_local_node_host_info

router = APIRouter(prefix="/nodes", tags=["nodes"])


@router.get("", response_model=list[NodeRead])
def list_nodes(db: Annotated[Session, Depends(get_db_session)]) -> list[NodeRead]:
    settings = get_settings()
    return list_node_reads(db, stale_after_seconds=settings.forgebox_agent_stale_after_seconds)


@router.post("/local/refresh", response_model=NodeMetricSnapshotRead)
def refresh_local_node(db: Annotated[Session, Depends(get_db_session)]) -> NodeMetricSnapshotRead:
    return refresh_local_node_metrics(db)


@router.post("/local/refresh-host-info", response_model=NodeHostInfoRead)
def refresh_local_node_host_info_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
) -> NodeHostInfoRead:
    return refresh_local_node_host_info(db, get_settings())


@router.get("/{node_id}", response_model=NodeRead)
def get_node_by_id(
    node_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> NodeRead:
    node = get_node_read(
        db,
        node_id,
        stale_after_seconds=get_settings().forgebox_agent_stale_after_seconds,
    )

    if node is None:
        raise HTTPException(status_code=404, detail="Node not found.")

    return node


@router.get("/{node_id}/host-info", response_model=NodeHostInfoEnvelope)
def get_host_info_for_node(
    node_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> NodeHostInfoEnvelope:
    node = get_node_record(db, node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="Node not found.")

    return NodeHostInfoEnvelope(host_info=get_node_host_info(db, node_id))


@router.get("/{node_id}/metrics", response_model=list[NodeMetricSnapshotRead])
def get_recent_metrics_for_node(
    node_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1)] = DEFAULT_METRICS_LIMIT,
) -> list[NodeMetricSnapshotRead]:
    node = get_node_record(db, node_id)

    if node is None:
        raise HTTPException(status_code=404, detail="Node not found.")

    return get_recent_node_metrics(db, node_id, limit=limit)


@router.get("/{node_id}/metrics/latest", response_model=NodeMetricSnapshotRead)
def get_latest_metrics_for_node(
    node_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> NodeMetricSnapshotRead:
    node = get_node_record(db, node_id)

    if node is None:
        raise HTTPException(status_code=404, detail="Node not found.")

    latest_metrics = get_latest_node_metrics(db, node_id)

    if latest_metrics is None:
        raise HTTPException(status_code=404, detail="Metrics not found for node.")

    return latest_metrics
