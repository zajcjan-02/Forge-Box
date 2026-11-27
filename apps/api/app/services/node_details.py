from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.agent import Agent
from app.models.node import Node
from app.models.node_host_info import NodeHostInfo
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.schemas.node import NodeRead, NodeSourceRead

SOURCE_TYPE_LOCAL_CONTROL_PLANE = "local_control_plane"
SOURCE_TYPE_REGISTERED_AGENT = "registered_agent"
SOURCE_TYPE_UNKNOWN = "unknown"
AGENT_STATUS_STALE = "stale"
AGENT_STATUS_UNKNOWN = "unknown"


def get_node_record(db: Session, node_id: UUID) -> Node | None:
    return db.scalar(
        select(Node)
        .options(selectinload(Node.agents))
        .where(Node.id == node_id)
    )


def list_node_reads(db: Session, *, stale_after_seconds: int) -> list[NodeRead]:
    nodes = list(
        db.scalars(
            select(Node)
            .options(selectinload(Node.agents))
            .order_by(Node.name)
        ).all()
    )
    return _build_node_reads(db, nodes, stale_after_seconds=stale_after_seconds)


def get_node_read(db: Session, node_id: UUID, *, stale_after_seconds: int) -> NodeRead | None:
    node = get_node_record(db, node_id)
    if node is None:
        return None

    reads = _build_node_reads(db, [node], stale_after_seconds=stale_after_seconds)
    return reads[0]


def _build_node_reads(
    db: Session,
    nodes: list[Node],
    *,
    stale_after_seconds: int,
) -> list[NodeRead]:
    if not nodes:
        return []

    node_ids = [node.id for node in nodes]
    host_info_node_ids = set(
        db.scalars(
            select(NodeHostInfo.node_id).where(NodeHostInfo.node_id.in_(node_ids))
        ).all()
    )
    metrics_node_ids = set(
        db.scalars(
            select(NodeMetricSnapshot.node_id).distinct().where(NodeMetricSnapshot.node_id.in_(node_ids))
        ).all()
    )
    now = datetime.now(UTC)

    return [
        _build_node_read(
            node,
            host_info_collected=node.id in host_info_node_ids,
            metrics_collected=node.id in metrics_node_ids,
            stale_after_seconds=stale_after_seconds,
            now=now,
        )
        for node in nodes
    ]


def _build_node_read(
    node: Node,
    *,
    host_info_collected: bool,
    metrics_collected: bool,
    stale_after_seconds: int,
    now: datetime,
) -> NodeRead:
    linked_agent = node.agents[0] if node.agents else None

    return NodeRead(
        id=node.id,
        name=node.name,
        hostname=node.hostname,
        role=node.role,
        status=node.status,
        runtime=node.runtime,
        is_local=node.is_local,
        os_name=node.os_name,
        os_version=node.os_version,
        architecture=node.architecture,
        cpu_model=node.cpu_model,
        cpu_cores=node.cpu_cores,
        memory_total_bytes=node.memory_total_bytes,
        last_seen_at=node.last_seen_at,
        created_at=node.created_at,
        updated_at=node.updated_at,
        source=_build_source_read(node, linked_agent, stale_after_seconds=stale_after_seconds, now=now),
        host_info_collected=host_info_collected,
        metrics_collected=metrics_collected,
    )


def _build_source_read(
    node: Node,
    linked_agent: Agent | None,
    *,
    stale_after_seconds: int,
    now: datetime,
) -> NodeSourceRead:
    if node.is_local:
        return NodeSourceRead(
            source_type=SOURCE_TYPE_LOCAL_CONTROL_PLANE,
            managed_by_agent=False,
        )

    if linked_agent is None:
        return NodeSourceRead(
            source_type=SOURCE_TYPE_UNKNOWN,
            managed_by_agent=False,
        )

    return NodeSourceRead(
        source_type=SOURCE_TYPE_REGISTERED_AGENT,
        managed_by_agent=True,
        agent_id=linked_agent.id,
        agent_name=linked_agent.name,
        agent_version=linked_agent.version,
        agent_status=_get_agent_display_status(
            linked_agent,
            stale_after_seconds=stale_after_seconds,
            now=now,
        ),
        agent_last_seen_at=linked_agent.last_seen_at,
    )


def _get_agent_display_status(
    agent: Agent,
    *,
    stale_after_seconds: int,
    now: datetime,
) -> str:
    if not agent.status:
        return AGENT_STATUS_UNKNOWN

    normalized_status = agent.status.strip().lower()
    if normalized_status == "online" and agent.last_seen_at is not None:
        if now - agent.last_seen_at > timedelta(seconds=stale_after_seconds):
            return AGENT_STATUS_STALE

    if normalized_status in {"online", "offline", AGENT_STATUS_UNKNOWN}:
        return normalized_status

    return AGENT_STATUS_UNKNOWN
