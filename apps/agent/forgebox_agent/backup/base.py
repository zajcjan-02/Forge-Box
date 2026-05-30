from typing import Protocol

from forgebox_agent.backup.types import (
    BackupArtifactResult,
    BackupExecutionContext,
    BackupRequest,
    BackupResult,
    BackupVerifyRequest,
    BackupVerifyResult,
)


class BackupExecutor(Protocol):
    def create_deployment_backup(self, request: BackupRequest) -> BackupResult: ...
    def verify_backup_artifact(self, request: BackupVerifyRequest) -> BackupVerifyResult: ...


class DeploymentBackupExecutor(Protocol):
    def create_deployment_backup(self, context: BackupExecutionContext) -> BackupArtifactResult: ...
    def verify_deployment_backup(self, context: BackupExecutionContext) -> BackupVerifyResult: ...
