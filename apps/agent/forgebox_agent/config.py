from pathlib import Path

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
    forgebox_heartbeat_interval_seconds: int = 15
    forgebox_agent_identity_path: Path = Path("/var/lib/forgebox-agent/identity.json")
