from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from uuid import uuid4

from forgebox_agent.backup.base import DeploymentBackupExecutor
from forgebox_agent.backup.safety import (
    BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY,
    BACKUP_SCOPE_DEPLOYMENT_METADATA,
    BACKUP_SCOPE_DEPLOYMENT_NAMED_VOLUMES,
    BACKUP_STATUS_VERIFICATION_FAILED,
    BACKUP_STATUS_VERIFIED,
    safe_join_under_root,
    validate_docker_named_volume_name,
)
from forgebox_agent.backup.types import BackupArtifactResult, BackupExecutionContext, BackupVerifyResult

BACKUP_ARCHIVE_FORMAT_VERSION = "1"
BACKUP_VOLUME_EXPORT_IMAGE = "alpine:3.20"
BACKUP_COMMAND_TIMEOUT_SECONDS = 60
REQUIRED_BACKUP_ARCHIVE_MEMBERS = ("deployment.json", "manifest.json")


@dataclass
class BackupCommandResult:
    args: list[str]
    return_code: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    command_not_found: bool = False

    @property
    def succeeded(self) -> bool:
        return not self.timed_out and not self.command_not_found and self.return_code == 0


def run_backup_command(args: list[str], timeout_seconds: int) -> BackupCommandResult:
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return BackupCommandResult(
            args=list(args),
            return_code=None,
            stdout=(exc.stdout or "").strip() if isinstance(exc.stdout, str) else "",
            stderr=(exc.stderr or "").strip() if isinstance(exc.stderr, str) else "",
            timed_out=True,
        )
    except FileNotFoundError as exc:
        return BackupCommandResult(
            args=list(args),
            return_code=None,
            stdout="",
            stderr=str(exc),
            command_not_found=True,
        )

    return BackupCommandResult(
        args=list(args),
        return_code=completed.returncode,
        stdout=completed.stdout.strip(),
        stderr=completed.stderr.strip(),
    )


class LocalBackupExecutor(DeploymentBackupExecutor):
    def __init__(
        self,
        *,
        backup_root: Path,
        runtime_dir: Path,
        compression: str = "gzip",
        command_runner=run_backup_command,
        command_timeout_seconds: int = BACKUP_COMMAND_TIMEOUT_SECONDS,
    ) -> None:
        if compression != "gzip":
            raise ValueError("Only gzip backup compression is supported in Stage 11C.")

        self.backup_root = backup_root
        self.runtime_dir = runtime_dir
        self.compression = compression
        self.command_runner = command_runner
        self.command_timeout_seconds = command_timeout_seconds

    def create_deployment_backup(self, context: BackupExecutionContext) -> BackupArtifactResult:
        backup_root = self.backup_root.resolve(strict=False)
        backup_root.mkdir(parents=True, exist_ok=True)

        run_dir = safe_join_under_root(
            backup_root,
            context.deployment_name,
            str(context.backup_run_id),
        )
        run_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = safe_join_under_root(run_dir, context.artifact_name)

        log_messages = [
            f"Using backup root {backup_root}",
            f"Writing backup artifact to {artifact_path}",
        ]
        manifest = self._base_manifest(context)
        compose_directory = None
        if BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY in context.scopes:
            compose_directory = self._resolve_compose_directory(context.compose_directory)

        temp_dir = safe_join_under_root(run_dir, f"tmp-{uuid4().hex}")
        temp_dir.mkdir(parents=True, exist_ok=False)
        try:
            deployment_json_path = temp_dir / "deployment.json"
            manifest_path = temp_dir / "manifest.json"
            volumes_dir = temp_dir / "volumes"
            deployment_json_path.write_text(
                json.dumps(self._deployment_payload(context), indent=2, sort_keys=True),
                encoding="utf-8",
            )
            manifest["files"].append({"path": "deployment.json", "status": "included"})

            if BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY in context.scopes:
                if compose_directory is None:
                    manifest["files"].append(
                        {
                            "path": "compose",
                            "status": "skipped",
                            "reason": "compose_directory_missing",
                        }
                    )
                    manifest["warnings"].append("Compose directory was not available for this deployment.")
                    log_messages.append("Compose directory not available; skipping compose/ in backup artifact.")
                elif not compose_directory.exists() or not compose_directory.is_dir():
                    manifest["files"].append(
                        {
                            "path": "compose",
                            "status": "skipped",
                            "reason": "compose_directory_not_found",
                        }
                    )
                    manifest["warnings"].append("Compose directory was recorded but is not present on disk.")
                    log_messages.append(
                        f"Compose directory {compose_directory} not found locally; skipping compose/ in backup artifact."
                    )
                else:
                    manifest["files"].append(
                        {
                            "path": "compose",
                            "status": "included",
                        }
                    )
                    log_messages.append(f"Including compose directory {compose_directory}.")

            if BACKUP_SCOPE_DEPLOYMENT_NAMED_VOLUMES in context.scopes:
                if not context.named_volumes:
                    manifest["volumes"].append(
                        {
                            "status": "skipped",
                            "reason": "no_trusted_named_volumes_in_context",
                        }
                    )
                    manifest["warnings"].append("No trusted named volumes were recorded for this deployment.")
                    log_messages.append("No trusted named volumes were provided in context; skipping volumes/.")
                else:
                    volumes_dir.mkdir(parents=True, exist_ok=True)
                    for volume in context.named_volumes:
                        volume_name = validate_docker_named_volume_name(volume.name)
                        volume_artifact_name = f"{volume_name}.tar.gz"
                        volume_artifact_path = safe_join_under_root(volumes_dir, volume_artifact_name)
                        command = [
                            "docker",
                            "run",
                            "--rm",
                            "-v",
                            f"{volume_name}:/data:ro",
                            "-v",
                            f"{volumes_dir.resolve()}:/backup",
                            BACKUP_VOLUME_EXPORT_IMAGE,
                            "tar",
                            "-czf",
                            f"/backup/{volume_artifact_name}",
                            "-C",
                            "/data",
                            ".",
                        ]
                        command_result = self.command_runner(command, self.command_timeout_seconds)
                        log_messages.append(f"Exporting Docker named volume {volume_name}.")
                        if command_result.stdout:
                            log_messages.append(f"stdout: {command_result.stdout}")
                        if command_result.stderr:
                            log_messages.append(f"stderr: {command_result.stderr}")
                        if not command_result.succeeded:
                            raise RuntimeError(self._format_volume_command_failure(volume_name, command_result))
                        if not volume_artifact_path.exists():
                            raise RuntimeError(
                                f"Docker named volume backup did not create the expected artifact for {volume_name}."
                            )
                        manifest["volumes"].append(
                            {
                                "name": volume_name,
                                "status": "included",
                                "path": f"volumes/{volume_artifact_name}",
                            }
                        )

            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")

            with tarfile.open(artifact_path, mode="w:gz") as archive:
                archive.add(deployment_json_path, arcname="deployment.json")
                archive.add(manifest_path, arcname="manifest.json")
                if compose_directory is not None and compose_directory.exists() and compose_directory.is_dir():
                    archive.add(compose_directory, arcname="compose")
                if volumes_dir.exists():
                    for volume_artifact in sorted(volumes_dir.iterdir()):
                        archive.add(volume_artifact, arcname=f"volumes/{volume_artifact.name}")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

        checksum_sha256 = self._sha256_for_file(artifact_path)
        size_bytes = artifact_path.stat().st_size
        log_messages.append(f"Backup archive created at {artifact_path}.")

        return BackupArtifactResult(
            message="Backup archive created.",
            artifact_name=context.artifact_name,
            artifact_path=str(artifact_path),
            size_bytes=size_bytes,
            checksum_sha256=checksum_sha256,
            log_messages=log_messages,
        )

    def verify_deployment_backup(self, context: BackupExecutionContext) -> BackupVerifyResult:
        backup_root = self.backup_root.resolve(strict=False)
        expected_artifact_path = safe_join_under_root(
            backup_root,
            context.deployment_name,
            str(context.backup_run_id),
            context.artifact_name,
        )
        artifact_path_value = context.artifact_path
        checksum_sha256 = context.checksum_sha256

        if artifact_path_value is None:
            return self._verification_failure(
                context,
                "Backup context did not include artifact_path.",
                [f"Verification aborted for {context.artifact_name}: missing artifact_path in context."],
            )
        if checksum_sha256 is None:
            return self._verification_failure(
                context,
                "Backup context did not include checksum_sha256.",
                [f"Verification aborted for {context.artifact_name}: missing checksum in context."],
            )

        artifact_path = Path(artifact_path_value).resolve(strict=False)
        log_messages = [
            f"Using backup root {backup_root}",
            f"Verifying backup artifact at {artifact_path}",
        ]

        try:
            artifact_path.relative_to(backup_root)
        except ValueError:
            return self._verification_failure(
                context,
                "Backup artifact escapes the configured backup root.",
                [*log_messages, "Artifact path is outside the configured backup root."],
            )

        if artifact_path != expected_artifact_path:
            return self._verification_failure(
                context,
                "Backup artifact path does not match the expected ForgeBox backup location.",
                [
                    *log_messages,
                    f"Expected artifact path {expected_artifact_path}, received {artifact_path}.",
                ],
            )

        if not artifact_path.exists() or not artifact_path.is_file():
            return self._verification_failure(
                context,
                "Backup artifact file does not exist.",
                [*log_messages, "Artifact file was not present on disk."],
            )

        actual_size_bytes = artifact_path.stat().st_size
        if context.size_bytes is not None and actual_size_bytes != context.size_bytes:
            return self._verification_failure(
                context,
                "Backup artifact size does not match the recorded size.",
                [
                    *log_messages,
                    f"Expected size {context.size_bytes} bytes, found {actual_size_bytes} bytes.",
                ],
            )

        actual_checksum_sha256 = self._sha256_for_file(artifact_path)
        if actual_checksum_sha256 != checksum_sha256:
            return self._verification_failure(
                context,
                "Backup artifact checksum does not match the recorded checksum.",
                [
                    *log_messages,
                    f"Expected checksum {checksum_sha256}, computed {actual_checksum_sha256}.",
                ],
            )

        try:
            with tarfile.open(artifact_path, mode="r:gz") as archive:
                archive_members = sorted(set(archive.getnames()))
                missing_members = [
                    member for member in REQUIRED_BACKUP_ARCHIVE_MEMBERS if member not in archive_members
                ]
                if missing_members:
                    return self._verification_failure(
                        context,
                        f"Backup artifact is missing required archive members: {', '.join(missing_members)}.",
                        [
                            *log_messages,
                            f"Archive members present: {', '.join(archive_members)}.",
                        ],
                    )

                manifest_payload = self._read_archive_json(archive, "manifest.json")
                deployment_payload = self._read_archive_json(archive, "deployment.json")
        except (tarfile.TarError, OSError, ValueError, json.JSONDecodeError) as exc:
            return self._verification_failure(
                context,
                f"Backup artifact could not be verified: {exc}",
                [*log_messages, f"Archive read failed: {exc}"],
            )

        try:
            self._validate_manifest_payload(context, manifest_payload)
            self._validate_deployment_payload(context, deployment_payload)
        except ValueError as exc:
            return self._verification_failure(
                context,
                f"Backup artifact manifest validation failed: {exc}",
                [*log_messages, f"Manifest validation failed: {exc}"],
            )

        log_messages.append("Verified required archive members, manifest.json, and deployment.json.")
        return BackupVerifyResult(
            success=True,
            message="Backup artifact verified.",
            status=BACKUP_STATUS_VERIFIED,
            target_type=context.target_type,
            scopes=context.scopes,
            artifact_name=context.artifact_name,
            verified=True,
            details={
                "artifact_path": str(artifact_path),
                "size_bytes": actual_size_bytes,
                "checksum_sha256": actual_checksum_sha256,
                "required_members": list(REQUIRED_BACKUP_ARCHIVE_MEMBERS),
                "archive_members": archive_members,
                "manifest_format_version": str(manifest_payload.get("format_version", "")),
            },
            log_messages=log_messages,
        )

    def _resolve_compose_directory(self, compose_directory: str | None) -> Path | None:
        if compose_directory is None:
            return None

        candidate = Path(compose_directory).resolve(strict=False)
        runtime_root = self.runtime_dir.resolve(strict=False)
        try:
            candidate.relative_to(runtime_root)
        except ValueError as exc:
            raise ValueError("Compose directory escapes the configured agent runtime directory.") from exc
        return candidate

    @staticmethod
    def _verification_failure(
        context: BackupExecutionContext,
        message: str,
        log_messages: list[str],
    ) -> BackupVerifyResult:
        return BackupVerifyResult(
            success=False,
            message=message,
            status=BACKUP_STATUS_VERIFICATION_FAILED,
            target_type=context.target_type,
            scopes=context.scopes,
            artifact_name=context.artifact_name,
            verified=False,
            log_messages=log_messages,
        )

    @staticmethod
    def _base_manifest(context: BackupExecutionContext) -> dict[str, object]:
        template_id = context.deployment_metadata.get("template_id")
        if not isinstance(template_id, str):
            template_id = ""
        return {
            "format_version": BACKUP_ARCHIVE_FORMAT_VERSION,
            "backup_run_id": str(context.backup_run_id),
            "policy_id": str(context.policy_id),
            "deployment_id": str(context.deployment_id),
            "deployment_name": context.deployment_name,
            "template_id": template_id,
            "target_type": context.target_type,
            "compression": "gzip",
            "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "runtime": context.runtime,
            "runtime_deployment_id": context.runtime_deployment_id,
            "scopes": list(context.scopes),
            "files": [],
            "volumes": [],
            "warnings": [],
        }

    @staticmethod
    def _deployment_payload(context: BackupExecutionContext) -> dict[str, object]:
        payload = {
            "id": str(context.deployment_id),
            "name": context.deployment_name,
            "runtime": context.runtime,
            "runtime_deployment_id": context.runtime_deployment_id,
        }
        if BACKUP_SCOPE_DEPLOYMENT_METADATA in context.scopes:
            payload["metadata"] = context.deployment_metadata
        return payload

    @staticmethod
    def _sha256_for_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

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
    def _validate_manifest_payload(
        context: BackupExecutionContext,
        manifest_payload: dict[str, object],
    ) -> None:
        if str(manifest_payload.get("format_version", "")).strip() != BACKUP_ARCHIVE_FORMAT_VERSION:
            raise ValueError("manifest format_version is invalid.")
        if str(manifest_payload.get("backup_run_id", "")).strip() != str(context.backup_run_id):
            raise ValueError("manifest backup_run_id does not match the active backup run.")
        if str(manifest_payload.get("policy_id", "")).strip() != str(context.policy_id):
            raise ValueError("manifest policy_id does not match the active policy.")
        if str(manifest_payload.get("deployment_id", "")).strip() != str(context.deployment_id):
            raise ValueError("manifest deployment_id does not match the active deployment.")
        if str(manifest_payload.get("deployment_name", "")).strip() != context.deployment_name:
            raise ValueError("manifest deployment_name does not match the active deployment.")
        if str(manifest_payload.get("target_type", "")).strip() != context.target_type:
            raise ValueError("manifest target_type does not match the active deployment.")

        manifest_scopes = manifest_payload.get("scopes")
        if not isinstance(manifest_scopes, list):
            raise ValueError("manifest scopes must be a JSON array.")
        if sorted(str(scope).strip() for scope in manifest_scopes) != sorted(context.scopes):
            raise ValueError("manifest scopes do not match the active backup policy.")

    @staticmethod
    def _validate_deployment_payload(
        context: BackupExecutionContext,
        deployment_payload: dict[str, object],
    ) -> None:
        if str(deployment_payload.get("id", "")).strip() != str(context.deployment_id):
            raise ValueError("deployment.json id does not match the active deployment.")
        if str(deployment_payload.get("name", "")).strip() != context.deployment_name:
            raise ValueError("deployment.json name does not match the active deployment.")

    def _format_volume_command_failure(
        self,
        volume_name: str,
        result: BackupCommandResult,
    ) -> str:
        if result.timed_out:
            return f"Docker named volume backup timed out for {volume_name}."
        if result.command_not_found:
            return f"Docker CLI is not available for named volume backup {volume_name}."
        detail = result.stderr or result.stdout or "Command failed."
        return f"Docker named volume backup failed for {volume_name}: {detail}"
