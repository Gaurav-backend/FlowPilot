from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "FlowPilot"
    app_env: str = "development"

    database_url: str
    secret_key: SecretStr

    access_token_expire_minutes: int = Field(default=30, gt=0)
    test_database_url: str | None = None

    tracking_api_base_url: str = "https://api.easypost.com/v2"
    tracking_api_key: SecretStr | None = None

    easypost_webhook_secret: SecretStr | None = None

    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_enabled: bool = True

    celery_broker_url: str = "redis://127.0.0.1:6379/1"
    celery_result_backend: str = "redis://127.0.0.1:6379/2"

    inbound_rate_limit_max_requests: int = Field(
        default=5,
        ge=1,
    )

    inbound_rate_limit_window_seconds: float = Field(
        default=60.0,
        gt=0,
    )

    tracking_rate_limit_max_requests: int = Field(default=5, ge=1)
    tracking_rate_limit_window_seconds: float = Field(default=60.0, gt=0)

    rate_limit_enabled: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


# Mypy cannot infer that BaseSettings loads required values from the environment.
settings = Settings()  # type: ignore[call-arg]
