"""全局配置模块。

作用：
    集中管理运行环境、日志、模型和分段预算相关配置。

调用场景：
    CLI 启动、图构建、模型初始化都会读取这里的配置对象。
"""

import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict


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


class LLMWritingStylePrompts(BaseModel):
    """LLM 文风提示配置。

    作用：
        表达默认、provider、精确模型和 operation 级文风提示，保留“字段缺失”
        与“字段存在但为空字符串”的差异。

    核心字段含义：
        `default` 为全局默认文风；`providers` 按 provider 精确匹配；
        `models` 使用 `provider:model` 精确键；`operations` 为可选 operation 覆盖层。

    调用场景：
        配置初始化阶段从 YAML 文件读取，prompt 构造前由文风 resolver 消费。
    """

    version: int = 1
    default: str | None = None
    providers: dict[str, str] = Field(default_factory=dict)
    models: dict[str, str] = Field(default_factory=dict)
    operations: dict[str, dict[str, str]] = Field(default_factory=dict)

    model_config = ConfigDict(extra="forbid")


_ROUTE_CHAINS_ADAPTER = TypeAdapter(dict[str, list[LLMOperationOverride]])
_WRITING_STYLE_PROMPTS_ADAPTER = TypeAdapter(LLMWritingStylePrompts)


def _parse_llm_operation_route_chains_file(path: Path) -> dict[str, list[LLMOperationOverride]]:
    """解析 operation 路由链配置文件。

    作用：
        从 YAML 或 JSON 文件读取 operation 到候选模型路由链的映射，
        并复用 `LLMOperationOverride` 的字段校验。

    关键输入输出：
        输入为配置文件路径；
        输出为 `dict[str, list[LLMOperationOverride]]`。

    调用场景：
        `AppSettings.settings_customise_sources()` 在环境变量未显式配置路由链时调用。
    """

    if not path.exists():
        raise ValueError(f"LLM operation 路由链配置文件不存在：{path}")
    if not path.is_file():
        raise ValueError(f"LLM operation 路由链配置路径不是文件：{path}")

    raw_text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix not in {".yaml", ".yml", ".json"}:
        raise ValueError(
            "LLM operation 路由链配置文件扩展名不受支持："
            f"{path}；仅支持 .yaml、.yml 或 .json"
        )

    try:
        if suffix in {".yaml", ".yml"}:
            payload = yaml.safe_load(raw_text) or {}
        else:
            payload = json.loads(raw_text)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"解析 LLM operation 路由链配置文件失败：{path}；{exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError(f"LLM operation 路由链配置结构无效：{path}；顶层必须是对象")

    try:
        return _ROUTE_CHAINS_ADAPTER.validate_python(payload)
    except ValidationError as exc:
        raise ValueError(f"LLM operation 路由链配置结构无效：{path}；{exc}") from exc


def _parse_llm_writing_style_prompts_file(path: Path) -> LLMWritingStylePrompts:
    """解析 LLM 文风提示配置文件。

    作用：
        从 YAML 文件读取文风提示配置，并复用 `LLMWritingStylePrompts` 做结构校验。

    关键输入输出：
        输入为配置文件路径；
        输出为可供 resolver 消费的 `LLMWritingStylePrompts` 对象。

    调用场景：
        `AppSettings.settings_customise_sources()` 在检测到文风配置文件路径时调用。
    """

    if not path.exists():
        raise ValueError(f"LLM 文风提示配置文件不存在：{path}")
    if not path.is_file():
        raise ValueError(f"LLM 文风提示配置路径不是文件：{path}")

    suffix = path.suffix.lower()
    if suffix not in {".yaml", ".yml"}:
        raise ValueError(
            f"LLM 文风提示配置文件扩展名不受支持：{path}；仅支持 .yaml 或 .yml"
        )

    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"解析 LLM 文风提示配置文件失败：{path}；{exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError(f"LLM 文风提示配置结构无效：{path}；顶层必须是对象")

    try:
        return _WRITING_STYLE_PROMPTS_ADAPTER.validate_python(payload)
    except ValidationError as exc:
        raise ValueError(f"LLM 文风提示配置结构无效：{path}；{exc}") from exc


def _first_configured_route_chains_file(
    *sources: dict[str, Any],
) -> Path | None:
    """按配置优先级取第一个路由链文件路径。

    作用：
        从初始化参数、真实环境变量和 `.env` 解析结果中寻找
        `llm_operation_route_chains_file`。

    调用场景：
        自定义 pydantic-settings source 需要决定是否加载外部路由链文件时使用。
    """

    for source in sources:
        value = source.get("llm_operation_route_chains_file")
        if value:
            return Path(value)
    return None


def _first_configured_writing_style_prompts_file(
    *sources: dict[str, Any],
) -> Path | None:
    """按配置优先级取第一个文风提示文件路径。

    作用：
        从初始化参数、真实环境变量和 `.env` 解析结果中寻找
        `llm_writing_style_prompts_file`。

    调用场景：
        自定义 pydantic-settings source 需要决定是否加载外部文风文件时使用。
    """

    for source in sources:
        value = source.get("llm_writing_style_prompts_file")
        if value:
            return Path(value)
    return None


def _has_explicit_route_chains(*sources: dict[str, Any]) -> bool:
    """判断高优先级配置源是否显式提供了路由链。

    作用：
        区分“没有配置路由链”和“显式配置为空对象 `{}`”，确保环境变量
        或初始化参数可以整体覆盖文件配置。

    调用场景：
        自定义文件配置 source 需要决定是否跳过文件加载时使用。
    """

    return any("llm_operation_route_chains" in source for source in sources)


def _has_explicit_writing_style_prompts(*sources: dict[str, Any]) -> bool:
    """判断高优先级配置源是否显式提供了文风提示结构。

    作用：
        区分“没有配置文风提示结构”和“显式传入空配置”，确保初始化参数
        或环境变量可以整体覆盖文件配置。

    调用场景：
        自定义文件配置 source 需要决定是否跳过文风文件加载时使用。
    """

    return any("llm_writing_style_prompts" in source for source in sources)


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
    user_data_dir: Path = Path("user_data")
    course_materials_api_base_url: str = "http://localhost:61225"
    course_materials_connect_timeout_seconds: float = Field(default=5.0, gt=0)
    course_materials_read_timeout_seconds: float = Field(default=120.0, gt=0)
    course_materials_file_retry_count: int = Field(default=2, ge=0)
    course_materials_allowed_origins: list[str] = Field(default_factory=list)
    log_json: bool = False
    log_to_file: bool = True

    llm_provider: str = "openai"
    llm_model: str
    vlm_model: str | None = None
    llm_operation_overrides: dict[str, LLMOperationOverride] = Field(default_factory=dict)
    llm_operation_route_chains_file: Path | None = None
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
    llm_writing_style_prompts_file: Path | None = None
    llm_writing_style_prompts: LLMWritingStylePrompts | None = None
    viewer_text_polishing_enabled: bool = False
    viewer_text_polishing_prompt_version: str = "v1"
    viewer_text_polishing_min_length: int = Field(default=40, ge=1)
    viewer_text_polishing_cache_subdir: str = "viewer_text_polishing"
    viewer_text_polishing_style_prompt: str = ""
    viewer_text_polishing_api_key: str | None = None
    viewer_text_polishing_base_url: str | None = None
    dev_user_header_enabled: bool = False
    public_asset_base_url: str | None = None
    llm_openai_use_responses_api: bool = True
    llm_openai_output_version: str | None = "responses/v1"
    llm_openai_use_previous_response_id: bool = False
    llm_openai_structured_output_strategy: str = "fallback"
    llm_openai_streaming_structured_fallback: bool = True
    # None 表示按标准 LANGFUSE_* 凭据自动探测是否启用；False 则强制关闭 tracing。
    langfuse_tracing_enabled: bool | None = None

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

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """插入 LLM 路由链文件配置源。

        作用：
            在初始化参数、真实环境变量和 `.env` 之后加载外部路由链文件，
            从而让显式 `SCO_LLM_OPERATION_ROUTE_CHAINS` 可以整体覆盖文件。

        关键输入输出：
            输入为 pydantic-settings 默认配置源；
            输出为带有自定义文件 source 的配置源顺序。

        调用场景：
            `AppSettings` 构造时由 pydantic-settings 自动调用。
        """

        def structured_file_settings() -> dict[str, Any]:
            """从结构化文件读取路由链和文风提示配置。"""

            init_data = init_settings()
            env_data = env_settings()
            dotenv_data = dotenv_settings()
            high_priority_sources = (init_data, env_data, dotenv_data)

            file_settings: dict[str, Any] = {}

            if not _has_explicit_route_chains(*high_priority_sources):
                route_chains_file = _first_configured_route_chains_file(*high_priority_sources)
                if route_chains_file is not None:
                    file_settings["llm_operation_route_chains"] = (
                        _parse_llm_operation_route_chains_file(route_chains_file)
                    )

            if not _has_explicit_writing_style_prompts(*high_priority_sources):
                writing_style_prompts_file = _first_configured_writing_style_prompts_file(
                    *high_priority_sources
                )
                if writing_style_prompts_file is not None:
                    file_settings["llm_writing_style_prompts"] = (
                        _parse_llm_writing_style_prompts_file(writing_style_prompts_file)
                    )

            return file_settings

        return (
            init_settings,
            env_settings,
            dotenv_settings,
            structured_file_settings,
            file_secret_settings,
        )
