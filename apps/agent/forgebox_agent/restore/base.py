from typing import Protocol

from forgebox_agent.restore.types import (
    RestoreRequest,
    RestoreResult,
    RestoreValidateRequest,
    RestoreValidateResult,
)


class RestoreExecutor(Protocol):
    def validate_backup_for_restore(self, request: RestoreValidateRequest) -> RestoreValidateResult: ...
    def restore_as_new_deployment(self, request: RestoreRequest) -> RestoreResult: ...
