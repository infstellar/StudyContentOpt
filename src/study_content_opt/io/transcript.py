from __future__ import annotations

import re
from pathlib import Path

from study_content_opt.domain.models import SubtitleUnit

SUBTITLE_LINE_RE = re.compile(
    r"^\[(\d{2}:\d{2}:\d{2},\d{3})\s+-->\s+(\d{2}:\d{2}:\d{2},\d{3})\]\s+(.*)$"
)


def parse_timestamp(value: str) -> float:
    hours, minutes, seconds_ms = value.split(":")
    seconds, milliseconds = seconds_ms.split(",")
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(milliseconds) / 1000.0
    )


def parse_subtitles(path: Path) -> list[SubtitleUnit]:
    subtitle_units: list[SubtitleUnit] = []
    for raw_index, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        match = SUBTITLE_LINE_RE.match(raw_line.strip())
        if not match:
            continue
        start_ts, end_ts, text = match.groups()
        subtitle_units.append(
            SubtitleUnit(
                subtitle_id=f"sub_{len(subtitle_units) + 1:04d}",
                start_ts=parse_timestamp(start_ts),
                end_ts=parse_timestamp(end_ts),
                text=text.strip(),
                raw_index=raw_index,
            )
        )
    return subtitle_units

