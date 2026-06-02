from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.secret import SecretCreateRequest, SecretRead
from app.services.secret_constants import DEFAULT_SECRETS_LIMIT
from app.services.secrets import create_secret, delete_secret, get_secret, list_secrets

router = APIRouter(prefix="/secrets", tags=["secrets"])


@router.post("", response_model=SecretRead, status_code=status.HTTP_201_CREATED)
def create_secret_endpoint(
    payload: SecretCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> SecretRead:
    try:
        secret = create_secret(
            db,
            name=payload.name,
            description=payload.description,
            value=payload.value,
            scope=payload.scope,
            created_by_user_id=current_user.id,
        )
        return SecretRead.model_validate(secret)
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("", response_model=list[SecretRead])
def list_secrets_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1)] = DEFAULT_SECRETS_LIMIT,
) -> list[SecretRead]:
    try:
        return [SecretRead.model_validate(secret) for secret in list_secrets(db, limit=limit)]
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/{secret_id}", response_model=SecretRead)
def get_secret_endpoint(
    secret_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> SecretRead:
    secret = get_secret(db, secret_id)
    if secret is None:
        raise HTTPException(status_code=404, detail="Secret not found.")
    return SecretRead.model_validate(secret)


@router.delete("/{secret_id}", response_model=SecretRead)
def delete_secret_endpoint(
    secret_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> SecretRead:
    try:
        return SecretRead.model_validate(delete_secret(db, secret_id=secret_id))
    except Exception as exc:
        raise_job_api_error(exc)
