import platform
from datetime import UTC, datetime
from uuid import UUID

import psutil
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.node import Node
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.services.metrics_collector import collect_local_metrics

LOCAL_NODE_NAME = "local-control-plane"
LOCAL_NODE_ROLE = "control-plane"
LOCAL_NODE_STATUS_ONLINE = "online"
LOCAL_NODE_RUNTIME = "docker-compose"
DEFAULT_METRICS_LIMIT = 20
MAX_METRICS_LIMIT = 100


def _get_cpu_cores() -> int | None:
    return psutil.cpu_count(logical=False) or psutil.cpu_count()


def _get_cpu_model() -> str | None:
    cpu_model = platform.processor().strip()
    return cpu_model or None


def ensure_local_node(db: Session) -> Node:
    node = db.scalar(select(Node).where(Node.name == LOCAL_NODE_NAME))
    now = datetime.now(UTC)
    memory_total_bytes = int(psutil.virtual_memory().total)

    if node is None:
        node = Node(
            name=LOCAL_NODE_NAME,
            hostname=platform.node() or None,
            role=LOCAL_NODE_ROLE,
            status=LOCAL_NODE_STATUS_ONLINE,
            runtime=LOCAL_NODE_RUNTIME,
            is_local=True,
            os_name=platform.system() or None,
            os_version=platform.version() or None,
            architecture=platform.machine() or None,
            cpu_model=_get_cpu_model(),
            cpu_cores=_get_cpu_cores(),
            memory_total_bytes=memory_total_bytes,
            last_seen_at=now,
        )
        db.add(node)
        db.commit()
        db.refresh(node)
        return node

    node.hostname = platform.node() or None
    node.role = LOCAL_NODE_ROLE
    node.status = LOCAL_NODE_STATUS_ONLINE
    node.runtime = LOCAL_NODE_RUNTIME
    node.is_local = True
    node.os_name = platform.system() or None
    node.os_version = platform.version() or None
    node.architecture = platform.machine() or None
    node.cpu_model = _get_cpu_model()
    node.cpu_cores = _get_cpu_cores()
    node.memory_total_bytes = memory_total_bytes
    node.last_seen_at = now
    db.commit()
    db.refresh(node)
    return node


def refresh_local_node_metrics(db: Session) -> NodeMetricSnapshot:
    node = ensure_local_node(db)
    metrics = collect_local_metrics()
    snapshot = NodeMetricSnapshot(
        node_id=node.id,
        cpu_percent=metrics.cpu_percent,
        memory_total_bytes=metrics.memory_total_bytes,
        memory_used_bytes=metrics.memory_used_bytes,
        memory_percent=metrics.memory_percent,
        disk_total_bytes=metrics.disk_total_bytes,
        disk_used_bytes=metrics.disk_used_bytes,
        disk_percent=metrics.disk_percent,
        uptime_seconds=metrics.uptime_seconds,
        collected_at=metrics.collected_at,
    )
    node.last_seen_at = metrics.collected_at
    node.memory_total_bytes = metrics.memory_total_bytes
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def get_nodes(db: Session) -> list[Node]:
    return list(db.scalars(select(Node).order_by(Node.name)).all())


def get_node(db: Session, node_id: UUID) -> Node | None:
    return db.get(Node, node_id)


def get_latest_node_metrics(db: Session, node_id: UUID) -> NodeMetricSnapshot | None:
    return db.scalar(
        select(NodeMetricSnapshot)
        .where(NodeMetricSnapshot.node_id == node_id)
        .order_by(NodeMetricSnapshot.collected_at.desc(), NodeMetricSnapshot.id.desc())
    )


def get_recent_node_metrics(
    db: Session,
    node_id: UUID,
    limit: int = DEFAULT_METRICS_LIMIT,
) -> list[NodeMetricSnapshot]:
    capped_limit = min(limit, MAX_METRICS_LIMIT)
    return list(
        db.scalars(
            select(NodeMetricSnapshot)
            .where(NodeMetricSnapshot.node_id == node_id)
            .order_by(NodeMetricSnapshot.collected_at.desc(), NodeMetricSnapshot.id.desc())
            .limit(capped_limit)
        ).all()
    )
