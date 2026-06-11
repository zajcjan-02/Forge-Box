from fastapi import APIRouter

from app.api.v1.agent_deployments import router as agent_deployments_router
from app.api.v1.agent_audit_events import router as agent_audit_events_router
from app.api.v1.alert_rules import router as alert_rules_router
from app.api.v1.auth import router as auth_router
from app.api.v1.agent_backups import router as agent_backups_router
from app.api.v1.agent_jobs import router as agent_jobs_router
from app.api.v1.agent_join_tokens import router as agent_join_tokens_router
from app.api.v1.agent_restores import router as agent_restores_router
from app.api.v1.agents import router as agents_router
from app.api.v1.app_templates import router as app_templates_router
from app.api.v1.audit_events import router as audit_events_router
from app.api.v1.backup import router as backup_router
from app.api.v1.deployments import router as deployments_router
from app.api.v1.gateway import router as gateway_router
from app.api.v1.health import router as health_router
from app.api.v1.health_state import router as health_state_router
from app.api.v1.incidents import router as incidents_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.nodes import router as nodes_router
from app.api.v1.restore import router as restore_router
from app.api.v1.runtime import router as runtime_router
from app.api.v1.secrets import router as secrets_router
from app.api.v1.system import router as system_router

api_router = APIRouter()
api_router.include_router(system_router, prefix="/system", tags=["system"])
api_router.include_router(auth_router)
api_router.include_router(agent_join_tokens_router)
api_router.include_router(agent_audit_events_router)
api_router.include_router(agent_backups_router)
api_router.include_router(agent_deployments_router)
api_router.include_router(agent_jobs_router)
api_router.include_router(agent_restores_router)
api_router.include_router(agents_router)
api_router.include_router(app_templates_router)
api_router.include_router(audit_events_router)
api_router.include_router(secrets_router)
api_router.include_router(alert_rules_router)
api_router.include_router(backup_router)
api_router.include_router(restore_router)
api_router.include_router(deployments_router)
api_router.include_router(gateway_router)
api_router.include_router(health_state_router)
api_router.include_router(incidents_router)
api_router.include_router(jobs_router)
api_router.include_router(nodes_router)
api_router.include_router(runtime_router)
api_router.include_router(health_router)
