from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.node import NodeMetricSnapshotRead, NodeRead
from app.services.local_node import (
    get_latest_node_metrics,
    get_node,
    get_nodes,
    refresh_local_node_metrics,
)

router = APIRouter(prefix="/nodes", tags=["nodes"])


@router.get("", response_model=list[NodeRead])
def list_nodes(db: Annotated[Session, Depends(get_db_session)]) -> list[NodeRead]:
    return get_nodes(db)


@router.post("/local/refresh", response_model=NodeMetricSnapshotRead)
def refresh_local_node(db: Annotated[Session, Depends(get_db_session)]) -> NodeMetricSnapshotRead:
    return refresh_local_node_metrics(db)


@router.get("/{node_id}", response_model=NodeRead)
def get_node_by_id(
    node_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> NodeRead:
    node = get_node(db, node_id)

    if node is None:
        raise HTTPException(status_code=404, detail="Node not found.")

    return node


@router.get("/{node_id}/metrics/latest", response_model=NodeMetricSnapshotRead)
def get_latest_metrics_for_node(
    node_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> NodeMetricSnapshotRead:
    node = get_node(db, node_id)

    if node is None:
        raise HTTPException(status_code=404, detail="Node not found.")

    latest_metrics = get_latest_node_metrics(db, node_id)

    if latest_metrics is None:
        raise HTTPException(status_code=404, detail="Metrics not found for node.")

    return latest_metrics

