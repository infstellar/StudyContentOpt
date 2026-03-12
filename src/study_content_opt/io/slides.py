from __future__ import annotations

import re
from pathlib import Path

import fitz
from pypdf import PdfReader

from study_content_opt.domain.models import SlideUnit

TIME_RANGE_RE = re.compile(
    r"(\d{2}:\d{2}:\d{2})\s*-\s*(\d{2}:\d{2}:\d{2}|END)",
    flags=re.IGNORECASE,
)


def parse_hhmmss(value: str) -> float:
    hours, minutes, seconds = value.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def extract_slides(path: Path) -> list[SlideUnit]:
    reader = PdfReader(str(path))
    slides: list[SlideUnit] = []
    for page_index, page in enumerate(reader.pages, start=1):
        extracted_text = (page.extract_text() or "").strip()
        start_ts = None
        end_ts = None
        match = TIME_RANGE_RE.search(extracted_text)
        if match:
            start_ts = parse_hhmmss(match.group(1))
            end_value = match.group(2)
            end_ts = None if end_value.upper() == "END" else parse_hhmmss(end_value)
        slides.append(
            SlideUnit(
                slide_id=f"slide_{page_index:04d}",
                page_index=page_index,
                start_ts_optional=start_ts,
                end_ts_optional=end_ts,
                source_path=path,
                extracted_text=extracted_text,
            )
        )
    return slides


def render_slide_page(path: Path, page_index: int) -> bytes:
    document = fitz.open(path)
    page = document.load_page(page_index - 1)
    pixmap = page.get_pixmap()
    return pixmap.tobytes("png")

