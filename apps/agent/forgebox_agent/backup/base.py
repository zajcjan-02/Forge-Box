from typing import Protocol

from forgebox_agent.backup.types import (
    BackupRequest,
    BackupResult,
    BackupVerifyRequest,
    BackupVerifyResult,
)


class BackupExecutor(Protocol):
    def create_deployment_backup(self, request: BackupRequest) -> BackupResult: ...
    def verify_backup_artifact(self, request: BackupVerifyRequest) -> BackupVerifyResult: ...
