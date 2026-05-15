"""Phoenix tracing 初始化模块。

作用：
    为 CLI 主流程提供统一的 Phoenix 自动埋点入口，
    负责读取 `.env`、注册 OpenTelemetry exporter，并启用 OpenInference 自动 instrumentation。

调用场景：
    `study_content_opt.cli.run()` 在真正构图和执行之前调用本模块，
    让 LangChain / OpenAI 相关调用自动出现在本地 Phoenix 中。
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

from study_content_opt.config import AppSettings

_TRACING_INITIALIZED = False


def _normalize_phoenix_http_endpoint(endpoint: str | None) -> str | None:
    """把 Phoenix HTTP collector 地址规范成 OTLP traces 路径。

    作用：
        兼容 `.env` 中只填写基础 UI 地址的常见写法，
        避免 Phoenix SDK 在显式传入 endpoint 时把请求错误发到根路径 `/`。

    关键输入输出：
        输入为环境变量中的 collector endpoint；
        若为空则返回 `None`，否则返回带 `/v1/traces` 的 HTTP endpoint。

    调用场景：
        `setup_tracing()` 在调用 `phoenix.otel.register()` 前统一规范 endpoint。
    """

    if not endpoint:
        return None
    normalized = endpoint.rstrip("/")
    if normalized.endswith("/v1/traces"):
        return normalized
    return f"{normalized}/v1/traces"


def setup_tracing(settings: AppSettings) -> bool:
    """按配置初始化 Phoenix 自动埋点。

    作用：
        在当前 Python 进程内至多注册一次 Phoenix tracing，
        并启用官方推荐的 `auto_instrument=True` 自动埋点模式。

    关键输入输出：
        输入为全局配置对象；
        若本次真正完成注册则返回 `True`，否则返回 `False`。

    调用场景：
        CLI 在执行系统 A 主图前调用，确保后续 LangChain / OpenAI 调用被自动采集。
    """

    global _TRACING_INITIALIZED

    if not settings.phoenix_tracing_enabled or _TRACING_INITIALIZED:
        return False

    load_dotenv(override=False)

    try:
        from phoenix.otel import register
    except ImportError as error:
        raise RuntimeError(
            "Phoenix tracing 已启用，但缺少依赖。"
            "请执行 `uv sync --extra dev`，"
            "或安装 `arize-phoenix-otel` 与 OpenInference instrumentation 包。"
        ) from error

    collector_endpoint = _normalize_phoenix_http_endpoint(
        os.environ.get("PHOENIX_COLLECTOR_ENDPOINT")
    )
    register(
        project_name=settings.phoenix_project_name,
        auto_instrument=True,
        batch=False,
        endpoint=collector_endpoint,
        protocol="http/protobuf",
    )
    _TRACING_INITIALIZED = True
    return True
