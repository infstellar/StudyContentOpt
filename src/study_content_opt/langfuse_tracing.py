"""Langfuse tracing 接入模块。

作用：
    封装 Langfuse SDK 的延迟初始化、LangChain/LangGraph callback config 构造
    和短生命周期 CLI 的刷新逻辑。

调用场景：
    CLI 在执行系统 A 主图前调用 `build_langfuse_invoke_config()`，
    在主图成功或失败结束后调用 `flush_langfuse_traces()`。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dotenv import load_dotenv

from study_content_opt.config import AppSettings

LANGFUSE_PUBLIC_KEY_ENV = "LANGFUSE_PUBLIC_KEY"
LANGFUSE_SECRET_KEY_ENV = "LANGFUSE_SECRET_KEY"
LANGFUSE_HOST_ENV = "LANGFUSE_HOST"
LANGFUSE_BASE_URL_ENV = "LANGFUSE_BASE_URL"
_DOTENV_LOADED = False


def _ensure_dotenv_loaded() -> None:
    """把本地 `.env` 中的标准 Langfuse 变量加载到进程环境。

    作用：
        `AppSettings` 只关心 `SCO_` 前缀字段，不会自动把 `LANGFUSE_*`
        写入 `os.environ`；Langfuse SDK 则会从标准环境变量读取凭据。

    调用场景：
        检查凭据或初始化 Langfuse SDK 前调用。
    """

    global _DOTENV_LOADED
    if _DOTENV_LOADED:
        return
    load_dotenv(override=False)
    _DOTENV_LOADED = True
    _ensure_langfuse_host_bypasses_proxy()


def _ensure_langfuse_host_bypasses_proxy() -> None:
    """把 Langfuse 本地地址加入代理绕过列表。

    作用：
        开发机常配置 HTTP(S) 代理；如果 Langfuse 运行在 localhost 或内网地址，
        SDK 请求不应绕到外部代理，否则可能出现超时或 502。

    调用场景：
        `.env` 加载完成后，根据 `LANGFUSE_HOST`/`LANGFUSE_BASE_URL` 自动补充。
    """

    raw_url = os.getenv(LANGFUSE_BASE_URL_ENV) or os.getenv(LANGFUSE_HOST_ENV)
    if not raw_url:
        return
    hostname = urlparse(raw_url).hostname
    if not hostname:
        return
    if not (
        hostname in {"localhost", "127.0.0.1"}
        or hostname.startswith("10.")
        or hostname.startswith("192.168.")
        or hostname.startswith("172.")
    ):
        return

    for key in ("NO_PROXY", "no_proxy"):
        existing = os.getenv(key, "")
        entries = [item.strip() for item in existing.split(",") if item.strip()]
        if hostname not in entries:
            entries.append(hostname)
            os.environ[key] = ",".join(entries)


def _has_langfuse_credentials() -> bool:
    """判断当前进程是否具备 Langfuse 最小凭据。

    作用：
        在 import Langfuse SDK 前做轻量检查，避免用户未配置凭据时产生无意义
        初始化错误。

    关键输入输出：
        无显式输入；输出为标准 `LANGFUSE_*` 环境变量是否足够初始化客户端。

    调用场景：
        `build_langfuse_invoke_config()` 判断 tracing 是否可尝试启用时调用。
    """

    _ensure_dotenv_loaded()
    return bool(
        os.getenv(LANGFUSE_PUBLIC_KEY_ENV)
        and os.getenv(LANGFUSE_SECRET_KEY_ENV)
        and (os.getenv(LANGFUSE_HOST_ENV) or os.getenv(LANGFUSE_BASE_URL_ENV))
    )


def _should_enable_langfuse_tracing(settings: AppSettings) -> bool:
    """根据应用配置和标准环境变量决定是否启用 Langfuse tracing。

    作用：
        支持 `SCO_LANGFUSE_TRACING_ENABLED=false` 显式关闭；未显式配置时，
        只要标准 Langfuse 凭据存在就自动尝试启用。

    关键输入输出：
        输入为应用配置；输出为本次运行是否应尝试创建 Langfuse callback。

    调用场景：
        CLI 每次运行 pipeline 前构造 invoke config 时调用。
    """

    if settings.langfuse_tracing_enabled is False:
        return False
    return _has_langfuse_credentials()


def _build_langfuse_metadata(
    *,
    settings: AppSettings,
    transcript: Path,
    slides: Path | None,
    output_dir: Path,
    course_cache_key: str,
) -> dict[str, Any]:
    """构造写入 Langfuse 的低敏 metadata。

    作用：
        只记录排查一次课程运行所需的路径、模型和缓存身份，不额外写入字幕正文、
        slide 图片内容、prompt 或 API key。

    关键输入输出：
        输入为本次 CLI 运行的文件路径、输出目录、课程缓存键和应用配置；
        输出为可放入 LangChain config metadata 的字典。

    调用场景：
        `build_langfuse_invoke_config()` 创建 LangGraph invoke config 时调用。
    """

    return {
        "app_env": settings.app_env,
        "course_cache_key": course_cache_key,
        "transcript_path": str(transcript),
        "transcript_exists": transcript.exists(),
        "slide_path": str(slides) if slides else None,
        "slide_exists": slides.exists() if slides else None,
        "output_dir": str(output_dir),
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "vlm_model": settings.vlm_model or settings.llm_model,
    }


def build_langfuse_invoke_config(
    settings: AppSettings,
    *,
    transcript: Path,
    slides: Path | None,
    output_dir: Path,
    course_cache_key: str,
    logger: Any,
) -> dict[str, Any]:
    """构造传给 LangGraph `invoke()` 的 Langfuse config。

    作用：
        使用官方 LangChain/LangGraph CallbackHandler 接入 Langfuse tracing；
        如果配置或 SDK 不可用，则安全降级为空 config。

    关键输入输出：
        输入为应用配置、本次运行路径、课程缓存键和日志对象；
        输出为可传给 `graph.invoke(..., config=...)` 的字典，或空字典。

    调用场景：
        `study-content-opt run` 在执行系统 A 主图前调用。
    """

    if not _should_enable_langfuse_tracing(settings):
        logger.info(
            "Langfuse tracing disabled",
            langfuse_tracing_enabled=settings.langfuse_tracing_enabled,
            has_langfuse_credentials=_has_langfuse_credentials(),
        )
        return {}

    try:
        # 延迟 import 确保 AppSettings 已先加载 .env，也让未安装 SDK 的环境可安全降级。
        from langfuse.langchain import CallbackHandler
    except Exception as error:  # noqa: BLE001
        logger.warning(
            "Langfuse tracing unavailable",
            error_type=type(error).__name__,
            reason="callback_handler_import_failed",
        )
        return {}

    try:
        handler = CallbackHandler()
    except Exception as error:  # noqa: BLE001
        logger.warning(
            "Langfuse tracing initialization failed",
            error_type=type(error).__name__,
            reason="callback_handler_init_failed",
        )
        return {}

    tags = [
        "study-content-opt",
        "system-a",
        "cli",
        f"env:{settings.app_env}",
    ]
    metadata = _build_langfuse_metadata(
        settings=settings,
        transcript=transcript,
        slides=slides,
        output_dir=output_dir,
        course_cache_key=course_cache_key,
    )
    logger.info(
        "Langfuse tracing enabled",
        tags=tags,
        course_cache_key=course_cache_key,
    )
    return {
        "callbacks": [handler],
        "run_name": "study-content-opt.pipeline",
        "tags": tags,
        "metadata": {
            **metadata,
            "langfuse_session_id": course_cache_key,
            "langfuse_tags": tags,
        },
    }


def flush_langfuse_traces(logger: Any) -> None:
    """刷新 Langfuse 后台发送队列。

    作用：
        CLI 是短生命周期进程，主图执行完后需要主动 flush，降低 trace 还在
        SDK 后台队列中就退出进程的概率。

    关键输入输出：
        输入为日志对象；无返回值。flush 失败只记录 warning，不改变业务退出状态。

    调用场景：
        `study-content-opt run` 在 `finally` 中调用。
    """

    _ensure_dotenv_loaded()
    try:
        from langfuse import get_client
    except Exception as error:  # noqa: BLE001
        logger.debug(
            "Langfuse client unavailable during flush",
            error_type=type(error).__name__,
        )
        return

    try:
        get_client().flush()
    except Exception as error:  # noqa: BLE001
        logger.warning(
            "Langfuse trace flush failed",
            error_type=type(error).__name__,
        )
