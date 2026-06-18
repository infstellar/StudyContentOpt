"""系统 A 组装阶段上下文构造模块。

作用：
    负责把稳定内容内核和原始字幕转换成策略层所需的 briefs 与上下文对象。

调用场景：
    编排器在浏览 period 摘要时使用，执行器在构造单 period / 全局策略上下文时复用。
"""

from __future__ import annotations

from study_content_opt.domain.models import Chunk, Period, SubtitleUnit
from study_content_opt.system_a.graphs.assembly.models import (
    AllPeriodsStrategyContext,
    ChunkBrief,
    ContentBriefs,
    ContentCore,
    PeriodBrief,
    PeriodSectionEmphasisPlan,
    PeriodSectionPlan,
    SectionPlanningContext,
    SectionPlanningSlideReference,
    SectionPlanningSubtitleReference,
    SinglePeriodStrategyContext,
    StrategyFragment,
)


def build_chunk_lookup(chunks: list[Chunk]) -> dict[str, list[Chunk]]:
    """按 period_id 对 chunk 分组。"""

    chunk_lookup: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        chunk_lookup.setdefault(chunk.period_id, []).append(chunk)
    return chunk_lookup


def build_content_briefs(period: Period, chunks: list[Chunk]) -> ContentBriefs:
    """为单个 period 构造摘要对象。"""

    return ContentBriefs(
        period_summary=period.period_summary.strip() or period.title,
        chunk_summaries=[
            ChunkBrief(
                chunk_id=item.chunk_id,
                chunk_type=item.chunk_type,
                summary=item.summary,
            )
            for item in chunks
        ],
    )


def build_period_briefs(content_core: ContentCore) -> list[PeriodBrief]:
    """为全部 period 构造摘要列表。"""

    chunk_lookup = build_chunk_lookup(content_core.chunks)
    return [
        PeriodBrief(
            period=period,
            content_briefs=build_content_briefs(period, chunk_lookup.get(period.period_id, [])),
        )
        for period in content_core.periods
    ]


def build_raw_transcript(period: Period, subtitle_lookup: dict[str, SubtitleUnit]) -> str | None:
    """把一个 period 覆盖的原始字幕按顺序拼接成纯文本。"""

    texts = [
        subtitle_lookup[item_id].text.strip()
        for item_id in period.subtitle_ids
        if item_id in subtitle_lookup and subtitle_lookup[item_id].text.strip()
    ]
    joined = " ".join(texts).strip()
    return joined or None


def build_single_period_context(
    *,
    period: Period,
    chunks: list[Chunk],
    subtitle_lookup: dict[str, SubtitleUnit],
    include_raw_transcript: bool,
    include_slide_images: bool,
    section_plan: PeriodSectionPlan | None = None,
    section_emphasis_plan: PeriodSectionEmphasisPlan | None = None,
    baseline_fragments: list[StrategyFragment] | None = None,
) -> SinglePeriodStrategyContext:
    """构造单 period 策略上下文。

    作用：
        为单个 period 收集摘要、原始字幕拼接文本和可追踪的字幕单元列表，
        供策略按需选择“全文视角”或“逐条引用视角”。

    关键输入输出：
        输入为 period、chunk、字幕索引和注入开关；
        输出为 `SinglePeriodStrategyContext`，其中 `subtitle_units`
        会在启用原始字幕注入时按 period 顺序带上原始字幕对象。
        `section_plan` 可选，用于策略按稳定锚点选择性填充内容；
        `baseline_fragments` 可选，用于非陈述策略读取同 period 已生成的基础正文。

    调用场景：
        `execute_strategies()` 在为逐 period 策略准备上下文变体时调用。
    """

    subtitle_units = (
        [subtitle_lookup[item_id] for item_id in period.subtitle_ids if item_id in subtitle_lookup]
        if include_raw_transcript
        else []
    )

    return SinglePeriodStrategyContext(
        period=period,
        content_briefs=build_content_briefs(period, chunks),
        raw_transcript=(
            build_raw_transcript(period, subtitle_lookup) if include_raw_transcript else None
        ),
        subtitle_units=subtitle_units,
        include_slide_images=include_slide_images,
        section_plan=section_plan,
        section_emphasis_plan=section_emphasis_plan,
        baseline_fragments=list(baseline_fragments or []),
    )


def build_section_planning_context(
    *,
    period: Period,
    chunks: list[Chunk],
    subtitle_lookup: dict[str, SubtitleUnit],
) -> SectionPlanningContext:
    """构造 period section planner 专用上下文。

    作用：
        为 base section planning 提供最小必要输入，只携带 period 摘要、
        chunk 摘要和可引用来源证据，避免把策略层自由文本块或展示层解释带入。

    关键输入输出：
        输入为 period、当前 period 的 chunks 和字幕索引；
        输出为 `SectionPlanningContext`，其中字幕和 slide 候选仅包含
        planner 规划边界与选源所需的稳定标识、定位字段和原始证据内容。

    调用场景：
        `build_period_section_plan()` 在调用 section planner 前使用。
    """

    return SectionPlanningContext(
        period=period,
        content_briefs=build_content_briefs(period, chunks),
        subtitle_references=[
            SectionPlanningSubtitleReference(
                subtitle_id=subtitle_lookup[item_id].subtitle_id,
                start_ts=subtitle_lookup[item_id].start_ts,
                end_ts=subtitle_lookup[item_id].end_ts,
                text=subtitle_lookup[item_id].text,
            )
            for item_id in period.subtitle_ids
            if item_id in subtitle_lookup
        ],
        slide_references=[
            SectionPlanningSlideReference(
                slide_id=item.slide_id,
                page_index=item.page_index,
                slide_type=item.slide_type,
                extracted_text=item.extracted_text,
                vlm_summary=item.vlm_summary,
                visual_entities=item.visual_entities,
                formula_notes=item.formula_notes,
            )
            for item in period.slide_units
        ],
    )


def build_all_periods_context(content_core: ContentCore) -> AllPeriodsStrategyContext:
    """构造全局策略上下文。"""

    return AllPeriodsStrategyContext(period_briefs=build_period_briefs(content_core))
