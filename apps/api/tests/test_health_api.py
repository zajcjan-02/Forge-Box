from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.contracts import (
    AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
    AUDIT_EVENT_INCIDENT_CLOSED,
    AUDIT_EVENT_INCIDENT_RESOLVED,
)
from app.core.security import REDACTED_SECRET_VALUE
from app.models.agent import Agent
from app.models.audit_event import AuditEvent
from app.models.backup_policy import BackupPolicy
from app.models.backup_run import BackupRun
from app.models.deployment import Deployment
from app.models.health_snapshot import HealthSnapshot as HealthSnapshotModel
from app.models.incident_event import IncidentEvent as IncidentEventModel
from app.models.job import Job
from app.models.node import Node
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.models.restore_run import RestoreRun
from app.services.health_service import create_incident, record_health_snapshot
from app.services.backup_constants import BACKUP_STATUS_FAILED
from app.services.job_constants import JOB_STATUS_FAILED
from app.services.restore_constants import RESTORE_STATUS_FAILED
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "health-agent",
    status: str = "online",
) -> Agent:
    agent, _ = _create_agent_with_token(db_session, name=name, status=status)
    return agent


def _create_agent_with_token(
    db_session: Session,
    *,
    name: str = "health-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 6, 11, 11, 0, tzinfo=UTC)
    node = Node(
        name=f"{name}-{uuid4()}",
        hostname=name,
        role="worker",
        status=status,
        runtime="unknown",
        is_local=False,
        os_name="Linux",
        os_version="6.x",
        architecture="x86_64",
        last_seen_at=now,
    )
    db_session.add(node)
    db_session.flush()

    raw_token = f"fb_agent_{uuid4().hex}"
    agent = Agent(
        node_id=node.id,
        name=name,
        version="0.1.0",
        status=status,
        token_hash=hash_token(raw_token),
        last_seen_at=now,
        registered_at=now,
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent, raw_token


def _create_deployment(
    db_session: Session,
    *,
    agent: Agent,
    name: str = "whoami-health",
    status: str = "running",
) -> Deployment:
    now = datetime(2026, 6, 11, 11, 0, tzinfo=UTC)
    deployment = Deployment(
        node_id=agent.node_id,
        agent_id=agent.id,
        name=name,
        runtime="docker_compose",
        status=status,
        runtime_deployment_id=name,
        working_directory=f"/var/lib/forgebox-agent/runtime/compose/{name}",
        metadata_json={"template_id": "whoami"},
        created_at=now,
        updated_at=now,
        last_seen_at=now,
        removed_at=None,
    )
    db_session.add(deployment)
    db_session.commit()
    db_session.refresh(deployment)
    return deployment


def _post_agent_health_snapshots(
    client: TestClient,
    *,
    agent: Agent,
    raw_agent_token: str,
    snapshots: list[dict[str, object]],
):
    return client.post(
        "/api/v1/agents/health-snapshots",
        json={
            "agent_id": str(agent.id),
            "agent_token": raw_agent_token,
            "snapshots": snapshots,
        },
    )


def _create_backup_policy_and_run(
    db_session: Session,
    *,
    deployment: Deployment,
    status: str = BACKUP_STATUS_FAILED,
) -> BackupRun:
    now = datetime(2026, 6, 11, 11, 0, tzinfo=UTC)
    policy = BackupPolicy(
        deployment_id=deployment.id,
        agent_id=deployment.agent_id,
        node_id=deployment.node_id,
        name=f"backup-{deployment.name}",
        target_type="local_agent_filesystem",
        target_config_json={},
        scopes_json=["deployment_metadata"],
        enabled=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add(policy)
    db_session.flush()
    run = BackupRun(
        policy_id=policy.id,
        deployment_id=deployment.id,
        agent_id=deployment.agent_id,
        node_id=deployment.node_id,
        job_id=None,
        status=status,
        artifact_name=f"{deployment.name}-{uuid4()}.tar.gz",
        artifact_path=None,
        size_bytes=None,
        checksum_sha256=None,
        started_at=now,
        completed_at=now,
        created_at=now,
        updated_at=now,
        error_message="backup failed",
        metadata_json={},
    )
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)
    return run


def _create_failed_restore_run(
    db_session: Session,
    *,
    deployment: Deployment,
    target_agent: Agent,
) -> RestoreRun:
    backup_run = _create_backup_policy_and_run(db_session, deployment=deployment, status="succeeded")
    now = datetime(2026, 6, 11, 11, 30, tzinfo=UTC)
    restore_run = RestoreRun(
        backup_run_id=backup_run.id,
        source_deployment_id=deployment.id,
        target_deployment_id=None,
        target_agent_id=target_agent.id,
        target_node_id=target_agent.node_id,
        job_id=None,
        mode="restore_as_new_deployment",
        new_deployment_name=f"{deployment.name}-restored",
        status=RESTORE_STATUS_FAILED,
        artifact_name=backup_run.artifact_name,
        artifact_path=backup_run.artifact_path,
        started_at=now,
        completed_at=now,
        created_at=now,
        updated_at=now,
        error_message="restore failed",
        metadata_json={},
    )
    db_session.add(restore_run)
    db_session.commit()
    db_session.refresh(restore_run)
    return restore_run


def _create_alert_rule_via_api(
    client: TestClient,
    *,
    agent_id: UUID,
    name: str = "Agent stale",
    metadata: dict[str, object] | None = None,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/alert-rules",
        json={
            "name": name,
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(agent_id),
            "enabled": True,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
            "metadata": metadata or {},
        },
    )
    assert response.status_code == 201
    return response.json()


def test_alert_rule_endpoints_create_list_detail_patch_and_delete_disable_work(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session)

    create_response = client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Agent stale",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(agent.id),
            "enabled": True,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
            "metadata": {
                "plain": "ok",
                "join_token": "fb_join_health_secret",
            },
        },
    )
    rule_id = create_response.json()["id"]
    list_response = client.get("/api/v1/alert-rules?limit=50")
    detail_response = client.get(f"/api/v1/alert-rules/{rule_id}")
    disable_response = client.patch(
        f"/api/v1/alert-rules/{rule_id}",
        json={"enabled": False},
    )
    enable_response = client.patch(
        f"/api/v1/alert-rules/{rule_id}",
        json={"enabled": True},
    )
    delete_response = client.delete(f"/api/v1/alert-rules/{rule_id}")
    deleted_detail_response = client.get(f"/api/v1/alert-rules/{rule_id}")

    assert create_response.status_code == 201
    assert create_response.json()["target_id"] == str(agent.id)
    assert create_response.json()["threshold"] == {"stale_after_seconds": 120}
    assert create_response.json()["cooldown_seconds"] == 300
    assert REDACTED_SECRET_VALUE in create_response.text
    assert "fb_join_health_secret" not in create_response.text
    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert disable_response.status_code == 200
    assert enable_response.status_code == 200
    assert delete_response.status_code == 204
    assert deleted_detail_response.status_code == 200
    assert list_response.json()[0]["id"] == rule_id
    assert detail_response.json()["id"] == rule_id
    assert disable_response.json()["enabled"] is False
    assert enable_response.json()["enabled"] is True
    assert deleted_detail_response.json()["enabled"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {
            "name": "Reserved rule",
            "rule_type": "external_url_down",
            "severity": "warning",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
        {
            "name": "Unknown rule",
            "rule_type": "made_up_rule",
            "severity": "warning",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
        {
            "name": "Dangerous threshold",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"command": "curl http://example.invalid"},
            "cooldown_seconds": 300,
        },
        {
            "name": "Bad severity",
            "rule_type": "agent_stale",
            "severity": "page",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
        {
            "name": "Bad target",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "external_host",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
    ],
)
def test_alert_rule_create_rejects_invalid_payloads(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    response = client.post("/api/v1/alert-rules", json=payload)

    assert response.status_code == 400
    assert "detail" in response.json()


def test_alert_rule_create_rejects_unknown_target_id(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Missing target",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(uuid4()),
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "agent target not found."


def test_health_snapshot_service_and_query_endpoints_return_latest_redacted_target_health(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="snapshot-agent")
    first = record_health_snapshot(
        db_session,
        target_type="agent",
        target_id=agent.id,
        status="degraded",
        summary="Agent reported stale heartbeat.",
        observed_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
        source="agent",
        metadata={"plain": "ok", "join_token": "fb_join_snapshot_secret"},
    )
    second = record_health_snapshot(
        db_session,
        target_type="agent",
        target_id=agent.id,
        status="healthy",
        summary="Agent heartbeat recovered.",
        observed_at=datetime(2026, 6, 11, 11, 5, tzinfo=UTC),
        source="agent",
        metadata={"plain": "ok", "api_key": "snapshot-secret"},
    )

    list_response = client.get(
        f"/api/v1/health/snapshots?target_type=agent&target_id={agent.id}&limit=50"
    )
    latest_response = client.get(f"/api/v1/health/targets/agent/{agent.id}/latest")

    assert first.metadata_json["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in first.metadata_json.values()
    assert second.metadata_json["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in second.metadata_json.values()
    assert list_response.status_code == 200
    assert latest_response.status_code == 200
    assert latest_response.json()["id"] == str(second.id)
    assert latest_response.json()["status"] == "healthy"
    assert latest_response.json()["summary"] == "Agent heartbeat recovered."
    assert len(list_response.json()) == 2
    assert list_response.json()[0]["id"] == str(second.id)
    assert list_response.json()[1]["id"] == str(first.id)
    assert "snapshot-secret" not in latest_response.text
    assert "fb_join_snapshot_secret" not in list_response.text


def test_incident_service_and_api_cover_lifecycle_events_audit_and_redaction(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="incident-agent")
    rule = _create_alert_rule_via_api(
        client,
        agent_id=agent.id,
        metadata={"plain": "ok", "api_key": "rule-secret"},
    )
    incident = create_incident(
        db_session,
        rule_id=UUID(str(rule["id"])),
        title="Agent stale incident",
        summary="Heartbeat lag exceeded threshold.",
        metadata={"plain": "ok", "join_token": "fb_join_incident_secret"},
    )

    list_response = client.get("/api/v1/incidents?limit=50")
    detail_response = client.get(f"/api/v1/incidents/{incident.id}")
    acknowledge_response = client.post(
        f"/api/v1/incidents/{incident.id}/acknowledge",
        json={"metadata": {"plain": "ok", "api_key": "ack-secret"}},
    )
    acknowledge_events_response = client.get(f"/api/v1/incidents/{incident.id}/events")
    resolve_response = client.post(f"/api/v1/incidents/{incident.id}/resolve", json={})
    close_response = client.post(f"/api/v1/incidents/{incident.id}/close")
    final_events_response = client.get(f"/api/v1/incidents/{incident.id}/events")

    audit_events = list(
        db_session.scalars(
            select(AuditEvent)
            .where(AuditEvent.resource_id == str(incident.id))
            .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
        ).all()
    )

    assert incident.status == "open"
    assert incident.metadata_json["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in incident.metadata_json.values()
    assert "fb_join_incident_secret" not in detail_response.text
    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert acknowledge_response.status_code == 200
    assert acknowledge_response.json()["status"] == "acknowledged"
    assert resolve_response.status_code == 200
    assert resolve_response.json()["status"] == "resolved"
    assert close_response.status_code == 200
    assert close_response.json()["status"] == "closed"
    assert list_response.json()[0]["id"] == str(incident.id)
    assert detail_response.json()["id"] == str(incident.id)
    assert acknowledge_events_response.status_code == 200
    assert [event["event_type"] for event in acknowledge_events_response.json()] == [
        "created",
        "acknowledged",
    ]
    assert final_events_response.status_code == 200
    assert [event["event_type"] for event in final_events_response.json()] == [
        "created",
        "acknowledged",
        "resolved",
        "closed",
    ]
    assert "ack-secret" not in acknowledge_events_response.text
    assert REDACTED_SECRET_VALUE in acknowledge_events_response.text
    assert {event.event_type for event in audit_events} >= {
        AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
        AUDIT_EVENT_INCIDENT_RESOLVED,
        AUDIT_EVENT_INCIDENT_CLOSED,
    }


def test_incident_actions_preserve_canonical_transition_metadata(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="metadata-incident-agent")
    rule = _create_alert_rule_via_api(client, agent_id=agent.id, name="Metadata transition")
    incident = create_incident(
        db_session,
        rule_id=UUID(str(rule["id"])),
        title="Transition metadata must stay canonical",
    )

    response = client.post(
        f"/api/v1/incidents/{incident.id}/acknowledge",
        json={
            "metadata": {
                "old_status": "closed",
                "new_status": "open",
                "plain": "ok",
                "api_key": "should-be-redacted",
            }
        },
    )
    events_response = client.get(f"/api/v1/incidents/{incident.id}/events")

    assert response.status_code == 200
    assert events_response.status_code == 200
    event = events_response.json()[-1]
    assert event["event_type"] == "acknowledged"
    assert event["metadata"]["old_status"] == "open"
    assert event["metadata"]["new_status"] == "acknowledged"
    assert event["metadata"]["plain"] == "ok"
    assert "should-be-redacted" not in events_response.text


def test_incident_lifecycle_rejects_forbidden_transition(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="forbidden-incident-agent")
    rule = _create_alert_rule_via_api(client, agent_id=agent.id, name="Forbidden transition")
    incident = create_incident(
        db_session,
        rule_id=UUID(str(rule["id"])),
        title="Cannot close open incident",
    )

    response = client.post(f"/api/v1/incidents/{incident.id}/close", json={})
    detail_response = client.get(f"/api/v1/incidents/{incident.id}")

    assert response.status_code == 400
    assert "not allowed" in response.json()["detail"]
    assert detail_response.status_code == 200
    assert detail_response.json()["status"] == "open"


def test_agent_health_ingestion_succeeds_for_own_targets_and_redacts_metadata(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_agent_token = _create_agent_with_token(db_session, name="ingest-agent")
    deployment = _create_deployment(db_session, agent=agent, name="ingest-deployment")

    response = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "agent",
                "target_id": str(agent.id),
                "status": "healthy",
                "summary": "Agent loop active",
                "observed_at": "2026-06-11T11:00:00Z",
                "metadata": {"plain": "ok", "api_key": "agent-secret"},
            },
            {
                "target_type": "deployment",
                "target_id": str(deployment.id),
                "status": "healthy",
                "summary": "Deployment is running",
                "observed_at": "2026-06-11T11:00:01Z",
                "metadata": {"plain": "ok", "join_token": "fb_join_health_secret"},
            },
        ],
    )

    persisted = list(db_session.scalars(select(Deployment.id).where(Deployment.id == deployment.id)).all())
    snapshots = list(
        db_session.scalars(
            select(HealthSnapshotModel).order_by(HealthSnapshotModel.observed_at.asc(), HealthSnapshotModel.id.asc())
        ).all()
    )

    assert persisted == [deployment.id]
    assert response.status_code == 201
    assert len(response.json()["snapshots"]) == 2
    assert response.json()["evaluation"]["total_rules"] == 0
    assert REDACTED_SECRET_VALUE in response.text
    assert "agent-secret" not in response.text
    assert "fb_join_health_secret" not in response.text
    assert len(snapshots) == 2
    assert any(REDACTED_SECRET_VALUE in snapshot.metadata_json.values() for snapshot in snapshots)


def test_agent_health_ingestion_rejects_reporting_for_other_agent(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_agent_token = _create_agent_with_token(db_session, name="source-agent")
    other_agent = _create_agent(db_session, name="other-agent")

    response = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "agent",
                "target_id": str(other_agent.id),
                "status": "healthy",
                "summary": "Nope",
                "observed_at": "2026-06-11T11:00:00Z",
                "metadata": {},
            }
        ],
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Agent can only report health snapshots for itself."


def test_agent_health_ingestion_rejects_reporting_for_unmanaged_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_agent_token = _create_agent_with_token(db_session, name="source-agent")
    other_agent = _create_agent(db_session, name="owner-agent")
    unmanaged_deployment = _create_deployment(db_session, agent=other_agent, name="owner-deployment")

    response = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "deployment",
                "target_id": str(unmanaged_deployment.id),
                "status": "unhealthy",
                "summary": "Nope",
                "observed_at": "2026-06-11T11:00:00Z",
                "metadata": {},
            }
        ],
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Agent can only report health snapshots for managed deployments."


def test_manual_alert_evaluation_requires_authentication(
    client: TestClient,
) -> None:
    authorization = client.headers.get("Authorization")
    if authorization is not None:
        del client.headers["Authorization"]

    try:
        response = client.post("/api/v1/alerts/evaluate")
    finally:
        if authorization is not None:
            client.headers["Authorization"] = authorization

    assert response.status_code == 401


def test_disabled_alert_rule_does_not_create_incident(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="disabled-agent")
    response = client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Disabled stale agent",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(agent.id),
            "enabled": False,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
    )

    evaluation = client.post("/api/v1/alerts/evaluate")
    incidents = client.get("/api/v1/incidents?limit=50")

    assert response.status_code == 201
    assert evaluation.status_code == 200
    assert evaluation.json()["total_rules"] == 0
    assert evaluation.json()["total_results"] == 0
    assert incidents.status_code == 200
    assert incidents.json() == []


def test_agent_stale_rule_creates_incident_via_manual_evaluation(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="stale-agent")
    agent.last_seen_at = datetime(2026, 6, 11, 10, 0, tzinfo=UTC)
    db_session.commit()
    rule = _create_alert_rule_via_api(client, agent_id=agent.id, name="Stale agent")

    response = client.post("/api/v1/alerts/evaluate")
    incidents_response = client.get("/api/v1/incidents?limit=50")

    assert response.status_code == 200
    assert response.json()["triggered_count"] >= 1
    assert any(
        result["rule_id"] == rule["id"] and result["target_id"] == str(agent.id) and result["outcome"] == "triggered"
        for result in response.json()["results"]
    )
    assert incidents_response.status_code == 200
    assert incidents_response.json()[0]["target_id"] == str(agent.id)
    assert incidents_response.json()[0]["status"] == "open"


def test_agent_stale_uses_backend_time_not_agent_reported_timestamp(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_agent_token = _create_agent_with_token(db_session, name="stale-by-server-time")
    agent.last_seen_at = datetime(2026, 6, 11, 10, 0, tzinfo=UTC)
    db_session.commit()
    rule = _create_alert_rule_via_api(client, agent_id=agent.id, name="Server time stale agent")

    response = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "agent",
                "target_id": str(agent.id),
                "status": "healthy",
                "summary": "Agent loop active",
                "observed_at": "2099-01-01T00:00:00Z",
                "metadata": {"plain": "ok"},
            }
        ],
    )

    assert response.status_code == 201
    assert response.json()["evaluation"]["triggered_count"] >= 1
    assert any(
        result["rule_id"] == rule["id"] and result["outcome"] == "triggered"
        for result in response.json()["evaluation"]["results"]
    )


def test_deployment_not_running_rule_triggers_and_auto_resolves_after_recovery(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_agent_token = _create_agent_with_token(db_session, name="deploy-agent")
    deployment = _create_deployment(db_session, agent=agent, name="deploy-health")
    rule = client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Deployment not running",
            "rule_type": "deployment_not_running",
            "severity": "critical",
            "target_type": "deployment",
            "target_id": str(deployment.id),
            "enabled": True,
            "threshold": {},
            "cooldown_seconds": 300,
        },
    ).json()

    failing_response = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "deployment",
                "target_id": str(deployment.id),
                "status": "unhealthy",
                "summary": "Deployment runtime status is stopped.",
                "observed_at": "2026-06-11T11:05:00Z",
                "metadata": {"runtime_status": "stopped"},
            }
        ],
    )
    incidents_after_failure = client.get("/api/v1/incidents?limit=50").json()

    recovering_response = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "deployment",
                "target_id": str(deployment.id),
                "status": "healthy",
                "summary": "Deployment is running.",
                "observed_at": "2026-06-11T11:10:00Z",
                "metadata": {"runtime_status": "running"},
            }
        ],
    )
    incident_detail = client.get(f"/api/v1/incidents/{incidents_after_failure[0]['id']}")

    assert failing_response.status_code == 201
    assert failing_response.json()["evaluation"]["triggered_count"] >= 1
    assert any(
        result["rule_id"] == rule["id"] and result["outcome"] == "triggered"
        for result in failing_response.json()["evaluation"]["results"]
    )
    assert recovering_response.status_code == 201
    assert recovering_response.json()["evaluation"]["resolved_count"] >= 1
    assert incident_detail.status_code == 200
    assert incident_detail.json()["status"] == "resolved"


def test_deployment_recovery_does_not_duplicate_resolve_events(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_agent_token = _create_agent_with_token(db_session, name="deploy-resolve-once")
    deployment = _create_deployment(db_session, agent=agent, name="deploy-resolve-once")
    client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Deployment recovers once",
            "rule_type": "deployment_not_running",
            "severity": "critical",
            "target_type": "deployment",
            "target_id": str(deployment.id),
            "enabled": True,
            "threshold": {},
            "cooldown_seconds": 300,
        },
    )

    failing_response = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "deployment",
                "target_id": str(deployment.id),
                "status": "unhealthy",
                "summary": "Deployment runtime status is stopped.",
                "observed_at": "2026-06-11T11:05:00Z",
                "metadata": {"runtime_status": "stopped"},
            }
        ],
    )
    incident_id = client.get("/api/v1/incidents?limit=50").json()[0]["id"]

    first_recovery = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "deployment",
                "target_id": str(deployment.id),
                "status": "healthy",
                "summary": "Deployment is running.",
                "observed_at": "2026-06-11T11:10:00Z",
                "metadata": {"runtime_status": "running"},
            }
        ],
    )
    second_recovery = _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "deployment",
                "target_id": str(deployment.id),
                "status": "healthy",
                "summary": "Deployment is still running.",
                "observed_at": "2026-06-11T11:15:00Z",
                "metadata": {"runtime_status": "running"},
            }
        ],
    )
    events = list(
        db_session.scalars(
            select(IncidentEventModel)
            .where(IncidentEventModel.incident_id == UUID(incident_id))
            .order_by(IncidentEventModel.created_at.asc(), IncidentEventModel.id.asc())
        ).all()
    )

    assert failing_response.status_code == 201
    assert first_recovery.status_code == 201
    assert first_recovery.json()["evaluation"]["resolved_count"] >= 1
    assert second_recovery.status_code == 201
    assert second_recovery.json()["evaluation"]["resolved_count"] == 0
    assert [event.event_type for event in events] == ["created", "resolved"]


def test_removed_deployment_resolves_active_incident_and_stays_quiet(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_agent_token = _create_agent_with_token(db_session, name="removed-deployment-agent")
    deployment = _create_deployment(db_session, agent=agent, name="removed-deployment-alert")
    client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Removed deployment quiets alerts",
            "rule_type": "deployment_not_running",
            "severity": "critical",
            "target_type": "deployment",
            "target_id": str(deployment.id),
            "enabled": True,
            "threshold": {},
            "cooldown_seconds": 300,
        },
    )
    _post_agent_health_snapshots(
        client,
        agent=agent,
        raw_agent_token=raw_agent_token,
        snapshots=[
            {
                "target_type": "deployment",
                "target_id": str(deployment.id),
                "status": "unhealthy",
                "summary": "Deployment runtime status is stopped.",
                "observed_at": "2026-06-11T11:05:00Z",
                "metadata": {"runtime_status": "stopped"},
            }
        ],
    )
    incident_id = client.get("/api/v1/incidents?limit=50").json()[0]["id"]

    deployment.status = "removed"
    deployment.removed_at = datetime(2026, 6, 11, 11, 10, tzinfo=UTC)
    deployment.updated_at = deployment.removed_at
    db_session.commit()

    first_after_remove = client.post("/api/v1/alerts/evaluate")
    second_after_remove = client.post("/api/v1/alerts/evaluate")
    incident_detail = client.get(f"/api/v1/incidents/{incident_id}")
    events = list(
        db_session.scalars(
            select(IncidentEventModel)
            .where(IncidentEventModel.incident_id == UUID(incident_id))
            .order_by(IncidentEventModel.created_at.asc(), IncidentEventModel.id.asc())
        ).all()
    )

    assert first_after_remove.status_code == 200
    assert first_after_remove.json()["resolved_count"] >= 1
    assert second_after_remove.status_code == 200
    assert second_after_remove.json()["resolved_count"] == 0
    assert incident_detail.status_code == 200
    assert incident_detail.json()["status"] == "resolved"
    assert [event.event_type for event in events] == ["created", "resolved"]


def test_node_cpu_high_rule_creates_incident_from_latest_metrics(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="metric-agent")
    db_session.add(
        NodeMetricSnapshot(
            node_id=agent.node_id,
            cpu_percent=95.0,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=25_000,
            disk_percent=25.0,
            uptime_seconds=123,
            collected_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
        )
    )
    db_session.commit()
    client.post(
        "/api/v1/alert-rules",
        json={
            "name": "CPU high",
            "rule_type": "node_cpu_high",
            "severity": "critical",
            "target_type": "node",
            "target_id": str(agent.node_id),
            "enabled": True,
            "threshold": {"percent": 90},
            "cooldown_seconds": 300,
        },
    )

    response = client.post("/api/v1/alerts/evaluate")
    incidents_response = client.get("/api/v1/incidents?limit=50")

    assert response.status_code == 200
    assert response.json()["triggered_count"] >= 1
    assert incidents_response.status_code == 200
    assert incidents_response.json()[0]["target_id"] == str(agent.node_id)


def test_job_failed_rule_deduplicates_and_respects_cooldown(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="job-agent")
    now = datetime(2026, 6, 11, 11, 0, tzinfo=UTC)
    db_session.add(
        Job(
            agent_id=agent.id,
            node_id=agent.node_id,
            deployment_id=None,
            type="agent.self_check",
            status=JOB_STATUS_FAILED,
            correlation_id=None,
            payload_json={},
            result_json=None,
            error_message="self check failed",
            created_by=None,
            created_at=now,
            updated_at=now,
            dispatched_at=now,
            started_at=now,
            completed_at=now,
            cancelled_at=None,
        )
    )
    db_session.commit()
    rule = client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Job failed",
            "rule_type": "job_failed",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(agent.id),
            "enabled": True,
            "threshold": {},
            "cooldown_seconds": 300,
        },
    ).json()

    first = client.post("/api/v1/alerts/evaluate")
    second = client.post("/api/v1/alerts/evaluate")
    incidents = client.get("/api/v1/incidents?rule_id=" + rule["id"] + "&limit=50")
    events = client.get(f"/api/v1/incidents/{incidents.json()[0]['id']}/events")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["triggered_count"] >= 1
    assert second.json()["cooldown_suppressed_count"] >= 1
    assert len(incidents.json()) == 1
    assert [event["event_type"] for event in events.json()] == ["created"]


def test_backup_failed_rule_creates_incident(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="backup-agent")
    deployment = _create_deployment(db_session, agent=agent, name="backup-deployment")
    _create_backup_policy_and_run(db_session, deployment=deployment)
    client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Backup failed",
            "rule_type": "backup_failed",
            "severity": "critical",
            "target_type": "deployment",
            "target_id": str(deployment.id),
            "enabled": True,
            "threshold": {},
            "cooldown_seconds": 300,
        },
    )

    response = client.post("/api/v1/alerts/evaluate")
    incidents_response = client.get("/api/v1/incidents?limit=50")

    assert response.status_code == 200
    assert response.json()["triggered_count"] >= 1
    assert incidents_response.status_code == 200
    assert incidents_response.json()[0]["target_id"] == str(deployment.id)


def test_restore_failed_rule_creates_incident(
    client: TestClient,
    db_session: Session,
) -> None:
    source_agent = _create_agent(db_session, name="restore-source")
    target_agent = _create_agent(db_session, name="restore-target")
    deployment = _create_deployment(db_session, agent=source_agent, name="restore-deployment")
    _create_failed_restore_run(db_session, deployment=deployment, target_agent=target_agent)
    client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Restore failed",
            "rule_type": "restore_failed",
            "severity": "critical",
            "target_type": "agent",
            "target_id": str(target_agent.id),
            "enabled": True,
            "threshold": {},
            "cooldown_seconds": 300,
        },
    )

    response = client.post("/api/v1/alerts/evaluate")
    incidents_response = client.get("/api/v1/incidents?limit=50")

    assert response.status_code == 200
    assert response.json()["triggered_count"] >= 1
    assert incidents_response.status_code == 200
    assert incidents_response.json()[0]["target_id"] == str(target_agent.id)
