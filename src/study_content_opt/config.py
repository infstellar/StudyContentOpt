from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    app_env: str = "dev"
    log_level: str = "INFO"
    output_dir: Path = Path("artifacts")
    log_json: bool = False
    log_to_file: bool = True

    llm_provider: str = "openai"
    llm_model: str | None = None
    vlm_model: str | None = None

    openai_api_key: str | None = None
    openai_base_url: str | None = None

    default_period_min_seconds: int = Field(default=5 * 60)
    default_period_target_seconds: int = Field(default=10 * 60)
    default_period_max_seconds: int = Field(default=20 * 60)
    default_chunk_target_seconds: int = Field(default=90)
    default_chunk_max_seconds: int = Field(default=3 * 60)

    model_config = SettingsConfigDict(
        env_prefix="SCO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
