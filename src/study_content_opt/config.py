"""全局配置模块。

作用：
    集中管理运行环境、日志、模型和分段预算相关配置。

调用场景：
    CLI 启动、图构建、模型初始化都会读取这里的配置对象。
"""

from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMOperationOverride(BaseModel):
    """单个操作的模型覆盖配置。

    作用：
        描述某个 `operation_name` 在运行时应使用的 provider、模型名与可选上游地址，
        作为按操作路由模型的最小配置单元。

    调用场景：
        `AppSettings.llm_operation_overrides` 从环境变量解析后，
        provider 层会读取该对象决定具体走哪种 LangChain 客户端。
    """

    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    credential_source: str | None = None
    use_responses_api: bool | None = None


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
    llm_operation_overrides: dict[str, LLMOperationOverride] = Field(default_factory=dict)
    llm_operation_route_chains: dict[str, list[LLMOperationOverride]] = Field(
        default_factory=dict
    )
    llm_operation_model_overrides: dict[str, str] = Field(default_factory=dict)
    llm_request_timeout_seconds: int = 600
    llm_max_retries: int = 0
    segmentation_semantic_retry_attempts: int = Field(default=5, ge=1)
    llm_max_parallel_calls: int = 4
    llm_cache_enabled: bool = True
    llm_cache_subdir: str = "llm_calls"
    llm_debug_recording_enabled: bool = True
    llm_debug_recording_subdir: str = "llm_debug"
    llm_cache_version: str = "v1"
    llm_cache_minify_prompt_whitespace: bool = False
    llm_cache_ignore_temperature_in_key: bool = False
    llm_cache_model_equivalence_groups: dict[str, list[str]] = Field(default_factory=dict)
    llm_cache_compatible_match_operations: dict[str, list[str]] = Field(default_factory=dict)
    llm_writing_style_prompt: str = ""
    viewer_text_polishing_enabled: bool = False
    viewer_text_polishing_prompt_version: str = "v1"
    viewer_text_polishing_min_length: int = Field(default=40, ge=1)
    viewer_text_polishing_cache_subdir: str = "viewer_text_polishing"
    viewer_text_polishing_style_prompt: str = ""
    viewer_text_polishing_api_key: str | None = None
    viewer_text_polishing_base_url: str | None = None
    llm_openai_use_responses_api: bool = True
    llm_openai_output_version: str | None = "responses/v1"
    llm_openai_use_previous_response_id: bool = False
    llm_openai_structured_output_strategy: str = "fallback"
    llm_openai_streaming_structured_fallback: bool = True

    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_fallback_api_key: str | None = None
    openai_fallback_base_url: str | None = None
    drawing_explanation_image_model: str = "gpt-image-2-packy"
    google_api_key: str | None = None
    google_base_url: str | None = None

    default_period_min_seconds: int = Field(default=5 * 60)
    default_period_target_seconds: int = Field(default=10 * 60)
    default_period_max_seconds: int = Field(default=20 * 60)
    default_chunk_target_seconds: int = Field(default=90)
    default_chunk_max_seconds: int = Field(default=3 * 60)
    period_metadata_estimated_units_per_second: float = 5.0
    allow_strategy_raw_transcript: bool = True
    allow_strategy_slide_images: bool = True

    model_config = SettingsConfigDict(
        env_prefix="SCO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
