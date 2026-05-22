from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.agent import AgentJoinTokenCreate, AgentJoinTokenCreated, AgentJoinTokenRead
from app.services.agents import create_join_token, list_join_tokens

router = APIRouter(prefix="/agent-join-tokens", tags=["agent-join-tokens"])


@router.post("", response_model=AgentJoinTokenCreated, status_code=status.HTTP_201_CREATED)
def create_agent_join_token(
    payload: AgentJoinTokenCreate,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentJoinTokenCreated:
    join_token, raw_token = create_join_token(db, payload)
    return AgentJoinTokenCreated(
        id=join_token.id,
        token=raw_token,
        description=join_token.description,
        expires_at=join_token.expires_at,
        used_at=join_token.used_at,
        revoked_at=join_token.revoked_at,
        is_reusable=join_token.is_reusable,
        created_at=join_token.created_at,
    )


@router.get("", response_model=list[AgentJoinTokenRead])
def get_agent_join_tokens(
    db: Annotated[Session, Depends(get_db_session)],
) -> list[AgentJoinTokenRead]:
    return list_join_tokens(db)
