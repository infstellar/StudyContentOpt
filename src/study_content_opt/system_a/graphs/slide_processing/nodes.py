"""课件处理节点模块。

作用：
    提供 slide 抽取、视觉占位理解和与文本骨架对齐的节点函数。

调用场景：
    课件处理子图在运行时会依次调用这里的节点。
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from time import perf_counter
from typing import Any

from langchain_core.messages import HumanMessage
from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Period, SlideUnit
from study_content_opt.io.slides import extract_slides, load_slide_image, render_slide_page
from study_content_opt.providers.llm import build_vision_model
from study_content_opt.system_a.graphs.slide_processing.prompts import (
    build_slide_alignment_prompt,
    build_slide_understanding_prompt,
)
from study_content_opt.system_a.graphs.slide_processing.schemas import (
    SlideAlignmentResult,
    SlideUnderstandingResult,
)
from study_content_opt.system_a.state import GraphState

UNDERSTANDING_CACHE_SUBDIR = "understanding"
ALIGNMENT_CACHE_SUBDIR = "alignment"
MIN_CACHE_CONFIDENCE = 0.2


def extract_slide_assets(state: GraphState, _: AppSettings) -> GraphState:
    """提取课件页信息。"""

    slide_path = state.get("slide_path")
    if not slide_path:
        logger.info("No slide file provided, skipping slide extraction")
        return {"slide_units": []}
    slide_units = extract_slides(Path(slide_path))
    timestamped_slide_count = sum(1 for slide in slide_units if _has_timestamp_metadata(slide))
    logger.info(
        "Extracted slide assets",
        slide_count=len(slide_units),
        slide_path=slide_path,
        timestamped_slide_count=timestamped_slide_count,
        untimestamped_slide_count=len(slide_units) - timestamped_slide_count,
    )
    return {"slide_units": slide_units}


def _ensure_cache_dir(settings: AppSettings, subdir_name: str) -> Path:
    """确保指定缓存子目录存在。"""

    cache_dir = settings.cache_dir / subdir_name
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _build_image_data_uri(image_bytes: bytes) -> str:
    """把图片字节转成 data URI，供多模态消息复用。"""

    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _build_slide_content_hash(slide: SlideUnit, image_bytes: bytes) -> str:
    """为 slide 当前内容构造缓存签名。"""

    digest = hashlib.sha1()
    digest.update(slide.slide_id.encode("utf-8"))
    digest.update(str(slide.page_index).encode("utf-8"))
    digest.update(slide.extracted_text.encode("utf-8"))
    digest.update(image_bytes)
    return digest.hexdigest()


def _build_period_boundary_hash(periods: list[Period]) -> str:
    """为 period 时间边界构造缓存签名。"""

    serialized = json.dumps(
        [
            {
                "period_id": period.period_id,
                "start_ts": period.start_ts,
                "end_ts": period.end_ts,
            }
            for period in periods
        ],
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha1(serialized.encode("utf-8")).hexdigest()


def _build_multimodal_message(prompt_text: str, image_bytes_list: list[bytes]) -> HumanMessage:
    """构造统一的多模态用户消息。"""

    content_blocks: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
    for image_bytes in image_bytes_list:
        content_blocks.append(
            {
                "type": "image_url",
                "image_url": {"url": _build_image_data_uri(image_bytes)},
            }
        )
    return HumanMessage(content=content_blocks)


def _load_json_cache(cache_path: Path) -> dict[str, Any] | None:
    """读取缓存 JSON。"""

    if not cache_path.exists():
        return None
    logger.debug("Loading JSON cache", cache_path=str(cache_path))
    return json.loads(cache_path.read_text(encoding="utf-8"))


def _write_json_cache(cache_path: Path, payload: dict[str, Any]) -> None:
    """稳定写入缓存 JSON。"""

    logger.debug("Writing JSON cache", cache_path=str(cache_path))
    cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _invoke_with_retry(invoker, *, operation_name: str, max_retries: int):
    """以有限重试方式调用模型。"""

    last_error: Exception | None = None
    total_attempts = max(1, max_retries + 1)
    for attempt in range(1, total_attempts + 1):
        start_ts = perf_counter()
        logger.debug(
            "Invoking model operation",
            operation_name=operation_name,
            attempt=attempt,
            total_attempts=total_attempts,
        )
        try:
            result = invoker()
            logger.debug(
                "Model operation succeeded",
                operation_name=operation_name,
                attempt=attempt,
                total_attempts=total_attempts,
                duration_ms=round((perf_counter() - start_ts) * 1000, 2),
            )
            return result
        except Exception as error:  # pragma: no cover - 网络类错误难以稳定复现
            last_error = error
            logger.warning(
                f"{operation_name} failed on attempt {attempt}/{total_attempts}: {error}"
            )
    raise RuntimeError(f"{operation_name} failed after {total_attempts} attempts") from last_error


def understand_slides(state: GraphState, settings: AppSettings) -> GraphState:
    """补充 slide 理解结果。

    作用：
        渲染每页 slide 图片，调用 VLM 生成结构化摘要，并把结果持久化到独立缓存目录。

    关键输入输出：
        输入为 `state["slide_units"]`，输出为补全了视觉理解字段和 `image_path` 的 slide 列表。

    调用场景：
        slide_processing 子图在抽取页资产后调用，为后续对齐和策略层提供统一的 slide 语义表示。
    """

    slides = state.get("slide_units", [])
    if not slides:
        logger.info("No slide units available, skipping slide understanding")
        return {"slide_units": []}

    understanding_dir = _ensure_cache_dir(settings, UNDERSTANDING_CACHE_SUBDIR)
    model = None
    updated_slides: list[SlideUnit] = []
    cache_hits = 0
    vlm_invocation_count = 0
    logger.info(
        "Starting slide understanding",
        slide_count=len(slides),
        cache_dir=str(understanding_dir),
    )

    for slide in slides:
        if slide.source_path is None:
            raise ValueError(f"Slide {slide.slide_id} is missing source_path.")
        logger.debug(
            "Understanding slide",
            slide_id=slide.slide_id,
            page_index=slide.page_index,
            has_extracted_text=bool(slide.extracted_text),
        )

        image_bytes = render_slide_page(slide.source_path, slide.page_index)
        image_path = understanding_dir / f"{slide.slide_id}.png"
        cache_path = understanding_dir / f"{slide.slide_id}.json"
        content_hash = _build_slide_content_hash(slide, image_bytes)
        cached_payload = _load_json_cache(cache_path)
        image_path.write_bytes(image_bytes)

        if (
            cached_payload
            and cached_payload.get("content_hash") == content_hash
            and image_path.exists()
            and float(cached_payload.get("result", {}).get("confidence", 0.0))
            >= MIN_CACHE_CONFIDENCE
        ):
            cache_hits += 1
            cached_result = SlideUnderstandingResult.model_validate(cached_payload["result"])
            logger.debug(
                "Using cached slide understanding",
                slide_id=slide.slide_id,
                cache_path=str(cache_path),
                confidence=cached_result.confidence,
                slide_type=cached_result.slide_type,
            )
            updated_slides.append(
                slide.model_copy(
                    update={
                        "image_path": image_path,
                        "vlm_summary": cached_result.vlm_summary,
                        "visual_entities": cached_result.visual_entities,
                        "formula_notes": cached_result.formula_notes,
                        "slide_type": cached_result.slide_type,
                        "confidence": cached_result.confidence,
                    }
                )
            )
            continue

        if model is None:
            model = build_vision_model(settings).with_structured_output(SlideUnderstandingResult)

        prompt_text = build_slide_understanding_prompt(slide)
        message = _build_multimodal_message(prompt_text, [image_bytes])
        logger.debug(
            "Calling VLM for slide understanding",
            slide_id=slide.slide_id,
            prompt_length=len(prompt_text),
            image_bytes=len(image_bytes),
        )
        result = _invoke_with_retry(
            lambda model=model, message=message: model.invoke([message]),
            operation_name=f"slide understanding for {slide.slide_id}",
            max_retries=settings.llm_max_retries,
        )
        vlm_invocation_count += 1
        _write_json_cache(
            cache_path,
            {
                "slide_id": slide.slide_id,
                "content_hash": content_hash,
                "result": result.model_dump(mode="json"),
            },
        )
        updated_slides.append(
            slide.model_copy(
                update={
                    "image_path": image_path,
                    "vlm_summary": result.vlm_summary,
                    "visual_entities": result.visual_entities,
                    "formula_notes": result.formula_notes,
                    "slide_type": result.slide_type,
                    "confidence": result.confidence,
                }
            )
        )
        logger.debug(
            "Completed slide understanding",
            slide_id=slide.slide_id,
            confidence=result.confidence,
            slide_type=result.slide_type,
            visual_entity_count=len(result.visual_entities),
            formula_note_count=len(result.formula_notes),
        )

    logger.info(
        "Understood slides",
        slide_count=len(updated_slides),
        cache_hits=cache_hits,
        vlm_invocation_count=vlm_invocation_count,
        cache_miss_count=len(updated_slides) - cache_hits,
        cache_dir=str(understanding_dir),
    )
    return {"slide_units": updated_slides}


def _build_timestamp_alignments(
    slide: SlideUnit,
    periods: list[Period],
) -> list[tuple[str, float, str]]:
    """根据页级时间戳直接推断 slide 归属。"""

    if slide.start_ts_optional is None and slide.end_ts_optional is None:
        return []

    matches: list[tuple[str, float, str]] = []
    if slide.start_ts_optional is not None and slide.end_ts_optional is not None:
        for period in periods:
            if (
                slide.start_ts_optional <= period.end_ts
                and slide.end_ts_optional >= period.start_ts
            ):
                matches.append((period.period_id, 1.0, "timestamp_overlap"))
        return matches

    point_ts = (
        slide.start_ts_optional
        if slide.start_ts_optional is not None
        else slide.end_ts_optional
    )
    if point_ts is None:
        return matches
    for period in periods:
        if period.start_ts <= point_ts <= period.end_ts:
            matches.append((period.period_id, 1.0, "timestamp_point"))
    return matches


def _has_timestamp_metadata(slide: SlideUnit) -> bool:
    """判断 slide 是否携带页级时间戳。"""

    return slide.start_ts_optional is not None or slide.end_ts_optional is not None


def _align_slide_with_vlm(
    *,
    slide: SlideUnit,
    periods: list[Period],
    settings: AppSettings,
    cache_dir: Path,
    period_boundary_hash: str,
    model,
) -> SlideAlignmentResult:
    """调用 VLM 为无时间戳 slide 判断归属。"""

    image_bytes = load_slide_image(slide)
    if image_bytes is None:
        raise ValueError(f"Slide {slide.slide_id} is missing cached image_path.")

    content_hash = _build_slide_content_hash(slide, image_bytes)
    cache_path = cache_dir / f"{slide.slide_id}.json"
    cached_payload = _load_json_cache(cache_path)
    if (
        cached_payload
        and cached_payload.get("content_hash") == content_hash
        and cached_payload.get("period_boundary_hash") == period_boundary_hash
    ):
        return SlideAlignmentResult.model_validate(cached_payload["result"])

    prompt_text = build_slide_alignment_prompt(slide, periods)
    message = _build_multimodal_message(prompt_text, [image_bytes])
    result = _invoke_with_retry(
        lambda: model.invoke([message]),
        operation_name=f"slide alignment for {slide.slide_id}",
        max_retries=settings.llm_max_retries,
    )
    _write_json_cache(
        cache_path,
        {
            "slide_id": slide.slide_id,
            "content_hash": content_hash,
            "period_boundary_hash": period_boundary_hash,
            "result": result.model_dump(mode="json"),
        },
    )
    return result


def align_slides_to_periods_or_chunks(state: GraphState, settings: AppSettings) -> GraphState:
    """把 slide 对齐到 period。

    作用：
        优先使用页级时间戳直接挂载 slide；对无时间戳页再调用 VLM 做语义归属。

    关键输入输出：
        输入为 `state["periods"]` 和 `state["slide_units"]`，
        输出为更新了 `period.slide_units` 的 period 列表。

    调用场景：
        slide_processing 子图在完成视觉理解后调用，作为策略层消费 slide 数据的最后一步。
    """

    periods = state.get("periods", [])
    slides = state.get("slide_units", [])
    if not periods or not slides:
        return {"periods": periods}

    alignment_dir = _ensure_cache_dir(settings, ALIGNMENT_CACHE_SUBDIR)
    period_lookup = {period.period_id: period for period in periods}
    mounted_slides: dict[str, list[SlideUnit]] = {period.period_id: [] for period in periods}
    period_boundary_hash = _build_period_boundary_hash(periods)
    alignment_model = None
    timestamp_direct_count = 0
    vlm_direct_count = 0
    logger.info(
        "Starting slide alignment",
        period_count=len(periods),
        slide_count=len(slides),
        cache_dir=str(alignment_dir),
    )

    for slide in slides:
        timestamp_alignments = _build_timestamp_alignments(slide, periods)
        if timestamp_alignments:
            logger.debug(
                "Aligning slide by timestamps",
                slide_id=slide.slide_id,
                matched_period_ids=[period_id for period_id, _, _ in timestamp_alignments],
            )
            for period_id, score, evidence in timestamp_alignments:
                mounted_slides[period_id].append(
                    slide.model_copy(
                        update={
                            "alignment_score": score,
                            "alignment_evidence": evidence,
                        }
                    )
                )
                timestamp_direct_count += 1
            continue
        if _has_timestamp_metadata(slide):
            logger.warning(
                "Slide has timestamps but matched no period",
                slide_id=slide.slide_id,
                start_ts=slide.start_ts_optional,
                end_ts=slide.end_ts_optional,
            )
            continue

        if alignment_model is None:
            alignment_model = build_vision_model(settings).with_structured_output(
                SlideAlignmentResult
            )

        logger.debug(
            "Calling VLM for slide alignment",
            slide_id=slide.slide_id,
            period_count=len(periods),
        )
        result = _align_slide_with_vlm(
            slide=slide,
            periods=periods,
            settings=settings,
            cache_dir=alignment_dir,
            period_boundary_hash=period_boundary_hash,
            model=alignment_model,
        )
        if not result.alignments:
            logger.warning(
                "Slide could not be aligned to any period",
                slide_id=slide.slide_id,
            )
            continue

        logger.debug(
            "Received VLM slide alignments",
            slide_id=slide.slide_id,
            alignment_count=len(result.alignments),
            matched_period_ids=[item.period_id for item in result.alignments],
        )
        for item in result.alignments:
            if item.period_id not in period_lookup:
                raise ValueError(
                    f"Slide {slide.slide_id} returned invalid period_id: {item.period_id}"
                )
            mounted_slides[item.period_id].append(
                slide.model_copy(
                    update={
                        "alignment_score": item.score,
                        "alignment_evidence": item.evidence,
                    }
                )
            )
            vlm_direct_count += 1

    updated_periods = [
        period.model_copy(update={"slide_units": mounted_slides.get(period.period_id, [])})
        for period in periods
    ]
    mounted_count = sum(len(items) for items in mounted_slides.values())
    logger.info(
        "Aligned slides",
        slide_count=len(slides),
        mounted_slide_count=mounted_count,
        timestamp_alignment_count=timestamp_direct_count,
        vlm_alignment_count=vlm_direct_count,
        cache_dir=str(alignment_dir),
    )
    return {"periods": updated_periods}
