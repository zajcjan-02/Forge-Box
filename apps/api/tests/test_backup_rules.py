from pathlib import Path
import shutil
from uuid import uuid4

import pytest

from app.services.backup_constants import (
    BACKUP_JOB_TYPES,
    BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
)
from app.services.backup_exceptions import BackupValidationError
from app.services.backup_rules import (
    is_safe_relative_name,
    safe_join_under_root,
    validate_backup_artifact_name,
    validate_backup_scopes,
    validate_backup_target_type,
    validate_no_path_traversal,
)
from app.services.job_constants import ALLOWED_JOB_TYPES
from app.services.job_exceptions import JobValidationError
from app.services.job_rules import validate_job_payload


def _make_test_dir(name: str) -> Path:
    test_dir = Path.cwd() / ".test-artifacts" / f"{name}-{uuid4()}"
    test_dir.mkdir(parents=True, exist_ok=False)
    return test_dir


def test_allowed_backup_scopes_are_accepted() -> None:
    assert validate_backup_scopes(
        [
            "deployment_metadata",
            "deployment_compose_directory",
            "deployment_named_volumes",
        ]
    ) == [
        "deployment_metadata",
        "deployment_compose_directory",
        "deployment_named_volumes",
    ]


@pytest.mark.parametrize(
    "scope",
    [
        "host_path",
        "arbitrary_directory",
        "raw_docker_socket",
        "all_docker_volumes",
        "all_containers",
        "system_backup",
    ],
)
def test_forbidden_backup_scopes_are_rejected(scope: str) -> None:
    with pytest.raises(BackupValidationError, match=scope):
        validate_backup_scopes([scope])


def test_backup_target_types_accept_only_local_agent_filesystem() -> None:
    assert validate_backup_target_type("local_agent_filesystem") == BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM

    with pytest.raises(BackupValidationError, match="reserved"):
        validate_backup_target_type("s3")

    with pytest.raises(BackupValidationError, match="reserved"):
        validate_backup_target_type("minio")

    with pytest.raises(BackupValidationError, match="Unsupported"):
        validate_backup_target_type("usb")


def test_backup_path_helpers_reject_unsafe_paths() -> None:
    assert is_safe_relative_name("backup-20260523.tar") is True
    assert is_safe_relative_name("../backup.tar") is False
    assert validate_backup_artifact_name("backup-20260523.tar") == "backup-20260523.tar"

    with pytest.raises(BackupValidationError, match="Path traversal"):
        validate_no_path_traversal("../backup.tar")

    with pytest.raises(BackupValidationError, match="Absolute paths"):
        validate_no_path_traversal("/etc")

    with pytest.raises(BackupValidationError, match="Absolute paths"):
        validate_backup_artifact_name("C:\\backups\\demo.tar")


def test_safe_join_under_root_preserves_backup_root() -> None:
    test_dir = _make_test_dir("backup-root")

    try:
        root = test_dir / "backups"
        expected = root.resolve(strict=False) / "whoami-demo" / "backup-20260523.tar"

        resolved = safe_join_under_root(root, "whoami-demo", "backup-20260523.tar")

        assert resolved == expected

        with pytest.raises(BackupValidationError, match="Path traversal"):
            safe_join_under_root(root, "..")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_backup_job_types_are_centrally_allowlisted() -> None:
    assert BACKUP_JOB_TYPES == {
        JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
        JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
    }
    assert JOB_TYPE_BACKUP_DEPLOYMENT_CREATE in ALLOWED_JOB_TYPES
    assert JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY in ALLOWED_JOB_TYPES


def test_generic_backup_job_payload_rejects_dangerous_keys() -> None:
    with pytest.raises(JobValidationError, match="host_path"):
        validate_job_payload(
            "backup.deployment.create",
            {
                "deployment_id": "deployment-id",
                "deployment_name": "whoami-demo",
                "target_type": "local_agent_filesystem",
                "scopes": ["deployment_metadata"],
                "artifact_name": "backup-20260523.tar",
                "host_path": "/etc",
            },
        )
