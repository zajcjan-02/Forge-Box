from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.health import (
    AlertRuleCreateRequest,
    AlertRuleRead,
    AlertRuleUpdateRequest,
    HealthEvaluationResultRead,
)
from app.services.health_service import (
    DEFAULT_ALERT_RULES_LIMIT,
    create_alert_rule,
    disable_alert_rule,
    evaluate_alert_rules,
    get_alert_rule,
    list_alert_rules,
    update_alert_rule,
)

router = APIRouter(tags=["health"])


@router.get("/alert-rules", response_model=list[AlertRuleRead])
def list_alert_rules_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    target_type: str | None = None,
    target_id: UUID | None = None,
    enabled: bool | None = None,
    severity: str | None = None,
    rule_type: str | None = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_ALERT_RULES_LIMIT,
) -> list[AlertRuleRead]:
    try:
        return list_alert_rules(
            db,
            target_type=target_type,
            target_id=target_id,
            enabled=enabled,
            severity=severity,
            rule_type=rule_type,
            limit=limit,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/alert-rules", response_model=AlertRuleRead, status_code=status.HTTP_201_CREATED)
def create_alert_rule_endpoint(
    payload: AlertRuleCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> AlertRuleRead:
    try:
        return create_alert_rule(
            db,
            name=payload.name,
            rule_type=payload.rule_type,
            severity=payload.severity,
            target_type=payload.target_type,
            target_id=payload.target_id,
            enabled=payload.enabled,
            threshold=payload.threshold,
            cooldown_seconds=payload.cooldown_seconds,
            created_by_user_id=current_user.id,
            metadata=payload.metadata,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/alerts/evaluate", response_model=HealthEvaluationResultRead)
def evaluate_alert_rules_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
) -> HealthEvaluationResultRead:
    try:
        return HealthEvaluationResultRead.model_validate(evaluate_alert_rules(db).to_payload())
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/alert-rules/{rule_id}", response_model=AlertRuleRead)
def get_alert_rule_endpoint(
    rule_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> AlertRuleRead:
    rule = get_alert_rule(db, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Alert rule not found.")
    return AlertRuleRead.model_validate(rule)


@router.patch("/alert-rules/{rule_id}", response_model=AlertRuleRead)
def update_alert_rule_endpoint(
    rule_id: UUID,
    payload: AlertRuleUpdateRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AlertRuleRead:
    try:
        return update_alert_rule(
            db,
            rule_id=rule_id,
            name=payload.name,
            severity=payload.severity,
            enabled=payload.enabled,
            threshold=payload.threshold,
            cooldown_seconds=payload.cooldown_seconds,
            metadata=payload.metadata,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.delete("/alert-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert_rule_endpoint(
    rule_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    try:
        disable_alert_rule(db, rule_id=rule_id)
    except Exception as exc:
        raise_job_api_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
