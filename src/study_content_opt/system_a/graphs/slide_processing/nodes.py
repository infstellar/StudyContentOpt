"""课件处理节点模块。

作用：
    提供 slide 抽取、视觉占位理解和与文本骨架对齐的节点函数。

调用场景：
    课件处理子图在运行时会依次调用这里的节点。
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Alignment
from study_content_opt.io.slides import extract_slides
from study_content_opt.system_a.state import GraphState


def extract_slide_assets(state: GraphState, _: AppSettings) -> GraphState:
    """提取课件页信息。"""

    slide_path = state.get("slide_path")
    if not slide_path:
        logger.info("No slide file provided, skipping slide extraction")
        return {"slide_units": []}
    slide_units = extract_slides(Path(slide_path))
    logger.info("Extracted slide assets", slide_count=len(slide_units), slide_path=slide_path)
    return {"slide_units": slide_units}


def understand_slides(state: GraphState, _: AppSettings) -> GraphState:
    """补充 slide 理解结果。"""

    updated_slides = []
    for slide in state.get("slide_units", []):
        text = slide.extracted_text.strip()
        if text:
            updated_slides.append(
                slide.model_copy(
                    update={
                        "slide_type": "timestamped_text_slide",
                        "vlm_summary": text.splitlines()[0][:120],
                        "confidence": 0.5,
                    }
                )
            )
        else:
            updated_slides.append(
                slide.model_copy(
                    update={
                        "slide_type": "image_heavy_slide",
                        "vlm_summary": "Vision placeholder required for image-heavy slide.",
                        "confidence": 0.1,
                    }
                )
            )
    logger.info("Understood slides", slide_count=len(updated_slides))
    return {"slide_units": updated_slides}


def align_slides_to_periods_or_chunks(state: GraphState, _: AppSettings) -> GraphState:
    """把 slide 对齐到 period。"""

    periods = state.get("periods", [])
    slides = state.get("slide_units", [])
    if not periods or not slides:
        return {"alignments": []}
    alignments: list[Alignment] = []
    for slide in slides:
        target_period = None
        if slide.start_ts_optional is not None:
            for period in periods:
                if period.start_ts <= slide.start_ts_optional <= period.end_ts:
                    target_period = period
                    break
        if target_period is None:
            position = min(len(periods) - 1, (slide.page_index - 1) * len(periods) // len(slides))
            target_period = periods[position]
        alignments.append(
            Alignment(
                alignment_id=f"align_{len(alignments) + 1:04d}",
                slide_id=slide.slide_id,
                target_type="period",
                target_id=target_period.period_id,
                score=0.3 if slide.start_ts_optional is None else 0.7,
                evidence=(
                    "timestamp_overlap"
                    if slide.start_ts_optional is not None
                    else "ordinal_fallback"
                ),
            )
        )
    logger.info("Aligned slides", alignment_count=len(alignments))
    return {"alignments": alignments}
