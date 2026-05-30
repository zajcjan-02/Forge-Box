from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import tarfile

from forgebox_agent.backup.local import BACKUP_ARCHIVE_FORMAT_VERSION
from forgebox_agent.restore.base import RestoreExecutor
from forgebox_agent.restore.safety import (
    RESTORE_STATUS_FAILED,
    RESTORE_STATUS_SUCCEEDED,
    RESTORE_STATUS_VALIDATED,
)
from forgebox_agent.restore.types import (
    RestoreExecutionContext,
    RestoreRequest,
    RestoreResult,
    RestoreValidateRequest,
    RestoreValidateResult,
)
from forgebox_agent.runtime import RuntimeAdapter
from forgebox_agent.templates import get_template

ALLOWED_ARCHIVE_ROOTS = {"manifest.json", "deployment.json", "compose", "volumes"}


class LocalRestoreExecutor(RestoreExecutor):
    def __init__(
        self,
        *,
        backup_root: Path,
        runtime_dir: Path,
        runtime_adapter: RuntimeAdapter,
    ) -> None:
        self.backup_root = backup_root
        self.runtime_dir = runtime_dir
        self.runtime_adapter = runtime_adapter

    def validate_backup_for_restore(self, request: RestoreValidateRequest) -> RestoreValidateResult:
        return RestoreValidateResult(
            success=True,
            message="Restore validation request accepted. Stage 12C validates artifacts during restore execution.",
            status=RESTORE_STATUS_VALIDATED,
            restore_mode=request.restore_mode,
            backup_run_id=request.backup_run_id,
            new_deployment_name=request.new_deployment_name,
            target_agent_id=request.target_agent_id,
            eligible=True,
            details={
                "artifact_opened": False,
                "filesystem_touched": False,
                "docker_accessed": False,
            },
            log_messages=[
                f"Validated restore target for {request.new_deployment_name}.",
                "Artifact validation is deferred until restore execution context is available.",
            ],
        )

    def restore_as_new_deployment(self, request: RestoreRequest) -> RestoreResult:
        if not isinstance(request, RestoreExecutionContext):
            raise ValueError("Restore execution requires a restore context.")

        project_dir: Path | None = None
        try:
            artifact_path, artifact_size, checksum_verified = self._validate_artifact_path(request)
            archive_members, manifest_payload, deployment_payload = self._read_and_validate_archive(request, artifact_path)
            template_id = self._resolve_template_id(request, manifest_payload, deployment_payload)
            project_dir = self._prepare_project_directory(request.new_deployment_name)
            reference_dir = project_dir / "restore-reference"
            reference_dir.mkdir(parents=True, exist_ok=False)
            self._write_reference_file(reference_dir / "manifest.json", manifest_payload)
            self._write_reference_file(reference_dir / "deployment.json", deployment_payload)

            compose_reference_present = any(name.startswith("compose/") for name in archive_members)
            volume_entries = [name for name in archive_members if name.startswith("volumes/") and not name.endswith("/")]
            volume_restore_status = "skipped"
            volume_restore_message = (
                "Volume restore is not implemented in Stage 12C; only metadata and trusted template rendering were used."
                if volume_entries
                else "No restorable named volume payloads were present in the archive."
            )

            log_messages = [
                f"Validated restore artifact {artifact_path}.",
                f"Using trusted template {template_id} for restored deployment {request.new_deployment_name}.",
            ]
            if compose_reference_present:
                log_messages.append("Backed-up compose content was detected in the archive and was not executed.")
            if volume_entries:
                log_messages.append("Named volume payloads were detected but skipped in Stage 12C.")

            runtime_result = self.runtime_adapter.deploy_template(template_id, request.new_deployment_name)
            log_messages.extend(runtime_result.log_messages)
            cleanup_performed = False
            if not runtime_result.success:
                cleanup_performed = self._cleanup_project_directory(project_dir)
                if cleanup_performed:
                    log_messages.append("Cleaned up the staged restore runtime directory after the local restore failure.")
            working_directory = self._extract_runtime_string(
                runtime_result.details,
                "working_directory",
            )
            runtime_deployment_id = self._extract_runtime_string(
                runtime_result.details,
                "runtime_deployment_id",
            ) or runtime_result.project_name or request.new_deployment_name

            return RestoreResult(
                success=runtime_result.success,
                message=runtime_result.message,
                status=RESTORE_STATUS_SUCCEEDED if runtime_result.success else RESTORE_STATUS_FAILED,
                restore_mode=request.restore_mode,
                backup_run_id=request.backup_run_id,
                new_deployment_name=request.new_deployment_name,
                target_agent_id=request.target_agent_id,
                restored=runtime_result.success,
                runtime=runtime_result.runtime,
                target_deployment_status="running" if runtime_result.success else None,
                template_id=template_id,
                runtime_deployment_id=runtime_deployment_id,
                working_directory=working_directory,
                ports=self._extract_runtime_list(runtime_result.details, "ports"),
                services=runtime_result.services or [],
                named_volumes=[],
                volume_restore_status=volume_restore_status,
                volume_restore_message=volume_restore_message,
                details={
                    "artifact_path": str(artifact_path),
                    "artifact_size_bytes": artifact_size,
                    "checksum_verified": checksum_verified,
                    "reference_directory": str(reference_dir),
                    "archive_members": archive_members,
                    "compose_reference_present": compose_reference_present,
                    "volume_entries_detected": len(volume_entries),
                    "cleanup_performed": cleanup_performed,
                },
                log_messages=log_messages,
            )
        except Exception:
            if project_dir is not None:
                self._cleanup_project_directory(project_dir)
            raise

    def _validate_artifact_path(self, request: RestoreExecutionContext) -> tuple[Path, int, bool]:
        backup_root = self.backup_root.resolve(strict=False)
        artifact_path = Path(request.artifact_path).resolve(strict=False)
        try:
            artifact_path.relative_to(backup_root)
        except ValueError as exc:
            raise ValueError("Backup artifact escapes the configured backup root.") from exc

        if not artifact_path.exists() or not artifact_path.is_file():
            raise ValueError("Backup artifact file does not exist.")

        if artifact_path.name != request.artifact_name:
            raise ValueError("Backup artifact path does not match the expected artifact_name.")

        artifact_size = artifact_path.stat().st_size
        if request.size_bytes is not None and artifact_size != request.size_bytes:
            raise ValueError("Backup artifact size does not match the recorded size.")

        checksum_verified = False
        if request.checksum_sha256 is not None:
            checksum = self._sha256_for_file(artifact_path)
            if checksum != request.checksum_sha256:
                raise ValueError("Backup artifact checksum does not match the recorded checksum.")
            checksum_verified = True

        return artifact_path, artifact_size, checksum_verified

    def _read_and_validate_archive(
        self,
        request: RestoreExecutionContext,
        artifact_path: Path,
    ) -> tuple[list[str], dict[str, object], dict[str, object]]:
        try:
            with tarfile.open(artifact_path, mode="r:gz") as archive:
                archive_members = self._validated_archive_members(archive)
                manifest_payload = self._read_archive_json(archive, "manifest.json")
                deployment_payload = self._read_archive_json(archive, "deployment.json")
        except (OSError, tarfile.TarError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"Backup artifact could not be restored safely: {exc}") from exc

        format_version = str(manifest_payload.get("format_version", "")).strip()
        if format_version != BACKUP_ARCHIVE_FORMAT_VERSION:
            raise ValueError("Unsupported restore manifest format_version.")
        if str(manifest_payload.get("backup_run_id", "")).strip() != str(request.backup_run_id):
            raise ValueError("manifest backup_run_id does not match the active restore run.")
        if str(manifest_payload.get("deployment_id", "")).strip() != str(request.source_deployment_id):
            raise ValueError("manifest deployment_id does not match the source deployment.")
        if str(manifest_payload.get("deployment_name", "")).strip() != request.source_deployment_name:
            raise ValueError("manifest deployment_name does not match the source deployment.")

        scopes = manifest_payload.get("scopes")
        if not isinstance(scopes, list):
            raise ValueError("manifest scopes must be a JSON array.")

        deployment_id = str(deployment_payload.get("id", "")).strip()
        deployment_name = str(deployment_payload.get("name", "")).strip()
        if deployment_id != str(request.source_deployment_id):
            raise ValueError("deployment.json id does not match the source deployment.")
        if deployment_name != request.source_deployment_name:
            raise ValueError("deployment.json name does not match the source deployment.")

        return archive_members, manifest_payload, deployment_payload

    def _resolve_template_id(
        self,
        request: RestoreExecutionContext,
        manifest_payload: dict[str, object],
        deployment_payload: dict[str, object],
    ) -> str:
        template_id = str(manifest_payload.get("template_id", "")).strip()
        if not template_id:
            raise ValueError("manifest template_id is required for trusted restore.")
        if get_template(template_id) is None:
            raise ValueError("Unknown app template.")

        deployment_metadata = deployment_payload.get("metadata")
        if isinstance(deployment_metadata, dict):
            deployment_template_id = str(deployment_metadata.get("template_id", "")).strip()
            if deployment_template_id and deployment_template_id != template_id:
                raise ValueError("deployment.json template_id does not match manifest template_id.")

        source_template_id = request.source_deployment_metadata.get("template_id")
        if isinstance(source_template_id, str) and source_template_id.strip() and source_template_id.strip() != template_id:
            raise ValueError("Restore context template_id does not match manifest template_id.")

        return template_id

    def _prepare_project_directory(self, deployment_name: str) -> Path:
        runtime_root = self.runtime_dir.resolve(strict=False)
        project_dir = (runtime_root / "compose" / deployment_name).resolve(strict=False)
        try:
            project_dir.relative_to(runtime_root)
        except ValueError as exc:
            raise ValueError("Resolved runtime directory escapes the configured runtime root.") from exc

        if project_dir.exists():
            raise ValueError("Target runtime directory already exists; restore will not overwrite it.")

        project_dir.mkdir(parents=True, exist_ok=False)
        return project_dir

    def _cleanup_project_directory(self, project_dir: Path) -> bool:
        runtime_root = self.runtime_dir.resolve(strict=False)
        resolved_project_dir = project_dir.resolve(strict=False)
        try:
            resolved_project_dir.relative_to(runtime_root)
        except ValueError as exc:
            raise ValueError("Resolved runtime directory escapes the configured runtime root.") from exc

        if not resolved_project_dir.exists():
            return False
        shutil.rmtree(resolved_project_dir)
        return True

    @staticmethod
    def _normalize_archive_member_name(name: str) -> str:
        candidate = name.replace("\\", "/").strip()
        if not candidate:
            raise ValueError("Archive members must have a name.")
        if (
            candidate.startswith(("/", "\\"))
            or PurePosixPath(candidate).is_absolute()
            or PureWindowsPath(candidate).is_absolute()
        ):
            raise ValueError(f"Archive member '{name}' uses an absolute path.")
        parts = [part for part in PurePosixPath(candidate).parts if part not in {"", "."}]
        if not parts:
            raise ValueError(f"Archive member '{name}' is empty.")
        if any(part == ".." for part in parts):
            raise ValueError(f"Archive member '{name}' uses path traversal.")
        if parts[0] not in ALLOWED_ARCHIVE_ROOTS:
            raise ValueError(f"Archive member '{name}' is not allowed.")
        if parts[0] in {"manifest.json", "deployment.json"} and len(parts) != 1:
            raise ValueError(f"Archive member '{name}' is not allowed.")
        return "/".join(parts)

    @classmethod
    def _validated_archive_members(cls, archive: tarfile.TarFile) -> list[str]:
        normalized_members: list[str] = []
        for member in archive.getmembers():
            normalized_name = cls._normalize_archive_member_name(member.name)
            if member.issym() or member.islnk():
                raise ValueError(f"Archive member '{member.name}' uses a link type that is not allowed.")
            if member.isdev() or member.ischr() or member.isblk() or member.isfifo():
                raise ValueError(f"Archive member '{member.name}' uses a device type that is not allowed.")
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"Archive member '{member.name}' uses an unsupported type.")
            normalized_members.append(normalized_name)

        if "manifest.json" not in normalized_members or "deployment.json" not in normalized_members:
            raise ValueError("Archive is missing required manifest.json or deployment.json.")
        return sorted(set(normalized_members))

    @staticmethod
    def _read_archive_json(archive: tarfile.TarFile, member_name: str) -> dict[str, object]:
        extracted = archive.extractfile(member_name)
        if extracted is None:
            raise ValueError(f"{member_name} is missing from the archive.")
        payload = json.loads(extracted.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"{member_name} must contain a JSON object.")
        return payload

    @staticmethod
    def _write_reference_file(path: Path, payload: dict[str, object]) -> None:
        path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    @staticmethod
    def _extract_runtime_string(details: dict[str, object], key: str) -> str | None:
        value = details.get(key)
        if not isinstance(value, str):
            return None
        candidate = value.strip()
        return candidate or None

    @staticmethod
    def _extract_runtime_list(details: dict[str, object], key: str) -> list[dict[str, str]]:
        value = details.get(key)
        if not isinstance(value, list):
            return []
        normalized: list[dict[str, str]] = []
        for item in value:
            if isinstance(item, dict):
                normalized.append(
                    {
                        str(raw_key): str(raw_value).strip()
                        for raw_key, raw_value in item.items()
                        if isinstance(raw_key, str)
                    }
                )
        return normalized

    @staticmethod
    def _sha256_for_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
