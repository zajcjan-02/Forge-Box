from forgebox_agent.restore.base import RestoreExecutor
from forgebox_agent.restore.safety import (
    RESTORE_STATUS_PENDING,
    RESTORE_STATUS_VALIDATED,
)
from forgebox_agent.restore.types import (
    RestoreRequest,
    RestoreResult,
    RestoreValidateRequest,
    RestoreValidateResult,
)

FAKE_RESTORE_VALIDATE_MESSAGE = (
    "Restore validation request accepted. Stage 12A does not open artifacts or restore data."
)
FAKE_RESTORE_CREATE_MESSAGE = (
    "Restore request accepted. Stage 12A does not create files, volumes, or deployments."
)


class FakeRestoreExecutor(RestoreExecutor):
    def validate_backup_for_restore(self, request: RestoreValidateRequest) -> RestoreValidateResult:
        return RestoreValidateResult(
            success=True,
            message=FAKE_RESTORE_VALIDATE_MESSAGE,
            status=RESTORE_STATUS_VALIDATED,
            restore_mode=request.restore_mode,
            backup_run_id=request.backup_run_id,
            new_deployment_name=request.new_deployment_name,
            target_agent_id=request.target_agent_id,
            eligible=True,
            details={
                "contract_only": True,
                "artifact_opened": False,
                "filesystem_touched": False,
                "docker_accessed": False,
            },
            log_messages=[
                f"Validated restore target for {request.new_deployment_name}.",
                "Stage 12A fake validation did not open the backup artifact.",
            ],
        )

    def restore_as_new_deployment(self, request: RestoreRequest) -> RestoreResult:
        return RestoreResult(
            success=True,
            message=FAKE_RESTORE_CREATE_MESSAGE,
            status=RESTORE_STATUS_PENDING,
            restore_mode=request.restore_mode,
            backup_run_id=request.backup_run_id,
            new_deployment_name=request.new_deployment_name,
            target_agent_id=request.target_agent_id,
            restored=False,
            details={
                "contract_only": True,
                "filesystem_touched": False,
                "docker_accessed": False,
                "deployment_created": False,
                "volumes_created": False,
            },
            log_messages=[
                f"Validated restore request for {request.new_deployment_name}.",
                "Stage 12A fake restore did not create a restored deployment.",
            ],
        )
