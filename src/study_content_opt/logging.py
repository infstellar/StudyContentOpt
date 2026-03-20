"""日志初始化模块。

作用：
    统一配置 `loguru` 的控制台和文件 sink。

调用场景：
    CLI 启动时调用一次，之后所有节点直接复用同一个 logger。
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from loguru import logger

from study_content_opt.config import AppSettings


def _summarize_log_value(value: Any) -> Any:
    """把复杂对象压缩成适合写日志的摘要。

    作用：
        避免直接把大段文本或完整对象结构写入日志，同时保留排查所需的规模信息。

    调用场景：
        节点入口/出口日志、CLI 总结日志等需要打印状态快照时调用。
    """

    if value is None:
        return None
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str):
        return value if len(value) <= 120 else f"str(len={len(value)})"
    if isinstance(value, Mapping):
        return {
            "type": type(value).__name__,
            "size": len(value),
            "keys": list(value.keys())[:8],
        }
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        first_item_type = type(value[0]).__name__ if value else None
        return {
            "type": type(value).__name__,
            "size": len(value),
            "item_type": first_item_type,
        }
    if hasattr(value, "__class__") and hasattr(value, "model_dump"):
        return {"type": value.__class__.__name__}
    return value


def summarize_mapping_for_logging(payload: Mapping[str, Any]) -> dict[str, Any]:
    """为日志生成紧凑的字典摘要。

    作用：
        对状态字典中的每个字段做轻量摘要，便于查看节点输入输出轮廓。

    调用场景：
        图节点包装器、CLI、异常日志等输出结构化上下文时调用。
    """

    return {key: _summarize_log_value(value) for key, value in payload.items()}


def _render_extra_payload(record: dict[str, Any]) -> str:
    """把结构化上下文字段渲染成紧凑文本。

    作用：
        让普通文本日志也能看到结构化字段，同时避免污染原始 `extra` 数据。

    调用场景：
        控制台和文件 formatter 在输出前都会调用。
    """

    extra_payload = {
        key: _summarize_log_value(value)
        for key, value in record["extra"].items()
        if value is not None and key != "rendered_extra"
    }
    if not extra_payload:
        return ""
    extra_json = json.dumps(extra_payload, ensure_ascii=False, default=str)
    # loguru 会再次对 format 字符串做模板替换，因此这里需要转义花括号。
    escaped_json = extra_json.replace("{", "{{").replace("}", "}}")
    return f" | {escaped_json}"


def _build_console_log_format(record: dict[str, Any]) -> str:
    """为控制台 sink 生成带颜色的日志格式。"""

    extra_text = _render_extra_payload(record)
    return (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level:<8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
        f"{extra_text}\n{{exception}}"
    )


def _build_file_log_format(record: dict[str, Any]) -> str:
    """为文件 sink 生成纯文本日志格式。"""

    extra_text = _render_extra_payload(record)
    return (
        "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:<8} | "
        "{name}:{function}:{line} | {message}"
        f"{extra_text}\n{{exception}}"
    )


def setup_logging(settings: AppSettings, output_dir: Path | None = None):
    """初始化全局日志。

    作用：
        根据配置决定日志级别、输出格式以及是否写文件。

    调用场景：
        CLI 在执行图之前先调用它，保证图节点中的日志都能落到统一位置。
    """

    # CLI 和图节点共用同一套 logger 配置，避免多个入口重复注册 sink。
    resolved_output_dir = output_dir or settings.output_dir
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level.upper(),
        serialize=settings.log_json,
        format=_build_console_log_format if not settings.log_json else None,
        colorize=not settings.log_json,
        backtrace=False,
        diagnose=False,
    )

    if settings.log_to_file:
        # 文件日志放到产物目录下，便于一次运行的结果和日志一起归档。
        resolved_output_dir.mkdir(parents=True, exist_ok=True)
        logger.add(
            resolved_output_dir / "study_content_opt.log",
            level=settings.log_level.upper(),
            serialize=settings.log_json,
            format=_build_file_log_format if not settings.log_json else None,
            rotation="10 MB",
            retention=5,
            enqueue=True,
            backtrace=False,
            diagnose=False,
        )

    logger.info(
        "Logging configured",
        log_level=settings.log_level.upper(),
        log_json=settings.log_json,
        log_to_file=settings.log_to_file,
        output_dir=str(resolved_output_dir),
    )
    return logger
