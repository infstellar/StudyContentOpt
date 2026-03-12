"""日志初始化模块。

作用：
    统一配置 `loguru` 的控制台和文件 sink。

调用场景：
    CLI 启动时调用一次，之后所有节点直接复用同一个 logger。
"""

from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

from study_content_opt.config import AppSettings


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
            rotation="10 MB",
            retention=5,
            enqueue=True,
            backtrace=False,
            diagnose=False,
        )

    return logger
