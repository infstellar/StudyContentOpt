"""字幕分段启发式算法模块。

作用：
    提供 period/chunk 的规则切分与 chunk 类型兜底判定逻辑。

调用场景：
    未配置 LLM 或 LLM 失败回退时，segmentation 阶段会直接使用这里的函数。
"""

from __future__ import annotations

import re

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import (
    BoundaryCandidate,
    Chunk,
    ChunkType,
    Period,
    SubtitleUnit,
)

ADMINISTRATIVE_HINT_RE = re.compile(
    r"\b("
    r"homework|assignment|exam|midterm|final|quiz|deadline|due|office hour|"
    r"attendance|grading|grade|submit|next class|announcement"
    r")\b"
)
CLASSROOM_CHATTER_HINT_RE = re.compile(
    r"\b(good morning|how are you|thank you|thanks|by the way|joke|laugh|funny)\b"
)
EXAMPLE_HINT_RE = re.compile(r"\bexample\b")
OVERVIEW_HINT_RE = re.compile(r"\b(review|recall)\b")
DEFINITION_HINT_RE = re.compile(r"\b(define|definition)\b")
DERIVATION_HINT_RE = re.compile(r"\b(so|therefore|suppose)\b")
TRANSITION_HINT_RE = re.compile(r"\b(let's turn to|continue)\b")


def detect_chunk_type(text: str) -> ChunkType:
    """基于关键词推断 chunk 类型。

    作用：
        为启发式切块和 LLM 非法输出兜底提供一个低成本类型判断。

    关键输入输出：
        输入为单段字幕文本，输出为允许集合中的 `ChunkType` 枚举值。

    调用场景：
        启发式 chunk 切分、`normalize_chunk_type()` 回退逻辑都会调用。
    """

    lowered = text.lower()
    if ADMINISTRATIVE_HINT_RE.search(lowered):
        return ChunkType.ADMINISTRATIVE
    if CLASSROOM_CHATTER_HINT_RE.search(lowered):
        return ChunkType.CLASSROOM_CHATTER
    if "mistake" in lowered or "correct" in lowered or "sorry" in lowered:
        return ChunkType.CORRECTION
    if EXAMPLE_HINT_RE.search(lowered):
        return ChunkType.EXAMPLE
    if OVERVIEW_HINT_RE.search(lowered):
        return ChunkType.OVERVIEW
    if DEFINITION_HINT_RE.search(lowered):
        return ChunkType.DEFINITION
    # 这里统一用词边界匹配，避免把 example / finally / also 等词的子串误伤成别的类型。
    if DERIVATION_HINT_RE.search(lowered):
        return ChunkType.DERIVATION_STEP
    if TRANSITION_HINT_RE.search(lowered):
        return ChunkType.TRANSITION
    return ChunkType.SUMMARY


def normalize_chunk_type(value: str, fallback_text: str) -> ChunkType:
    """把 LLM 返回的 chunk 类型归一化到允许集合中。

    作用：
        先接纳合法的 LLM 分类，再为非法值提供稳定的启发式回退。

    关键输入输出：
        输入为模型输出类型和回退文本，输出为允许集合中的 `ChunkType`。

    调用场景：
        `resolve_chunks_from_llm()` 在落地 chunk 前调用。
    """

    try:
        return ChunkType(value.strip().lower())
    except ValueError:
        return detect_chunk_type(fallback_text)


def build_period(
    period_index: int,
    subtitle_slice: list[SubtitleUnit],
    boundary_reason: str,
) -> Period:
    """根据一段字幕切片构造 `Period` 对象。

    作用：
        将启发式阶段得到的字幕区间统一包装成内部 `Period` 模型。

    关键输入输出：
        输入为 period 序号、字幕切片和边界原因，输出为完整 `Period` 对象。

    调用场景：
        `segment_periods_heuristic()` 在完成一次切分后调用。
    """

    start_ts = subtitle_slice[0].start_ts
    end_ts = subtitle_slice[-1].end_ts
    title = subtitle_slice[0].text[:80] or f"Period {period_index}"
    return Period(
        period_id=f"period_{period_index:03d}",
        start_ts=start_ts,
        end_ts=end_ts,
        title=title,
        teaching_goal="Placeholder teaching goal.",
        boundary_reason=boundary_reason,
        confidence=0.4,
        subtitle_ids=[item.subtitle_id for item in subtitle_slice],
    )


def segment_periods_heuristic(
    subtitle_units: list[SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Period]:
    """使用启发式策略切分 period。

    作用：
        结合候选切点和时间预算，将完整字幕流切成多个教学主题段。

    关键输入输出：
        输入为字幕列表、边界候选和配置，输出为按顺序排列的 `Period` 列表。

    调用场景：
        未启用 LLM 或 LLM 分段失败时作为回退路径使用。
    """

    candidate_ids = {candidate.subtitle_id for candidate in candidates}
    periods: list[Period] = []
    start_index = 0
    for index in range(1, len(subtitle_units)):
        current_duration = subtitle_units[index].end_ts - subtitle_units[start_index].start_ts
        should_cut = False
        boundary_reason = "max_duration"
        if (
            current_duration >= settings.default_period_min_seconds
            and subtitle_units[index].subtitle_id in candidate_ids
        ):
            should_cut = True
            boundary_reason = "candidate_boundary"
        elif current_duration >= settings.default_period_target_seconds:
            should_cut = True
        elif current_duration >= settings.default_period_max_seconds:
            should_cut = True
        if should_cut:
            periods.append(
                build_period(
                    period_index=len(periods) + 1,
                    subtitle_slice=subtitle_units[start_index:index],
                    boundary_reason=boundary_reason,
                )
            )
            start_index = index
    if start_index < len(subtitle_units):
        periods.append(
            build_period(
                period_index=len(periods) + 1,
                subtitle_slice=subtitle_units[start_index:],
                boundary_reason="final_span",
            )
        )
    return periods


def segment_chunks_heuristic(
    periods: list[Period],
    subtitle_lookup: dict[str, SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Chunk]:
    """使用启发式策略切分 chunk。

    作用：
        在每个 period 内结合时长预算和候选切点继续切出讲义生成级内容块。

    关键输入输出：
        输入为 periods、字幕索引、候选边界和配置，输出为全量 `Chunk` 列表。

    调用场景：
        未启用 LLM 或 LLM chunk 切分失败时作为回退路径使用。
    """

    boundary_ids = {candidate.subtitle_id for candidate in candidates}
    chunks: list[Chunk] = []
    for period in periods:
        period_subtitles = [subtitle_lookup[item_id] for item_id in period.subtitle_ids]
        start_index = 0
        for index in range(1, len(period_subtitles)):
            current_duration = (
                period_subtitles[index].end_ts - period_subtitles[start_index].start_ts
            )
            current_subtitle = period_subtitles[index]
            if (
                current_duration >= settings.default_chunk_target_seconds
                and current_subtitle.subtitle_id in boundary_ids
            ) or current_duration >= settings.default_chunk_max_seconds:
                chunk_slice = period_subtitles[start_index:index]
                if chunk_slice:
                    seed_text = chunk_slice[0].text
                    chunks.append(
                        Chunk(
                            chunk_id=f"chunk_{len(chunks) + 1:04d}",
                            period_id=period.period_id,
                            start_ts=chunk_slice[0].start_ts,
                            end_ts=chunk_slice[-1].end_ts,
                            chunk_type=detect_chunk_type(seed_text),
                            micro_topic=seed_text[:80],
                            speaker_intent="heuristic_placeholder",
                            summary=seed_text[:160],
                            subtitle_ids=[item.subtitle_id for item in chunk_slice],
                        )
                    )
                start_index = index
        tail_slice = period_subtitles[start_index:]
        if tail_slice:
            seed_text = tail_slice[0].text
            chunks.append(
                Chunk(
                    chunk_id=f"chunk_{len(chunks) + 1:04d}",
                    period_id=period.period_id,
                    start_ts=tail_slice[0].start_ts,
                    end_ts=tail_slice[-1].end_ts,
                    chunk_type=detect_chunk_type(seed_text),
                    micro_topic=seed_text[:80],
                    speaker_intent="heuristic_placeholder",
                    summary=seed_text[:160],
                    subtitle_ids=[item.subtitle_id for item in tail_slice],
                )
            )
    return chunks
