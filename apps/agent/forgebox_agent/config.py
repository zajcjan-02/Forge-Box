from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    forgebox_api_url: str = "http://api:8000"
    forgebox_join_token: str
    forgebox_agent_name: str = "simulated-agent"
    forgebox_agent_version: str = "0.1.0"
    forgebox_heartbeat_interval_seconds: int = Field(default=15, ge=1)
    forgebox_metrics_interval_seconds: int = Field(default=15, ge=1)
    forgebox_health_interval_seconds: int = Field(default=30, ge=1)
    forgebox_job_poll_interval_seconds: int = Field(default=5, ge=1)
    forgebox_agent_disk_path: str = "/"
    forgebox_agent_identity_path: Path = Path("/var/lib/forgebox-agent/identity.json")
    forgebox_enable_docker_compose_runtime: bool = False
    forgebox_agent_runtime_dir: Path = Path("/var/lib/forgebox-agent/runtime")
    forgebox_backup_root: Path = Path("/var/lib/forgebox-agent/backups")
    forgebox_backup_compression: str = "gzip"
    forgebox_host_display_name: str | None = None
    forgebox_environment_type: str | None = None
    forgebox_host_info_refresh_on_startup: bool = True
