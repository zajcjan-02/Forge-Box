from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.agent import (
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentMetricSubmitRequest,
    AgentRead,
    AgentRegisterRequest,
    AgentRegisterResponse,
)
from app.schemas.deployment import LatestRuntimeCapabilitiesRead, RuntimeCapabilitiesRead
from app.schemas.node import NodeMetricSnapshotRead
from app.services.agents import (
    AgentAuthenticationError,
    AgentNotFoundError,
    InvalidJoinTokenError,
    get_agent,
    heartbeat_agent,
    list_agents,
    register_agent,
    submit_agent_metrics,
)
from app.services.deployment_rules import sanitize_deployment_metadata
from app.services.deployments import get_latest_runtime_capabilities_job

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/register", response_model=AgentRegisterResponse, status_code=status.HTTP_201_CREATED)
def register_remote_agent(
    payload: AgentRegisterRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentRegisterResponse:
    try:
        agent, raw_agent_token = register_agent(db, payload)
    except InvalidJoinTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    return AgentRegisterResponse(
        agent_id=agent.id,
        node_id=agent.node_id,
        agent_token=raw_agent_token,
    )


@router.post("/heartbeat", response_model=AgentHeartbeatResponse)
def heartbeat_registered_agent(
    payload: AgentHeartbeatRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentHeartbeatResponse:
    try:
        agent = heartbeat_agent(db, payload)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AgentAuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    return AgentHeartbeatResponse(
        agent_id=agent.id,
        node_id=agent.node_id,
        status=agent.status,
        last_seen_at=agent.last_seen_at,
    )


@router.post("/metrics", response_model=NodeMetricSnapshotRead, status_code=status.HTTP_201_CREATED)
def submit_registered_agent_metrics(
    payload: AgentMetricSubmitRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> NodeMetricSnapshotRead:
    try:
        return submit_agent_metrics(db, payload)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AgentAuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


@router.get("", response_model=list[AgentRead])
def get_agents(
    db: Annotated[Session, Depends(get_db_session)],
) -> list[AgentRead]:
    return list_agents(db)


@router.get("/{agent_id}", response_model=AgentRead)
def get_agent_by_id(
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentRead:
    agent = get_agent(db, agent_id)

    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")

    return agent


@router.get("/{agent_id}/runtime/latest-capabilities", response_model=LatestRuntimeCapabilitiesRead | None)
def get_latest_runtime_capabilities(
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> LatestRuntimeCapabilitiesRead | None:
    try:
        job = get_latest_runtime_capabilities_job(db, agent_id)
    except Exception as exc:
        raise_job_api_error(exc)

    if job is None or not isinstance(job.result_json, dict) or job.completed_at is None:
        return None

    try:
        capabilities = RuntimeCapabilitiesRead.model_validate(
            sanitize_deployment_metadata(job.result_json)
        )
    except ValidationError:
        return None

    return LatestRuntimeCapabilitiesRead(
        job_id=job.id,
        completed_at=job.completed_at,
        capabilities=capabilities,
    )
