from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

from study_content_opt.config import AppSettings


def setup_logging(settings: AppSettings, output_dir: Path | None = None):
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

