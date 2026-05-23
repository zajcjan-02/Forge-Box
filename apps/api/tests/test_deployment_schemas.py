from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from app.schemas.deployment import (
    DeploymentRecordSkeleton,
    DeploymentRuntimeValue,
    DeploymentStatusValue,
    RuntimeCapabilitiesRead,
)
from app.services.deployment_constants import (
    DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
    DEPLOYMENT_RUNTIMES,
    DEPLOYMENT_STATUSES,
)


def test_deployment_status_and_runtime_values_validate_expected_constants() -> None:
    status_adapter = TypeAdapter(DeploymentStatusValue)
    runtime_adapter = TypeAdapter(DeploymentRuntimeValue)

    assert {status_adapter.validate_python(value) for value in DEPLOYMENT_STATUSES} == DEPLOYMENT_STATUSES
    assert {runtime_adapter.validate_python(value) for value in DEPLOYMENT_RUNTIMES} == DEPLOYMENT_RUNTIMES

    with pytest.raises(ValidationError):
        status_adapter.validate_python("starting")

    with pytest.raises(ValidationError):
        runtime_adapter.validate_python("docker")


def test_stage5a_deployment_schemas_capture_the_safe_domain_shape() -> None:
    record = DeploymentRecordSkeleton.model_validate(
        {
            "id": str(uuid4()),
            "agent_id": str(uuid4()),
            "node_id": str(uuid4()),
            "name": "smoke-app",
            "runtime": DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
            "status": "pending",
            "runtime_deployment_id": "future-runtime-id",
            "working_directory": "/srv/forgebox/future",
            "metadata_json": {"source": "stage5a"},
        }
    )
    capabilities = RuntimeCapabilitiesRead.model_validate(
        {
            "docker_available": False,
            "docker_version": None,
            "compose_available": False,
            "compose_version": None,
            "runtime": DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
            "can_manage_forgebox_deployments": False,
        }
    )

    assert record.status == "pending"
    assert record.runtime == DEPLOYMENT_RUNTIME_DOCKER_COMPOSE
    assert record.metadata_json == {"source": "stage5a"}
    assert capabilities.model_dump(mode="json") == {
        "docker_available": False,
        "docker_version": None,
        "compose_available": False,
        "compose_version": None,
        "runtime": "docker_compose",
        "can_manage_forgebox_deployments": False,
    }
