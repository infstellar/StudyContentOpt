"""课件解析模块。

作用：
    从 PPT/PDF 中抽取页级结构化信息，并为后续 VLM 理解保留页面渲染能力。

调用场景：
    图在进入 slide 处理阶段时，会调用这里抽取 `SlideUnit`。
"""

from __future__ import annotations

import re
from pathlib import Path

import fitz
from pypdf import PdfReader

from study_content_opt.domain.models import SlideUnit

TIME_RANGE_RE = re.compile(
    r"(\d{2}:\d{2}:\d{2})\s*[-—–~]\s*(\d{2}:\d{2}:\d{2}|END)",
    flags=re.IGNORECASE,
)


def parse_hhmmss(value: str) -> float:
    """把 `HH:MM:SS` 时间戳转成秒。

    作用：
        解析 PDF 页内可能存在的时间范围文本。

    调用场景：
        `extract_slides()` 从文本层命中页级时间戳时调用。
    """

    # PDF 页内时间戳没有毫秒，转换成秒即可满足当前对齐精度。
    hours, minutes, seconds = value.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def extract_slides(path: Path) -> list[SlideUnit]:
    """从 PDF 中提取页级对象。

    作用：
        读取每一页的文本层信息，并尽可能抽出页级时间范围。

    调用场景：
        `extract_slide_assets()` 节点调用该函数，得到后续 slide 理解的输入。
    """

    reader = PdfReader(str(path))
    slides: list[SlideUnit] = []
    for page_index, page in enumerate(reader.pages, start=1):
        extracted_text = (page.extract_text() or "").strip()
        start_ts = None
        end_ts = None
        # 如果 PDF 文本层里带了页级时间范围，先保留为弱对齐信号。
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
    """把指定页渲染成 PNG 字节串。

    作用：
        为后续接入 VLM 或视觉 OCR 保留统一图像输入接口。

    调用场景：
        当 slide 是图片型页面或文本层不足时，视觉节点可调用此函数。
    """

    # 后续接入 VLM 时直接复用这个 PNG 字节串，不必重复写临时文件。
    with fitz.open(path) as document:
        page = document.load_page(page_index - 1)
        pixmap = page.get_pixmap()
        return pixmap.tobytes("png")


def load_slide_image(unit: SlideUnit) -> bytes | None:
    """从缓存目录读取 slide PNG 文件。

    作用：
        为对齐阶段和策略执行阶段提供统一的图片读取入口，避免两边各自处理路径判空。

    调用场景：
        `align_slides_to_periods_or_chunks()` 和多模态教学策略在需要 slide 图片时调用。
    """

    if unit.image_path and unit.image_path.exists():
        return unit.image_path.read_bytes()
    return None
