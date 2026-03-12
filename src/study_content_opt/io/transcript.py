"""字幕解析模块。

作用：
    从带时间戳的转写文本中抽取 `SubtitleUnit` 列表。

调用场景：
    图的前置节点会调用这里，把原始字幕文件转成内部标准对象。
"""

from __future__ import annotations

import re
from pathlib import Path

from study_content_opt.domain.models import SubtitleUnit

SUBTITLE_LINE_RE = re.compile(
    r"^\[(\d{2}:\d{2}:\d{2},\d{3})\s+-->\s+(\d{2}:\d{2}:\d{2},\d{3})\]\s+(.*)$"
)


def parse_timestamp(value: str) -> float:
    """把 `HH:MM:SS,mmm` 形式的字幕时间戳转成秒。

    作用：
        为后续时长计算、边界检测和多模态对齐提供统一时间格式。

    调用场景：
        `parse_subtitles()` 在逐条构造 `SubtitleUnit` 时调用。
    """

    # LangGraph 内统一使用秒级浮点时间，便于后续分段和对齐计算。
    hours, minutes, seconds_ms = value.split(":")
    seconds, milliseconds = seconds_ms.split(",")
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(milliseconds) / 1000.0
    )


def parse_subtitles(path: Path) -> list[SubtitleUnit]:
    """解析字幕文件并输出标准化字幕单元列表。

    作用：
        过滤出符合预期格式的字幕行，并保留时间戳、原文和原始行号。

    调用场景：
        `normalize_subtitles()` 节点在图起始阶段调用该函数。
    """

    subtitle_units: list[SubtitleUnit] = []
    for raw_index, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        match = SUBTITLE_LINE_RE.match(raw_line.strip())
        if not match:
            continue
        start_ts, end_ts, text = match.groups()
        subtitle_units.append(
            SubtitleUnit(
                # 生成稳定的内部 ID，后续 period/chunk/引用都依赖它串联。
                subtitle_id=f"sub_{len(subtitle_units) + 1:04d}",
                start_ts=parse_timestamp(start_ts),
                end_ts=parse_timestamp(end_ts),
                text=text.strip(),
                raw_index=raw_index,
            )
        )
    return subtitle_units
