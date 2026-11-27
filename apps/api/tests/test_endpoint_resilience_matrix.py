from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
import re
from typing import Any, Literal
from uuid import UUID, uuid4

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.endpoint_permissions import AUTH_CLASSIFICATION_HUMAN, get_endpoint_permission
from app.main import app
from app.models.agent import Agent
from app.models.gateway_route import GatewayRoute
from app.models.node import Node
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.models.user import User
from app.schemas.audit import AuditEventCreate
from app.services.audit_events import record_audit_event
from app.services.auth import create_user
from app.services.app_templates import create_template_deployment_job
from app.services.deployments import create_pending_smoke_deployment, mark_deployment_status
from app.services.gateway_runtime import GatewayHealth
from app.services.health_service import (
    acknowledge_incident as acknowledge_incident_service,
    close_incident as close_incident_service,
    create_incident,
    record_health_snapshot,
    resolve_incident as resolve_incident_service,
)
from app.services.local_node import ensure_local_node
from app.services.metrics_collector import LocalMetricData
from app.services.node_host_info import HostInfoData, upsert_node_host_info
from app.services.token_utils import hash_token

UNSET = object()
FRAMEWORK_PATHS = {"/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"}
SENSITIVE_KEY_PATTERN = re.compile(
    r"(agent_token|join_token|token_hash|raw_token|password|secret|credential|plaintext|ciphertext|encrypted[_-]?value|api[_-]?key|private[_-]?key)",
    re.IGNORECASE,
)
TOKEN_VALUE_PATTERN = re.compile(r"fb_(?:agent|join)_[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class PreparedRequest:
    path: str
    params: Mapping[str, Any] | None = None
    json: Any = UNSET
    headers: Mapping[str, str] | None = None
    meta: Mapping[str, Any] = field(default_factory=dict)


RequestBuilder = Callable[["MatrixContext"], PreparedRequest]
ResponseAsserter = Callable[["MatrixContext", Response, PreparedRequest], None]


@dataclass(frozen=True)
class EndpointCase:
    name: str
    kind: Literal["success", "bad_request"]
    expected_status: int
    build_request: RequestBuilder
    assert_response: ResponseAsserter | None = None
    allow_access_token: bool = False
    allow_raw_join_token: bool = False
    allow_raw_agent_token: bool = False
    skip_sensitive_response_assert: bool = False


@dataclass(frozen=True)
class EndpointSpec:
    method: str
    path_template: str
    cases: Sequence[EndpointCase]


@dataclass(frozen=True)
class AgentFixture:
    id: UUID
    node_id: UUID
    token: str
    name: str


class GatewayClientStub:
    def __init__(
        self,
        *,
        health: GatewayHealth | None = None,
        load_error: Exception | None = None,
    ) -> None:
        self.health = health or GatewayHealth(reachable=True, status="ok")
        self.load_error = load_error
        self.loaded_caddyfiles: list[str] = []

    def load_caddyfile(self, caddyfile: str) -> None:
        self.loaded_caddyfiles.append(caddyfile)
        if self.load_error is not None:
            raise self.load_error

    def check_health(self) -> GatewayHealth:
        return self.health


def _request(
    path: str,
    *,
    params: Mapping[str, Any] | None = None,
    json: Any = UNSET,
    headers: Mapping[str, str] | None = None,
    meta: Mapping[str, Any] | None = None,
) -> PreparedRequest:
    return PreparedRequest(path=path, params=params, json=json, headers=headers, meta=meta or {})


def _headers_case(path: str, accept: str | None = None) -> PreparedRequest:
    headers = {"accept": accept} if accept is not None else None
    return _request(path, headers=headers)


def _invalid_uuid_path(path_template: str) -> str:
    return re.sub(r"\{[^/]+\}", "not-a-uuid", path_template)


def _assert_dict_keys(*keys: str) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        for key in keys:
            assert key in body

    return _assert


def _assert_audit_event_read(expected_event_type: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        for key in ("id", "event_type", "actor_type", "resource_type", "outcome", "metadata", "created_at"):
            assert key in body
        if expected_event_type is not None:
            assert body["event_type"] == expected_event_type

    return _assert


def _assert_agent_audit_event_read(expected_event_type: str) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert body["event_type"] == expected_event_type
        assert body["actor_type"] == "agent"
        assert isinstance(body["metadata"], dict)

    return _assert


def _assert_list_response(min_length: int | None = None, exact_length: int | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length
        if exact_length is not None:
            assert len(body) == exact_length

    return _assert


def _assert_json_none(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    assert response.json() is None


def _assert_no_content(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    assert response.status_code == 204
    assert response.content == b""


def _assert_bad_request(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert "detail" in body


def _assert_health_live(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    assert response.json() == {"status": "ok"}


def _assert_health_ready(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    assert response.json() == {"status": "ok", "database": "connected"}


def _assert_health_snapshot_read(
    expected_status: str | None = None,
    *,
    expected_target_type: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        for key in ("id", "target_type", "target_id", "status", "observed_at", "created_at", "source", "metadata"):
            assert key in body
        if expected_status is not None:
            assert body["status"] == expected_status
        if expected_target_type is not None:
            assert body["target_type"] == expected_target_type
        assert isinstance(body["metadata"], dict)

    return _assert


def _assert_health_snapshot_list(
    *,
    min_length: int | None = None,
    exact_length: int | None = None,
    expected_first_status: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length
        if exact_length is not None:
            assert len(body) == exact_length
        if body and expected_first_status is not None:
            assert body[0]["status"] == expected_first_status

    return _assert


def _assert_alert_rule(expected_enabled: bool, *, expected_rule_type: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        for key in (
            "id",
            "name",
            "rule_type",
            "severity",
            "target_type",
            "enabled",
            "threshold",
            "cooldown_seconds",
            "metadata",
        ):
            assert key in body
        assert body["enabled"] is expected_enabled
        if expected_rule_type is not None:
            assert body["rule_type"] == expected_rule_type
        assert isinstance(body["metadata"], dict)

    return _assert


def _assert_alert_rule_list(
    *,
    min_length: int | None = None,
    exact_length: int | None = None,
    expected_enabled: bool | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length
        if exact_length is not None:
            assert len(body) == exact_length
        if body and expected_enabled is not None:
            assert all(item["enabled"] is expected_enabled for item in body)

    return _assert


def _assert_health_evaluation_result(
    *,
    expected_total_rules: int | None = None,
    expected_total_results: int | None = None,
    expected_triggered_count: int | None = None,
    expected_resolved_count: int | None = None,
    expected_ok_count: int | None = None,
    expected_skipped_count: int | None = None,
    expected_cooldown_suppressed_count: int | None = None,
    expected_rule_types: Sequence[str] | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        for key in (
            "evaluated_at",
            "total_rules",
            "total_results",
            "triggered_count",
            "resolved_count",
            "ok_count",
            "skipped_count",
            "cooldown_suppressed_count",
            "results",
        ):
            assert key in body
        assert isinstance(body["results"], list)
        if expected_total_rules is not None:
            assert body["total_rules"] == expected_total_rules
        if expected_total_results is not None:
            assert body["total_results"] == expected_total_results
        if expected_triggered_count is not None:
            assert body["triggered_count"] == expected_triggered_count
        if expected_resolved_count is not None:
            assert body["resolved_count"] == expected_resolved_count
        if expected_ok_count is not None:
            assert body["ok_count"] == expected_ok_count
        if expected_skipped_count is not None:
            assert body["skipped_count"] == expected_skipped_count
        if expected_cooldown_suppressed_count is not None:
            assert body["cooldown_suppressed_count"] == expected_cooldown_suppressed_count
        if expected_rule_types is not None:
            assert [item["rule_type"] for item in body["results"]] == list(expected_rule_types)
        for item in body["results"]:
            assert isinstance(item, dict)
            for key in ("rule_id", "rule_type", "target_type", "target_id", "outcome", "message", "incident_id", "metadata"):
                assert key in item
            assert isinstance(item["metadata"], dict)

    return _assert


def _assert_incident_read(expected_status: str) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        for key in ("id", "target_type", "target_id", "severity", "status", "title", "metadata", "created_at"):
            assert key in body
        assert body["status"] == expected_status
        assert isinstance(body["metadata"], dict)

    return _assert


def _assert_incident_list(
    *,
    min_length: int | None = None,
    exact_length: int | None = None,
    expected_status: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length
        if exact_length is not None:
            assert len(body) == exact_length
        if body and expected_status is not None:
            assert body[0]["status"] == expected_status

    return _assert


def _assert_incident_event_list(
    expected_length: int,
    *,
    expected_last_event_type: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        assert len(body) == expected_length
        assert all(isinstance(item, dict) for item in body)
        if expected_last_event_type is not None:
            assert body[-1]["event_type"] == expected_last_event_type

    return _assert


def _assert_agent_health_snapshot_submit(
    *,
    expected_snapshot_count: int,
    expected_target_types: Sequence[str] | None = None,
    expected_total_rules: int | None = None,
    forbidden_fragments: Sequence[str] | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) == {"snapshots", "evaluation"}
        assert isinstance(body["snapshots"], list)
        assert len(body["snapshots"]) == expected_snapshot_count
        if expected_target_types is not None:
            assert [item["target_type"] for item in body["snapshots"]] == list(expected_target_types)
        for snapshot in body["snapshots"]:
            assert isinstance(snapshot, dict)
            for key in ("id", "target_type", "target_id", "status", "observed_at", "created_at", "source", "metadata"):
                assert key in snapshot
            assert isinstance(snapshot["metadata"], dict)
        evaluation = body["evaluation"]
        assert isinstance(evaluation, dict)
        for key in (
            "evaluated_at",
            "total_rules",
            "total_results",
            "triggered_count",
            "resolved_count",
            "ok_count",
            "skipped_count",
            "cooldown_suppressed_count",
            "results",
        ):
            assert key in evaluation
        assert isinstance(evaluation["results"], list)
        if expected_total_rules is not None:
            assert evaluation["total_rules"] == expected_total_rules
        for fragment in forbidden_fragments or ():
            assert fragment not in response.text

    return _assert


def _assert_agent_deployment_health_targets(
    *,
    exact_length: int | None = None,
    min_length: int | None = None,
    expected_names: Sequence[str] | None = None,
    expected_names_meta_key: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) == {"targets"}
        assert isinstance(body["targets"], list)
        if exact_length is not None:
            assert len(body["targets"]) == exact_length
        if min_length is not None:
            assert len(body["targets"]) >= min_length
        expected_names_value = expected_names
        if expected_names_meta_key is not None:
            expected_names_value = prepared.meta[expected_names_meta_key]
        if expected_names_value is not None:
            assert [item["deployment_name"] for item in body["targets"]] == list(expected_names_value)
        for target in body["targets"]:
            assert isinstance(target, dict)
            for key in ("deployment_id", "deployment_name", "runtime_deployment_id", "template_id", "probe_definition"):
                assert key in target
            assert isinstance(target["probe_definition"], dict)

    return _assert


def _assert_system_info(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert set(body) == {"name", "stage", "version"}


def _assert_auth_login_response(expected_email: str, expected_role: str) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) == {"access_token", "token_type", "expires_at", "user"}
        assert isinstance(body["access_token"], str)
        assert body["token_type"] == "bearer"
        assert isinstance(body["expires_at"], str)
        assert body["user"]["email"] == expected_email
        assert body["user"]["role"] == expected_role
        assert "password_hash" not in body

    return _assert


def _assert_auth_user_read(expected_email: str, expected_role: str) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) == {"id", "email", "name", "role"}
        assert body["email"] == expected_email
        assert body["role"] == expected_role
        assert "password_hash" not in body

    return _assert


def _assert_auth_logout(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    assert response.json() == {"status": "ok"}


def _assert_auth_status(
    *,
    auth_enabled: bool,
    has_users: bool,
    bootstrap_required: bool,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        assert response.json() == {
            "auth_enabled": auth_enabled,
            "has_users": has_users,
            "bootstrap_required": bootstrap_required,
        }

    return _assert


def _assert_join_token_created(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert body["token"].startswith("fb_join_")
    assert "token_hash" not in body


def _assert_agent_registration(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert body["agent_token"].startswith("fb_agent_")
    assert UUID(body["agent_id"])
    assert UUID(body["node_id"])


def _assert_job_poll_has_job(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert isinstance(body["job"], dict)
    assert UUID(body["job"]["id"])
    assert "type" in body["job"]
    assert "correlation_id" in body["job"]
    assert isinstance(body["job"]["payload"], dict)


def _assert_job_poll_null(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    assert response.json() == {"job": None}


def _assert_job_read(
    expected_type: str | None = None,
    *,
    expected_status: str | None = None,
    id_meta_key: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert "id" in body
        assert "type" in body
        assert "status" in body
        if expected_type is not None:
            assert body["type"] == expected_type
        if expected_status is not None:
            assert body["status"] == expected_status
        if id_meta_key is not None:
            assert body["id"] == prepared.meta[id_meta_key]

    return _assert


def _create_audit_event_record(
    ctx: MatrixContext,
    *,
    event_type: str = "job.created",
    actor_type: str = "user",
    actor_id: str = "user-123",
    resource_type: str = "job",
    resource_id: str = "job-123",
    outcome: str = "success",
    correlation_id: str = "matrix-corr",
    message: str = "Matrix audit event.",
) -> str:
    event = record_audit_event(
        ctx.db_session,
        AuditEventCreate(
            event_type=event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            actor_display="Matrix User",
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            severity="info",
            correlation_id=correlation_id,
            request_id="matrix-request",
            message=message,
            metadata={"plain": "ok"},
            ip_address="127.0.0.1",
            user_agent="pytest-matrix",
        ),
    )
    return str(event.id)


def _assert_job_log_response(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert set(body) >= {"id", "job_id", "level", "message", "created_at"}


def _assert_job_logs_list(min_length: int | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length

    return _assert


def _assert_node_metric_response(expected_node_meta_key: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {
            "id",
            "node_id",
            "cpu_percent",
            "memory_percent",
            "disk_percent",
            "collected_at",
        }
        if expected_node_meta_key is not None:
            assert body["node_id"] == prepared.meta[expected_node_meta_key]

    return _assert


def _assert_node_host_info_response(expected_node_meta_key: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert "node_id" in body
        assert "metadata" in body
        if expected_node_meta_key is not None:
            assert body["node_id"] == prepared.meta[expected_node_meta_key]

    return _assert


def _assert_node_detail(expected_name: str | None = None, *, node_id_meta_key: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {"id", "name", "status", "source", "host_info_collected", "metrics_collected"}
        if expected_name is not None:
            assert body["name"] == expected_name
        if node_id_meta_key is not None:
            assert body["id"] == prepared.meta[node_id_meta_key]

    return _assert


def _assert_agent_read(agent_id_meta_key: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {"id", "node_id", "name", "version", "status", "registered_at"}
        if agent_id_meta_key is not None:
            assert body["id"] == prepared.meta[agent_id_meta_key]

    return _assert


def _assert_host_info_envelope(expect_none: bool) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert "host_info" in body
        if expect_none:
            assert body["host_info"] is None
        else:
            assert isinstance(body["host_info"], dict)

    return _assert


def _assert_runtime_job_queued(expected_type: str) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert isinstance(body["job"], dict)
        assert body["job"]["type"] == expected_type
        assert body["job"]["status"] == "queued"

    return _assert


def _assert_runtime_deployment_job(expected_type: str, expected_status: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert isinstance(body["deployment"], dict)
        assert isinstance(body["job"], dict)
        assert body["job"]["type"] == expected_type
        if expected_status is not None:
            assert body["deployment"]["status"] == expected_status

    return _assert


def _assert_gateway_route(expected_status: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {
            "id",
            "deployment_id",
            "node_id",
            "agent_id",
            "route_slug",
            "public_path",
            "local_url",
            "upstream_url",
            "status",
        }
        if expected_status is not None:
            assert body["status"] == expected_status

    return _assert


def _assert_gateway_config_preview(expected_route_count: int | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {"caddyfile", "route_count"}
        assert isinstance(body["caddyfile"], str)
        assert "admin 0.0.0.0:2019" in body["caddyfile"]
        assert "# Generated by ForgeBox. Do not edit manually." in body["caddyfile"]
        assert 'respond /health "ok" 200' in body["caddyfile"]
        if expected_route_count is not None:
            assert body["route_count"] == expected_route_count

    return _assert


def _assert_gateway_config_apply(expected_route_count: int | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {"applied", "route_count", "route_ids", "applied_at"}
        assert body["applied"] is True
        assert isinstance(body["route_ids"], list)
        if expected_route_count is not None:
            assert body["route_count"] == expected_route_count
            assert len(body["route_ids"]) == expected_route_count

    return _assert


def _assert_gateway_health(expected_reachable: bool, expected_status: str) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {"reachable", "status", "detail"}
        assert body["reachable"] is expected_reachable
        assert body["status"] == expected_status

    return _assert


def _assert_backup_policy(expected_enabled: bool | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {
            "id",
            "deployment_id",
            "agent_id",
            "node_id",
            "name",
            "target_type",
            "target_config",
            "scopes",
            "enabled",
        }
        if expected_enabled is not None:
            assert body["enabled"] is expected_enabled

    return _assert


def _assert_backup_policy_list(
    min_length: int | None = None,
    exact_length: int | None = None,
    *,
    expected_enabled: bool | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length
        if exact_length is not None:
            assert len(body) == exact_length
        for item in body:
            assert set(item) >= {
                "id",
                "deployment_id",
                "agent_id",
                "node_id",
                "name",
                "target_type",
                "target_config",
                "scopes",
                "enabled",
            }
            if expected_enabled is not None:
                assert item["enabled"] is expected_enabled

    return _assert


def _assert_backup_run(expected_status: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {
            "id",
            "policy_id",
            "deployment_id",
            "agent_id",
            "node_id",
            "job_id",
            "status",
            "artifact_name",
            "metadata",
        }
        if expected_status is not None:
            assert body["status"] == expected_status

    return _assert


def _assert_backup_run_list(
    min_length: int | None = None,
    exact_length: int | None = None,
    *,
    expected_status: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length
        if exact_length is not None:
            assert len(body) == exact_length
        for item in body:
            assert set(item) >= {
                "id",
                "policy_id",
                "deployment_id",
                "agent_id",
                "node_id",
                "job_id",
                "status",
                "artifact_name",
                "metadata",
            }
            if expected_status is not None:
                assert item["status"] == expected_status

    return _assert


def _assert_backup_run_job_response(
    expected_status: str = "queued",
    *,
    expected_job_type: str = "backup.deployment.create",
    expect_linked_job_id: bool = True,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert isinstance(body["backup_run"], dict)
        assert isinstance(body["job"], dict)
        assert body["backup_run"]["status"] == expected_status
        assert body["job"]["type"] == expected_job_type
        assert set(body["job"]["payload"]) == {"backup_run_id", "policy_id", "deployment_id"}
        if expect_linked_job_id:
            assert body["backup_run"]["job_id"] == body["job"]["id"]

    return _assert


def _assert_backup_event_list(
    min_length: int,
    *,
    expected_last_event_type: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        assert len(body) >= min_length
        for item in body:
            assert set(item) >= {
                "id",
                "backup_run_id",
                "level",
                "event_type",
                "message",
                "metadata",
                "created_at",
            }
        if expected_last_event_type is not None:
            assert body[-1]["event_type"] == expected_last_event_type

    return _assert


def _assert_restore_run(expected_status: str | None = None) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) >= {
            "id",
            "backup_run_id",
            "source_deployment_id",
            "target_deployment_id",
            "target_agent_id",
            "target_node_id",
            "job_id",
            "mode",
            "new_deployment_name",
            "status",
            "artifact_name",
            "metadata",
        }
        if expected_status is not None:
            assert body["status"] == expected_status
        if expected_status == "succeeded":
            assert body["target_deployment_id"] is not None

    return _assert


def _assert_restore_run_list(
    min_length: int | None = None,
    exact_length: int | None = None,
    *,
    expected_status: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if min_length is not None:
            assert len(body) >= min_length
        if exact_length is not None:
            assert len(body) == exact_length
        for item in body:
            assert set(item) >= {
                "id",
                "backup_run_id",
                "source_deployment_id",
                "target_agent_id",
                "target_node_id",
                "job_id",
                "mode",
                "new_deployment_name",
                "status",
                "artifact_name",
                "metadata",
            }
            if expected_status is not None:
                assert item["status"] == expected_status

    return _assert


def _assert_restore_run_job_response(
    expected_status: str = "queued",
    *,
    expected_job_type: str = "restore.deployment.create_new",
    expect_linked_job_id: bool = True,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert isinstance(body["restore_run"], dict)
        assert isinstance(body["job"], dict)
        assert body["restore_run"]["status"] == expected_status
        assert body["job"]["type"] == expected_job_type
        assert set(body["job"]["payload"]) == {"restore_run_id", "backup_run_id", "new_deployment_name"}
        if expect_linked_job_id:
            assert body["restore_run"]["job_id"] == body["job"]["id"]

    return _assert


def _assert_restore_event_list(
    min_length: int,
    *,
    expected_last_event_type: str | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        assert len(body) >= min_length
        for item in body:
            assert set(item) >= {
                "id",
                "restore_run_id",
                "level",
                "event_type",
                "message",
                "metadata",
                "created_at",
            }
        if expected_last_event_type is not None:
            assert body[-1]["event_type"] == expected_last_event_type

    return _assert


def _assert_agent_backup_context(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert set(body) >= {
        "backup_run_id",
        "policy_id",
        "job_id",
        "deployment_id",
        "deployment_name",
        "target_type",
        "scopes",
        "artifact_name",
        "deployment_metadata",
        "named_volumes",
    }


def _assert_agent_restore_context(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert set(body) >= {
        "restore_run_id",
        "backup_run_id",
        "job_id",
        "source_deployment_id",
        "source_deployment_name",
        "target_agent_id",
        "target_node_id",
        "new_deployment_name",
        "restore_mode",
        "artifact_name",
        "artifact_path",
        "source_deployment_metadata",
    }


def _assert_latest_runtime_capabilities(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
    body = response.json()
    assert isinstance(body, dict)
    assert isinstance(body["capabilities"], dict)
    assert set(body["capabilities"]) >= {
        "docker_available",
        "compose_available",
        "runtime",
        "can_manage_forgebox_deployments",
    }


def _assert_secret_read(
    *,
    expected_name: str | None = None,
    secret_id_meta_key: str | None = None,
    plaintext_meta_key: str | None = None,
    expect_deleted: bool | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) == {
            "id",
            "name",
            "scope",
            "description",
            "metadata",
            "created_at",
            "updated_at",
            "last_used_at",
            "deleted_at",
        }
        assert body["scope"] == "global"
        assert isinstance(body["metadata"], dict)
        assert "value" not in body
        assert "encrypted_value" not in body
        assert "token_hash" not in body
        if expected_name is not None:
            assert body["name"] == expected_name
        if secret_id_meta_key is not None:
            assert body["id"] == prepared.meta[secret_id_meta_key]
        if plaintext_meta_key is not None:
            assert prepared.meta[plaintext_meta_key] not in response.text
        if expect_deleted is True:
            assert isinstance(body["deleted_at"], str)
        elif expect_deleted is False:
            assert body["deleted_at"] is None

    return _assert


def _assert_secret_list(
    *,
    exact_length: int | None = None,
    expected_names: Sequence[str] | None = None,
    plaintext_values: Sequence[str] | None = None,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, __: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, list)
        if exact_length is not None:
            assert len(body) == exact_length
        if expected_names is not None:
            assert [item["name"] for item in body] == list(expected_names)
        for item in body:
            assert set(item) == {
                "id",
                "name",
                "scope",
                "description",
                "metadata",
                "created_at",
                "updated_at",
                "last_used_at",
                "deleted_at",
            }
            assert item["scope"] == "global"
            assert isinstance(item["metadata"], dict)
            assert "value" not in item
            assert "encrypted_value" not in item
            assert "token_hash" not in item
            assert item["deleted_at"] is None
        for plaintext_value in plaintext_values or ():
            assert plaintext_value not in response.text

    return _assert


def _assert_runtime_deployment_job_without_forbidden_text(
    expected_type: str,
    expected_status: str | None = None,
    *,
    forbidden_meta_keys: Sequence[str] = (),
) -> ResponseAsserter:
    base_assert = _assert_runtime_deployment_job(expected_type, expected_status)

    def _assert(ctx: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        base_assert(ctx, response, prepared)
        for meta_key in forbidden_meta_keys:
            assert str(prepared.meta[meta_key]) not in response.text

    return _assert


def _assert_template_execution_context(
    *,
    expected_secret_name: str,
    plaintext_meta_key: str,
    site_name_meta_key: str,
) -> ResponseAsserter:
    def _assert(_: MatrixContext, response: Response, prepared: PreparedRequest) -> None:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body) == {
            "job_id",
            "deployment_id",
            "template_id",
            "deployment_name",
            "runtime_deployment_id",
            "parameters",
            "secrets",
        }
        assert body["job_id"] == prepared.meta["job_id"]
        assert body["deployment_id"] == prepared.meta["deployment_id"]
        assert body["template_id"] == "whoami-parameterized"
        assert body["deployment_name"] == prepared.meta["deployment_name"]
        assert body["runtime_deployment_id"] == prepared.meta["deployment_name"]
        assert body["parameters"] == {"site_name": prepared.meta[site_name_meta_key]}
        assert body["secrets"] == {
            expected_secret_name: prepared.meta[plaintext_meta_key],
        }
        assert "encrypted_value" not in response.text
        assert "token_hash" not in response.text
        assert "agent_token" not in response.text
        assert "join_token" not in response.text

    return _assert


class MatrixContext:
    def __init__(self, client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
        self.client = client
        self.db_session = db_session
        self.monkeypatch = monkeypatch
        self._cached_human_auth_headers: dict[str, dict[str, str]] = {}

    def request(self, spec: EndpointSpec, prepared: PreparedRequest) -> Response:
        kwargs: dict[str, Any] = {}
        if prepared.params is not None:
            kwargs["params"] = dict(prepared.params)
        headers = self._headers_for_request(spec, prepared)
        if headers is not None:
            kwargs["headers"] = headers
        if prepared.json is not UNSET:
            kwargs["json"] = prepared.json
        return self.client.request(spec.method, prepared.path, **kwargs)

    def _headers_for_request(self, spec: EndpointSpec, prepared: PreparedRequest) -> dict[str, str] | None:
        headers = dict(prepared.headers or {})
        endpoint_permission = get_endpoint_permission(spec.method, spec.path_template)
        assert endpoint_permission is not None, f"Missing endpoint permission for {spec.method} {spec.path_template}"

        if (
            endpoint_permission.auth_classification == AUTH_CLASSIFICATION_HUMAN
            and not any(header_name.lower() == "authorization" for header_name in headers)
        ):
            headers.update(self._default_human_auth_headers())

        return headers or None

    def _default_human_auth_headers(self) -> dict[str, str]:
        cached_headers = self._cached_human_auth_headers.get("admin")
        if cached_headers is not None:
            return dict(cached_headers)

        headers = self.auth_header_for_user(
            email="matrix-admin@example.com",
            password="VerySecurePassword123",
            name="Matrix Admin",
            role="admin",
        )
        self._cached_human_auth_headers["admin"] = dict(headers)
        return dict(headers)

    def unique(self, prefix: str) -> str:
        return f"{prefix}-{uuid4().hex[:8]}"

    def create_join_token_api(
        self,
        *,
        description: str | None = None,
        is_reusable: bool = False,
        expires_in_minutes: int | None = 60,
    ) -> dict[str, Any]:
        payload = {
            "description": description or self.unique("join-token"),
            "expires_in_minutes": expires_in_minutes,
            "is_reusable": is_reusable,
        }
        response = self.client.post("/api/v1/agent-join-tokens", json=payload)
        assert response.status_code == 201
        return response.json()

    def register_agent_api(
        self,
        *,
        join_token: str | None = None,
        hostname: str | None = None,
    ) -> dict[str, str]:
        token = join_token or self.create_join_token_api()["token"]
        host = hostname or self.unique("worker")
        response = self.client.post(
            "/api/v1/agents/register",
            json={
                "join_token": token,
                "hostname": host,
                "os_name": "Linux",
                "os_version": "6.x",
                "architecture": "x86_64",
                "agent_version": "0.1.0",
            },
        )
        assert response.status_code == 201
        return response.json()

    def create_agent_direct(self, *, name: str | None = None, status: str = "online") -> AgentFixture:
        now = datetime(2026, 5, 26, 12, 0, tzinfo=UTC)
        hostname = name or self.unique("agent")
        node = Node(
            name=f"{hostname}-{uuid4().hex[:6]}",
            hostname=hostname,
            role="worker",
            status=status,
            runtime="unknown",
            is_local=False,
            os_name="Linux",
            os_version="6.x",
            architecture="x86_64",
            last_seen_at=now,
        )
        self.db_session.add(node)
        self.db_session.flush()

        raw_token = f"fb_agent_{uuid4().hex}"
        agent = Agent(
            node_id=node.id,
            name=hostname,
            version="0.1.0",
            status=status,
            token_hash=hash_token(raw_token),
            last_seen_at=now,
            registered_at=now,
        )
        self.db_session.add(agent)
        self.db_session.commit()
        self.db_session.refresh(agent)
        return AgentFixture(id=agent.id, node_id=agent.node_id, token=raw_token, name=hostname)

    def create_user_direct(
        self,
        *,
        email: str | None = None,
        password: str = "VerySecurePassword123",
        name: str = "Auth User",
        role: str = "admin",
        is_active: bool = True,
    ) -> User:
        return create_user(
            self.db_session,
            email=email or f"{self.unique('user')}@example.com",
            name=name,
            password=password,
            role=role,
            is_active=is_active,
        )

    def login_user_api(
        self,
        *,
        email: str = "admin@example.com",
        password: str = "VerySecurePassword123",
        name: str = "Admin User",
        role: str = "admin",
    ) -> dict[str, Any]:
        user = self.create_user_direct(email=email, password=password, name=name, role=role)
        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": password},
        )
        assert response.status_code == 200
        return response.json()

    def auth_header_for_user(
        self,
        *,
        email: str = "admin@example.com",
        password: str = "VerySecurePassword123",
        name: str = "Admin User",
        role: str = "admin",
    ) -> dict[str, str]:
        login = self.login_user_api(email=email, password=password, name=name, role=role)
        return {"Authorization": f"Bearer {login['access_token']}"}

    def create_secret_api(
        self,
        *,
        name: str | None = None,
        description: str | None = None,
        value: str | None = None,
        scope: str = "global",
    ) -> dict[str, Any]:
        payload = {
            "name": name or self.unique("secret"),
            "value": value or f"{self.unique('secret-value')}-plaintext",
            "scope": scope,
        }
        if description is not None:
            payload["description"] = description

        response = self.client.post("/api/v1/secrets", json=payload)
        assert response.status_code == 201
        return response.json()

    def clear_users(self) -> None:
        self.db_session.query(User).delete()
        self.db_session.commit()

    def create_job_api(
        self,
        *,
        agent_id: UUID,
        job_type: str = "agent.ping",
        payload: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = self.client.post(
            "/api/v1/jobs",
            json={
                "agent_id": str(agent_id),
                "type": job_type,
                "payload": dict(payload or {}),
            },
        )
        assert response.status_code == 201
        return response.json()

    def poll_job(self, agent: AgentFixture) -> dict[str, Any]:
        response = self.client.post(
            "/api/v1/agents/jobs/poll",
            json={"agent_id": str(agent.id), "agent_token": agent.token},
        )
        assert response.status_code == 200
        return response.json()

    def start_job(self, agent: AgentFixture, job_id: str) -> dict[str, Any]:
        response = self.client.post(
            f"/api/v1/agents/jobs/{job_id}/start",
            json={"agent_id": str(agent.id), "agent_token": agent.token},
        )
        assert response.status_code == 200
        return response.json()

    def dispatch_job(self, agent: AgentFixture, job_id: str) -> dict[str, Any]:
        for _ in range(10):
            polled = self.poll_job(agent)
            job = polled["job"]
            assert job is not None
            if job["id"] == job_id:
                return job
        raise AssertionError(f"Job {job_id} was not dispatched for agent {agent.id}.")

    def complete_job(
        self,
        agent: AgentFixture,
        job_id: str,
        *,
        result: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = self.client.post(
            f"/api/v1/agents/jobs/{job_id}/complete",
            json={
                "agent_id": str(agent.id),
                "agent_token": agent.token,
                "result": dict(result or {}),
            },
        )
        assert response.status_code == 200
        return response.json()

    def prepare_dispatched_job(self, *, job_type: str = "agent.ping") -> tuple[AgentFixture, dict[str, Any]]:
        agent = self.create_agent_direct()
        job = self.create_job_api(agent_id=agent.id, job_type=job_type)
        self.poll_job(agent)
        return agent, job

    def prepare_running_job(self, *, job_type: str = "agent.ping") -> tuple[AgentFixture, dict[str, Any]]:
        agent, job = self.prepare_dispatched_job(job_type=job_type)
        self.start_job(agent, job["id"])
        return agent, job

    def create_smoke_deployment(self, *, status: str = "pending") -> tuple[AgentFixture, Any]:
        agent = self.create_agent_direct()
        deployment = create_pending_smoke_deployment(self.db_session, agent.id)
        if status != "pending":
            deployment = mark_deployment_status(self.db_session, deployment.id, status)
        return agent, deployment

    def create_template_deployment(self, *, status: str = "pending", name: str | None = None) -> tuple[AgentFixture, Any]:
        agent = self.create_agent_direct()
        deployment, _ = create_template_deployment_job(
            self.db_session,
            template_id="whoami",
            agent_id=agent.id,
            deployment_name=name or self.unique("whoami"),
        )
        if status != "pending":
            deployment = mark_deployment_status(self.db_session, deployment.id, status)
        return agent, deployment

    def prepare_parameterized_template_deployment_job(
        self,
        *,
        deployment_name: str | None = None,
        site_name: str = "ForgeBox Demo",
    ) -> dict[str, Any]:
        agent = self.create_agent_direct()
        secret_name = self.unique("secret")
        plaintext = f"{self.unique('secret-value')}-plaintext"
        secret = self.create_secret_api(name=secret_name, value=plaintext)
        final_deployment_name = deployment_name or self.unique("whoami-parameterized")
        deployment, job = create_template_deployment_job(
            self.db_session,
            template_id="whoami-parameterized",
            agent_id=agent.id,
            deployment_name=final_deployment_name,
            parameters={"site_name": site_name},
            secrets={"admin_password": {"secret_id": secret["id"]}},
        )
        return {
            "agent": agent,
            "secret": secret,
            "plaintext": plaintext,
            "site_name": site_name,
            "deployment_name": final_deployment_name,
            "deployment_id": str(deployment.id),
            "job_id": str(job.id),
        }

    def create_gateway_route_api(self, *, deployment_id: UUID, route_slug: str) -> dict[str, Any]:
        response = self.client.post(
            f"/api/v1/deployments/{deployment_id}/gateway-route",
            json={"route_slug": route_slug},
        )
        assert response.status_code == 201
        return response.json()

    def create_backup_policy_api(
        self,
        *,
        deployment_id: UUID,
        name: str | None = None,
        scopes: Sequence[str] | None = None,
        target_config: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "deployment_id": str(deployment_id),
            "name": name or self.unique("backup-policy"),
            "target_type": "local_agent_filesystem",
            "scopes": list(scopes or ["deployment_metadata", "deployment_compose_directory"]),
        }
        if target_config is not None:
            payload["target_config"] = dict(target_config)
        response = self.client.post("/api/v1/backup-policies", json=payload)
        assert response.status_code == 201
        return response.json()

    def create_alert_rule_api(
        self,
        *,
        target_type: str,
        target_id: UUID | str | None,
        rule_type: str = "agent_stale",
        severity: str = "warning",
        name: str | None = None,
        threshold: Mapping[str, Any] | None = None,
        cooldown_seconds: int = 300,
        enabled: bool = True,
        metadata: Mapping[str, Any] | None = None,
        json: Any = UNSET,
    ) -> dict[str, Any]:
        payload: Any = json
        if payload is UNSET:
            payload = {
                "name": name or self.unique("alert-rule"),
                "rule_type": rule_type,
                "severity": severity,
                "target_type": target_type,
                "target_id": str(target_id) if target_id is not None else None,
                "enabled": enabled,
                "threshold": dict(threshold or {"stale_after_seconds": 120}),
                "cooldown_seconds": cooldown_seconds,
                "metadata": dict(metadata or {}),
            }
        response = self.client.post("/api/v1/alert-rules", json=payload)
        assert response.status_code == 201
        return response.json()

    def add_health_snapshot(
        self,
        *,
        target_type: str,
        target_id: UUID | str,
        status: str = "healthy",
        summary: str | None = None,
        source: str = "agent",
        metadata: Mapping[str, Any] | None = None,
        observed_at: datetime | None = None,
    ) -> Any:
        return record_health_snapshot(
            self.db_session,
            target_type=target_type,
            target_id=target_id,
            status=status,
            summary=summary or f"{target_type} health {status}",
            source=source,
            metadata=metadata,
            observed_at=observed_at,
        )

    def create_incident_direct(
        self,
        *,
        rule_id: UUID | str | None = None,
        target_type: str | None = None,
        target_id: UUID | str | None = None,
        severity: str | None = None,
        title: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Any:
        return create_incident(
            self.db_session,
            rule_id=rule_id,
            target_type=target_type,
            target_id=target_id,
            severity=severity,
            title=title or self.unique("incident"),
            metadata=metadata or {"plain": "ok"},
        )

    def prepare_incident(
        self,
        *,
        status: Literal["open", "acknowledged", "resolved", "closed"] = "open",
    ) -> tuple[AgentFixture, dict[str, Any], Any]:
        agent = self.create_agent_direct()
        rule = self.create_alert_rule_api(target_type="agent", target_id=agent.id)
        incident = self.create_incident_direct(rule_id=rule["id"], title=self.unique("incident"))

        if status == "acknowledged":
            acknowledge_incident_service(
                self.db_session,
                incident_id=incident.id,
                actor_type="system",
                actor_id=None,
            )
        elif status == "resolved":
            resolve_incident_service(
                self.db_session,
                incident_id=incident.id,
                actor_type="system",
                actor_id=None,
            )
        elif status == "closed":
            resolve_incident_service(
                self.db_session,
                incident_id=incident.id,
                actor_type="system",
                actor_id=None,
            )
            close_incident_service(
                self.db_session,
                incident_id=incident.id,
                actor_type="system",
                actor_id=None,
            )

        self.db_session.refresh(incident)
        return agent, rule, incident

    def create_backup_run_api(self, *, policy_id: UUID | str, json: Any = UNSET) -> dict[str, Any]:
        path = f"/api/v1/backup-policies/{policy_id}/runs"
        kwargs: dict[str, Any] = {}
        if json is not UNSET:
            kwargs["json"] = json
        response = self.client.post(path, **kwargs)
        assert response.status_code == 201
        return response.json()

    def create_backup_verify_api(self, *, run_id: UUID | str, json: Any = UNSET) -> dict[str, Any]:
        path = f"/api/v1/backup-runs/{run_id}/verify"
        kwargs: dict[str, Any] = {}
        if json is not UNSET:
            kwargs["json"] = json
        response = self.client.post(path, **kwargs)
        assert response.status_code == 201
        return response.json()

    def complete_backup_run_artifact(
        self,
        agent: AgentFixture,
        deployment: Any,
        run: Mapping[str, Any],
        *,
        size_bytes: int = 4096,
        checksum_sha256: str = "a" * 64,
    ) -> dict[str, Any]:
        response = self.client.post(
            f"/api/v1/agents/backup-runs/{run['backup_run']['id']}/complete",
            json={
                "agent_id": str(agent.id),
                "agent_token": agent.token,
                "job_id": run["job"]["id"],
                "result": {
                    "message": "Backup archive created.",
                    "artifact_name": run["backup_run"]["artifact_name"],
                    "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment.name}/{run['backup_run']['id']}/{run['backup_run']['artifact_name']}",
                    "size_bytes": size_bytes,
                    "checksum_sha256": checksum_sha256,
                },
            },
        )
        assert response.status_code == 200
        return response.json()

    def prepare_backup_run(
        self,
        *,
        scopes: Sequence[str] | None = None,
        deployment_name: str | None = None,
        working_directory: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        job_state: Literal["queued", "dispatched", "running"] = "queued",
    ) -> tuple[AgentFixture, Any, dict[str, Any], dict[str, Any]]:
        agent, deployment = self.create_template_deployment(name=deployment_name or self.unique("whoami"))
        if working_directory is not None:
            deployment.working_directory = working_directory
        if metadata is not None:
            deployment.metadata_json = {**(deployment.metadata_json or {}), **dict(metadata)}
        if working_directory is not None or metadata is not None:
            self.db_session.commit()
            self.db_session.refresh(deployment)

        policy = self.create_backup_policy_api(
            deployment_id=deployment.id,
            scopes=scopes,
        )
        run = self.create_backup_run_api(policy_id=policy["id"])

        if job_state == "dispatched":
            self.dispatch_job(agent, run["job"]["id"])
        elif job_state == "running":
            self.dispatch_job(agent, run["job"]["id"])
            self.start_job(agent, run["job"]["id"])

        return agent, deployment, policy, run

    def create_restore_run_api(
        self,
        *,
        backup_run_id: UUID | str,
        target_agent_id: UUID | str,
        new_deployment_name: str | None = None,
        json: Any = UNSET,
    ) -> dict[str, Any]:
        payload: Any = json
        if payload is UNSET:
            payload = {
                "backup_run_id": str(backup_run_id),
                "target_agent_id": str(target_agent_id),
                "new_deployment_name": new_deployment_name or self.unique("restore"),
                "mode": "restore_as_new_deployment",
            }
        response = self.client.post("/api/v1/restore-runs", json=payload)
        assert response.status_code == 201
        return response.json()

    def create_restore_as_new_api(
        self,
        *,
        backup_run_id: UUID | str,
        target_agent_id: UUID | str,
        new_deployment_name: str | None = None,
        json: Any = UNSET,
    ) -> dict[str, Any]:
        payload: Any = json
        if payload is UNSET:
            payload = {
                "target_agent_id": str(target_agent_id),
                "new_deployment_name": new_deployment_name or self.unique("restore"),
            }
        response = self.client.post(
            f"/api/v1/backup-runs/{backup_run_id}/restore-as-new",
            json=payload,
        )
        assert response.status_code == 201
        return response.json()

    def prepare_restorable_backup_run(
        self,
        *,
        backup_state: Literal["succeeded", "verified"] = "succeeded",
        deployment_name: str | None = None,
    ) -> tuple[AgentFixture, Any, dict[str, Any], dict[str, Any]]:
        agent, deployment, policy, run = self.prepare_backup_run(
            deployment_name=deployment_name or self.unique("backup"),
        )
        self.dispatch_job(agent, run["job"]["id"])
        self.start_job(agent, run["job"]["id"])
        self.complete_backup_run_artifact(agent, deployment, run)

        if backup_state == "verified":
            verify_run = self.create_backup_verify_api(run_id=run["backup_run"]["id"])
            self.dispatch_job(agent, verify_run["job"]["id"])
            self.start_job(agent, verify_run["job"]["id"])
            self.complete_job(
                agent,
                verify_run["job"]["id"],
                result={
                    "success": True,
                    "message": "Backup artifact verified.",
                    "status": "verified",
                    "target_type": "local_agent_filesystem",
                    "scopes": ["deployment_metadata", "deployment_compose_directory"],
                    "artifact_name": run["backup_run"]["artifact_name"],
                    "verified": True,
                    "details": {
                        "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment.name}/{run['backup_run']['id']}/{run['backup_run']['artifact_name']}",
                        "size_bytes": 4096,
                        "checksum_sha256": "a" * 64,
                    },
                },
            )

        return agent, deployment, policy, run

    def prepare_restore_run(
        self,
        *,
        backup_state: Literal["succeeded", "verified"] = "succeeded",
        restore_job_state: Literal["queued", "dispatched", "running", "failed", "succeeded"] = "queued",
        source_name: str | None = None,
        restore_name: str | None = None,
    ) -> tuple[AgentFixture, Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
        agent, deployment, policy, backup_run = self.prepare_restorable_backup_run(
            backup_state=backup_state,
            deployment_name=source_name,
        )
        requested_restore_name = restore_name or self.unique("restore")
        restore_run = self.create_restore_as_new_api(
            backup_run_id=backup_run["backup_run"]["id"],
            target_agent_id=agent.id,
            new_deployment_name=requested_restore_name,
        )

        if restore_job_state == "dispatched":
            self.dispatch_job(agent, restore_run["job"]["id"])
        elif restore_job_state == "running":
            self.dispatch_job(agent, restore_run["job"]["id"])
            self.start_job(agent, restore_run["job"]["id"])
        elif restore_job_state == "failed":
            self.dispatch_job(agent, restore_run["job"]["id"])
            self.start_job(agent, restore_run["job"]["id"])
            self.fail_job(agent, restore_run["job"]["id"], error_message="restore failed")
        elif restore_job_state == "succeeded":
            self.dispatch_job(agent, restore_run["job"]["id"])
            self.start_job(agent, restore_run["job"]["id"])
            response = self.client.post(
                f"/api/v1/agents/restore-runs/{restore_run['restore_run']['id']}/complete",
                json={
                    "agent_id": str(agent.id),
                    "agent_token": agent.token,
                    "job_id": restore_run["job"]["id"],
                    "result": {
                        "message": "Restored deployment created.",
                        "runtime": "docker_compose",
                        "target_deployment_status": "running",
                        "template_id": "whoami",
                        "runtime_deployment_id": requested_restore_name,
                        "working_directory": f"/var/lib/forgebox-agent/runtime/compose/{requested_restore_name}",
                        "ports": [],
                        "services": [],
                        "named_volumes": [],
                        "volume_restore_status": "skipped",
                        "volume_restore_message": "Volume restore is not implemented in Stage 12C.",
                    },
                },
            )
            assert response.status_code == 200

        return agent, deployment, policy, backup_run, restore_run

    def add_metric_snapshot(self, node_id: UUID, *, index: int = 1) -> NodeMetricSnapshot:
        snapshot = NodeMetricSnapshot(
            node_id=node_id,
            cpu_percent=10.0 * index,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000 + index,
            memory_percent=50.0 + index,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000 + index,
            disk_percent=40.0 + index,
            uptime_seconds=100 * index,
            collected_at=datetime(2026, 5, 26, 12, index, tzinfo=UTC),
        )
        self.db_session.add(snapshot)
        self.db_session.commit()
        self.db_session.refresh(snapshot)
        return snapshot

    def add_host_info(self, node_id: UUID, *, index: int = 1, metadata: Mapping[str, Any] | None = None) -> Any:
        return upsert_node_host_info(
            self.db_session,
            node_id,
            HostInfoData(
                host_display_name=f"host-{index}",
                environment_hostname=f"env-{index}",
                container_hostname=f"container-{index}",
                environment_type="container",
                is_containerized=True,
                runtime="docker_compose",
                docker_available=True,
                docker_version="28.0.0",
                compose_available=True,
                compose_version="2.29.1",
                metadata_json=dict(metadata or {"platform": "Linux"}),
                collected_at=datetime(2026, 5, 26, 13, index, tzinfo=UTC),
            ),
        )

    def stub_local_metrics(self, *, index: int = 1) -> None:
        self.monkeypatch.setattr(
            "app.services.local_node.collect_local_metrics",
            lambda: LocalMetricData(
                cpu_percent=20.0 + index,
                memory_total_bytes=16_000,
                memory_used_bytes=8_000 + index,
                memory_percent=50.0 + index,
                disk_total_bytes=100_000,
                disk_used_bytes=40_000 + index,
                disk_percent=40.0 + index,
                uptime_seconds=1_000 + index,
                collected_at=datetime(2026, 5, 26, 14, index, tzinfo=UTC),
            ),
        )

    def stub_local_host_info(self, *, index: int = 1, metadata: Mapping[str, Any] | None = None) -> None:
        self.monkeypatch.setattr(
            "app.services.node_host_info.collect_local_host_info",
            lambda settings: HostInfoData(
                host_display_name=f"local-host-{index}",
                environment_hostname=f"local-env-{index}",
                container_hostname=f"local-env-{index}",
                environment_type="container",
                is_containerized=True,
                runtime="docker-compose",
                docker_available=False,
                compose_available=False,
                metadata_json=dict(metadata or {"platform": "Linux"}),
                collected_at=datetime(2026, 5, 26, 15, index, tzinfo=UTC),
            ),
        )

    def stub_gateway_client(
        self,
        *,
        health: GatewayHealth | None = None,
        load_error: Exception | None = None,
    ) -> GatewayClientStub:
        stub = GatewayClientStub(health=health, load_error=load_error)
        self.monkeypatch.setattr(
            "app.services.gateway_runtime.get_caddy_admin_client",
            lambda: stub,
        )
        return stub

    def fail_job(self, agent: AgentFixture, job_id: str, *, error_message: str) -> dict[str, Any]:
        response = self.client.post(
            f"/api/v1/agents/jobs/{job_id}/fail",
            json={
                "agent_id": str(agent.id),
                "agent_token": agent.token,
                "error_message": error_message,
            },
        )
        assert response.status_code == 200
        return response.json()


def _iter_application_routes() -> set[tuple[str, str]]:
    routes: set[tuple[str, str]] = set()
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path in FRAMEWORK_PATHS:
            continue
        for method in sorted(route.methods or set()):
            if method in {"HEAD", "OPTIONS"}:
                continue
            routes.add((method, route.path))
    return routes


def _is_gateway_route(path_template: str) -> bool:
    return path_template.startswith("/api/v1/gateway") or path_template.endswith("/gateway-route")


def _iter_gateway_application_routes() -> set[tuple[str, str]]:
    return {
        (method, path)
        for method, path in _iter_application_routes()
        if _is_gateway_route(path)
    }


def _iter_gateway_spec_routes() -> set[tuple[str, str]]:
    return {
        (spec.method, spec.path_template)
        for spec in ENDPOINT_SPECS
        if _is_gateway_route(spec.path_template)
    }


def _assert_no_sensitive_json(
    value: Any,
    *,
    allow_access_token: bool,
    allow_raw_join_token: bool,
    allow_raw_agent_token: bool,
    path: tuple[str, ...] = (),
) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            key_text = str(key)
            is_allowed_key = (
                allow_access_token and path == () and key_text == "access_token"
            ) or (allow_raw_join_token and path == () and key_text == "token") or (
                allow_raw_agent_token and path == () and key_text == "agent_token"
            )
            if SENSITIVE_KEY_PATTERN.search(key_text) and not is_allowed_key:
                raise AssertionError(f"sensitive key leaked at {'.'.join(path + (key_text,))}")
            if key_text == "access_token" and not is_allowed_key:
                raise AssertionError(f"sensitive key leaked at {'.'.join(path + (key_text,))}")
            _assert_no_sensitive_json(
                item,
                allow_access_token=allow_access_token,
                allow_raw_join_token=allow_raw_join_token,
                allow_raw_agent_token=allow_raw_agent_token,
                path=path + (key_text,),
            )
        return

    if isinstance(value, list):
        for index, item in enumerate(value):
            _assert_no_sensitive_json(
                item,
                allow_access_token=allow_access_token,
                allow_raw_join_token=allow_raw_join_token,
                allow_raw_agent_token=allow_raw_agent_token,
                path=path + (str(index),),
            )
        return

    if isinstance(value, str):
        lowered = value.lower()
        if "token_hash" in lowered:
            raise AssertionError(f"token_hash leaked at {'.'.join(path)}")
        if TOKEN_VALUE_PATTERN.search(value):
            allowed_join_value = allow_raw_join_token and path == ("token",) and value.startswith("fb_join_")
            allowed_agent_value = allow_raw_agent_token and path == ("agent_token",) and value.startswith("fb_agent_")
            if not (allowed_join_value or allowed_agent_value):
                raise AssertionError(f"raw token leaked at {'.'.join(path)}")


def _assert_no_sensitive_response(response: Response, case: EndpointCase) -> None:
    body = response.json()
    _assert_no_sensitive_json(
        body,
        allow_access_token=case.allow_access_token,
        allow_raw_join_token=case.allow_raw_join_token,
        allow_raw_agent_token=case.allow_raw_agent_token,
    )


def _base_registration_payload() -> dict[str, Any]:
    return {
        "hostname": "matrix-agent",
        "os_name": "Linux",
        "os_version": "6.x",
        "architecture": "x86_64",
        "agent_version": "0.1.0",
    }


def _health_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/health/live",
            cases=[
                EndpointCase("default", "success", 200, lambda ctx: _headers_case("/health/live"), _assert_health_live),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: _headers_case("/health/live", "application/json"),
                    _assert_health_live,
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: _headers_case("/health/live", "*/*"),
                    _assert_health_live,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/health/live", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/health/live", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/health/ready",
            cases=[
                EndpointCase("default", "success", 200, lambda ctx: _headers_case("/health/ready"), _assert_health_ready),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: _headers_case("/health/ready", "application/json"),
                    _assert_health_ready,
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: _headers_case("/health/ready", "*/*"),
                    _assert_health_ready,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/health/ready", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/health/ready", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/health/live",
            cases=[
                EndpointCase("default", "success", 200, lambda ctx: _headers_case("/api/v1/health/live"), _assert_health_live),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: _headers_case("/api/v1/health/live", "application/json"),
                    _assert_health_live,
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: _headers_case("/api/v1/health/live", "*/*"),
                    _assert_health_live,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/health/live", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/health/live", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/health/ready",
            cases=[
                EndpointCase("default", "success", 200, lambda ctx: _headers_case("/api/v1/health/ready"), _assert_health_ready),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: _headers_case("/api/v1/health/ready", "application/json"),
                    _assert_health_ready,
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: _headers_case("/api/v1/health/ready", "*/*"),
                    _assert_health_ready,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/health/ready", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/health/ready", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _health_state_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/health/snapshots",
            cases=[
                EndpointCase(
                    "empty_list",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/health/snapshots", params={"limit": 50}),
                    _assert_health_snapshot_list(exact_length=0),
                ),
                EndpointCase(
                    "single_snapshot",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_health_snapshot(target_type="agent", target_id=agent.id, status="healthy"),
                        _request(
                            "/api/v1/health/snapshots",
                            params={"target_type": "agent", "target_id": str(agent.id), "limit": 50},
                        ),
                    )[2],
                    _assert_health_snapshot_list(min_length=1, expected_first_status="healthy"),
                ),
                EndpointCase(
                    "latest_first",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_health_snapshot(
                            target_type="agent",
                            target_id=agent.id,
                            status="degraded",
                            observed_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
                        ),
                        ctx.add_health_snapshot(
                            target_type="agent",
                            target_id=agent.id,
                            status="healthy",
                            observed_at=datetime(2026, 6, 11, 11, 5, tzinfo=UTC),
                        ),
                        _request(
                            "/api/v1/health/snapshots",
                            params={"target_type": "agent", "target_id": str(agent.id), "limit": 50},
                        ),
                    )[3],
                    _assert_health_snapshot_list(min_length=2, expected_first_status="healthy"),
                ),
                EndpointCase(
                    "invalid_target_id_query",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/health/snapshots",
                        params={"target_type": "agent", "target_id": "not-a-uuid"},
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/health/snapshots", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/health/targets/{target_type}/{target_id}/latest",
            cases=[
                EndpointCase(
                    "healthy_snapshot",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_health_snapshot(target_type="agent", target_id=agent.id, status="healthy"),
                        _request(f"/api/v1/health/targets/agent/{agent.id}/latest"),
                    )[2],
                    _assert_health_snapshot_read("healthy", expected_target_type="agent"),
                ),
                EndpointCase(
                    "degraded_snapshot",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_health_snapshot(target_type="agent", target_id=agent.id, status="degraded"),
                        _request(f"/api/v1/health/targets/agent/{agent.id}/latest"),
                    )[2],
                    _assert_health_snapshot_read("degraded", expected_target_type="agent"),
                ),
                EndpointCase(
                    "latest_of_multiple",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_health_snapshot(
                            target_type="agent",
                            target_id=agent.id,
                            status="healthy",
                            observed_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
                        ),
                        ctx.add_health_snapshot(
                            target_type="agent",
                            target_id=agent.id,
                            status="unhealthy",
                            observed_at=datetime(2026, 6, 11, 11, 10, tzinfo=UTC),
                        ),
                        _request(f"/api/v1/health/targets/agent/{agent.id}/latest"),
                    )[3],
                    _assert_health_snapshot_read("unhealthy", expected_target_type="agent"),
                ),
                EndpointCase(
                    "invalid_target_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        _invalid_uuid_path("/api/v1/health/targets/{target_type}/{target_id}/latest")
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_health_snapshot(target_type="agent", target_id=agent.id, status="healthy"),
                        _request(f"/api/v1/health/targets/agent/{agent.id}/latest", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/alert-rules",
            cases=[
                EndpointCase(
                    "empty_list",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/alert-rules", params={"limit": 50}),
                    _assert_alert_rule_list(exact_length=0),
                ),
                EndpointCase(
                    "single_rule",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request("/api/v1/alert-rules", params={"limit": 50}),
                    )[2],
                    _assert_alert_rule_list(min_length=1),
                ),
                EndpointCase(
                    "filter_disabled",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        ctx.client.patch(f"/api/v1/alert-rules/{rule['id']}", json={"enabled": False}),
                        _request("/api/v1/alert-rules", params={"enabled": "false", "limit": 50}),
                    )[3],
                    _assert_alert_rule_list(min_length=1, expected_enabled=False),
                ),
                EndpointCase(
                    "invalid_target_id_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/alert-rules", params={"target_id": "not-a-uuid"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/alert-rules", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/alert-rules",
            cases=[
                EndpointCase(
                    "agent_stale",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/alert-rules",
                            json={
                                "name": ctx.unique("alert-rule"),
                                "rule_type": "agent_stale",
                                "severity": "warning",
                                "target_type": "agent",
                                "target_id": str(agent.id),
                                "threshold": {"stale_after_seconds": 120},
                                "cooldown_seconds": 300,
                            },
                        ),
                    )[1],
                    _assert_alert_rule(True, expected_rule_type="agent_stale"),
                ),
                EndpointCase(
                    "node_cpu_high",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/alert-rules",
                            json={
                                "name": ctx.unique("alert-rule"),
                                "rule_type": "node_cpu_high",
                                "severity": "critical",
                                "target_type": "node",
                                "target_id": str(agent.node_id),
                                "threshold": {"percent": 90},
                                "cooldown_seconds": 300,
                            },
                        ),
                    )[1],
                    _assert_alert_rule(True, expected_rule_type="node_cpu_high"),
                ),
                EndpointCase(
                    "node_disk_high",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/alert-rules",
                            json={
                                "name": ctx.unique("alert-rule"),
                                "rule_type": "node_disk_high",
                                "severity": "warning",
                                "target_type": "node",
                                "target_id": str(agent.node_id),
                                "threshold": {"percent": 95},
                                "cooldown_seconds": 600,
                            },
                        ),
                    )[1],
                    _assert_alert_rule(True, expected_rule_type="node_disk_high"),
                ),
                EndpointCase(
                    "invalid_target_type",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/alert-rules",
                        json={
                            "name": ctx.unique("alert-rule"),
                            "rule_type": "agent_stale",
                            "severity": "warning",
                            "target_type": "external_url",
                            "target_id": str(uuid4()),
                            "threshold": {"stale_after_seconds": 120},
                            "cooldown_seconds": 300,
                        },
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "dangerous_threshold",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/alert-rules",
                            json={
                                "name": ctx.unique("alert-rule"),
                                "rule_type": "agent_stale",
                                "severity": "warning",
                                "target_type": "agent",
                                "target_id": str(agent.id),
                                "threshold": {"command": "curl http://example.invalid"},
                                "cooldown_seconds": 300,
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/alerts/evaluate",
            cases=[
                EndpointCase(
                    "no_rules",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/alerts/evaluate"),
                    _assert_health_evaluation_result(
                        expected_total_rules=0,
                        expected_total_results=0,
                        expected_triggered_count=0,
                        expected_resolved_count=0,
                        expected_ok_count=0,
                        expected_skipped_count=0,
                        expected_cooldown_suppressed_count=0,
                    ),
                ),
                EndpointCase(
                    "agent_stale_triggers_incident",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        agent_row := ctx.db_session.get(Agent, agent.id),
                        setattr(agent_row, "last_seen_at", datetime(2020, 1, 1, tzinfo=UTC)),
                        ctx.db_session.commit(),
                        ctx.create_alert_rule_api(
                            target_type="agent",
                            target_id=agent.id,
                            rule_type="agent_stale",
                            threshold={"stale_after_seconds": 60},
                        ),
                        _request("/api/v1/alerts/evaluate"),
                    )[5],
                    _assert_health_evaluation_result(
                        expected_total_rules=1,
                        expected_total_results=1,
                        expected_triggered_count=1,
                        expected_resolved_count=0,
                        expected_ok_count=0,
                        expected_skipped_count=0,
                        expected_cooldown_suppressed_count=0,
                        expected_rule_types=["agent_stale"],
                    ),
                ),
                EndpointCase(
                    "deployment_not_running_triggers_incident",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.create_template_deployment(name=ctx.unique("health-deployment")),
                        ctx.add_health_snapshot(
                            target_type="deployment",
                            target_id=prepared[1].id,
                            status="unhealthy",
                        ),
                        ctx.create_alert_rule_api(
                            target_type="deployment",
                            target_id=prepared[1].id,
                            rule_type="deployment_not_running",
                            severity="critical",
                            threshold={},
                        ),
                        _request("/api/v1/alerts/evaluate"),
                    )[3],
                    _assert_health_evaluation_result(
                        expected_total_rules=1,
                        expected_total_results=1,
                        expected_triggered_count=1,
                        expected_resolved_count=0,
                        expected_ok_count=0,
                        expected_skipped_count=0,
                        expected_cooldown_suppressed_count=0,
                        expected_rule_types=["deployment_not_running"],
                    ),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/alerts/evaluate", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/alerts/evaluate", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/alert-rules/{rule_id}",
            cases=[
                EndpointCase(
                    "detail_enabled",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request(f"/api/v1/alert-rules/{rule['id']}"),
                    )[2],
                    _assert_alert_rule(True),
                ),
                EndpointCase(
                    "detail_disabled",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        ctx.client.patch(f"/api/v1/alert-rules/{rule['id']}", json={"enabled": False}),
                        _request(f"/api/v1/alert-rules/{rule['id']}"),
                    )[3],
                    _assert_alert_rule(False),
                ),
                EndpointCase(
                    "detail_node_rule",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(
                            target_type="node",
                            target_id=agent.node_id,
                            rule_type="node_cpu_high",
                            threshold={"percent": 90},
                        ),
                        _request(f"/api/v1/alert-rules/{rule['id']}"),
                    )[2],
                    _assert_alert_rule(True, expected_rule_type="node_cpu_high"),
                ),
                EndpointCase(
                    "invalid_rule_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/alert-rules/{rule_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request(f"/api/v1/alert-rules/{rule['id']}", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="PATCH",
            path_template="/api/v1/alert-rules/{rule_id}",
            cases=[
                EndpointCase(
                    "disable_rule",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request(f"/api/v1/alert-rules/{rule['id']}", json={"enabled": False}),
                    )[2],
                    _assert_alert_rule(False),
                ),
                EndpointCase(
                    "re_enable_rule",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        ctx.client.patch(f"/api/v1/alert-rules/{rule['id']}", json={"enabled": False}),
                        _request(f"/api/v1/alert-rules/{rule['id']}", json={"enabled": True}),
                    )[3],
                    _assert_alert_rule(True),
                ),
                EndpointCase(
                    "metadata_patch",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request(
                            f"/api/v1/alert-rules/{rule['id']}",
                            json={"metadata": {"plain": "ok", "join_token": "fb_join_matrix_secret"}},
                        ),
                    )[2],
                    _assert_alert_rule(True),
                ),
                EndpointCase(
                    "invalid_rule_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        _invalid_uuid_path("/api/v1/alert-rules/{rule_id}"),
                        json={"enabled": False},
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_extra_field",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request(f"/api/v1/alert-rules/{rule['id']}", json={"enabled": False, "path": "/etc"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="DELETE",
            path_template="/api/v1/alert-rules/{rule_id}",
            cases=[
                EndpointCase(
                    "enabled_rule",
                    "success",
                    204,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request(f"/api/v1/alert-rules/{rule['id']}"),
                    )[2],
                    _assert_no_content,
                ),
                EndpointCase(
                    "already_disabled",
                    "success",
                    204,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        ctx.client.patch(f"/api/v1/alert-rules/{rule['id']}", json={"enabled": False}),
                        _request(f"/api/v1/alert-rules/{rule['id']}"),
                    )[3],
                    _assert_no_content,
                ),
                EndpointCase(
                    "node_rule",
                    "success",
                    204,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(
                            target_type="node",
                            target_id=agent.node_id,
                            rule_type="node_cpu_high",
                            threshold={"percent": 90},
                        ),
                        _request(f"/api/v1/alert-rules/{rule['id']}"),
                    )[2],
                    _assert_no_content,
                ),
                EndpointCase(
                    "invalid_rule_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/alert-rules/{rule_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        rule := ctx.create_alert_rule_api(target_type="agent", target_id=agent.id),
                        _request(f"/api/v1/alert-rules/{rule['id']}", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/incidents",
            cases=[
                EndpointCase(
                    "empty_list",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/incidents", params={"limit": 50}),
                    _assert_incident_list(exact_length=0),
                ),
                EndpointCase(
                    "open_incident",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request("/api/v1/incidents", params={"limit": 50}),
                    )[1],
                    _assert_incident_list(min_length=1, expected_status="open"),
                ),
                EndpointCase(
                    "filter_closed",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="closed"),
                        _request("/api/v1/incidents", params={"status": "closed", "limit": 50}),
                    )[1],
                    _assert_incident_list(min_length=1, expected_status="closed"),
                ),
                EndpointCase(
                    "invalid_rule_id_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/incidents", params={"rule_id": "not-a-uuid"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_status_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/incidents", params={"status": "broken"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/incidents/{incident_id}",
            cases=[
                EndpointCase(
                    "detail_open",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}"),
                    )[1],
                    _assert_incident_read("open"),
                ),
                EndpointCase(
                    "detail_acknowledged",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="acknowledged"),
                        _request(f"/api/v1/incidents/{prepared[2].id}"),
                    )[1],
                    _assert_incident_read("acknowledged"),
                ),
                EndpointCase(
                    "detail_closed",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="closed"),
                        _request(f"/api/v1/incidents/{prepared[2].id}"),
                    )[1],
                    _assert_incident_read("closed"),
                ),
                EndpointCase(
                    "invalid_incident_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/incidents/{incident_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/incidents/{incident_id}/events",
            cases=[
                EndpointCase(
                    "open_events",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/events"),
                    )[1],
                    _assert_incident_event_list(1, expected_last_event_type="created"),
                ),
                EndpointCase(
                    "acknowledged_events",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="acknowledged"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/events"),
                    )[1],
                    _assert_incident_event_list(2, expected_last_event_type="acknowledged"),
                ),
                EndpointCase(
                    "closed_events",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="closed"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/events"),
                    )[1],
                    _assert_incident_event_list(3, expected_last_event_type="closed"),
                ),
                EndpointCase(
                    "invalid_incident_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/incidents/{incident_id}/events")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/events", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/incidents/{incident_id}/acknowledge",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/acknowledge"),
                    )[1],
                    _assert_incident_read("acknowledged"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/acknowledge", json={}),
                    )[1],
                    _assert_incident_read("acknowledged"),
                ),
                EndpointCase(
                    "metadata_body",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(
                            f"/api/v1/incidents/{prepared[2].id}/acknowledge",
                            json={"metadata": {"plain": "ok", "join_token": "fb_join_matrix_secret"}},
                        ),
                    )[1],
                    _assert_incident_read("acknowledged"),
                ),
                EndpointCase(
                    "invalid_incident_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/incidents/{incident_id}/acknowledge")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/acknowledge", json={"path": "/etc"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/incidents/{incident_id}/resolve",
            cases=[
                EndpointCase(
                    "open_incident",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/resolve"),
                    )[1],
                    _assert_incident_read("resolved"),
                ),
                EndpointCase(
                    "acknowledged_incident",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="acknowledged"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/resolve", json={}),
                    )[1],
                    _assert_incident_read("resolved"),
                ),
                EndpointCase(
                    "custom_message",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(
                            f"/api/v1/incidents/{prepared[2].id}/resolve",
                            json={"message": "Incident resolved by operator."},
                        ),
                    )[1],
                    _assert_incident_read("resolved"),
                ),
                EndpointCase(
                    "invalid_incident_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/incidents/{incident_id}/resolve")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="open"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/resolve", json={"path": "/etc"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/incidents/{incident_id}/close",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="resolved"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/close"),
                    )[1],
                    _assert_incident_read("closed"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="resolved"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/close", json={}),
                    )[1],
                    _assert_incident_read("closed"),
                ),
                EndpointCase(
                    "custom_message",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="resolved"),
                        _request(
                            f"/api/v1/incidents/{prepared[2].id}/close",
                            json={"message": "Incident closed after review."},
                        ),
                    )[1],
                    _assert_incident_read("closed"),
                ),
                EndpointCase(
                    "invalid_incident_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/incidents/{incident_id}/close")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_incident(status="resolved"),
                        _request(f"/api/v1/incidents/{prepared[2].id}/close", json={"path": "/etc"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _system_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/system/info",
            cases=[
                EndpointCase("default", "success", 200, lambda ctx: _headers_case("/api/v1/system/info"), _assert_system_info),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: _headers_case("/api/v1/system/info", "application/json"),
                    _assert_system_info,
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: _headers_case("/api/v1/system/info", "*/*"),
                    _assert_system_info,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/system/info", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/system/info", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        )
    ]


def _auth_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/auth/login",
            cases=[
                EndpointCase(
                    "default",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.create_user_direct(email="admin@example.com", password="VerySecurePassword123", name="Admin User"),
                        _request(
                            "/api/v1/auth/login",
                            json={"email": "admin@example.com", "password": "VerySecurePassword123"},
                        ),
                    )[1],
                    _assert_auth_login_response("admin@example.com", "admin"),
                    allow_access_token=True,
                ),
                EndpointCase(
                    "uppercase_email",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.create_user_direct(email="Admin@Example.com", password="VerySecurePassword123", name="Admin User"),
                        _request(
                            "/api/v1/auth/login",
                            json={"email": "ADMIN@EXAMPLE.COM", "password": "VerySecurePassword123"},
                        ),
                    )[1],
                    _assert_auth_login_response("admin@example.com", "admin"),
                    allow_access_token=True,
                ),
                EndpointCase(
                    "surrounding_whitespace",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.create_user_direct(
                            email="operator@example.com",
                            password="VerySecurePassword123",
                            name="Operator User",
                            role="operator",
                        ),
                        _request(
                            "/api/v1/auth/login",
                            json={"email": "  operator@example.com  ", "password": "VerySecurePassword123"},
                        ),
                    )[1],
                    _assert_auth_login_response("operator@example.com", "operator"),
                    allow_access_token=True,
                ),
                EndpointCase(
                    "missing_password",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/auth/login", json={"email": "admin@example.com"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_email",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/auth/login", json={"password": "VerySecurePassword123"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/auth/me",
            cases=[
                EndpointCase(
                    "admin",
                    "success",
                    200,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(
                            email="admin@example.com",
                            password="VerySecurePassword123",
                            name="Admin User",
                            role="admin",
                        ),
                        _request("/api/v1/auth/me", headers=headers),
                    )[1],
                    _assert_auth_user_read("admin@example.com", "admin"),
                ),
                EndpointCase(
                    "operator",
                    "success",
                    200,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(
                            email="operator@example.com",
                            password="VerySecurePassword123",
                            name="Operator User",
                            role="operator",
                        ),
                        _request("/api/v1/auth/me", headers=headers),
                    )[1],
                    _assert_auth_user_read("operator@example.com", "operator"),
                ),
                EndpointCase(
                    "viewer",
                    "success",
                    200,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(
                            email="viewer@example.com",
                            password="VerySecurePassword123",
                            name="Viewer User",
                            role="viewer",
                        ),
                        _request("/api/v1/auth/me", headers=headers),
                    )[1],
                    _assert_auth_user_read("viewer@example.com", "viewer"),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(),
                        _request("/api/v1/auth/me", headers=headers, params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(),
                        _request("/api/v1/auth/me", headers=headers, params={"debug": "true"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/auth/logout",
            cases=[
                EndpointCase(
                    "admin",
                    "success",
                    200,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(
                            email="admin@example.com",
                            password="VerySecurePassword123",
                            name="Admin User",
                            role="admin",
                        ),
                        _request("/api/v1/auth/logout", headers=headers),
                    )[1],
                    _assert_auth_logout,
                ),
                EndpointCase(
                    "operator",
                    "success",
                    200,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(
                            email="operator@example.com",
                            password="VerySecurePassword123",
                            name="Operator User",
                            role="operator",
                        ),
                        _request("/api/v1/auth/logout", headers=headers),
                    )[1],
                    _assert_auth_logout,
                ),
                EndpointCase(
                    "viewer",
                    "success",
                    200,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(
                            email="viewer@example.com",
                            password="VerySecurePassword123",
                            name="Viewer User",
                            role="viewer",
                        ),
                        _request("/api/v1/auth/logout", headers=headers),
                    )[1],
                    _assert_auth_logout,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(),
                        _request("/api/v1/auth/logout", headers=headers, params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        headers := ctx.auth_header_for_user(),
                        _request("/api/v1/auth/logout", headers=headers, params={"debug": "true"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/auth/status",
            cases=[
                EndpointCase(
                    "setup_required",
                    "success",
                    200,
                    lambda ctx: (ctx.clear_users(), _headers_case("/api/v1/auth/status"))[1],
                    _assert_auth_status(auth_enabled=True, has_users=False, bootstrap_required=True),
                ),
                EndpointCase(
                    "has_users",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.create_user_direct(email="admin@example.com", password="VerySecurePassword123", name="Admin User"),
                        _headers_case("/api/v1/auth/status"),
                    )[1],
                    _assert_auth_status(auth_enabled=True, has_users=True, bootstrap_required=False),
                ),
                EndpointCase(
                    "auth_disabled",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.clear_users(),
                        ctx.monkeypatch.delenv("FORGEBOX_AUTH_SECRET_KEY", raising=False),
                        get_settings.cache_clear(),
                        _headers_case("/api/v1/auth/status"),
                    )[3],
                    _assert_auth_status(auth_enabled=False, has_users=False, bootstrap_required=True),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/auth/status", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/auth/status", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _join_token_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agent-join-tokens",
            cases=[
                EndpointCase(
                    "basic",
                    "success",
                    201,
                    lambda ctx: _request(
                        "/api/v1/agent-join-tokens",
                        json={"description": ctx.unique("join"), "expires_in_minutes": 60, "is_reusable": False},
                    ),
                    _assert_join_token_created,
                    allow_raw_join_token=True,
                ),
                EndpointCase(
                    "reusable",
                    "success",
                    201,
                    lambda ctx: _request(
                        "/api/v1/agent-join-tokens",
                        json={"description": ctx.unique("join"), "expires_in_minutes": 30, "is_reusable": True},
                    ),
                    _assert_join_token_created,
                    allow_raw_join_token=True,
                ),
                EndpointCase(
                    "no_expiry",
                    "success",
                    201,
                    lambda ctx: _request(
                        "/api/v1/agent-join-tokens",
                        json={"description": ctx.unique("join"), "expires_in_minutes": None, "is_reusable": False},
                    ),
                    _assert_join_token_created,
                    allow_raw_join_token=True,
                ),
                EndpointCase(
                    "invalid_expiry_type",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/agent-join-tokens",
                        json={"description": "bad", "expires_in_minutes": {"minutes": 5}, "is_reusable": False},
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_expiry_value",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/agent-join-tokens",
                        json={"description": "bad", "expires_in_minutes": 0, "is_reusable": False},
                    ),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/agent-join-tokens",
            cases=[
                EndpointCase("empty", "success", 200, lambda ctx: _request("/api/v1/agent-join-tokens"), _assert_list_response(exact_length=0)),
                EndpointCase(
                    "single_item",
                    "success",
                    200,
                    lambda ctx: (ctx.create_join_token_api(), _request("/api/v1/agent-join-tokens"))[1],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "multiple_items",
                    "success",
                    200,
                    lambda ctx: (ctx.create_join_token_api(), ctx.create_join_token_api(is_reusable=True), _request("/api/v1/agent-join-tokens"))[2],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/agent-join-tokens", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/agent-join-tokens", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _agent_registration_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/register",
            cases=[
                EndpointCase(
                    "single_use",
                    "success",
                    201,
                    lambda ctx: _request(
                        "/api/v1/agents/register",
                        json={**_base_registration_payload(), "join_token": ctx.create_join_token_api()["token"], "hostname": ctx.unique("worker")},
                    ),
                    _assert_agent_registration,
                    allow_raw_agent_token=True,
                ),
                EndpointCase(
                    "reusable_first",
                    "success",
                    201,
                    lambda ctx: _request(
                        "/api/v1/agents/register",
                        json={
                            **_base_registration_payload(),
                            "join_token": ctx.create_join_token_api(is_reusable=True)["token"],
                            "hostname": ctx.unique("worker"),
                        },
                    ),
                    _assert_agent_registration,
                    allow_raw_agent_token=True,
                ),
                EndpointCase(
                    "reusable_second",
                    "success",
                    201,
                    lambda ctx: (
                        token := ctx.create_join_token_api(is_reusable=True)["token"],
                        ctx.register_agent_api(join_token=token),
                        _request(
                            "/api/v1/agents/register",
                            json={**_base_registration_payload(), "join_token": token, "hostname": ctx.unique("worker")},
                        ),
                    )[2],
                    _assert_agent_registration,
                    allow_raw_agent_token=True,
                ),
                EndpointCase(
                    "missing_join_token",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/agents/register", json=_base_registration_payload()),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "hostname_wrong_type",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/agents/register",
                        json={
                            **_base_registration_payload(),
                            "join_token": ctx.create_join_token_api()["token"],
                            "hostname": {"bad": True},
                        },
                    ),
                    _assert_bad_request,
                ),
            ],
        )
    ]


def _agent_mutation_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/heartbeat",
            cases=[
                EndpointCase(
                    "online",
                    "success",
                    200,
                    lambda ctx: (
                        reg := ctx.register_agent_api(),
                        _request(
                            "/api/v1/agents/heartbeat",
                            json={"agent_id": reg["agent_id"], "agent_token": reg["agent_token"], "status": "online"},
                            meta={"agent_id": reg["agent_id"]},
                        ),
                    )[1],
                    _assert_dict_keys("agent_id", "node_id", "status", "last_seen_at"),
                ),
                EndpointCase(
                    "offline",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/heartbeat",
                            json={"agent_id": str(agent.id), "agent_token": agent.token, "status": "offline"},
                        ),
                    )[1],
                    _assert_dict_keys("agent_id", "node_id", "status", "last_seen_at"),
                ),
                EndpointCase(
                    "unknown",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(status="unknown"),
                        _request(
                            "/api/v1/agents/heartbeat",
                            json={"agent_id": str(agent.id), "agent_token": agent.token, "status": "unknown"},
                        ),
                    )[1],
                    _assert_dict_keys("agent_id", "node_id", "status", "last_seen_at"),
                ),
                EndpointCase(
                    "missing_agent_token",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request("/api/v1/agents/heartbeat", json={"agent_id": str(agent.id), "status": "online"}),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/agents/heartbeat",
                        json={"agent_id": "not-a-uuid", "agent_token": "fb_agent_invalid", "status": "online"},
                    ),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/metrics",
            cases=[
                EndpointCase(
                    "basic",
                    "success",
                    201,
                    lambda ctx: (
                        reg := ctx.register_agent_api(),
                        _request(
                            "/api/v1/agents/metrics",
                            json={
                                "agent_id": reg["agent_id"],
                                "agent_token": reg["agent_token"],
                                "cpu_percent": 12.5,
                                "memory_total_bytes": 16_000,
                                "memory_used_bytes": 8_000,
                                "memory_percent": 50.0,
                                "disk_total_bytes": 100_000,
                                "disk_used_bytes": 40_000,
                                "disk_percent": 40.0,
                                "uptime_seconds": 123,
                                "collected_at": "2026-05-26T12:00:00Z",
                            },
                            meta={"node_id": reg["node_id"]},
                        ),
                    )[1],
                    _assert_node_metric_response("node_id"),
                ),
                EndpointCase(
                    "without_uptime",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/metrics",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "cpu_percent": 10.0,
                                "memory_total_bytes": 16_000,
                                "memory_used_bytes": 7_000,
                                "memory_percent": 43.7,
                                "disk_total_bytes": 100_000,
                                "disk_used_bytes": 35_000,
                                "disk_percent": 35.0,
                            },
                            meta={"node_id": str(agent.node_id)},
                        ),
                    )[1],
                    _assert_node_metric_response("node_id"),
                ),
                EndpointCase(
                    "different_sample",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/metrics",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "cpu_percent": 30.0,
                                "memory_total_bytes": 32_000,
                                "memory_used_bytes": 21_000,
                                "memory_percent": 65.6,
                                "disk_total_bytes": 200_000,
                                "disk_used_bytes": 100_000,
                                "disk_percent": 50.0,
                                "uptime_seconds": 999,
                            },
                            meta={"node_id": str(agent.node_id)},
                        ),
                    )[1],
                    _assert_node_metric_response("node_id"),
                ),
                EndpointCase(
                    "missing_cpu_percent",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/metrics",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "memory_total_bytes": 16_000,
                                "memory_used_bytes": 8_000,
                                "memory_percent": 50.0,
                                "disk_total_bytes": 100_000,
                                "disk_used_bytes": 40_000,
                                "disk_percent": 40.0,
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "wrong_memory_type",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/metrics",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "cpu_percent": 12.5,
                                "memory_total_bytes": {"bad": True},
                                "memory_used_bytes": 8_000,
                                "memory_percent": 50.0,
                                "disk_total_bytes": 100_000,
                                "disk_used_bytes": 40_000,
                                "disk_percent": 40.0,
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/host-info",
            cases=[
                EndpointCase(
                    "basic",
                    "success",
                    201,
                    lambda ctx: (
                        reg := ctx.register_agent_api(),
                        _request(
                            "/api/v1/agents/host-info",
                            json={
                                "agent_id": reg["agent_id"],
                                "agent_token": reg["agent_token"],
                                "host_display_name": "matrix-host",
                                "environment_hostname": "matrix-env",
                                "container_hostname": "matrix-env",
                                "environment_type": "container",
                                "is_containerized": True,
                                "runtime": "docker_compose",
                                "docker_available": True,
                                "docker_version": "28.0.0",
                                "compose_available": True,
                                "compose_version": "2.29.1",
                                "metadata": {"platform": "Linux"},
                            },
                            meta={"node_id": reg["node_id"]},
                        ),
                    )[1],
                    _assert_node_host_info_response("node_id"),
                ),
                EndpointCase(
                    "minimal",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/host-info",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "environment_hostname": "matrix-env",
                            },
                            meta={"node_id": str(agent.node_id)},
                        ),
                    )[1],
                    _assert_node_host_info_response("node_id"),
                ),
                EndpointCase(
                    "with_metadata",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/host-info",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "environment_hostname": "matrix-env",
                                "metadata": {"region": "lab", "platform": "Linux"},
                            },
                            meta={"node_id": str(agent.node_id)},
                        ),
                    )[1],
                    _assert_node_host_info_response("node_id"),
                ),
                EndpointCase(
                    "missing_agent_token",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/host-info",
                            json={"agent_id": str(agent.id), "environment_hostname": "matrix-env"},
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_metadata_type",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/host-info",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "environment_hostname": "matrix-env",
                                "metadata": ["bad"],
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/health-snapshots",
            cases=[
                EndpointCase(
                    "agent_only",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/health-snapshots",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "snapshots": [
                                    {
                                        "target_type": "agent",
                                        "target_id": str(agent.id),
                                        "status": "healthy",
                                        "summary": "Agent loop active",
                                        "observed_at": "2026-06-11T11:00:00Z",
                                        "metadata": {"plain": "ok"},
                                    }
                                ],
                            },
                        ),
                    )[1],
                    _assert_agent_health_snapshot_submit(
                        expected_snapshot_count=1,
                        expected_target_types=["agent"],
                        expected_total_rules=0,
                    ),
                ),
                EndpointCase(
                    "agent_and_managed_deployment",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.create_template_deployment(name=ctx.unique("health-managed")),
                        _request(
                            "/api/v1/agents/health-snapshots",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "snapshots": [
                                    {
                                        "target_type": "agent",
                                        "target_id": str(prepared[0].id),
                                        "status": "healthy",
                                        "summary": "Agent loop active",
                                        "observed_at": "2026-06-11T11:00:00Z",
                                        "metadata": {"plain": "ok"},
                                    },
                                    {
                                        "target_type": "deployment",
                                        "target_id": str(prepared[1].id),
                                        "status": "healthy",
                                        "summary": "Deployment is running",
                                        "observed_at": "2026-06-11T11:00:01Z",
                                        "metadata": {"runtime_status": "running"},
                                    },
                                ],
                            },
                        ),
                    )[1],
                    _assert_agent_health_snapshot_submit(
                        expected_snapshot_count=2,
                        expected_target_types=["agent", "deployment"],
                        expected_total_rules=0,
                    ),
                ),
                EndpointCase(
                    "metadata_redacted",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/health-snapshots",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "snapshots": [
                                    {
                                        "target_type": "agent",
                                        "target_id": str(agent.id),
                                        "status": "degraded",
                                        "summary": "Docker is unavailable",
                                        "observed_at": "2026-06-11T11:00:02Z",
                                        "metadata": {
                                            "plain": "ok",
                                            "api_key": "should-not-leak",
                                            "join_token": "fb_join_matrix_secret",
                                        },
                                    }
                                ],
                            },
                        ),
                    )[1],
                    _assert_agent_health_snapshot_submit(
                        expected_snapshot_count=1,
                        expected_target_types=["agent"],
                        expected_total_rules=0,
                        forbidden_fragments=["should-not-leak", "fb_join_matrix_secret"],
                    ),
                ),
                EndpointCase(
                    "missing_agent_token",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/health-snapshots",
                            json={
                                "agent_id": str(agent.id),
                                "snapshots": [
                                    {
                                        "target_type": "agent",
                                        "target_id": str(agent.id),
                                        "status": "healthy",
                                        "summary": "Agent loop active",
                                    }
                                ],
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_target_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/health-snapshots",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "snapshots": [
                                    {
                                        "target_type": "agent",
                                        "target_id": "not-a-uuid",
                                        "status": "healthy",
                                        "summary": "Agent loop active",
                                    }
                                ],
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _agent_job_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/jobs/poll",
            cases=[
                EndpointCase(
                    "no_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request("/api/v1/agents/jobs/poll", json={"agent_id": str(agent.id), "agent_token": agent.token}),
                    )[1],
                    _assert_job_poll_null,
                ),
                EndpointCase(
                    "dispatches_oldest",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request("/api/v1/agents/jobs/poll", json={"agent_id": str(agent.id), "agent_token": agent.token}),
                    )[2],
                    _assert_job_poll_has_job,
                ),
                EndpointCase(
                    "skips_other_agent_jobs",
                    "success",
                    200,
                    lambda ctx: (
                        first := ctx.create_agent_direct(),
                        second := ctx.create_agent_direct(),
                        ctx.create_job_api(agent_id=second.id, job_type="agent.ping"),
                        ctx.create_job_api(agent_id=first.id, job_type="agent.self_check"),
                        _request("/api/v1/agents/jobs/poll", json={"agent_id": str(first.id), "agent_token": first.token}),
                    )[4],
                    _assert_job_poll_has_job,
                ),
                EndpointCase(
                    "missing_agent_token",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request("/api/v1/agents/jobs/poll", json={"agent_id": str(agent.id)}))[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/agents/jobs/poll", json={"agent_id": "not-a-uuid", "agent_token": "fb_agent_invalid"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/jobs/{job_id}/start",
            cases=[
                EndpointCase(
                    "ping",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/start",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token},
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.ping", expected_status="running"),
                ),
                EndpointCase(
                    "self_check",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.self_check"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/start",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token},
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.self_check", expected_status="running"),
                ),
                EndpointCase(
                    "metrics_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.collect_metrics_once"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/start",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token},
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.collect_metrics_once", expected_status="running"),
                ),
                EndpointCase(
                    "invalid_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request("/api/v1/agents/jobs/not-a-uuid/start", json={"agent_id": str(agent.id), "agent_token": agent.token}))[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_agent_token",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(f"/api/v1/agents/jobs/{agent_job[1]['id']}/start", json={"agent_id": str(agent_job[0].id)}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/jobs/{job_id}/log",
            cases=[
                EndpointCase(
                    "info",
                    "success",
                    201,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/log",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "level": "info",
                                "message": "job log line",
                            },
                        ),
                    )[1],
                    _assert_job_log_response,
                ),
                EndpointCase(
                    "warning",
                    "success",
                    201,
                    lambda ctx: (
                        agent_job := ctx.prepare_running_job(job_type="agent.self_check"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/log",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "level": "warning",
                                "message": "slow step",
                            },
                        ),
                    )[1],
                    _assert_job_log_response,
                ),
                EndpointCase(
                    "error",
                    "success",
                    201,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.collect_metrics_once"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/log",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "level": "error",
                                "message": "collector retry",
                            },
                        ),
                    )[1],
                    _assert_job_log_response,
                ),
                EndpointCase(
                    "invalid_level",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/log",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "level": "verbose",
                                "message": "bad level",
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_message",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/log",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "level": "info",
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/jobs/{job_id}/complete",
            cases=[
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/complete",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "result": {"message": "pong"},
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.ping", expected_status="succeeded"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_running_job(job_type="agent.self_check"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/complete",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "result": {"ok": True},
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.self_check", expected_status="succeeded"),
                ),
                EndpointCase(
                    "inspect_payload",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="runtime.capabilities.inspect"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/complete",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "result": {
                                    "docker_available": True,
                                    "compose_available": True,
                                    "runtime": "docker_compose",
                                    "can_manage_forgebox_deployments": True,
                                },
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="runtime.capabilities.inspect", expected_status="succeeded"),
                ),
                EndpointCase(
                    "invalid_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request("/api/v1/agents/jobs/not-a-uuid/complete", json={"agent_id": str(agent.id), "agent_token": agent.token, "result": {}}))[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "wrong_result_type",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/complete",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token, "result": ["bad"]},
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/jobs/{job_id}/fail",
            cases=[
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.collect_metrics_once"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/fail",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "error_message": "collector unavailable",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.collect_metrics_once", expected_status="failed"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_running_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/fail",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "error_message": "step failed",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.ping", expected_status="failed"),
                ),
                EndpointCase(
                    "self_check",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.self_check"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/fail",
                            json={
                                "agent_id": str(agent_job[0].id),
                                "agent_token": agent_job[0].token,
                                "error_message": "unsupported environment",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.self_check", expected_status="failed"),
                ),
                EndpointCase(
                    "invalid_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request("/api/v1/agents/jobs/not-a-uuid/fail", json={"agent_id": str(agent.id), "agent_token": agent.token, "error_message": "bad"}))[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_error_message",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/fail",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token},
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/jobs/{job_id}/reject",
            cases=[
                EndpointCase(
                    "queued",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{job['id']}/reject",
                            json={"agent_id": str(agent.id), "agent_token": agent.token, "reason": "not needed"},
                        ),
                    )[2],
                    _assert_job_read(expected_type="agent.ping", expected_status="rejected"),
                ),
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.self_check"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/reject",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token, "reason": "unsupported"},
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.self_check", expected_status="rejected"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_running_job(job_type="agent.collect_metrics_once"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/reject",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token, "reason": "unsupported"},
                        ),
                    )[1],
                    _assert_job_read(expected_type="agent.collect_metrics_once", expected_status="rejected"),
                ),
                EndpointCase(
                    "invalid_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request("/api/v1/agents/jobs/not-a-uuid/reject", json={"agent_id": str(agent.id), "agent_token": agent.token, "reason": "bad"}))[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_reason",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        _request(
                            f"/api/v1/agents/jobs/{agent_job[1]['id']}/reject",
                            json={"agent_id": str(agent_job[0].id), "agent_token": agent_job[0].token},
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _agent_audit_event_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/audit-events",
            cases=[
                EndpointCase(
                    "job_started",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id),
                        _request(
                            "/api/v1/agents/audit-events",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "event_type": "agent.job.started",
                                "resource_type": "job",
                                "resource_id": job["id"],
                                "outcome": "success",
                                "severity": "info",
                                "correlation_id": job["correlation_id"],
                                "message": f"Agent started job {job['id']}.",
                                "metadata": {"plain": "ok"},
                            },
                        ),
                    )[2],
                    _assert_agent_audit_event_read("agent.job.started"),
                ),
                EndpointCase(
                    "runtime_failed_redacted",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.create_smoke_deployment(),
                        _request(
                            "/api/v1/agents/audit-events",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "event_type": "agent.runtime.action_failed",
                                "resource_type": "deployment",
                                "resource_id": str(prepared[1].id),
                                "outcome": "failure",
                                "severity": "error",
                                "correlation_id": "matrix-agent-audit-2",
                                "message": "Agent runtime action failed.",
                                "metadata": {
                                    "join_token": "fb_join_matrix_secret",
                                    "plain": "ok",
                                },
                            },
                        ),
                    )[1],
                    _assert_agent_audit_event_read("agent.runtime.action_failed"),
                ),
                EndpointCase(
                    "backup_completed",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(),
                        _request(
                            "/api/v1/agents/audit-events",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "event_type": "agent.backup.completed",
                                "resource_type": "backup_run",
                                "resource_id": prepared[3]["backup_run"]["id"],
                                "outcome": "success",
                                "severity": "info",
                                "correlation_id": prepared[3]["job"]["correlation_id"],
                                "message": "Agent completed a backup run.",
                                "metadata": {"artifact_name": "backup.tar.gz"},
                            },
                        ),
                    )[1],
                    _assert_agent_audit_event_read("agent.backup.completed"),
                ),
                EndpointCase(
                    "missing_message",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id),
                        _request(
                            "/api/v1/agents/audit-events",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "event_type": "agent.job.started",
                                "resource_type": "job",
                                "resource_id": job["id"],
                                "outcome": "success",
                                "metadata": {},
                            },
                        ),
                    )[2],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "client_actor_type_forbidden",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id),
                        _request(
                            "/api/v1/agents/audit-events",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "event_type": "agent.job.started",
                                "resource_type": "job",
                                "resource_id": job["id"],
                                "outcome": "success",
                                "correlation_id": job["correlation_id"],
                                "message": f"Agent started job {job['id']}.",
                                "metadata": {},
                                "actor_type": "user",
                            },
                        ),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _agent_read_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/agents",
            cases=[
                EndpointCase("empty", "success", 200, lambda ctx: _request("/api/v1/agents"), _assert_list_response(exact_length=0)),
                EndpointCase(
                    "single_agent",
                    "success",
                    200,
                    lambda ctx: (ctx.create_agent_direct(), _request("/api/v1/agents"))[1],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "multiple_agents",
                    "success",
                    200,
                    lambda ctx: (ctx.create_agent_direct(), ctx.create_agent_direct(), _request("/api/v1/agents"))[2],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/agents", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/agents", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/agents/{agent_id}",
            cases=[
                EndpointCase(
                    "direct_agent",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/agents/{agent.id}", meta={"agent_id": str(agent.id)}),
                    )[1],
                    _assert_agent_read("agent_id"),
                ),
                EndpointCase(
                    "registered_agent",
                    "success",
                    200,
                    lambda ctx: (
                        reg := ctx.register_agent_api(),
                        _request(f"/api/v1/agents/{reg['agent_id']}", meta={"agent_id": reg["agent_id"]}),
                    )[1],
                    _assert_agent_read("agent_id"),
                ),
                EndpointCase(
                    "second_direct_agent",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(name="beta-agent"),
                        _request(f"/api/v1/agents/{agent.id}", meta={"agent_id": str(agent.id)}),
                    )[1],
                    _assert_agent_read("agent_id"),
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/agents/{agent_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/agents/{agent.id}", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/agents/{agent_id}/runtime/latest-capabilities",
            cases=[
                EndpointCase(
                    "no_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/agents/{agent.id}/runtime/latest-capabilities"),
                    )[1],
                    _assert_json_none,
                ),
                EndpointCase(
                    "valid_capabilities",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.client.post(f"/api/v1/runtime/agents/{agent.id}/inspect").json()["job"],
                        ctx.poll_job(agent),
                        ctx.complete_job(
                            agent,
                            job["id"],
                            result={
                                "docker_available": True,
                                "compose_available": True,
                                "runtime": "docker_compose",
                                "can_manage_forgebox_deployments": True,
                            },
                        ),
                        _request(f"/api/v1/agents/{agent.id}/runtime/latest-capabilities"),
                    )[4],
                    _assert_latest_runtime_capabilities,
                ),
                EndpointCase(
                    "invalid_result_shape",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.client.post(f"/api/v1/runtime/agents/{agent.id}/inspect").json()["job"],
                        ctx.poll_job(agent),
                        ctx.complete_job(agent, job["id"], result={"message": "missing capability fields"}),
                        _request(f"/api/v1/agents/{agent.id}/runtime/latest-capabilities"),
                    )[4],
                    _assert_json_none,
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/agents/{agent_id}/runtime/latest-capabilities")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/agents/{agent.id}/runtime/latest-capabilities", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _app_template_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/app-templates",
            cases=[
                EndpointCase("default", "success", 200, lambda ctx: _request("/api/v1/app-templates"), _assert_list_response(min_length=1)),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/app-templates", headers={"accept": "application/json"}),
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/app-templates", headers={"accept": "*/*"}),
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/app-templates", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/app-templates", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/app-templates/{template_id}",
            cases=[
                EndpointCase("default", "success", 200, lambda ctx: _request("/api/v1/app-templates/whoami"), _assert_dict_keys("id", "name", "requires", "default_ports")),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/app-templates/whoami", headers={"accept": "application/json"}),
                    _assert_dict_keys("id", "name", "requires", "default_ports"),
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/app-templates/whoami", headers={"accept": "*/*"}),
                    _assert_dict_keys("id", "name", "requires", "default_ports"),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/app-templates/whoami", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/app-templates/whoami", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/app-templates/{template_id}/deploy",
            cases=[
                EndpointCase(
                    "basic",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/app-templates/whoami/deploy",
                            json={"agent_id": str(agent.id), "deployment_name": ctx.unique("whoami")},
                        ),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.deploy_template", "pending"),
                ),
                EndpointCase(
                    "parameterized_template",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_parameterized_template_deployment_job(),
                        _request(
                            "/api/v1/app-templates/whoami-parameterized/deploy",
                            json={
                                "agent_id": str(prepared["agent"].id),
                                "deployment_name": prepared["deployment_name"],
                                "parameters": {"site_name": prepared["site_name"]},
                                "secrets": {"admin_password": {"secret_id": prepared["secret"]["id"]}},
                            },
                            meta={
                                "plaintext": prepared["plaintext"],
                                "secret_id": prepared["secret"]["id"],
                            },
                        ),
                    )[1],
                    _assert_runtime_deployment_job_without_forbidden_text(
                        "runtime.compose.deploy_template",
                        "pending",
                        forbidden_meta_keys=("plaintext", "secret_id"),
                    ),
                ),
                EndpointCase(
                    "registered_agent",
                    "success",
                    201,
                    lambda ctx: (
                        reg := ctx.register_agent_api(),
                        _request(
                            "/api/v1/app-templates/whoami/deploy",
                            json={"agent_id": reg["agent_id"], "deployment_name": ctx.unique("deploy")},
                        ),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.deploy_template", "pending"),
                ),
                EndpointCase(
                    "missing_deployment_name",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request("/api/v1/app-templates/whoami/deploy", json={"agent_id": str(agent.id)}),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_required_secret",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/app-templates/whoami-parameterized/deploy",
                            json={
                                "agent_id": str(agent.id),
                                "deployment_name": ctx.unique("whoami"),
                                "parameters": {"site_name": "ForgeBox Demo"},
                                "secrets": {},
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _audit_event_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/audit-events",
            cases=[
                EndpointCase(
                    "empty",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/audit-events"),
                    _assert_list_response(exact_length=0),
                ),
                EndpointCase(
                    "filtered_by_event_type",
                    "success",
                    200,
                    lambda ctx: (
                        _create_audit_event_record(ctx, event_type="job.created", resource_id="job-a"),
                        _create_audit_event_record(
                            ctx,
                            event_type="deployment.lifecycle_requested",
                            resource_type="deployment",
                            resource_id="deployment-a",
                            correlation_id="matrix-deploy",
                        ),
                        _request("/api/v1/audit-events", params={"event_type": "deployment.lifecycle_requested"}),
                    )[2],
                    _assert_list_response(exact_length=1),
                ),
                EndpointCase(
                    "limit_one",
                    "success",
                    200,
                    lambda ctx: (
                        _create_audit_event_record(ctx, resource_id="job-1", correlation_id="limit-1"),
                        _create_audit_event_record(ctx, resource_id="job-2", correlation_id="limit-2"),
                        _request("/api/v1/audit-events", params={"limit": 1}),
                    )[2],
                    _assert_list_response(exact_length=1),
                ),
                EndpointCase(
                    "limit_too_large",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/audit-events", params={"limit": 201}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/audit-events", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/audit-events/{audit_event_id}",
            cases=[
                EndpointCase(
                    "job_created_event",
                    "success",
                    200,
                    lambda ctx: (
                        event_id := _create_audit_event_record(ctx, event_type="job.created", resource_id="job-detail-1"),
                        _request(f"/api/v1/audit-events/{event_id}", meta={"audit_event_id": event_id}),
                    )[1],
                    _assert_audit_event_read("job.created"),
                ),
                EndpointCase(
                    "deployment_event",
                    "success",
                    200,
                    lambda ctx: (
                        event_id := _create_audit_event_record(
                            ctx,
                            event_type="deployment.lifecycle_requested",
                            resource_type="deployment",
                            resource_id="deployment-detail-1",
                        ),
                        _request(f"/api/v1/audit-events/{event_id}", meta={"audit_event_id": event_id}),
                    )[1],
                    _assert_audit_event_read("deployment.lifecycle_requested"),
                ),
                EndpointCase(
                    "secret_event",
                    "success",
                    200,
                    lambda ctx: (
                        event_id := _create_audit_event_record(
                            ctx,
                            event_type="secret.created",
                            resource_type="secret",
                            resource_id="secret-detail-1",
                        ),
                        _request(f"/api/v1/audit-events/{event_id}", meta={"audit_event_id": event_id}),
                    )[1],
                    _assert_audit_event_read("secret.created"),
                ),
                EndpointCase(
                    "invalid_uuid",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/audit-events/{audit_event_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        event_id := _create_audit_event_record(ctx, resource_id="audit-unexpected"),
                        _request(f"/api/v1/audit-events/{event_id}", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _agent_deployment_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/deployments/health-targets",
            cases=[
                EndpointCase(
                    "empty_targets",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/deployments/health-targets",
                            json={"agent_id": str(agent.id), "agent_token": agent.token},
                        ),
                    )[1],
                    _assert_agent_deployment_health_targets(exact_length=0),
                ),
                EndpointCase(
                    "single_managed_deployment",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.create_template_deployment(name=ctx.unique("health-target")),
                        _request(
                            "/api/v1/agents/deployments/health-targets",
                            json={"agent_id": str(prepared[0].id), "agent_token": prepared[0].token},
                            meta={"expected_names": [prepared[1].name]},
                        ),
                    )[1],
                    _assert_agent_deployment_health_targets(
                        exact_length=1,
                        expected_names_meta_key="expected_names",
                    ),
                ),
                EndpointCase(
                    "removed_deployment_excluded",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.create_template_deployment(
                            status="removed",
                            name=ctx.unique("removed-health-target"),
                        ),
                        _request(
                            "/api/v1/agents/deployments/health-targets",
                            json={"agent_id": str(prepared[0].id), "agent_token": prepared[0].token},
                        ),
                    )[1],
                    _assert_agent_deployment_health_targets(exact_length=0),
                ),
                EndpointCase(
                    "missing_agent_token",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/deployments/health-targets",
                            json={"agent_id": str(agent.id)},
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/agents/deployments/health-targets",
                        json={"agent_id": "not-a-uuid", "agent_token": "fb_agent_invalid"},
                    ),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/deployments/{deployment_id}/execution-context",
            cases=[
                EndpointCase(
                    "default",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_parameterized_template_deployment_job(),
                        _request(
                            f"/api/v1/agents/deployments/{prepared['deployment_id']}/execution-context",
                            json={
                                "agent_id": str(prepared["agent"].id),
                                "agent_token": prepared["agent"].token,
                                "job_id": prepared["job_id"],
                            },
                            meta=prepared,
                        ),
                    )[1],
                    _assert_template_execution_context(
                        expected_secret_name="admin_password",
                        plaintext_meta_key="plaintext",
                        site_name_meta_key="site_name",
                    ),
                    skip_sensitive_response_assert=True,
                ),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_parameterized_template_deployment_job(site_name="ForgeBox Matrix"),
                        _request(
                            f"/api/v1/agents/deployments/{prepared['deployment_id']}/execution-context",
                            json={
                                "agent_id": str(prepared["agent"].id),
                                "agent_token": prepared["agent"].token,
                                "job_id": prepared["job_id"],
                            },
                            headers={"accept": "application/json"},
                            meta=prepared,
                        ),
                    )[1],
                    _assert_template_execution_context(
                        expected_secret_name="admin_password",
                        plaintext_meta_key="plaintext",
                        site_name_meta_key="site_name",
                    ),
                    skip_sensitive_response_assert=True,
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_parameterized_template_deployment_job(site_name="ForgeBox Any"),
                        _request(
                            f"/api/v1/agents/deployments/{prepared['deployment_id']}/execution-context",
                            json={
                                "agent_id": str(prepared["agent"].id),
                                "agent_token": prepared["agent"].token,
                                "job_id": prepared["job_id"],
                            },
                            headers={"accept": "*/*"},
                            meta=prepared,
                        ),
                    )[1],
                    _assert_template_execution_context(
                        expected_secret_name="admin_password",
                        plaintext_meta_key="plaintext",
                        site_name_meta_key="site_name",
                    ),
                    skip_sensitive_response_assert=True,
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_parameterized_template_deployment_job(),
                        _request(
                            _invalid_uuid_path("/api/v1/agents/deployments/{deployment_id}/execution-context"),
                            json={
                                "agent_id": str(prepared["agent"].id),
                                "agent_token": prepared["agent"].token,
                                "job_id": prepared["job_id"],
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_parameterized_template_deployment_job(),
                        _request(
                            f"/api/v1/agents/deployments/{prepared['deployment_id']}/execution-context",
                            json={
                                "agent_id": str(prepared["agent"].id),
                                "agent_token": prepared["agent"].token,
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _secret_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/secrets",
            cases=[
                EndpointCase(
                    "basic",
                    "success",
                    201,
                    lambda ctx: (
                        name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        _request(
                            "/api/v1/secrets",
                            json={
                                "name": name,
                                "value": plaintext,
                                "scope": "global",
                            },
                            meta={"name": name, "plaintext": plaintext},
                        ),
                    )[2],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        plaintext_meta_key="plaintext",
                        expect_deleted=False,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "with_description",
                    "success",
                    201,
                    lambda ctx: (
                        name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        _request(
                            "/api/v1/secrets",
                            json={
                                "name": name,
                                "description": "Matrix secret description",
                                "value": plaintext,
                                "scope": "global",
                            },
                            meta={"name": name, "plaintext": plaintext},
                        ),
                    )[2],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        plaintext_meta_key="plaintext",
                        expect_deleted=False,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "different_name",
                    "success",
                    201,
                    lambda ctx: (
                        name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        _request(
                            "/api/v1/secrets",
                            json={
                                "name": name,
                                "description": "Second matrix secret",
                                "value": plaintext,
                                "scope": "global",
                            },
                            meta={"name": name, "plaintext": plaintext},
                        ),
                    )[2],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        plaintext_meta_key="plaintext",
                        expect_deleted=False,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "missing_value",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/secrets",
                        json={
                            "name": ctx.unique("secret"),
                            "description": "Missing value field",
                            "scope": "global",
                        },
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_name",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/secrets",
                        json={
                            "name": "Invalid Name",
                            "value": "matrix-invalid-name-secret",
                            "scope": "global",
                        },
                    ),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/secrets",
            cases=[
                EndpointCase(
                    "single_secret",
                    "success",
                    200,
                    lambda ctx: (
                        secret_name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        ctx.create_secret_api(name=secret_name, value=plaintext),
                        _request(
                            "/api/v1/secrets",
                            meta={"plaintext_values": [plaintext], "expected_names": [secret_name]},
                        ),
                    )[3],
                    lambda ctx, response, prepared: _assert_secret_list(
                        exact_length=1,
                        expected_names=prepared.meta["expected_names"],
                        plaintext_values=prepared.meta["plaintext_values"],
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: (
                        first_name := ctx.unique("secret"),
                        first_plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        ctx.create_secret_api(name=first_name, value=first_plaintext),
                        second_name := ctx.unique("secret"),
                        second_plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        ctx.create_secret_api(name=second_name, value=second_plaintext),
                        _request(
                            "/api/v1/secrets",
                            headers={"accept": "application/json"},
                            meta={
                                "plaintext_values": [first_plaintext, second_plaintext],
                                "expected_names": [second_name, first_name],
                            },
                        ),
                    )[6],
                    lambda ctx, response, prepared: _assert_secret_list(
                        exact_length=2,
                        expected_names=prepared.meta["expected_names"],
                        plaintext_values=prepared.meta["plaintext_values"],
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "limit_one",
                    "success",
                    200,
                    lambda ctx: (
                        first_name := ctx.unique("secret"),
                        ctx.create_secret_api(name=first_name, value=f"{ctx.unique('secret-value')}-plaintext"),
                        second_name := ctx.unique("secret"),
                        second_plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        ctx.create_secret_api(name=second_name, value=second_plaintext),
                        _request(
                            "/api/v1/secrets",
                            params={"limit": 1},
                            headers={"accept": "*/*"},
                            meta={"plaintext_values": [second_plaintext], "expected_names": [second_name]},
                        ),
                    )[5],
                    lambda ctx, response, prepared: _assert_secret_list(
                        exact_length=1,
                        expected_names=prepared.meta["expected_names"],
                        plaintext_values=prepared.meta["plaintext_values"],
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/secrets", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_limit",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/secrets", params={"limit": 0}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/secrets/{secret_id}",
            cases=[
                EndpointCase(
                    "default",
                    "success",
                    200,
                    lambda ctx: (
                        secret_name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        secret := ctx.create_secret_api(name=secret_name, value=plaintext),
                        _request(
                            f"/api/v1/secrets/{secret['id']}",
                            meta={"secret_id": secret["id"], "plaintext": plaintext, "name": secret_name},
                        ),
                    )[3],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        secret_id_meta_key="secret_id",
                        plaintext_meta_key="plaintext",
                        expect_deleted=False,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: (
                        secret_name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        secret := ctx.create_secret_api(name=secret_name, description="Detail matrix secret", value=plaintext),
                        _request(
                            f"/api/v1/secrets/{secret['id']}",
                            headers={"accept": "application/json"},
                            meta={"secret_id": secret["id"], "plaintext": plaintext, "name": secret_name},
                        ),
                    )[3],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        secret_id_meta_key="secret_id",
                        plaintext_meta_key="plaintext",
                        expect_deleted=False,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: (
                        secret_name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        secret := ctx.create_secret_api(name=secret_name, value=plaintext),
                        _request(
                            f"/api/v1/secrets/{secret['id']}",
                            headers={"accept": "*/*"},
                            meta={"secret_id": secret["id"], "plaintext": plaintext, "name": secret_name},
                        ),
                    )[3],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        secret_id_meta_key="secret_id",
                        plaintext_meta_key="plaintext",
                        expect_deleted=False,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "invalid_secret_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/secrets/{secret_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        secret := ctx.create_secret_api(),
                        _request(f"/api/v1/secrets/{secret['id']}", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="DELETE",
            path_template="/api/v1/secrets/{secret_id}",
            cases=[
                EndpointCase(
                    "default",
                    "success",
                    200,
                    lambda ctx: (
                        secret_name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        secret := ctx.create_secret_api(name=secret_name, value=plaintext),
                        _request(
                            f"/api/v1/secrets/{secret['id']}",
                            meta={"secret_id": secret["id"], "plaintext": plaintext, "name": secret_name},
                        ),
                    )[3],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        secret_id_meta_key="secret_id",
                        plaintext_meta_key="plaintext",
                        expect_deleted=True,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "accept_json",
                    "success",
                    200,
                    lambda ctx: (
                        secret_name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        secret := ctx.create_secret_api(name=secret_name, description="Delete matrix secret", value=plaintext),
                        _request(
                            f"/api/v1/secrets/{secret['id']}",
                            headers={"accept": "application/json"},
                            meta={"secret_id": secret["id"], "plaintext": plaintext, "name": secret_name},
                        ),
                    )[3],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        secret_id_meta_key="secret_id",
                        plaintext_meta_key="plaintext",
                        expect_deleted=True,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "accept_any",
                    "success",
                    200,
                    lambda ctx: (
                        secret_name := ctx.unique("secret"),
                        plaintext := f"{ctx.unique('secret-value')}-plaintext",
                        secret := ctx.create_secret_api(name=secret_name, value=plaintext),
                        _request(
                            f"/api/v1/secrets/{secret['id']}",
                            headers={"accept": "*/*"},
                            meta={"secret_id": secret["id"], "plaintext": plaintext, "name": secret_name},
                        ),
                    )[3],
                    lambda ctx, response, prepared: _assert_secret_read(
                        expected_name=prepared.meta["name"],
                        secret_id_meta_key="secret_id",
                        plaintext_meta_key="plaintext",
                        expect_deleted=True,
                    )(ctx, response, prepared),
                ),
                EndpointCase(
                    "invalid_secret_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/secrets/{secret_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        secret := ctx.create_secret_api(),
                        _request(f"/api/v1/secrets/{secret['id']}", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _job_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/jobs",
            cases=[
                EndpointCase(
                    "agent_ping",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request("/api/v1/jobs", json={"agent_id": str(agent.id), "type": "agent.ping", "payload": {}}),
                    )[1],
                    _assert_job_read(expected_type="agent.ping", expected_status="queued"),
                ),
                EndpointCase(
                    "inspect",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/jobs",
                            json={"agent_id": str(agent.id), "type": "runtime.capabilities.inspect", "payload": {}},
                        ),
                    )[1],
                    _assert_job_read(expected_type="runtime.capabilities.inspect", expected_status="queued"),
                ),
                EndpointCase(
                    "lifecycle",
                    "success",
                    201,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        deployment := create_pending_smoke_deployment(ctx.db_session, agent.id),
                        mark_deployment_status(ctx.db_session, deployment.id, "stopped"),
                        _request(
                            "/api/v1/jobs",
                            json={
                                "agent_id": str(agent.id),
                                "type": "runtime.compose.start_deployment",
                                "payload": {
                                    "deployment_id": str(deployment.id),
                                    "deployment_name": deployment.name,
                                    "runtime_deployment_id": deployment.runtime_deployment_id,
                                },
                            },
                        ),
                    )[3],
                    _assert_job_read(expected_type="runtime.compose.start_deployment", expected_status="queued"),
                ),
                EndpointCase(
                    "missing_type",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request("/api/v1/jobs", json={"agent_id": str(agent.id), "payload": {}}))[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsupported_type",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request("/api/v1/jobs", json={"agent_id": str(agent.id), "type": "runtime.shell.exec", "payload": {}}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/jobs",
            cases=[
                EndpointCase("empty", "success", 200, lambda ctx: _request("/api/v1/jobs"), _assert_list_response(exact_length=0)),
                EndpointCase(
                    "with_limit",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        ctx.create_job_api(agent_id=agent.id, job_type="agent.self_check"),
                        _request("/api/v1/jobs", params={"limit": 2}),
                    )[3],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "filtered",
                    "success",
                    200,
                    lambda ctx: (
                        first := ctx.create_agent_direct(),
                        second := ctx.create_agent_direct(),
                        ctx.create_job_api(agent_id=first.id, job_type="agent.ping"),
                        ctx.create_job_api(agent_id=second.id, job_type="agent.self_check"),
                        _request("/api/v1/jobs", params={"agent_id": str(first.id), "limit": 10}),
                    )[4],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "invalid_limit",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/jobs", params={"limit": 0}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/jobs", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/jobs/{job_id}",
            cases=[
                EndpointCase(
                    "queued_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request(f"/api/v1/jobs/{job['id']}", meta={"job_id": job["id"]}),
                    )[2],
                    _assert_job_read(expected_type="agent.ping", id_meta_key="job_id"),
                ),
                EndpointCase(
                    "cancelled_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.self_check"),
                        ctx.client.post(f"/api/v1/jobs/{job['id']}/cancel"),
                        _request(f"/api/v1/jobs/{job['id']}", meta={"job_id": job["id"]}),
                    )[3],
                    _assert_job_read(expected_type="agent.self_check", id_meta_key="job_id"),
                ),
                EndpointCase(
                    "completed_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_dispatched_job(job_type="agent.ping"),
                        ctx.complete_job(agent_job[0], agent_job[1]["id"], result={"message": "pong"}),
                        _request(f"/api/v1/jobs/{agent_job[1]['id']}", meta={"job_id": agent_job[1]['id']}),
                    )[2],
                    _assert_job_read(expected_type="agent.ping", id_meta_key="job_id"),
                ),
                EndpointCase(
                    "invalid_job_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/jobs/{job_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request(f"/api/v1/jobs/{job['id']}", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/jobs/{job_id}/logs",
            cases=[
                EndpointCase(
                    "queued_logs",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request(f"/api/v1/jobs/{job['id']}/logs"),
                    )[2],
                    _assert_job_logs_list(min_length=1),
                ),
                EndpointCase(
                    "cancelled_logs",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        ctx.client.post(f"/api/v1/jobs/{job['id']}/cancel"),
                        _request(f"/api/v1/jobs/{job['id']}/logs"),
                    )[3],
                    _assert_job_logs_list(min_length=2),
                ),
                EndpointCase(
                    "completed_logs",
                    "success",
                    200,
                    lambda ctx: (
                        agent_job := ctx.prepare_running_job(job_type="agent.ping"),
                        ctx.complete_job(agent_job[0], agent_job[1]["id"], result={"message": "pong"}),
                        _request(f"/api/v1/jobs/{agent_job[1]['id']}/logs"),
                    )[2],
                    _assert_job_logs_list(min_length=3),
                ),
                EndpointCase(
                    "invalid_job_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/jobs/{job_id}/logs")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request(f"/api/v1/jobs/{job['id']}/logs", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/jobs/{job_id}/cancel",
            cases=[
                EndpointCase(
                    "ping_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request(f"/api/v1/jobs/{job['id']}/cancel"),
                    )[2],
                    _assert_job_read(expected_type="agent.ping", expected_status="cancelled"),
                ),
                EndpointCase(
                    "self_check_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.self_check"),
                        _request(f"/api/v1/jobs/{job['id']}/cancel"),
                    )[2],
                    _assert_job_read(expected_type="agent.self_check", expected_status="cancelled"),
                ),
                EndpointCase(
                    "inspect_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="runtime.capabilities.inspect"),
                        _request(f"/api/v1/jobs/{job['id']}/cancel"),
                    )[2],
                    _assert_job_read(expected_type="runtime.capabilities.inspect", expected_status="cancelled"),
                ),
                EndpointCase(
                    "invalid_job_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/jobs/{job_id}/cancel")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        job := ctx.create_job_api(agent_id=agent.id, job_type="agent.ping"),
                        _request(f"/api/v1/jobs/{job['id']}/cancel", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _node_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/nodes",
            cases=[
                EndpointCase("local_only", "success", 200, lambda ctx: _request("/api/v1/nodes"), _assert_list_response(min_length=1)),
                EndpointCase(
                    "with_remote",
                    "success",
                    200,
                    lambda ctx: (ctx.create_agent_direct(), _request("/api/v1/nodes"))[1],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "with_host_info",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_host_info(agent.node_id, index=1),
                        _request("/api/v1/nodes"),
                    )[2],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/nodes", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/nodes", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/nodes/local/refresh",
            cases=[
                EndpointCase(
                    "sample_one",
                    "success",
                    200,
                    lambda ctx: (ctx.stub_local_metrics(index=1), _request("/api/v1/nodes/local/refresh"))[1],
                    _assert_node_metric_response(),
                ),
                EndpointCase(
                    "sample_two",
                    "success",
                    200,
                    lambda ctx: (ctx.stub_local_metrics(index=2), _request("/api/v1/nodes/local/refresh"))[1],
                    _assert_node_metric_response(),
                ),
                EndpointCase(
                    "sample_three",
                    "success",
                    200,
                    lambda ctx: (ctx.stub_local_metrics(index=3), _request("/api/v1/nodes/local/refresh"))[1],
                    _assert_node_metric_response(),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/nodes/local/refresh", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/nodes/local/refresh", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/nodes/local/refresh-host-info",
            cases=[
                EndpointCase(
                    "sample_one",
                    "success",
                    200,
                    lambda ctx: (ctx.stub_local_host_info(index=1), _request("/api/v1/nodes/local/refresh-host-info"))[1],
                    _assert_node_host_info_response(),
                ),
                EndpointCase(
                    "sample_two",
                    "success",
                    200,
                    lambda ctx: (ctx.stub_local_host_info(index=2), _request("/api/v1/nodes/local/refresh-host-info"))[1],
                    _assert_node_host_info_response(),
                ),
                EndpointCase(
                    "with_metadata",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.stub_local_host_info(index=3, metadata={"platform": "Linux", "region": "lab"}),
                        _request("/api/v1/nodes/local/refresh-host-info"),
                    )[1],
                    _assert_node_host_info_response(),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/nodes/local/refresh-host-info", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "debug_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/nodes/local/refresh-host-info", params={"debug": "true"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/nodes/{node_id}",
            cases=[
                EndpointCase(
                    "local_node",
                    "success",
                    200,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        _request(f"/api/v1/nodes/{node.id}", meta={"node_id": str(node.id)}),
                    )[1],
                    _assert_node_detail(expected_name="local-control-plane", node_id_meta_key="node_id"),
                ),
                EndpointCase(
                    "remote_node",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/nodes/{agent.node_id}", meta={"node_id": str(agent.node_id)}),
                    )[1],
                    _assert_node_detail(node_id_meta_key="node_id"),
                ),
                EndpointCase(
                    "remote_node_with_metrics",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_metric_snapshot(agent.node_id, index=1),
                        _request(f"/api/v1/nodes/{agent.node_id}", meta={"node_id": str(agent.node_id)}),
                    )[2],
                    _assert_node_detail(node_id_meta_key="node_id"),
                ),
                EndpointCase(
                    "invalid_node_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/nodes/{node_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/nodes/{agent.node_id}", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/nodes/{node_id}/host-info",
            cases=[
                EndpointCase(
                    "no_host_info",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/nodes/{agent.node_id}/host-info"),
                    )[1],
                    _assert_host_info_envelope(expect_none=True),
                ),
                EndpointCase(
                    "local_host_info",
                    "success",
                    200,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        ctx.add_host_info(node.id, index=1),
                        _request(f"/api/v1/nodes/{node.id}/host-info"),
                    )[2],
                    _assert_host_info_envelope(expect_none=False),
                ),
                EndpointCase(
                    "remote_host_info",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_host_info(agent.node_id, index=2),
                        _request(f"/api/v1/nodes/{agent.node_id}/host-info"),
                    )[2],
                    _assert_host_info_envelope(expect_none=False),
                ),
                EndpointCase(
                    "invalid_node_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/nodes/{node_id}/host-info")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(f"/api/v1/nodes/{agent.node_id}/host-info", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/nodes/{node_id}/metrics",
            cases=[
                EndpointCase(
                    "empty",
                    "success",
                    200,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        _request(f"/api/v1/nodes/{node.id}/metrics"),
                    )[1],
                    _assert_list_response(exact_length=0),
                ),
                EndpointCase(
                    "with_snapshots",
                    "success",
                    200,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        ctx.add_metric_snapshot(node.id, index=1),
                        ctx.add_metric_snapshot(node.id, index=2),
                        _request(f"/api/v1/nodes/{node.id}/metrics"),
                    )[3],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "with_limit",
                    "success",
                    200,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        ctx.add_metric_snapshot(node.id, index=1),
                        ctx.add_metric_snapshot(node.id, index=2),
                        _request(f"/api/v1/nodes/{node.id}/metrics", params={"limit": 1}),
                    )[3],
                    _assert_list_response(exact_length=1),
                ),
                EndpointCase(
                    "invalid_limit",
                    "bad_request",
                    400,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        _request(f"/api/v1/nodes/{node.id}/metrics", params={"limit": 0}),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        _request(f"/api/v1/nodes/{node.id}/metrics", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/nodes/{node_id}/metrics/latest",
            cases=[
                EndpointCase(
                    "local_latest",
                    "success",
                    200,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        ctx.add_metric_snapshot(node.id, index=1),
                        _request(f"/api/v1/nodes/{node.id}/metrics/latest", meta={"node_id": str(node.id)}),
                    )[2],
                    _assert_node_metric_response("node_id"),
                ),
                EndpointCase(
                    "updated_latest",
                    "success",
                    200,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        ctx.add_metric_snapshot(node.id, index=1),
                        ctx.add_metric_snapshot(node.id, index=3),
                        _request(f"/api/v1/nodes/{node.id}/metrics/latest", meta={"node_id": str(node.id)}),
                    )[3],
                    _assert_node_metric_response("node_id"),
                ),
                EndpointCase(
                    "remote_latest",
                    "success",
                    200,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        ctx.add_metric_snapshot(agent.node_id, index=2),
                        _request(f"/api/v1/nodes/{agent.node_id}/metrics/latest", meta={"node_id": str(agent.node_id)}),
                    )[2],
                    _assert_node_metric_response("node_id"),
                ),
                EndpointCase(
                    "invalid_node_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/nodes/{node_id}/metrics/latest")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        node := ensure_local_node(ctx.db_session),
                        ctx.add_metric_snapshot(node.id, index=1),
                        _request(f"/api/v1/nodes/{node.id}/metrics/latest", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _deployment_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/deployments",
            cases=[
                EndpointCase("empty", "success", 200, lambda ctx: _request("/api/v1/deployments"), _assert_list_response(exact_length=0)),
                EndpointCase(
                    "with_limit",
                    "success",
                    200,
                    lambda ctx: (
                        created := ctx.create_smoke_deployment(status="pending"),
                        _request("/api/v1/deployments", params={"limit": 10}),
                    )[1],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "filtered_by_status",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.create_smoke_deployment(status="running"),
                        ctx.create_template_deployment(status="stopped"),
                        _request("/api/v1/deployments", params={"status": "running", "limit": 10}),
                    )[2],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "invalid_limit",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/deployments", params={"limit": 0}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/deployments", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/deployments/{deployment_id}",
            cases=[
                EndpointCase(
                    "smoke_pending",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(
                            f"/api/v1/deployments/{agent_deployment[1].id}",
                            meta={"deployment_id": str(agent_deployment[1].id)},
                        ),
                    )[1],
                    _assert_dict_keys("id", "agent_id", "node_id", "status", "metadata"),
                ),
                EndpointCase(
                    "template_stopped",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="stopped"),
                        _request(
                            f"/api/v1/deployments/{agent_deployment[1].id}",
                            meta={"deployment_id": str(agent_deployment[1].id)},
                        ),
                    )[1],
                    _assert_dict_keys("id", "agent_id", "node_id", "status", "metadata"),
                ),
                EndpointCase(
                    "removed",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="removed"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}"),
                    )[1],
                    _assert_dict_keys("id", "agent_id", "node_id", "status", "metadata"),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/deployments/{deployment_id}/events",
            cases=[
                EndpointCase(
                    "smoke_events",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/events"),
                    )[1],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "template_events",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/events"),
                    )[1],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "after_refresh",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        ctx.client.post(f"/api/v1/deployments/{agent_deployment[1].id}/refresh"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/events"),
                    )[2],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}/events")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/events", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/deployments/{deployment_id}/jobs",
            cases=[
                EndpointCase(
                    "no_jobs",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/jobs"),
                    )[1],
                    _assert_list_response(exact_length=0),
                ),
                EndpointCase(
                    "template_job",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/jobs"),
                    )[1],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "multiple_jobs",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        ctx.client.post(f"/api/v1/deployments/{agent_deployment[1].id}/refresh"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/jobs"),
                    )[2],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}/jobs")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/jobs", params={"unexpected": "1"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _deployment_action_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/deployments/{deployment_id}/refresh",
            cases=[
                EndpointCase(
                    "pending",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/refresh"),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.refresh_deployment", "refreshing"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/refresh", json={}),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.refresh_deployment", "refreshing"),
                ),
                EndpointCase(
                    "stopped_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="stopped"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/refresh", json=None),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.refresh_deployment", "refreshing"),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}/refresh")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/refresh", json={"compose_yaml": "services: {}"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/deployments/{deployment_id}/start",
            cases=[
                EndpointCase(
                    "stopped_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="stopped"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/start"),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.start_deployment"),
                ),
                EndpointCase(
                    "stopped_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="stopped"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/start", json={}),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.start_deployment"),
                ),
                EndpointCase(
                    "failed_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="failed"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/start", json=None),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.start_deployment"),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}/start")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="stopped"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/start", json={"image": "nginx:latest"}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/deployments/{deployment_id}/stop",
            cases=[
                EndpointCase(
                    "running_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/stop"),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.stop_deployment"),
                ),
                EndpointCase(
                    "unknown_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="unknown"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/stop", json={}),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.stop_deployment"),
                ),
                EndpointCase(
                    "running_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/stop", json=None),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.stop_deployment"),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}/stop")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/stop", json={"ports": ["80:80"]}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/deployments/{deployment_id}/restart",
            cases=[
                EndpointCase(
                    "running_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/restart"),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.restart_deployment", "restarting"),
                ),
                EndpointCase(
                    "unknown_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="unknown"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/restart", json={}),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.restart_deployment", "restarting"),
                ),
                EndpointCase(
                    "running_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/restart", json=None),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.restart_deployment", "restarting"),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}/restart")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/restart", json={"volumes": ["/:/host"]}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/deployments/{deployment_id}/remove",
            cases=[
                EndpointCase(
                    "pending_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/remove"),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.remove_deployment", "removing"),
                ),
                EndpointCase(
                    "running_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/remove", json={}),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.remove_deployment", "removing"),
                ),
                EndpointCase(
                    "stopped_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(status="stopped"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/remove", json=None),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.remove_deployment", "removing"),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/deployments/{deployment_id}/remove")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/deployments/{agent_deployment[1].id}/remove", json={"env": {"A": "B"}}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _backup_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/backup-policies",
            cases=[
                EndpointCase(
                    "empty_list",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/backup-policies", params={"limit": 50}),
                    _assert_backup_policy_list(exact_length=0),
                ),
                EndpointCase(
                    "single_policy",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request("/api/v1/backup-policies", params={"limit": 50}),
                    )[2],
                    _assert_backup_policy_list(min_length=1),
                ),
                EndpointCase(
                    "filter_disabled",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        ctx.client.patch(
                            f"/api/v1/backup-policies/{policy['id']}",
                            json={"enabled": False},
                        ),
                        _request("/api/v1/backup-policies", params={"enabled": "false", "limit": 50}),
                    )[3],
                    _assert_backup_policy_list(min_length=1, expected_enabled=False),
                ),
                EndpointCase(
                    "invalid_deployment_id_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/backup-policies", params={"deployment_id": "not-a-uuid"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/backup-policies", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/backup-policies",
            cases=[
                EndpointCase(
                    "minimal_body",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        _request(
                            "/api/v1/backup-policies",
                            json={
                                "deployment_id": str(agent_deployment[1].id),
                                "name": ctx.unique("backup-policy"),
                                "target_type": "local_agent_filesystem",
                                "scopes": ["deployment_metadata"],
                            },
                        ),
                    )[1],
                    _assert_backup_policy(True),
                ),
                EndpointCase(
                    "explicit_default_target_config",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        _request(
                            "/api/v1/backup-policies",
                            json={
                                "deployment_id": str(agent_deployment[1].id),
                                "name": ctx.unique("backup-policy"),
                                "target_type": "local_agent_filesystem",
                                "scopes": [
                                    "deployment_metadata",
                                    "deployment_compose_directory",
                                ],
                                "target_config": {"backup_root": "default"},
                            },
                        ),
                    )[1],
                    _assert_backup_policy(True),
                ),
                EndpointCase(
                    "named_volumes_scope",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        _request(
                            "/api/v1/backup-policies",
                            json={
                                "deployment_id": str(agent_deployment[1].id),
                                "name": ctx.unique("backup-policy"),
                                "target_type": "local_agent_filesystem",
                                "scopes": [
                                    "deployment_metadata",
                                    "deployment_named_volumes",
                                ],
                            },
                        ),
                    )[1],
                    _assert_backup_policy(True),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/backup-policies",
                        json={
                            "deployment_id": "not-a-uuid",
                            "name": ctx.unique("backup-policy"),
                            "target_type": "local_agent_filesystem",
                            "scopes": ["deployment_metadata"],
                        },
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_target_config",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        _request(
                            "/api/v1/backup-policies",
                            json={
                                "deployment_id": str(agent_deployment[1].id),
                                "name": ctx.unique("backup-policy"),
                                "target_type": "local_agent_filesystem",
                                "scopes": ["deployment_metadata"],
                                "target_config": {"path": "/etc"},
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/backup-policies/{policy_id}",
            cases=[
                EndpointCase(
                    "detail_enabled",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}"),
                    )[2],
                    _assert_backup_policy(True),
                ),
                EndpointCase(
                    "detail_disabled",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        ctx.client.patch(f"/api/v1/backup-policies/{policy['id']}", json={"enabled": False}),
                        _request(f"/api/v1/backup-policies/{policy['id']}"),
                    )[3],
                    _assert_backup_policy(False),
                ),
                EndpointCase(
                    "detail_with_default_target_config",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(
                            deployment_id=agent_deployment[1].id,
                            target_config={"backup_root": "default"},
                        ),
                        _request(f"/api/v1/backup-policies/{policy['id']}"),
                    )[2],
                    _assert_backup_policy(True),
                ),
                EndpointCase(
                    "invalid_policy_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/backup-policies/{policy_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="PATCH",
            path_template="/api/v1/backup-policies/{policy_id}",
            cases=[
                EndpointCase(
                    "disable_policy",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}", json={"enabled": False}),
                    )[2],
                    _assert_backup_policy(False),
                ),
                EndpointCase(
                    "re_enable_policy",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        ctx.client.patch(f"/api/v1/backup-policies/{policy['id']}", json={"enabled": False}),
                        _request(f"/api/v1/backup-policies/{policy['id']}", json={"enabled": True}),
                    )[3],
                    _assert_backup_policy(True),
                ),
                EndpointCase(
                    "idempotent_enable",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}", json={"enabled": True}),
                    )[2],
                    _assert_backup_policy(True),
                ),
                EndpointCase(
                    "invalid_policy_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        _invalid_uuid_path("/api/v1/backup-policies/{policy_id}"),
                        json={"enabled": False},
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_extra_field",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(
                            f"/api/v1/backup-policies/{policy['id']}",
                            json={"enabled": False, "path": "/etc"},
                        ),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/backup-policies/{policy_id}/runs",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}/runs"),
                    )[2],
                    _assert_backup_run_job_response(),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}/runs", json={}),
                    )[2],
                    _assert_backup_run_job_response(),
                ),
                EndpointCase(
                    "null_body",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}/runs", json=None),
                    )[2],
                    _assert_backup_run_job_response(),
                ),
                EndpointCase(
                    "invalid_policy_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/backup-policies/{policy_id}/runs")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        _request(f"/api/v1/backup-policies/{policy['id']}/runs", json={"path": "/etc"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/backup-runs",
            cases=[
                EndpointCase(
                    "empty_list",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/backup-runs", params={"limit": 50}),
                    _assert_backup_run_list(exact_length=0),
                ),
                EndpointCase(
                    "filter_by_policy_id",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        ctx.create_backup_run_api(policy_id=policy["id"]),
                        _request(
                            "/api/v1/backup-runs",
                            params={"policy_id": policy["id"], "status": "queued", "limit": 50},
                        ),
                    )[3],
                    _assert_backup_run_list(min_length=1, expected_status="queued"),
                ),
                EndpointCase(
                    "filter_by_deployment_id",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        ctx.create_backup_run_api(policy_id=policy["id"]),
                        _request(
                            "/api/v1/backup-runs",
                            params={"deployment_id": str(agent_deployment[1].id), "limit": 50},
                        ),
                    )[3],
                    _assert_backup_run_list(min_length=1),
                ),
                EndpointCase(
                    "invalid_policy_id_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/backup-runs", params={"policy_id": "not-a-uuid"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_status_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/backup-runs", params={"status": "archiving"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/backup-runs/{run_id}",
            cases=[
                EndpointCase(
                    "detail_queued",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}"),
                    )[3],
                    _assert_backup_run("queued"),
                ),
                EndpointCase(
                    "detail_running",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}"),
                    )[5],
                    _assert_backup_run("running"),
                ),
                EndpointCase(
                    "detail_failed",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        ctx.fail_job(
                            agent_deployment[0],
                            run["job"]["id"],
                            error_message="backup failed",
                        ),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}"),
                    )[6],
                    _assert_backup_run("failed"),
                ),
                EndpointCase(
                    "invalid_run_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/backup-runs/{run_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        _request(
                            f"/api/v1/backup-runs/{run['backup_run']['id']}",
                            params={"unexpected": "1"},
                        ),
                    )[3],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/backup-runs/{run_id}/events",
            cases=[
                EndpointCase(
                    "queued_events",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}/events"),
                    )[3],
                    _assert_backup_event_list(2, expected_last_event_type="job_created"),
                ),
                EndpointCase(
                    "running_events",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}/events"),
                    )[5],
                    _assert_backup_event_list(3, expected_last_event_type="status_changed"),
                ),
                EndpointCase(
                    "failed_events",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        ctx.fail_job(
                            agent_deployment[0],
                            run["job"]["id"],
                            error_message="backup failed",
                        ),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}/events"),
                    )[6],
                    _assert_backup_event_list(5, expected_last_event_type="status_changed"),
                ),
                EndpointCase(
                    "invalid_run_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/backup-runs/{run_id}/events")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        _request(
                            f"/api/v1/backup-runs/{run['backup_run']['id']}/events",
                            params={"unexpected": "1"},
                        ),
                    )[3],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/backup-runs/{run_id}/verify",
            cases=[
                EndpointCase(
                    "succeeded_run_no_body",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        ctx.complete_backup_run_artifact(agent_deployment[0], agent_deployment[1], run),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}/verify"),
                    )[6],
                    _assert_backup_run_job_response(
                        "verifying",
                        expected_job_type="backup.deployment.verify",
                        expect_linked_job_id=False,
                    ),
                ),
                EndpointCase(
                    "verified_run_empty_body",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        ctx.complete_backup_run_artifact(agent_deployment[0], agent_deployment[1], run),
                        verify_run := ctx.create_backup_verify_api(run_id=run["backup_run"]["id"]),
                        ctx.dispatch_job(agent_deployment[0], verify_run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], verify_run["job"]["id"]),
                        ctx.complete_job(
                            agent_deployment[0],
                            verify_run["job"]["id"],
                            result={
                                "success": True,
                                "message": "Backup artifact verified.",
                                "status": "verified",
                                "target_type": "local_agent_filesystem",
                                "scopes": ["deployment_metadata", "deployment_compose_directory"],
                                "artifact_name": run["backup_run"]["artifact_name"],
                                "verified": True,
                                "details": {
                                    "artifact_path": f"/var/lib/forgebox-agent/backups/{agent_deployment[1].name}/{run['backup_run']['id']}/{run['backup_run']['artifact_name']}",
                                    "size_bytes": 4096,
                                    "checksum_sha256": "a" * 64,
                                },
                            },
                        ),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}/verify", json={}),
                    )[10],
                    _assert_backup_run_job_response(
                        "verifying",
                        expected_job_type="backup.deployment.verify",
                        expect_linked_job_id=False,
                    ),
                ),
                EndpointCase(
                    "verification_failed_retry_null_body",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        ctx.complete_backup_run_artifact(agent_deployment[0], agent_deployment[1], run),
                        verify_run := ctx.create_backup_verify_api(run_id=run["backup_run"]["id"]),
                        ctx.dispatch_job(agent_deployment[0], verify_run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], verify_run["job"]["id"]),
                        ctx.fail_job(
                            agent_deployment[0],
                            verify_run["job"]["id"],
                            error_message="verification failed",
                        ),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}/verify", json=None),
                    )[10],
                    _assert_backup_run_job_response(
                        "verifying",
                        expected_job_type="backup.deployment.verify",
                        expect_linked_job_id=False,
                    ),
                ),
                EndpointCase(
                    "invalid_run_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/backup-runs/{run_id}/verify")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("backup"),
                        ),
                        policy := ctx.create_backup_policy_api(deployment_id=agent_deployment[1].id),
                        run := ctx.create_backup_run_api(policy_id=policy["id"]),
                        ctx.dispatch_job(agent_deployment[0], run["job"]["id"]),
                        ctx.start_job(agent_deployment[0], run["job"]["id"]),
                        ctx.complete_backup_run_artifact(agent_deployment[0], agent_deployment[1], run),
                        _request(f"/api/v1/backup-runs/{run['backup_run']['id']}/verify", json={"path": "/etc"}),
                    )[6],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _restore_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/restore-runs",
            cases=[
                EndpointCase(
                    "from_succeeded_backup",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="succeeded"),
                        _request(
                            "/api/v1/restore-runs",
                            json={
                                "backup_run_id": prepared[3]["backup_run"]["id"],
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": ctx.unique("restore"),
                                "mode": "restore_as_new_deployment",
                            },
                        ),
                    )[1],
                    _assert_restore_run_job_response(),
                ),
                EndpointCase(
                    "from_verified_backup",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="verified"),
                        _request(
                            "/api/v1/restore-runs",
                            json={
                                "backup_run_id": prepared[3]["backup_run"]["id"],
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": ctx.unique("restore"),
                                "mode": "restore_as_new_deployment",
                            },
                        ),
                    )[1],
                    _assert_restore_run_job_response(),
                ),
                EndpointCase(
                    "second_restore_name",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="succeeded"),
                        _request(
                            "/api/v1/restore-runs",
                            json={
                                "backup_run_id": prepared[3]["backup_run"]["id"],
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": f"{ctx.unique('restore')}-copy",
                                "mode": "restore_as_new_deployment",
                            },
                        ),
                    )[1],
                    _assert_restore_run_job_response(),
                ),
                EndpointCase(
                    "invalid_backup_run_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/restore-runs",
                        json={
                            "backup_run_id": "not-a-uuid",
                            "target_agent_id": str(uuid4()),
                            "new_deployment_name": ctx.unique("restore"),
                            "mode": "restore_as_new_deployment",
                        },
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="succeeded"),
                        _request(
                            "/api/v1/restore-runs",
                            json={
                                "backup_run_id": prepared[3]["backup_run"]["id"],
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": ctx.unique("restore"),
                                "mode": "restore_as_new_deployment",
                                "host_path": "/etc",
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/restore-runs",
            cases=[
                EndpointCase(
                    "empty_list",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/restore-runs", params={"limit": 50}),
                    _assert_restore_run_list(exact_length=0),
                ),
                EndpointCase(
                    "filter_by_backup_run_id",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="succeeded"),
                        _request(
                            "/api/v1/restore-runs",
                            params={
                                "backup_run_id": prepared[3]["backup_run"]["id"],
                                "status": "queued",
                                "limit": 50,
                            },
                        ),
                    )[1],
                    _assert_restore_run_list(min_length=1, expected_status="queued"),
                ),
                EndpointCase(
                    "filter_by_target_agent_id",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="verified"),
                        _request(
                            "/api/v1/restore-runs",
                            params={
                                "target_agent_id": str(prepared[0].id),
                                "limit": 50,
                            },
                        ),
                    )[1],
                    _assert_restore_run_list(min_length=1),
                ),
                EndpointCase(
                    "invalid_backup_run_id_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/restore-runs", params={"backup_run_id": "not-a-uuid"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "invalid_status_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/restore-runs", params={"status": "restoring"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/restore-runs/{restore_run_id}",
            cases=[
                EndpointCase(
                    "detail_queued",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="succeeded", restore_job_state="queued"),
                        _request(f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}"),
                    )[1],
                    _assert_restore_run("queued"),
                ),
                EndpointCase(
                    "detail_running",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="succeeded", restore_job_state="running"),
                        _request(f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}"),
                    )[1],
                    _assert_restore_run("running"),
                ),
                EndpointCase(
                    "detail_succeeded",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="verified", restore_job_state="succeeded"),
                        _request(f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}"),
                    )[1],
                    _assert_restore_run("succeeded"),
                ),
                EndpointCase(
                    "invalid_restore_run_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/restore-runs/{restore_run_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="succeeded", restore_job_state="queued"),
                        _request(
                            f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}",
                            params={"unexpected": "1"},
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/restore-runs/{restore_run_id}/events",
            cases=[
                EndpointCase(
                    "queued_events",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="succeeded", restore_job_state="queued"),
                        _request(f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}/events"),
                    )[1],
                    _assert_restore_event_list(2, expected_last_event_type="job_created"),
                ),
                EndpointCase(
                    "running_events",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="succeeded", restore_job_state="running"),
                        _request(f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}/events"),
                    )[1],
                    _assert_restore_event_list(3, expected_last_event_type="status_changed"),
                ),
                EndpointCase(
                    "succeeded_events",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="verified", restore_job_state="succeeded"),
                        _request(f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}/events"),
                    )[1],
                    _assert_restore_event_list(5, expected_last_event_type="status_changed"),
                ),
                EndpointCase(
                    "invalid_restore_run_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/restore-runs/{restore_run_id}/events")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(backup_state="succeeded", restore_job_state="queued"),
                        _request(
                            f"/api/v1/restore-runs/{prepared[4]['restore_run']['id']}/events",
                            params={"unexpected": "1"},
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/backup-runs/{backup_run_id}/restore-as-new",
            cases=[
                EndpointCase(
                    "succeeded_backup",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="succeeded"),
                        _request(
                            f"/api/v1/backup-runs/{prepared[3]['backup_run']['id']}/restore-as-new",
                            json={
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": ctx.unique("restore"),
                            },
                        ),
                    )[1],
                    _assert_restore_run_job_response(),
                ),
                EndpointCase(
                    "verified_backup",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="verified"),
                        _request(
                            f"/api/v1/backup-runs/{prepared[3]['backup_run']['id']}/restore-as-new",
                            json={
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": ctx.unique("restore"),
                            },
                        ),
                    )[1],
                    _assert_restore_run_job_response(),
                ),
                EndpointCase(
                    "alternate_name",
                    "success",
                    201,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="succeeded"),
                        _request(
                            f"/api/v1/backup-runs/{prepared[3]['backup_run']['id']}/restore-as-new",
                            json={
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": f"{ctx.unique('restore')}-copy",
                            },
                        ),
                    )[1],
                    _assert_restore_run_job_response(),
                ),
                EndpointCase(
                    "invalid_backup_run_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        _invalid_uuid_path("/api/v1/backup-runs/{backup_run_id}/restore-as-new"),
                        json={
                            "target_agent_id": str(uuid4()),
                            "new_deployment_name": ctx.unique("restore"),
                        },
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_restorable_backup_run(backup_state="succeeded"),
                        _request(
                            f"/api/v1/backup-runs/{prepared[3]['backup_run']['id']}/restore-as-new",
                            json={
                                "target_agent_id": str(prepared[0].id),
                                "new_deployment_name": ctx.unique("restore"),
                                "host_path": "/etc",
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _gateway_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="GET",
            path_template="/api/v1/gateway/routes",
            cases=[
                EndpointCase(
                    "empty",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/gateway/routes"),
                    _assert_list_response(exact_length=0),
                ),
                EndpointCase(
                    "one_route",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request("/api/v1/gateway/routes"),
                    )[2],
                    _assert_list_response(min_length=1),
                ),
                EndpointCase(
                    "multiple_statuses",
                    "success",
                    200,
                    lambda ctx: (
                        first := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        second := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        first_route := ctx.create_gateway_route_api(
                            deployment_id=first[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        second_route := ctx.create_gateway_route_api(
                            deployment_id=second[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.client.post(f"/api/v1/gateway/routes/{first_route['id']}/disable", json={}),
                        ctx.client.post(f"/api/v1/gateway/routes/{second_route['id']}/remove", json=None),
                        _request("/api/v1/gateway/routes"),
                    )[6],
                    _assert_list_response(min_length=2),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/gateway/routes", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query_pair",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/gateway/routes", params={"one": "1", "two": "2"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/gateway/routes/{route_id}",
            cases=[
                EndpointCase(
                    "pending_route",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}"),
                    )[2],
                    _assert_gateway_route("pending"),
                ),
                EndpointCase(
                    "disabled_route",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.client.post(f"/api/v1/gateway/routes/{route['id']}/disable", json={}),
                        _request(f"/api/v1/gateway/routes/{route['id']}"),
                    )[3],
                    _assert_gateway_route("disabled"),
                ),
                EndpointCase(
                    "removed_route",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.client.post(f"/api/v1/gateway/routes/{route['id']}/remove", json=None),
                        _request(f"/api/v1/gateway/routes/{route['id']}"),
                    )[3],
                    _assert_gateway_route("removed"),
                ),
                EndpointCase(
                    "invalid_route_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/gateway/routes/{route_id}")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}", params={"unexpected": "1"}),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/deployments/{deployment_id}/gateway-route",
            cases=[
                EndpointCase(
                    "pending_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        _request(
                            f"/api/v1/deployments/{agent_deployment[1].id}/gateway-route",
                            json={"route_slug": ctx.unique("route")},
                        ),
                    )[1],
                    _assert_gateway_route("pending"),
                ),
                EndpointCase(
                    "stopped_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="stopped",
                            name=ctx.unique("gateway"),
                        ),
                        _request(
                            f"/api/v1/deployments/{agent_deployment[1].id}/gateway-route",
                            json={"route_slug": ctx.unique("route")},
                        ),
                    )[1],
                    _assert_gateway_route("pending"),
                ),
                EndpointCase(
                    "failed_template",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="failed",
                            name=ctx.unique("gateway"),
                        ),
                        _request(
                            f"/api/v1/deployments/{agent_deployment[1].id}/gateway-route",
                            json={"route_slug": ctx.unique("route")},
                        ),
                    )[1],
                    _assert_gateway_route("pending"),
                ),
                EndpointCase(
                    "invalid_deployment_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        _invalid_uuid_path("/api/v1/deployments/{deployment_id}/gateway-route"),
                        json={"route_slug": "whoami-demo"},
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "forbidden_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        _request(
                            f"/api/v1/deployments/{agent_deployment[1].id}/gateway-route",
                            json={
                                "route_slug": ctx.unique("route"),
                                "upstream_url": "http://evil.example.com:8080",
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/gateway/routes/{route_id}/disable",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}/disable"),
                    )[2],
                    _assert_gateway_route("disabled"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}/disable", json={}),
                    )[2],
                    _assert_gateway_route("disabled"),
                ),
                EndpointCase(
                    "null_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}/disable", json=None),
                    )[2],
                    _assert_gateway_route("disabled"),
                ),
                EndpointCase(
                    "invalid_route_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/gateway/routes/{route_id}/disable")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(
                            f"/api/v1/gateway/routes/{route['id']}/disable",
                            json={"upstream_url": "http://evil.example.com:8080"},
                        ),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/gateway/routes/{route_id}/remove",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}/remove"),
                    )[2],
                    _assert_gateway_route("removed"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}/remove", json={}),
                    )[2],
                    _assert_gateway_route("removed"),
                ),
                EndpointCase(
                    "null_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(f"/api/v1/gateway/routes/{route['id']}/remove", json=None),
                    )[2],
                    _assert_gateway_route("removed"),
                ),
                EndpointCase(
                    "invalid_route_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/gateway/routes/{route_id}/remove")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(
                            f"/api/v1/gateway/routes/{route['id']}/remove",
                            json={"target_url": "http://169.254.169.254"},
                        ),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/gateway/config/preview",
            cases=[
                EndpointCase(
                    "empty",
                    "success",
                    200,
                    lambda ctx: _request("/api/v1/gateway/config/preview"),
                    _assert_gateway_config_preview(0),
                ),
                EndpointCase(
                    "one_pending_route",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(
                            "/api/v1/gateway/config/preview",
                            meta={"route_slug": route["route_slug"]},
                        ),
                    )[2],
                    _assert_gateway_config_preview(1),
                ),
                EndpointCase(
                    "disabled_and_removed_excluded",
                    "success",
                    200,
                    lambda ctx: (
                        first := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        second := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        third := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        first_route := ctx.create_gateway_route_api(
                            deployment_id=first[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        second_route := ctx.create_gateway_route_api(
                            deployment_id=second[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        third_route := ctx.create_gateway_route_api(
                            deployment_id=third[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.client.post(f"/api/v1/gateway/routes/{second_route['id']}/disable", json={}),
                        ctx.client.post(f"/api/v1/gateway/routes/{third_route['id']}/remove", json=None),
                        _request(
                            "/api/v1/gateway/config/preview",
                            meta={"route_slug": first_route["route_slug"]},
                        ),
                    )[8],
                    _assert_gateway_config_preview(1),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/gateway/config/preview", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query_pair",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/gateway/config/preview", params={"one": "1", "two": "2"}),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/gateway/routes/{route_id}/apply",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.stub_gateway_client(),
                        _request(f"/api/v1/gateway/routes/{route['id']}/apply"),
                    )[3],
                    _assert_gateway_route("active"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        route_record := ctx.db_session.get(GatewayRoute, UUID(route["id"])),
                        setattr(route_record, "status", "active"),
                        ctx.db_session.commit(),
                        ctx.stub_gateway_client(),
                        _request(f"/api/v1/gateway/routes/{route['id']}/apply", json={}),
                    )[6],
                    _assert_gateway_route("active"),
                ),
                EndpointCase(
                    "null_body",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.stub_gateway_client(),
                        _request(f"/api/v1/gateway/routes/{route['id']}/apply", json=None),
                    )[3],
                    _assert_gateway_route("active"),
                ),
                EndpointCase(
                    "invalid_route_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/gateway/routes/{route_id}/apply")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        route := ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        _request(
                            f"/api/v1/gateway/routes/{route['id']}/apply",
                            json={"caddyfile": ":8080 { reverse_proxy http://evil }"},
                        ),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/gateway/config/apply",
            cases=[
                EndpointCase(
                    "empty_config",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.stub_gateway_client(),
                        _request("/api/v1/gateway/config/apply"),
                    )[1],
                    _assert_gateway_config_apply(0),
                ),
                EndpointCase(
                    "one_pending_route",
                    "success",
                    200,
                    lambda ctx: (
                        agent_deployment := ctx.create_template_deployment(
                            status="pending",
                            name=ctx.unique("gateway"),
                        ),
                        ctx.create_gateway_route_api(
                            deployment_id=agent_deployment[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.stub_gateway_client(),
                        _request("/api/v1/gateway/config/apply", json={}),
                    )[3],
                    _assert_gateway_config_apply(1),
                ),
                EndpointCase(
                    "disabled_and_removed_excluded",
                    "success",
                    200,
                    lambda ctx: (
                        first := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        second := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        third := ctx.create_template_deployment(status="pending", name=ctx.unique("gateway")),
                        first_route := ctx.create_gateway_route_api(
                            deployment_id=first[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        second_route := ctx.create_gateway_route_api(
                            deployment_id=second[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        third_route := ctx.create_gateway_route_api(
                            deployment_id=third[1].id,
                            route_slug=ctx.unique("route"),
                        ),
                        ctx.client.post(f"/api/v1/gateway/routes/{second_route['id']}/disable", json={}),
                        ctx.client.post(f"/api/v1/gateway/routes/{third_route['id']}/remove", json=None),
                        ctx.stub_gateway_client(),
                        _request("/api/v1/gateway/config/apply", json=None),
                    )[9],
                    _assert_gateway_config_apply(1),
                ),
                EndpointCase(
                    "unsafe_payload_target",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/gateway/config/apply",
                        json={"target_url": "http://169.254.169.254"},
                    ),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload_caddyfile",
                    "bad_request",
                    400,
                    lambda ctx: _request(
                        "/api/v1/gateway/config/apply",
                        json={"caddyfile": ":8080 { reverse_proxy http://evil }"},
                    ),
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="GET",
            path_template="/api/v1/gateway/health",
            cases=[
                EndpointCase(
                    "reachable",
                    "success",
                    200,
                    lambda ctx: (
                        ctx.stub_gateway_client(
                            health=GatewayHealth(reachable=True, status="ok"),
                        ),
                        _request("/api/v1/gateway/health"),
                    )[1],
                    _assert_gateway_health(True, "ok"),
                ),
                EndpointCase(
                    "gateway_unavailable",
                    "success",
                    503,
                    lambda ctx: (
                        ctx.stub_gateway_client(
                            health=GatewayHealth(
                                reachable=False,
                                status="unavailable",
                                detail="Gateway is unavailable: connection refused.",
                            ),
                        ),
                        _request("/api/v1/gateway/health"),
                    )[1],
                    _assert_gateway_health(False, "unavailable"),
                ),
                EndpointCase(
                    "unexpected_response",
                    "success",
                    503,
                    lambda ctx: (
                        ctx.stub_gateway_client(
                            health=GatewayHealth(
                                reachable=False,
                                status="unexpected_response",
                                detail="Gateway returned status 502.",
                            ),
                        ),
                        _request("/api/v1/gateway/health"),
                    )[1],
                    _assert_gateway_health(False, "unexpected_response"),
                ),
                EndpointCase(
                    "unexpected_query",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/gateway/health", params={"unexpected": "1"}),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unexpected_query_pair",
                    "bad_request",
                    400,
                    lambda ctx: _request("/api/v1/gateway/health", params={"one": "1", "two": "2"}),
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _runtime_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/runtime/agents/{agent_id}/inspect",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    201,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/inspect"))[1],
                    _assert_runtime_job_queued("runtime.capabilities.inspect"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    201,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/inspect", json={}))[1],
                    _assert_runtime_job_queued("runtime.capabilities.inspect"),
                ),
                EndpointCase(
                    "null_body",
                    "success",
                    201,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/inspect", json=None))[1],
                    _assert_runtime_job_queued("runtime.capabilities.inspect"),
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/runtime/agents/{agent_id}/inspect")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/inspect", json={"compose_yaml": "services: {}"}))[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/runtime/agents/{agent_id}/smoke-app/deploy",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    201,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy"))[1],
                    _assert_runtime_deployment_job("runtime.compose.deploy_smoke_app", "pending"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    201,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy", json={}))[1],
                    _assert_runtime_deployment_job("runtime.compose.deploy_smoke_app", "pending"),
                ),
                EndpointCase(
                    "null_body",
                    "success",
                    201,
                    lambda ctx: (reg := ctx.register_agent_api(), _request(f"/api/v1/runtime/agents/{reg['agent_id']}/smoke-app/deploy", json=None))[1],
                    _assert_runtime_deployment_job("runtime.compose.deploy_smoke_app", "pending"),
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/runtime/agents/{agent_id}/smoke-app/deploy")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy", json={"image": "nginx:latest"}))[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/runtime/agents/{agent_id}/smoke-app/list",
            cases=[
                EndpointCase(
                    "no_body",
                    "success",
                    201,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/smoke-app/list"))[1],
                    _assert_runtime_job_queued("runtime.compose.list_deployments"),
                ),
                EndpointCase(
                    "empty_body",
                    "success",
                    201,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/smoke-app/list", json={}))[1],
                    _assert_runtime_job_queued("runtime.compose.list_deployments"),
                ),
                EndpointCase(
                    "null_body",
                    "success",
                    201,
                    lambda ctx: (reg := ctx.register_agent_api(), _request(f"/api/v1/runtime/agents/{reg['agent_id']}/smoke-app/list", json=None))[1],
                    _assert_runtime_job_queued("runtime.compose.list_deployments"),
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/runtime/agents/{agent_id}/smoke-app/list")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (agent := ctx.create_agent_direct(), _request(f"/api/v1/runtime/agents/{agent.id}/smoke-app/list", json={"ports": ["80:80"]}))[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/runtime/agents/{agent_id}/smoke-app/stop",
            cases=[
                EndpointCase(
                    "pending_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/stop"),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.stop_smoke_app"),
                ),
                EndpointCase(
                    "running_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/stop", json={}),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.stop_smoke_app"),
                ),
                EndpointCase(
                    "failed_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="failed"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/stop", json=None),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.stop_smoke_app"),
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/runtime/agents/{agent_id}/smoke-app/stop")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/stop", json={"volumes": ["/:/host"]}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/runtime/agents/{agent_id}/smoke-app/remove",
            cases=[
                EndpointCase(
                    "pending_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/remove"),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.remove_smoke_app", "removing"),
                ),
                EndpointCase(
                    "running_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="running"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/remove", json={}),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.remove_smoke_app", "removing"),
                ),
                EndpointCase(
                    "stopped_smoke",
                    "success",
                    201,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="stopped"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/remove", json=None),
                    )[1],
                    _assert_runtime_deployment_job("runtime.compose.remove_smoke_app", "removing"),
                ),
                EndpointCase(
                    "invalid_agent_id",
                    "bad_request",
                    400,
                    lambda ctx: _request(_invalid_uuid_path("/api/v1/runtime/agents/{agent_id}/smoke-app/remove")),
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_payload",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent_deployment := ctx.create_smoke_deployment(status="pending"),
                        _request(f"/api/v1/runtime/agents/{agent_deployment[0].id}/smoke-app/remove", json={"env": {"A": "B"}}),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _agent_backup_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/backup-runs/{run_id}/context",
            cases=[
                EndpointCase(
                    "queued_basic",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(
                            working_directory=f"/var/lib/forgebox-agent/runtime/compose/{ctx.unique('backup')}",
                            metadata={"named_volumes": [ctx.unique("vol")]},
                        ),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_agent_backup_context,
                ),
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="dispatched"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_agent_backup_context,
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="running"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_agent_backup_context,
                ),
                EndpointCase(
                    "invalid_run_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/backup-runs/not-a-uuid/context",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "job_id": str(uuid4()),
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/backup-runs/{run_id}/complete",
            cases=[
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="dispatched"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                                "result": {
                                    "message": "Backup archive created.",
                                    "artifact_name": prepared[3]["backup_run"]["artifact_name"],
                                    "artifact_path": f"/var/lib/forgebox-agent/backups/{prepared[1].name}/{prepared[3]['backup_run']['id']}/{prepared[3]['backup_run']['artifact_name']}",
                                    "size_bytes": 4096,
                                    "checksum_sha256": "a" * 64,
                                },
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="backup.deployment.create", expected_status="succeeded"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="running"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                                "result": {
                                    "message": "Backup archive created.",
                                    "artifact_name": prepared[3]["backup_run"]["artifact_name"],
                                    "artifact_path": f"/var/lib/forgebox-agent/backups/{prepared[1].name}/{prepared[3]['backup_run']['id']}/{prepared[3]['backup_run']['artifact_name']}",
                                    "size_bytes": 8192,
                                    "checksum_sha256": "b" * 64,
                                },
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="backup.deployment.create", expected_status="succeeded"),
                ),
                EndpointCase(
                    "alternate_payload",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="running"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                                "result": {
                                    "message": "Backup archive created for alternate payload",
                                    "artifact_name": prepared[3]["backup_run"]["artifact_name"],
                                    "artifact_path": f"/var/lib/forgebox-agent/backups/{prepared[1].name}/{prepared[3]['backup_run']['id']}/{prepared[3]['backup_run']['artifact_name']}",
                                    "size_bytes": 16384,
                                    "checksum_sha256": "c" * 64,
                                },
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="backup.deployment.create", expected_status="succeeded"),
                ),
                EndpointCase(
                    "invalid_run_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/backup-runs/not-a-uuid/complete",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "job_id": str(uuid4()),
                                "result": {
                                    "message": "Backup archive created.",
                                    "artifact_name": "backup.tar.gz",
                                    "artifact_path": "/var/lib/forgebox-agent/backups/demo/backup.tar.gz",
                                    "size_bytes": 1,
                                    "checksum_sha256": "a" * 64,
                                },
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_checksum",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="running"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                                "result": {
                                    "message": "Backup archive created.",
                                    "artifact_name": prepared[3]["backup_run"]["artifact_name"],
                                    "artifact_path": f"/var/lib/forgebox-agent/backups/{prepared[1].name}/{prepared[3]['backup_run']['id']}/{prepared[3]['backup_run']['artifact_name']}",
                                    "size_bytes": 4096,
                                },
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/backup-runs/{run_id}/fail",
            cases=[
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="dispatched"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                                "error_message": "backup failed",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="backup.deployment.create", expected_status="failed"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="running"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                                "error_message": "backup failed while running",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="backup.deployment.create", expected_status="failed"),
                ),
                EndpointCase(
                    "redacted_error",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="running"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                                "error_message": "fb_agent_secret backup failed",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="backup.deployment.create", expected_status="failed"),
                ),
                EndpointCase(
                    "invalid_run_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/backup-runs/not-a-uuid/fail",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "job_id": str(uuid4()),
                                "error_message": "backup failed",
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_error_message",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_backup_run(job_state="running"),
                        _request(
                            f"/api/v1/agents/backup-runs/{prepared[3]['backup_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[3]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


def _agent_restore_specs() -> list[EndpointSpec]:
    return [
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/restore-runs/{restore_run_id}/context",
            cases=[
                EndpointCase(
                    "queued",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="queued"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_agent_restore_context,
                ),
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="dispatched"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_agent_restore_context,
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="running"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_agent_restore_context,
                ),
                EndpointCase(
                    "invalid_restore_run_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/restore-runs/not-a-uuid/context",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "job_id": str(uuid4()),
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/context",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/restore-runs/{restore_run_id}/start",
            cases=[
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="dispatched"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/start",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_restore_run("running"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="running"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/start",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_restore_run("running"),
                ),
                EndpointCase(
                    "running_repeat",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="running"),
                        ctx.client.post(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/start",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/start",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                    )[2],
                    _assert_restore_run("running"),
                ),
                EndpointCase(
                    "invalid_restore_run_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/restore-runs/not-a-uuid/start",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "job_id": str(uuid4()),
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_job_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="dispatched"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/start",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/restore-runs/{restore_run_id}/complete",
            cases=[
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        restore_name := ctx.unique("restore"),
                        prepared := ctx.prepare_restore_run(
                            restore_job_state="dispatched",
                            restore_name=restore_name,
                        ),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                                "result": {
                                    "message": "Restored deployment created.",
                                    "runtime": "docker_compose",
                                    "target_deployment_status": "running",
                                    "template_id": "whoami",
                                    "runtime_deployment_id": restore_name,
                                    "working_directory": f"/var/lib/forgebox-agent/runtime/compose/{restore_name}",
                                    "ports": [{"name": "http", "url": "http://localhost:18081"}],
                                    "services": [{"name": "whoami", "state": "running"}],
                                    "named_volumes": [],
                                    "volume_restore_status": "skipped",
                                    "volume_restore_message": "Volume restore is not implemented in Stage 12C.",
                                },
                            },
                        ),
                    )[2],
                    _assert_job_read(expected_type="restore.deployment.create_new", expected_status="succeeded"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        restore_name := ctx.unique("restore"),
                        prepared := ctx.prepare_restore_run(
                            restore_job_state="running",
                            restore_name=restore_name,
                        ),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                                "result": {
                                    "message": "Restored deployment created.",
                                    "runtime": "docker_compose",
                                    "target_deployment_status": "running",
                                    "template_id": "whoami",
                                    "runtime_deployment_id": restore_name,
                                    "working_directory": f"/var/lib/forgebox-agent/runtime/compose/{restore_name}",
                                    "ports": [{"name": "http", "url": "http://localhost:18081"}],
                                    "services": [{"name": "whoami", "state": "running"}],
                                    "named_volumes": [],
                                    "volume_restore_status": "skipped",
                                    "volume_restore_message": "Volume restore is not implemented in Stage 12C.",
                                },
                            },
                        ),
                    )[2],
                    _assert_job_read(expected_type="restore.deployment.create_new", expected_status="succeeded"),
                ),
                EndpointCase(
                    "alternate_payload",
                    "success",
                    200,
                    lambda ctx: (
                        restore_name := ctx.unique("restore"),
                        prepared := ctx.prepare_restore_run(
                            restore_job_state="running",
                            restore_name=restore_name,
                        ),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                                "result": {
                                    "message": "Restored deployment created with alternate payload.",
                                    "runtime": "docker_compose",
                                    "target_deployment_status": "running",
                                    "template_id": "whoami",
                                    "runtime_deployment_id": restore_name,
                                    "working_directory": f"/var/lib/forgebox-agent/runtime/compose/{restore_name}",
                                    "ports": [{"name": "http", "url": "http://localhost:28081"}],
                                    "services": [
                                        {"name": "whoami", "state": "running"},
                                        {"name": "sidecar", "state": "running"},
                                    ],
                                    "named_volumes": [],
                                    "volume_restore_status": "skipped",
                                    "volume_restore_message": "Volume restore is not implemented in Stage 12C.",
                                },
                            },
                        ),
                    )[2],
                    _assert_job_read(expected_type="restore.deployment.create_new", expected_status="succeeded"),
                ),
                EndpointCase(
                    "invalid_restore_run_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/restore-runs/not-a-uuid/complete",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "job_id": str(uuid4()),
                                "result": {
                                    "message": "Restored deployment created.",
                                    "runtime": "docker_compose",
                                    "target_deployment_status": "running",
                                    "template_id": "whoami",
                                    "runtime_deployment_id": "restore-demo",
                                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/restore-demo",
                                    "ports": [],
                                    "services": [],
                                    "named_volumes": [],
                                    "volume_restore_status": "skipped",
                                },
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "unsafe_result",
                    "bad_request",
                    400,
                    lambda ctx: (
                        restore_name := ctx.unique("restore"),
                        prepared := ctx.prepare_restore_run(
                            restore_job_state="running",
                            restore_name=restore_name,
                        ),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/complete",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                                "result": {
                                    "message": "Restored deployment created.",
                                    "runtime": "docker_compose",
                                    "target_deployment_status": "running",
                                    "template_id": "missing-template",
                                    "runtime_deployment_id": restore_name,
                                    "working_directory": f"/var/lib/forgebox-agent/runtime/compose/{restore_name}",
                                    "ports": [],
                                    "services": [],
                                    "named_volumes": [],
                                    "volume_restore_status": "skipped",
                                },
                            },
                        ),
                    )[2],
                    _assert_bad_request,
                ),
            ],
        ),
        EndpointSpec(
            method="POST",
            path_template="/api/v1/agents/restore-runs/{restore_run_id}/fail",
            cases=[
                EndpointCase(
                    "dispatched",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="dispatched"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                                "error_message": "restore failed",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="restore.deployment.create_new", expected_status="failed"),
                ),
                EndpointCase(
                    "running",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="running"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                                "error_message": "restore failed while running",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="restore.deployment.create_new", expected_status="failed"),
                ),
                EndpointCase(
                    "redacted_error",
                    "success",
                    200,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="running"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                                "error_message": "fb_agent_secret restore failed",
                            },
                        ),
                    )[1],
                    _assert_job_read(expected_type="restore.deployment.create_new", expected_status="failed"),
                ),
                EndpointCase(
                    "invalid_restore_run_id",
                    "bad_request",
                    400,
                    lambda ctx: (
                        agent := ctx.create_agent_direct(),
                        _request(
                            "/api/v1/agents/restore-runs/not-a-uuid/fail",
                            json={
                                "agent_id": str(agent.id),
                                "agent_token": agent.token,
                                "job_id": str(uuid4()),
                                "error_message": "restore failed",
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
                EndpointCase(
                    "missing_error_message",
                    "bad_request",
                    400,
                    lambda ctx: (
                        prepared := ctx.prepare_restore_run(restore_job_state="running"),
                        _request(
                            f"/api/v1/agents/restore-runs/{prepared[4]['restore_run']['id']}/fail",
                            json={
                                "agent_id": str(prepared[0].id),
                                "agent_token": prepared[0].token,
                                "job_id": prepared[4]["job"]["id"],
                            },
                        ),
                    )[1],
                    _assert_bad_request,
                ),
            ],
        ),
    ]


ENDPOINT_SPECS: list[EndpointSpec] = [
    *_health_specs(),
    *_health_state_specs(),
    *_system_specs(),
    *_auth_specs(),
    *_join_token_specs(),
    *_agent_registration_specs(),
    *_agent_mutation_specs(),
    *_agent_job_specs(),
    *_agent_audit_event_specs(),
    *_agent_backup_specs(),
    *_agent_restore_specs(),
    *_agent_deployment_specs(),
    *_agent_read_specs(),
    *_app_template_specs(),
    *_audit_event_specs(),
    *_secret_specs(),
    *_job_specs(),
    *_node_specs(),
    *_deployment_specs(),
    *_deployment_action_specs(),
    *_backup_specs(),
    *_restore_specs(),
    *_gateway_specs(),
    *_runtime_specs(),
]


def _iter_spec_cases() -> Iterable[tuple[EndpointSpec, EndpointCase]]:
    for spec in ENDPOINT_SPECS:
        for case in spec.cases:
            yield spec, case


def test_every_endpoint_has_exactly_five_cases() -> None:
    for spec in ENDPOINT_SPECS:
        assert len(spec.cases) == 5, f"{spec.method} {spec.path_template} must have exactly 5 cases"


def test_every_endpoint_has_three_success_and_two_bad_request_cases() -> None:
    for spec in ENDPOINT_SPECS:
        success_count = sum(case.kind == "success" for case in spec.cases)
        bad_request_count = sum(case.kind == "bad_request" for case in spec.cases)
        assert success_count == 3, f"{spec.method} {spec.path_template} must have 3 success cases"
        assert bad_request_count == 2, f"{spec.method} {spec.path_template} must have 2 bad_request cases"
        assert all(
            case.expected_status == 400 for case in spec.cases if case.kind == "bad_request"
        ), f"{spec.method} {spec.path_template} bad_request cases must expect 400"


def test_endpoint_matrix_covers_all_application_routes() -> None:
    actual_routes = _iter_application_routes()
    declared_routes = {(spec.method, spec.path_template) for spec in ENDPOINT_SPECS}
    assert declared_routes == actual_routes


def test_endpoint_matrix_covers_all_gateway_routes() -> None:
    assert _iter_gateway_spec_routes() == _iter_gateway_application_routes()


def test_every_gateway_endpoint_has_three_success_and_two_bad_request_cases() -> None:
    for spec in ENDPOINT_SPECS:
        if not _is_gateway_route(spec.path_template):
            continue
        success_count = sum(case.kind == "success" for case in spec.cases)
        bad_request_count = sum(case.kind == "bad_request" for case in spec.cases)
        assert success_count == 3, f"{spec.method} {spec.path_template} must have 3 success cases"
        assert bad_request_count == 2, f"{spec.method} {spec.path_template} must have 2 bad_request cases"


def test_stage16_ui_backing_endpoints_are_explicitly_covered() -> None:
    declared_routes = {(spec.method, spec.path_template) for spec in ENDPOINT_SPECS}
    expected_routes = {
        ("GET", "/api/v1/health/snapshots"),
        ("GET", "/api/v1/health/targets/{target_type}/{target_id}/latest"),
        ("GET", "/api/v1/alert-rules"),
        ("POST", "/api/v1/alert-rules"),
        ("GET", "/api/v1/alert-rules/{rule_id}"),
        ("PATCH", "/api/v1/alert-rules/{rule_id}"),
        ("DELETE", "/api/v1/alert-rules/{rule_id}"),
        ("POST", "/api/v1/alerts/evaluate"),
        ("GET", "/api/v1/incidents"),
        ("GET", "/api/v1/incidents/{incident_id}"),
        ("GET", "/api/v1/incidents/{incident_id}/events"),
        ("POST", "/api/v1/incidents/{incident_id}/acknowledge"),
        ("POST", "/api/v1/incidents/{incident_id}/resolve"),
        ("POST", "/api/v1/incidents/{incident_id}/close"),
        ("POST", "/api/v1/agents/health-snapshots"),
    }

    assert expected_routes <= declared_routes


@pytest.mark.parametrize(
    ("spec", "case"),
    list(_iter_spec_cases()),
    ids=lambda item: f"{item.method} {item.path_template}" if isinstance(item, EndpointSpec) else item.name,
)
def test_endpoint_resilience_matrix(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    spec: EndpointSpec,
    case: EndpointCase,
) -> None:
    ctx = MatrixContext(client, db_session, monkeypatch)
    prepared = case.build_request(ctx)
    response = ctx.request(spec, prepared)

    assert response.status_code == case.expected_status
    assert response.status_code < 500 or response.status_code == 503 == case.expected_status
    if not case.skip_sensitive_response_assert:
        _assert_no_sensitive_response(response, case)

    if case.assert_response is not None:
        case.assert_response(ctx, response, prepared)


def test_matrix_adds_auth_headers_for_human_routes(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = MatrixContext(client, db_session, monkeypatch)
    prepared = _request("/api/v1/system/info")

    headers = ctx._headers_for_request(
        EndpointSpec(method="GET", path_template="/api/v1/system/info", cases=[]),
        prepared,
    )

    assert headers is not None
    assert headers["Authorization"].startswith("Bearer ")
