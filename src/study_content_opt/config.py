"""全局配置模块。

作用：
    集中管理运行环境、日志、模型和分段预算相关配置。

调用场景：
    CLI 启动、图构建、模型初始化都会读取这里的配置对象。
"""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """应用配置对象。

    作用：
        从环境变量和 `.env` 文件中读取系统运行所需配置。

    调用场景：
        CLI 启动时实例化一次，然后传递给图构建、日志初始化和模型工厂。
    """

    app_env: str = "dev"
    log_level: str = "INFO"
    output_dir: Path = Path("artifacts")
    cache_dir: Path = Path(".cache")
    log_json: bool = False
    log_to_file: bool = True

    llm_provider: str = "openai"
    llm_model: str
    vlm_model: str | None = None
    llm_request_timeout_seconds: int = 600
    llm_max_retries: int = 0
    llm_max_parallel_calls: int = 4
    llm_cache_enabled: bool = True
    llm_cache_subdir: str = "llm_calls"
    llm_cache_version: str = "v1"
    llm_cache_minify_prompt_whitespace: bool = False
    llm_cache_ignore_temperature_in_key: bool = False
    llm_writing_style_prompt: str = ""

    openai_api_key: str | None = None
    openai_base_url: str | None = None

    default_period_min_seconds: int = Field(default=5 * 60)
    default_period_target_seconds: int = Field(default=10 * 60)
    default_period_max_seconds: int = Field(default=20 * 60)
    default_chunk_target_seconds: int = Field(default=90)
    default_chunk_max_seconds: int = Field(default=3 * 60)
    allow_strategy_raw_transcript: bool = True
    allow_strategy_slide_images: bool = True

    model_config = SettingsConfigDict(
        env_prefix="SCO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
