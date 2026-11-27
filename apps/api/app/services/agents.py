from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.agent import Agent
from app.models.agent_join_token import AgentJoinToken
from app.models.node import Node
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.schemas.agent import (
    AgentHeartbeatRequest,
    AgentMetricSubmitRequest,
    AgentJoinTokenCreate,
    AgentRegisterRequest,
)
from app.services.token_utils import AGENT_TOKEN_PREFIX, JOIN_TOKEN_PREFIX, generate_token, hash_token, verify_token

AGENT_STATUS_ONLINE = "online"
AGENT_STATUS_OFFLINE = "offline"
AGENT_STATUS_UNKNOWN = "unknown"
REMOTE_NODE_ROLE = "worker"
REMOTE_NODE_RUNTIME = "unknown"
DEV_JOIN_TOKEN_DESCRIPTION = "Development Docker Compose join token"
INVALID_JOIN_TOKEN_MESSAGE = "Invalid join token."
INVALID_AGENT_TOKEN_MESSAGE = "Invalid agent token."
AGENT_NOT_FOUND_MESSAGE = "Agent not found."


class InvalidJoinTokenError(Exception):
    pass


class AgentAuthenticationError(Exception):
    pass


class AgentNotFoundError(Exception):
    pass


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _build_remote_node_name(db: Session, hostname: str) -> str:
    existing_names = set(
        db.scalars(
            select(Node.name).where(Node.name.like(f"{hostname}%"))
        ).all()
    )

    if hostname not in existing_names:
        return hostname

    suffix = 2
    while f"{hostname}-{suffix}" in existing_names:
        suffix += 1

    return f"{hostname}-{suffix}"


def _get_join_token_record(db: Session, raw_token: str) -> AgentJoinToken | None:
    return db.scalar(
        select(AgentJoinToken).where(AgentJoinToken.token_hash == hash_token(raw_token))
    )


def _join_token_is_valid(join_token: AgentJoinToken, now: datetime) -> bool:
    if join_token.revoked_at is not None:
        return False

    if join_token.expires_at is not None and join_token.expires_at <= now:
        return False

    if not join_token.is_reusable and join_token.used_at is not None:
        return False

    return True


def create_join_token(
    db: Session,
    payload: AgentJoinTokenCreate,
) -> tuple[AgentJoinToken, str]:
    raw_token = generate_token(JOIN_TOKEN_PREFIX)
    expires_at = None
    if payload.expires_in_minutes is not None:
        expires_at = _utc_now() + timedelta(minutes=payload.expires_in_minutes)

    join_token = AgentJoinToken(
        token_hash=hash_token(raw_token),
        description=payload.description,
        expires_at=expires_at,
        is_reusable=payload.is_reusable,
    )
    db.add(join_token)
    db.commit()
    db.refresh(join_token)
    return join_token, raw_token


def list_join_tokens(db: Session) -> list[AgentJoinToken]:
    return list(db.scalars(select(AgentJoinToken).order_by(AgentJoinToken.created_at.desc())).all())


def ensure_dev_join_token(db: Session, raw_token: str) -> AgentJoinToken:
    token_hash = hash_token(raw_token)
    join_token = db.scalar(
        select(AgentJoinToken).where(AgentJoinToken.token_hash == token_hash)
    )

    if join_token is None:
        join_token = AgentJoinToken(
            token_hash=token_hash,
            description=DEV_JOIN_TOKEN_DESCRIPTION,
            is_reusable=True,
        )
        db.add(join_token)
        db.commit()
        db.refresh(join_token)
        return join_token

    join_token.description = DEV_JOIN_TOKEN_DESCRIPTION
    join_token.expires_at = None
    join_token.used_at = None
    join_token.revoked_at = None
    join_token.is_reusable = True
    db.commit()
    db.refresh(join_token)
    return join_token


def register_agent(
    db: Session,
    payload: AgentRegisterRequest,
) -> tuple[Agent, str]:
    now = _utc_now()
    join_token = _get_join_token_record(db, payload.join_token)

    if join_token is None or not _join_token_is_valid(join_token, now):
        raise InvalidJoinTokenError(INVALID_JOIN_TOKEN_MESSAGE)

    node = Node(
        name=_build_remote_node_name(db, payload.hostname),
        hostname=payload.hostname,
        role=REMOTE_NODE_ROLE,
        status=AGENT_STATUS_ONLINE,
        runtime=REMOTE_NODE_RUNTIME,
        is_local=False,
        os_name=payload.os_name,
        os_version=payload.os_version,
        architecture=payload.architecture,
        last_seen_at=now,
    )
    db.add(node)
    db.flush()

    raw_agent_token = generate_token(AGENT_TOKEN_PREFIX)
    agent = Agent(
        node_id=node.id,
        name=payload.hostname,
        version=payload.agent_version,
        status=AGENT_STATUS_ONLINE,
        token_hash=hash_token(raw_agent_token),
        last_seen_at=now,
        registered_at=now,
    )
    db.add(agent)

    if not join_token.is_reusable:
        join_token.used_at = now

    db.commit()
    db.refresh(agent)
    return agent, raw_agent_token


def authenticate_agent(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
) -> Agent:
    agent = db.scalar(
        select(Agent)
        .options(selectinload(Agent.node))
        .where(Agent.id == agent_id)
    )

    if agent is None:
        raise AgentNotFoundError(AGENT_NOT_FOUND_MESSAGE)

    if not verify_token(agent_token, agent.token_hash):
        raise AgentAuthenticationError(INVALID_AGENT_TOKEN_MESSAGE)

    return agent


def touch_agent_last_seen(db: Session, agent: Agent) -> Agent:
    now = _utc_now()
    agent.last_seen_at = now
    if agent.node is not None:
        agent.node.last_seen_at = now
    db.flush()
    return agent


def heartbeat_agent(
    db: Session,
    payload: AgentHeartbeatRequest,
) -> Agent:
    agent = authenticate_agent(
        db,
        agent_id=payload.agent_id,
        agent_token=payload.agent_token,
    )
    now = _utc_now()
    agent.status = payload.status
    agent.last_seen_at = now
    agent.node.status = payload.status
    agent.node.last_seen_at = now
    db.commit()
    db.refresh(agent)
    return agent


def submit_agent_metrics(
    db: Session,
    payload: AgentMetricSubmitRequest,
) -> NodeMetricSnapshot:
    agent = authenticate_agent(
        db,
        agent_id=payload.agent_id,
        agent_token=payload.agent_token,
    )
    now = _utc_now()
    snapshot = NodeMetricSnapshot(
        node_id=agent.node_id,
        cpu_percent=payload.cpu_percent,
        memory_total_bytes=payload.memory_total_bytes,
        memory_used_bytes=payload.memory_used_bytes,
        memory_percent=payload.memory_percent,
        disk_total_bytes=payload.disk_total_bytes,
        disk_used_bytes=payload.disk_used_bytes,
        disk_percent=payload.disk_percent,
        uptime_seconds=payload.uptime_seconds,
        collected_at=payload.collected_at or now,
    )
    agent.status = AGENT_STATUS_ONLINE
    agent.last_seen_at = now
    agent.node.status = AGENT_STATUS_ONLINE
    agent.node.last_seen_at = now
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def list_agents(db: Session) -> list[Agent]:
    return list(
        db.scalars(
            select(Agent)
            .options(selectinload(Agent.node))
            .order_by(Agent.registered_at.desc(), Agent.name.asc())
        ).all()
    )


def get_agent(db: Session, agent_id: UUID) -> Agent | None:
    return db.scalar(
        select(Agent)
        .options(selectinload(Agent.node))
        .where(Agent.id == agent_id)
    )
