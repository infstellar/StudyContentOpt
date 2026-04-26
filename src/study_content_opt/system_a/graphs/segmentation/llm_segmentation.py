"""字幕分段 LLM 实现模块。

作用：
    封装 period/chunk 的 LLM prompt 调用、结果解析和内部对象转换逻辑。

调用场景：
    `nodes.py` 在启用 LLM 的情况下会调用这里的函数执行真实分段。
"""

from __future__ import annotations

from collections.abc import Callable

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import BoundaryCandidate, Chunk, Period, SubtitleUnit
from study_content_opt.providers.llm import build_text_model
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.system_a.graphs.segmentation.heuristics import normalize_chunk_type
from study_content_opt.system_a.graphs.segmentation.prompts import (
    build_chunk_segmentation_prompt,
    build_period_segmentation_prompt,
)
from study_content_opt.system_a.graphs.segmentation.schemas import (
    LLMChunkItem,
    LLMChunkResponse,
    LLMPeriodItem,
    LLMPeriodResponse,
)

_RETRYABLE_SEGMENTATION_VALIDATION_ERROR_MESSAGES = (
    "LLM period response is empty.",
    "LLM returned unknown subtitle ids for period segmentation.",
    "LLM period segmentation produced an invalid range.",
    "LLM period segmentation is not contiguous from the expected start.",
    "LLM period segmentation did not cover all subtitles.",
    "LLM chunk response is empty",
    "LLM returned unknown subtitle ids for chunk segmentation.",
    "LLM chunk segmentation produced an invalid range.",
    "LLM chunk segmentation is not contiguous from the expected start.",
    "LLM chunk segmentation did not cover all subtitles in",
)


def _is_retryable_segmentation_validation_error(error: Exception) -> bool:
    """判断 segmentation 的业务级非法结果是否允许重试。

    作用：
        只把模型偶发返回的非法分段结果视为可恢复错误，
        避免把其它实现问题误判成可重试场景。

    关键输入输出：
        输入为当前异常对象，输出为布尔值，表示是否应继续尝试。

    调用场景：
        segmentation 的 period/chunk structured output 调用失败后使用。
    """

    if not isinstance(error, ValueError):
        return False
    error_message = str(error)
    return any(
        fragment in error_message
        for fragment in _RETRYABLE_SEGMENTATION_VALIDATION_ERROR_MESSAGES
    )


def _invoke_with_segmentation_semantic_retry[StructuredResponseT, ResolvedResultT](
    *,
    invoker: Callable[[], StructuredResponseT],
    resolver: Callable[[StructuredResponseT], ResolvedResultT],
    operation_name: str,
    total_attempts: int,
) -> tuple[StructuredResponseT, ResolvedResultT]:
    """为 segmentation 的业务级非法结果提供有限重试。

    作用：
        当 structured output 通过 schema、但未通过字幕覆盖与连续性校验时，
        在当前节点内有限次重试，尽量消化模型的偶发脏结果。

    关键输入输出：
        输入为真实调用函数、结果解析函数、操作名和总尝试次数；
        输出为最终成功的结构化响应对象与解析后的内部对象。

    调用场景：
        `segment_periods_with_llm()` 和 `segment_single_period_chunks_with_llm()`
        在调用 provider 层缓存封装时复用。
    """

    last_error: Exception | None = None
    normalized_attempts = max(1, total_attempts)
    for attempt in range(1, normalized_attempts + 1):
        logger.debug(
            "Invoking segmentation operation with semantic retry guard",
            operation_name=operation_name,
            attempt=attempt,
            total_attempts=normalized_attempts,
        )
        try:
            result = invoker()
            resolved_result = resolver(result)
            if attempt > 1:
                logger.info(
                    "Segmentation semantic retry eventually succeeded",
                    operation_name=operation_name,
                    attempt=attempt,
                    total_attempts=normalized_attempts,
                )
            return result, resolved_result
        except Exception as error:
            if not _is_retryable_segmentation_validation_error(error):
                raise
            last_error = error
            logger.warning(
                "Segmentation semantic validation failed",
                operation_name=operation_name,
                attempt=attempt,
                total_attempts=normalized_attempts,
                error=str(error),
            )
            if attempt == normalized_attempts:
                raise
    raise RuntimeError(
        f"{operation_name} exhausted semantic retry attempts without returning a valid result."
    ) from last_error


def resolve_periods_from_llm(
    period_items: list[LLMPeriodItem],
    subtitle_units: list[SubtitleUnit],
) -> list[Period]:
    """把 LLM 返回的 period 规划项转成内部 `Period` 对象。

    作用：
        校验模型返回的字幕范围是否连续完整，并转换为标准 `Period` 列表。

    关键输入输出：
        输入为 `LLMPeriodItem` 列表和全量字幕，输出为按顺序排列的 `Period` 列表。

    调用场景：
        `segment_periods_with_llm()` 在拿到结构化输出后调用。
    """

    if not period_items:
        raise ValueError("LLM period response is empty.")

    subtitle_index = {item.subtitle_id: index for index, item in enumerate(subtitle_units)}
    periods: list[Period] = []
    expected_start_index = 0
    logger.debug(
        "Resolving period plan from LLM output",
        period_item_count=len(period_items),
        subtitle_count=len(subtitle_units),
    )

    for period_index, item in enumerate(period_items, start=1):
        if (
            item.start_subtitle_id not in subtitle_index
            or item.end_subtitle_id not in subtitle_index
        ):
            raise ValueError("LLM returned unknown subtitle ids for period segmentation.")
        start_index = subtitle_index[item.start_subtitle_id]
        end_index = subtitle_index[item.end_subtitle_id]
        if end_index < start_index:
            raise ValueError("LLM period segmentation produced an invalid range.")
        if start_index != expected_start_index:
            raise ValueError("LLM period segmentation is not contiguous from the expected start.")
        subtitle_slice = subtitle_units[start_index : end_index + 1]
        periods.append(
            Period(
                period_id=f"period_{period_index:03d}",
                start_ts=subtitle_slice[0].start_ts,
                end_ts=subtitle_slice[-1].end_ts,
                title=item.title.strip() or f"Period {period_index}",
                teaching_goal=item.teaching_goal.strip() or "LLM generated teaching goal.",
                topic_tags=item.topic_tags,
                boundary_reason=item.boundary_reason.strip() or "llm_segmentation",
                confidence=max(0.0, min(1.0, item.confidence)),
                subtitle_ids=[subtitle.subtitle_id for subtitle in subtitle_slice],
            )
        )
        logger.debug(
            "Resolved period from LLM output",
            period_id=periods[-1].period_id,
            start_subtitle_id=item.start_subtitle_id,
            end_subtitle_id=item.end_subtitle_id,
            subtitle_count=len(subtitle_slice),
            duration_seconds=subtitle_slice[-1].end_ts - subtitle_slice[0].start_ts,
        )
        expected_start_index = end_index + 1

    if expected_start_index != len(subtitle_units):
        raise ValueError("LLM period segmentation did not cover all subtitles.")

    return periods


def segment_periods_with_llm(
    subtitle_units: list[SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Period]:
    """使用真实 LLM 完成全局 period 切分。

    作用：
        调用文本模型完成整段字幕的教学主题切分。

    关键输入输出：
        输入为全量字幕、边界候选和配置，输出为 `Period` 列表。

    调用场景：
        `segment_periods()` 在启用 LLM 时调用。
    """

    prompt = build_period_segmentation_prompt(subtitle_units, candidates)
    logger.info(
        "Invoking LLM for period segmentation",
        subtitle_count=len(subtitle_units),
        candidate_count=len(candidates),
    )
    result, periods = _invoke_with_segmentation_semantic_retry(
        operation_name="period_segmentation",
        total_attempts=settings.segmentation_semantic_retry_attempts,
        invoker=lambda: invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMPeriodResponse,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name="period_segmentation",
            model_role="text",
            cache_input_payload={
                "prompt": prompt,
            },
            response_validator=lambda response: resolve_periods_from_llm(
                response.periods,
                subtitle_units,
            ),
        ),
        resolver=lambda response: resolve_periods_from_llm(response.periods, subtitle_units),
    )
    logger.info(
        "Received LLM period segmentation response",
        period_item_count=len(result.periods),
    )
    return periods


def resolve_chunks_from_llm(
    chunk_items: list[LLMChunkItem],
    period: Period,
    period_subtitles: list[SubtitleUnit],
    chunk_offset: int,
) -> list[Chunk]:
    """把 LLM 返回的 chunk 规划项转成内部 `Chunk` 对象。

    作用：
        校验单个 period 内 chunk 范围是否连续完整，并转换为标准 `Chunk` 列表。

    关键输入输出：
        输入为 `LLMChunkItem` 列表、period 上下文、字幕切片和偏移量，输出为 `Chunk` 列表。

    调用场景：
        `segment_single_period_chunks_with_llm()` 在拿到结构化输出后调用。
    """

    if not chunk_items:
        raise ValueError(f"LLM chunk response is empty for {period.period_id}.")

    subtitle_index = {item.subtitle_id: index for index, item in enumerate(period_subtitles)}
    chunks: list[Chunk] = []
    expected_start_index = 0
    logger.debug(
        "Resolving chunk plan from LLM output",
        period_id=period.period_id,
        chunk_item_count=len(chunk_items),
        subtitle_count=len(period_subtitles),
    )

    for item in chunk_items:
        if (
            item.start_subtitle_id not in subtitle_index
            or item.end_subtitle_id not in subtitle_index
        ):
            raise ValueError("LLM returned unknown subtitle ids for chunk segmentation.")
        start_index = subtitle_index[item.start_subtitle_id]
        end_index = subtitle_index[item.end_subtitle_id]
        if end_index < start_index:
            raise ValueError("LLM chunk segmentation produced an invalid range.")
        if start_index != expected_start_index:
            raise ValueError("LLM chunk segmentation is not contiguous from the expected start.")
        subtitle_slice = period_subtitles[start_index : end_index + 1]
        seed_text = subtitle_slice[0].text
        chunks.append(
            Chunk(
                chunk_id=f"chunk_{chunk_offset + len(chunks) + 1:04d}",
                period_id=period.period_id,
                start_ts=subtitle_slice[0].start_ts,
                end_ts=subtitle_slice[-1].end_ts,
                chunk_type=normalize_chunk_type(item.chunk_type, seed_text),
                micro_topic=item.micro_topic.strip() or seed_text[:80],
                speaker_intent=item.speaker_intent.strip() or "llm_generated",
                summary=item.summary.strip() or seed_text[:160],
                subtitle_ids=[subtitle.subtitle_id for subtitle in subtitle_slice],
            )
        )
        logger.debug(
            "Resolved chunk from LLM output",
            period_id=period.period_id,
            chunk_id=chunks[-1].chunk_id,
            start_subtitle_id=item.start_subtitle_id,
            end_subtitle_id=item.end_subtitle_id,
            subtitle_count=len(subtitle_slice),
            duration_seconds=subtitle_slice[-1].end_ts - subtitle_slice[0].start_ts,
            chunk_type=str(chunks[-1].chunk_type),
        )
        expected_start_index = end_index + 1

    if expected_start_index != len(period_subtitles):
        raise ValueError(
            f"LLM chunk segmentation did not cover all subtitles in {period.period_id}."
        )

    return chunks


def segment_single_period_chunks_with_llm(
    period: Period,
    period_subtitles: list[SubtitleUnit],
    period_candidates: list[BoundaryCandidate],
    settings: AppSettings,
    chunk_offset: int,
) -> list[Chunk]:
    """使用真实 LLM 完成单个 period 的 chunk 切分。

    作用：
        调用文本模型完成一个 period 内的局部教学切块。

    关键输入输出：
        输入为当前 period、其字幕切片、局部候选边界、配置和 chunk 偏移量，输出为 `Chunk` 列表。

    调用场景：
        `segment_chunks_with_llm()` 遍历每个 period 时调用。
    """

    prompt = build_chunk_segmentation_prompt(period, period_subtitles, period_candidates)
    logger.debug(
        "Invoking LLM for chunk segmentation",
        period_id=period.period_id,
        subtitle_count=len(period_subtitles),
        candidate_count=len(period_candidates),
        chunk_offset=chunk_offset,
    )
    result, chunks = _invoke_with_segmentation_semantic_retry(
        operation_name="chunk_segmentation",
        total_attempts=settings.segmentation_semantic_retry_attempts,
        invoker=lambda: invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMChunkResponse,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name="chunk_segmentation",
            model_role="text",
            cache_input_payload={
                "period_id": period.period_id,
                "prompt": prompt,
            },
            response_validator=lambda response: resolve_chunks_from_llm(
                response.chunks,
                period,
                period_subtitles,
                chunk_offset,
            ),
        ),
        resolver=lambda response: resolve_chunks_from_llm(
            response.chunks,
            period,
            period_subtitles,
            chunk_offset,
        ),
    )
    logger.info(
        "Received LLM chunk segmentation response",
        period_id=period.period_id,
        chunk_item_count=len(result.chunks),
    )
    return chunks


def segment_chunks_with_llm(
    periods: list[Period],
    subtitle_lookup: dict[str, SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Chunk]:
    """使用真实 LLM 完成所有 period 的 chunk 切分。

    作用：
        遍历所有 period，逐个调用模型完成局部 chunk 切分并汇总结果。

    关键输入输出：
        输入为 periods、字幕索引、候选边界和配置，输出为全量 `Chunk` 列表。

    调用场景：
        `segment_chunks_for_period()` 在启用 LLM 时调用。
    """

    candidate_lookup = {candidate.subtitle_id: candidate for candidate in candidates}
    all_chunks: list[Chunk] = []
    logger.debug(
        "Starting multi-period chunk segmentation",
        period_count=len(periods),
        candidate_count=len(candidates),
    )
    for period in periods:
        period_subtitles = [subtitle_lookup[item_id] for item_id in period.subtitle_ids]
        period_candidates = [
            candidate_lookup[item.subtitle_id]
            for item in period_subtitles
            if item.subtitle_id in candidate_lookup
        ]
        logger.debug(
            "Segmenting chunks for period",
            period_id=period.period_id,
            subtitle_count=len(period_subtitles),
            candidate_count=len(period_candidates),
            existing_chunk_count=len(all_chunks),
        )
        all_chunks.extend(
            segment_single_period_chunks_with_llm(
                period=period,
                period_subtitles=period_subtitles,
                period_candidates=period_candidates,
                settings=settings,
                chunk_offset=len(all_chunks),
            )
        )
    logger.info(
        "Finished multi-period chunk segmentation",
        total_chunk_count=len(all_chunks),
    )
    return all_chunks
