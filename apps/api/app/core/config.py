from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ForgeBox API"
    app_stage: str = "stage16b"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    postgres_db: str = "forgebox"
    postgres_user: str = "forgebox"
    postgres_password: str = "forgebox"
    postgres_host: str = "db"
    postgres_port: int = 5432
    database_url: str | None = None
    forgebox_enable_dev_join_token: bool = False
    forgebox_dev_join_token: str | None = None
    forgebox_host_display_name: str | None = None
    forgebox_environment_type: str | None = None
    forgebox_agent_stale_after_seconds: int = 60
    forgebox_gateway_internal_url: str = "http://gateway:8080"
    forgebox_gateway_admin_url: str = "http://gateway:2019"
    forgebox_gateway_request_timeout_seconds: float = 3.0
    forgebox_auth_secret_key: str | None = None
    forgebox_secret_key: str | None = None
    forgebox_auth_token_expire_minutes: int = 720
    forgebox_bootstrap_admin_email: str | None = None
    forgebox_bootstrap_admin_password: str | None = None
    forgebox_bootstrap_admin_name: str | None = None

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url:
            return self.database_url

        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def forgebox_gateway_health_url(self) -> str:
        return f"{self.forgebox_gateway_internal_url.rstrip('/')}/health"


@lru_cache
def get_settings() -> Settings:
    return Settings()
