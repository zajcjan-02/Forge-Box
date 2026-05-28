from forgebox_agent.backup.base import BackupExecutor
from forgebox_agent.backup.safety import BACKUP_STATUS_PENDING, BACKUP_STATUS_VERIFYING
from forgebox_agent.backup.types import (
    BackupRequest,
    BackupResult,
    BackupVerifyRequest,
    BackupVerifyResult,
)

FAKE_BACKUP_CREATE_MESSAGE = "Backup request validated. Stage 11A does not copy data or create archives."
FAKE_BACKUP_VERIFY_MESSAGE = "Backup verification request validated. Stage 11A does not open backup artifacts."


class FakeBackupExecutor(BackupExecutor):
    def create_deployment_backup(self, request: BackupRequest) -> BackupResult:
        return BackupResult(
            success=True,
            message=FAKE_BACKUP_CREATE_MESSAGE,
            status=BACKUP_STATUS_PENDING,
            target_type=request.target_type,
            scopes=request.scopes,
            artifact_name=request.artifact_name,
            details={
                "contract_only": True,
                "archive_created": False,
                "docker_accessed": False,
                "deployment_id": request.deployment_id,
                "deployment_name": request.deployment_name,
            },
            log_messages=[
                f"Validated backup request for {request.deployment_name}.",
                "Stage 11A fake executor did not create an archive.",
            ],
        )

    def verify_backup_artifact(self, request: BackupVerifyRequest) -> BackupVerifyResult:
        return BackupVerifyResult(
            success=True,
            message=FAKE_BACKUP_VERIFY_MESSAGE,
            status=BACKUP_STATUS_VERIFYING,
            target_type=request.target_type,
            scopes=request.scopes,
            artifact_name=request.artifact_name,
            verified=False,
            details={
                "contract_only": True,
                "artifact_opened": False,
                "docker_accessed": False,
                "deployment_id": request.deployment_id,
                "deployment_name": request.deployment_name,
            },
            log_messages=[
                f"Validated backup verification request for {request.artifact_name}.",
                "Stage 11A fake executor did not open the artifact.",
            ],
        )
