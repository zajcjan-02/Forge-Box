from uuid import uuid4

import pytest

from app.services.job_exceptions import JobValidationError
from app.services.job_constants import ALLOWED_JOB_TYPES
from app.services.restore_constants import (
    ALLOWLISTED_RESTORE_JOB_TYPES,
    FORBIDDEN_RESTORE_JOB_TYPES,
    JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
    JOB_TYPE_RESTORE_DEPLOYMENT_OVERWRITE,
    JOB_TYPE_RESTORE_DEPLOYMENT_VALIDATE_BACKUP,
    JOB_TYPE_RESTORE_HOST_PATH,
    JOB_TYPE_RESTORE_VOLUME_RAW,
    RESTORE_JOB_TYPES,
    RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT,
    RESTORE_MODE_RESTORE_FILES_ONLY,
    RESTORE_MODE_RESTORE_OVER_EXISTING_DEPLOYMENT,
    RESTORE_MODE_RESTORE_TO_EXTERNAL_PATH,
    RESTORE_MODE_RESTORE_VOLUME_ONLY,
)
from app.services.restore_exceptions import RestoreValidationError
from app.services.job_rules import validate_job_payload
from app.services.restore_rules import (
    validate_restore_artifact_eligibility_shape,
    validate_restore_mode,
    validate_restore_payload,
)


def _safe_restore_payload() -> dict[str, str]:
    return {
        "backup_run_id": str(uuid4()),
        "new_deployment_name": "restore-demo",
        "restore_mode": "restore_as_new_deployment",
        "target_agent_id": str(uuid4()),
    }


def _eligible_artifact_shape(*, path: str = "compose/docker-compose.yml", format_version: str = "1") -> dict[str, object]:
    return {
        "backup_run": {
            "id": str(uuid4()),
            "status": "verified",
        },
        "artifact": {
            "artifact_name": f"restore-demo-{uuid4()}.tar.gz",
            "artifact_path": "/var/lib/forgebox-agent/backups/restore-demo/archive.tar.gz",
            "checksum_sha256": "a" * 64,
        },
        "manifest": {
            "format_version": format_version,
            "template_id": "whoami",
            "scopes": [
                "deployment_metadata",
                "deployment_compose_directory",
            ],
            "files": [
                {"path": path, "status": "included"},
            ],
            "volumes": [
                {"name": "restore-demo-data", "status": "included"},
            ],
        },
        "deployment_metadata": {
            "template_id": "whoami",
            "runtime": "docker_compose",
        },
    }


def test_restore_mode_accepts_only_restore_as_new_deployment() -> None:
    assert validate_restore_mode("restore_as_new_deployment") == RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT


@pytest.mark.parametrize(
    "mode",
    [
        RESTORE_MODE_RESTORE_OVER_EXISTING_DEPLOYMENT,
        RESTORE_MODE_RESTORE_FILES_ONLY,
        RESTORE_MODE_RESTORE_VOLUME_ONLY,
        RESTORE_MODE_RESTORE_TO_EXTERNAL_PATH,
    ],
)
def test_reserved_restore_modes_are_rejected(mode: str) -> None:
    with pytest.raises(RestoreValidationError, match="reserved"):
        validate_restore_mode(mode)


def test_restore_payload_rejects_forbidden_keys() -> None:
    with pytest.raises(RestoreValidationError, match="host_path"):
        validate_restore_payload(
            {
                **_safe_restore_payload(),
                "host_path": "/etc",
            }
        )


@pytest.mark.parametrize(
    "value",
    ["../bad", "bad/name", "BadName", "bad_name", "bad name", "bad;rm-rf"],
)
def test_restore_payload_rejects_unsafe_deployment_names(value: str) -> None:
    with pytest.raises(RestoreValidationError, match="deployment_name"):
        validate_restore_payload(
            {
                **_safe_restore_payload(),
                "new_deployment_name": value,
            }
        )


def test_restore_job_types_are_centrally_defined_and_only_create_new_is_allowlisted() -> None:
    assert RESTORE_JOB_TYPES == {
        JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
        JOB_TYPE_RESTORE_DEPLOYMENT_VALIDATE_BACKUP,
    }
    assert ALLOWLISTED_RESTORE_JOB_TYPES == {JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW}
    assert JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW in ALLOWED_JOB_TYPES
    assert JOB_TYPE_RESTORE_DEPLOYMENT_VALIDATE_BACKUP not in ALLOWED_JOB_TYPES


def test_destructive_restore_job_types_are_not_allowed() -> None:
    assert FORBIDDEN_RESTORE_JOB_TYPES == {
        JOB_TYPE_RESTORE_DEPLOYMENT_OVERWRITE,
        JOB_TYPE_RESTORE_HOST_PATH,
        JOB_TYPE_RESTORE_VOLUME_RAW,
    }
    assert FORBIDDEN_RESTORE_JOB_TYPES.isdisjoint(RESTORE_JOB_TYPES)
    assert FORBIDDEN_RESTORE_JOB_TYPES.isdisjoint(ALLOWED_JOB_TYPES)


def test_restore_job_payload_allows_only_restore_run_fields() -> None:
    validate_job_payload(
        "restore.deployment.create_new",
        {
            "restore_run_id": str(uuid4()),
            "backup_run_id": str(uuid4()),
            "new_deployment_name": "restore-demo",
        },
    )

    with pytest.raises(JobValidationError, match="host_path"):
        validate_job_payload(
            "restore.deployment.create_new",
            {
                "restore_run_id": str(uuid4()),
                "backup_run_id": str(uuid4()),
                "new_deployment_name": "restore-demo",
                "host_path": "/etc",
            },
        )


def test_restore_artifact_eligibility_rejects_unsupported_manifest_version() -> None:
    with pytest.raises(RestoreValidationError, match="format_version"):
        validate_restore_artifact_eligibility_shape(
            _eligible_artifact_shape(format_version="999")
        )


def test_restore_artifact_eligibility_rejects_path_traversal_entries() -> None:
    with pytest.raises(RestoreValidationError, match="Path traversal"):
        validate_restore_artifact_eligibility_shape(
            _eligible_artifact_shape(path="../compose/docker-compose.yml")
        )


def test_restore_artifact_eligibility_rejects_absolute_paths() -> None:
    with pytest.raises(RestoreValidationError, match="Absolute paths"):
        validate_restore_artifact_eligibility_shape(
            _eligible_artifact_shape(path="/etc/passwd")
        )
