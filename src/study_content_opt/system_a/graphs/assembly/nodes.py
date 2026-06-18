"""学习材料组装节点模块。

作用：
    提供内容内核构建、策略编排、策略执行、片段整合和最终产物持久化相关节点函数。

调用场景：
    assembly 子图在运行时会依次调用这里的节点，完成第二层和第三层的主流程。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from study_content_opt.asset_urls import build_asset_url
from study_content_opt.config import AppSettings
from study_content_opt.course_registry import CourseRegistry, CourseRegistryError, CourseScope
from study_content_opt.domain.models import Chunk, ChunkType, SlideVisualContentType
from study_content_opt.material_editing import (
    MaterialLinePatchConflictError,
    MaterialLinePatchService,
)
from study_content_opt.providers.llm import build_text_model, resolve_model_route
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.providers.llm_writing_styles import resolve_llm_writing_style
from study_content_opt.providers.parallel import run_parallel
from study_content_opt.system_a.graphs.assembly.composition import (
    CompositionFailureError,
    build_mechanical_sections,
    compose_section_contributions_with_llm,
    compose_within_period_fragments_with_llm,
)
from study_content_opt.system_a.graphs.assembly.context_builders import (
    build_all_periods_context,
    build_chunk_lookup,
    build_section_planning_context,
    build_single_period_context,
)
from study_content_opt.system_a.graphs.assembly.markdown_normalization import (
    sanitize_markdown_text,
)
from study_content_opt.system_a.graphs.assembly.models import (
    AdaptivePeriodBlock,
    ComposedSection,
    ContentCore,
    ContributionRole,
    CourseOverview,
    LearningMaterial,
    PeriodMetadata,
    PeriodSectionEmphasisPlan,
    PeriodSectionPlan,
    PlannedSection,
    RawMaterialExplanationLayer,
    SectionContribution,
    SectionEmphasisReview,
    SectionExpansionBudget,
    SinglePeriodStrategyContext,
    StrategyFragment,
    StrategyPlan,
    StrategySlideProvenance,
    StrategySubtitleProvenance,
)
from study_content_opt.system_a.graphs.assembly.orchestration import plan_strategies_with_llm
from study_content_opt.system_a.graphs.assembly.ppt_line_insertion import (
    PPTInsertionSlideCandidate,
    PPTLineSnapshot,
    PPTPeriodInsertionContext,
    apply_ppt_insertions_to_current_snapshot,
    is_low_value_slide,
)
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_period_section_emphasis_review_prompt,
    build_period_section_planning_prompt,
    build_period_summary_prompt,
    build_ppt_line_insertion_prompt,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMPeriodSectionEmphasisReviewResponse,
    LLMPeriodSectionPlanResponse,
    LLMPeriodSummaryResponse,
    LLMPPTLineInsertionResponse,
)
from study_content_opt.system_a.graphs.assembly.strategies.overview import OverviewStrategy
from study_content_opt.system_a.graphs.assembly.strategies.raw_material_restatement import (
    RawMaterialExplanationBuilder,
)
from study_content_opt.system_a.graphs.assembly.strategies.registry import (
    StrategyRegistry,
    build_default_strategy_registry,
)
from study_content_opt.system_a.state import GraphState, resolve_output_dir

if TYPE_CHECKING:
    from study_content_opt.domain.models import Period, SubtitleUnit
    from study_content_opt.system_a.graphs.assembly.strategies.base import TeachingStrategy


_CITE_TAG_PATTERN = re.compile(r"\[cite:[^\]]+\]")
_FENCED_BLOCK_PATTERN = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_PATTERN = re.compile(r"`[^`]+`")
_MARKDOWN_HEADING_PATTERN = re.compile(r"^#{1,6}\s*", re.M)
_BLOCKQUOTE_MARKER_PATTERN = re.compile(r"^>\s?", re.M)
_IMAGE_PATTERN = re.compile(r"!\[[^\]]*]\([^)]*\)")
_LINK_PATTERN = re.compile(r"\[([^\]]+)]\([^)]*\)")
_EMPHASIS_PATTERN = re.compile(r"[*_~]")
_WHITESPACE_PATTERN = re.compile(r"\s+")
_CJK_CHARACTER_PATTERN = re.compile(r"[\u4e00-\u9fff]")
_LATIN_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+(?:[-_./][A-Za-z0-9]+)*")
_PERIOD_TEXT_COUNT_METHOD = "plain_text_mixed_units_v1"
_PERIOD_DURATION_ESTIMATION_METHOD = "fixed_rate_plain_text_mixed_units_v1"
_CORE_PERIOD_STRATEGY_NAMES = frozenset({"statement"})
_SECTION_PLAN_SINGLE_SECTION_SUBTITLE_THRESHOLD = 6
_SECTION_PLAN_SINGLE_SECTION_DURATION_THRESHOLD_SECONDS = 300.0
_SECTION_PLAN_LARGE_SECTION_SUBTITLE_RATIO = 0.7
_LOW_INFORMATION_CHUNK_TYPES = frozenset(
    {
        ChunkType.ADMINISTRATIVE,
        ChunkType.CLASSROOM_CHATTER,
        ChunkType.TRANSITION,
    }
)
_SECTION_EXPANSION_BUDGET_ORDER: dict[SectionExpansionBudget, int] = {
    "skip": 0,
    "one_paragraph": 1,
    "concise": 2,
    "normal": 3,
    "full": 4,
}
_SECTION_EXPANSIVE_STRATEGY_NAMES = frozenset(
    {
        "concept_motivation",
        "worked_example",
        "multi_perspective",
        "quiz",
        "faq",
        "rhetorical_question",
    }
)
_SECTION_LOW_BUDGETS = frozenset({"skip", "one_paragraph", "concise"})


@dataclass(frozen=True)
class _PeriodCompositionTaskResult:
    """承载单个 period 结构润色任务的结果。

    作用：
        让并行任务把段落结果、局部校验问题和失败标记一起返回，
        避免线程间共享可变列表。

    调用场景：
        `compose_fragments()` 并行执行 period 级结构润色后，用该对象统一归并结果。
    """

    sections: list[ComposedSection]
    issues: list[str]
    failed: bool = False


@dataclass(frozen=True)
class _PlannedPeriodCompositionTaskResult:
    """承载 section plan 驱动的单 period 组合结果。

    作用：
        让并行 composition 返回固定 base sections 和局部校验问题。

    调用场景：
        `compose_fragments()` 在存在 `period_section_plans` 时按 period 并行组合。
    """

    sections: list[ComposedSection]
    issues: list[str]
    failed: bool = False


@dataclass(frozen=True)
class _PeriodStrategyTaskSpec:
    """承载单个 period 策略任务的执行规格。

    作用：
        在主线程中先完成上下文构建与顺序编号，再把无共享写入依赖的执行信息传给 worker。

    调用场景：
        `execute_strategies()` 构造单 period 策略任务列表后，使用该对象生成并行任务。
    """

    period_index: int
    strategy_index: int
    period_id: str
    strategy_name: str
    strategy: TeachingStrategy
    context: SinglePeriodStrategyContext


@dataclass(frozen=True)
class _PeriodStrategyTaskResult:
    """承载单个 period 策略任务的执行结果。

    作用：
        让 worker 只返回自身生成的片段与顺序元数据，最终由主线程按既定顺序统一合并。

    调用场景：
        `execute_strategies()` 在并行执行 single-period 策略后使用该对象归并结果。
    """

    period_index: int
    strategy_index: int
    period_id: str
    strategy_name: str
    fragments: list[StrategyFragment]
    issues: list[str]
    warnings: list[str] | None = None


def build_content_core(state: GraphState, _: AppSettings) -> GraphState:
    """从图状态构造稳定内容内核。"""

    content_core = ContentCore(
        periods=state.get("periods", []),
        chunks=state.get("chunks", []),
    )
    mounted_slide_count = sum(len(period.slide_units) for period in content_core.periods)
    logger.info(
        "Built content core",
        period_count=len(content_core.periods),
        chunk_count=len(content_core.chunks),
        raw_slide_count=len(state.get("slide_units", [])),
        mounted_slide_count=mounted_slide_count,
    )
    return {"content_core": content_core}


def build_course_overview_strategy(settings: AppSettings) -> OverviewStrategy:
    """创建固定课程梗概策略实例。

    作用：
        为固定课程梗概节点提供可替换的策略创建边界，便于测试用桩对象避开真实 LLM。

    关键输入输出：
        输入为全局配置；输出为 `OverviewStrategy` 或等价测试桩对象。

    调用场景：
        `build_course_overview_layer()` 每次生成梗概前调用。
    """

    return OverviewStrategy(settings)


def _normalize_period_summary_text(summary: str) -> str:
    """清洗并校验固定 period 摘要文本。"""

    normalized = sanitize_markdown_text(summary).strip()
    if len(normalized) < 50 or len(normalized) > 300:
        raise RuntimeError("Period summary must be between 50 and 300 characters.")
    return normalized


def build_period_summary_layer(
    state: GraphState,
    settings: AppSettings,
) -> GraphState:
    """构造独立于普通策略编排的固定 period 摘要层。

    作用：
        为每个 period 固定生成一条摘要，并直接回写到稳定内容内核里的
        `period.period_summary` 字段，供后续固定层、策略层与 viewer 统一复用。

    关键输入输出：
        输入为已构造的 `content_core` 与字幕索引；输出为写回摘要后的 `content_core`。

    调用场景：
        assembly 子图在课程梗概和策略编排前调用，确保后续所有链路看到的是同一份
        固定 period 摘要，而不是临时占位文本。
    """

    content_core = state["content_core"]
    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    chunk_lookup = build_chunk_lookup(content_core.chunks)
    updated_periods: list[Period] = []

    for period in content_core.periods:
        context = build_single_period_context(
            period=period,
            chunks=chunk_lookup.get(period.period_id, []),
            subtitle_lookup=subtitle_lookup,
            include_raw_transcript=True,
            include_slide_images=False,
        )
        prompt = build_period_summary_prompt(context)
        response = invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMPeriodSummaryResponse,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name="period_summary",
            model_role="text",
            cache_input_payload={
                "period_id": period.period_id,
                "prompt": prompt,
            },
        )
        summary = _normalize_period_summary_text(response.summary)
        updated_periods.append(period.model_copy(update={"period_summary": summary}))
        logger.info(
            "Built fixed period summary",
            period_id=period.period_id,
            summary_length=len(summary),
        )

    return {
        "content_core": content_core.model_copy(update={"periods": updated_periods}),
    }


def build_course_overview_layer(
    state: GraphState,
    settings: AppSettings,
) -> GraphState:
    """构造独立于普通策略编排的课程梗概层。

    作用：
        固定执行全局 overview 生成逻辑，为新学习材料产出稳定课程背景，
        不让 LLM-A 决定是否启用该能力。

    关键输入输出：
        输入为已构造的 `content_core`；输出为 `course_overview`。

    调用场景：
        assembly 子图在策略编排前调用，后续渲染和 system_b 都读取该稳定字段。
    """

    content_core = state["content_core"]
    strategy = build_course_overview_strategy(settings)
    try:
        fragments = strategy.run(build_all_periods_context(content_core))
    except Exception as error:
        raise RuntimeError("Course overview generation failed.") from error

    overview_content = "\n\n".join(
        sanitize_markdown_text(fragment.content).strip()
        for fragment in fragments
        if fragment.content.strip()
    ).strip()
    if not overview_content:
        raise RuntimeError("Course overview generation failed: empty overview content.")

    overview = CourseOverview(
        content=overview_content,
        source_period_ids=[period.period_id for period in content_core.periods],
        generated_at=datetime.now(UTC).isoformat(),
    )
    logger.info(
        "Built course overview layer",
        source_period_count=len(overview.source_period_ids),
        content_length=len(overview.content),
    )
    return {"course_overview": overview}


def build_raw_material_explanation_layer(
    state: GraphState,
    settings: AppSettings,
) -> GraphState:
    """构造独立于正文策略的原始资料解释层。

    作用：
        逐个 period 生成字幕 explanation units，并把 slide canonical semantics
        组织进独立 companion 视图，避免这部分内容再伪装成正文策略片段。

    关键输入输出：
        输入为内容内核与原始字幕索引；输出为 `raw_material_explanation_layer`。

    调用场景：
        assembly 子图在策略编排前调用，作为 viewer 与 cite companion 的独立数据来源。
    """

    content_core = state["content_core"]
    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    chunk_lookup = build_chunk_lookup(content_core.chunks)
    builder = RawMaterialExplanationBuilder(settings)
    explanations = []
    for period in content_core.periods:
        context = build_single_period_context(
            period=period,
            chunks=chunk_lookup.get(period.period_id, []),
            subtitle_lookup=subtitle_lookup,
            include_raw_transcript=True,
            include_slide_images=False,
        )
        explanations.append(builder.build_period_explanation(context))
    return {"raw_material_explanation_layer": RawMaterialExplanationLayer(periods=explanations)}


def _normalize_period_section_plan(
    *,
    period: Period,
    response: LLMPeriodSectionPlanResponse,
    subtitle_lookup: dict[str, SubtitleUnit],
    chunks: list[Chunk] | None = None,
    issues: list[str],
) -> PeriodSectionPlan:
    """校验并规范化单个 period 的 section plan。

    作用：
        过滤非法 period/source id，生成稳定 section id，并记录非阻断 validation issue。

    关键输入输出：
        输入为当前 period、LLM planner 响应和字幕索引；输出为可落盘的 `PeriodSectionPlan`。

    调用场景：
        `build_period_section_plan()` 在每次 LLM 调用后使用。
    """

    valid_subtitle_ids = set(period.subtitle_ids) & set(subtitle_lookup)
    valid_slide_ids = {item.slide_id for item in period.slide_units}
    seen_orders: set[int] = set()
    planned_sections: list[PlannedSection] = []
    for item in sorted(response.sections, key=lambda section: section.order):
        if item.period_id != period.period_id:
            issues.append(
                "Section plan contains mismatched period id: "
                f"expected={period.period_id}, actual={item.period_id}"
            )
            continue
        if item.order in seen_orders:
            issues.append(
                "Section plan contains duplicate order: "
                f"period_id={period.period_id}, order={item.order}"
            )
            continue
        seen_orders.add(item.order)
        invalid_subtitle_ids = [
            source_id
            for source_id in item.source_subtitle_ids
            if source_id not in valid_subtitle_ids
        ]
        invalid_slide_ids = [
            source_id for source_id in item.source_slide_ids if source_id not in valid_slide_ids
        ]
        if invalid_subtitle_ids:
            issues.append(
                "Section plan provenance contains unknown subtitle ids: "
                f"period_id={period.period_id}, ids={', '.join(invalid_subtitle_ids)}"
            )
        if invalid_slide_ids:
            issues.append(
                "Section plan provenance contains unknown slide ids: "
                f"period_id={period.period_id}, ids={', '.join(invalid_slide_ids)}"
            )
        stable_section_id = f"section_{period.period_id}_{len(planned_sections) + 1:03d}"
        planned_sections.append(
            PlannedSection(
                section_id=stable_section_id,
                period_id=period.period_id,
                order=len(planned_sections) + 1,
                title=item.title.strip() or period.title,
                learning_goal=item.learning_goal.strip() or period.teaching_goal,
                section_role=item.section_role,
                topic_label=item.topic_label.strip() if item.topic_label else None,
                facets=[facet.strip() for facet in item.facets if facet.strip()],
                source_subtitle_ids=[
                    source_id
                    for source_id in item.source_subtitle_ids
                    if source_id in valid_subtitle_ids
                ],
                source_slide_ids=[
                    source_id for source_id in item.source_slide_ids if source_id in valid_slide_ids
                ],
                boundary_rationale=item.boundary_rationale.strip()
                or "该 section 是完成当前 period 学习目标的一个过程锚点。",
            )
        )
    if not planned_sections:
        issues.append(
            "Section planner returned no usable sections; generated fallback section: "
            f"period_id={period.period_id}"
        )
        planned_sections.append(
            PlannedSection(
                section_id=f"section_{period.period_id}_001",
                period_id=period.period_id,
                order=1,
                title=period.title,
                learning_goal=period.teaching_goal,
                section_role="exposition",
                source_subtitle_ids=[
                    source_id
                    for source_id in period.subtitle_ids
                    if source_id in valid_subtitle_ids
                ],
                source_slide_ids=[source_id for source_id in valid_slide_ids],
                boundary_rationale="planner 未返回可用划分，系统保留单一主线锚点兜底。",
            )
        )
    _record_section_plan_emphasis_issues(
        period=period,
        planned_sections=planned_sections,
        valid_subtitle_ids=valid_subtitle_ids,
        chunks=chunks or [],
        issues=issues,
    )
    return PeriodSectionPlan(period_id=period.period_id, sections=planned_sections)


def _record_section_plan_emphasis_issues(
    *,
    period: Period,
    planned_sections: list[PlannedSection],
    valid_subtitle_ids: set[str],
    chunks: list[Chunk],
    issues: list[str],
) -> None:
    """记录 section 重点分配相关的非阻断提醒。

    作用：
        只对明显过粗、来源不足或低信息内容独立成段的情况写入 issue，
        不改写 planner 已产出的 section plan。

    关键输入输出：
        输入为规范化后的 section、period 来源范围和 chunk 覆盖；输出为追加到
        `issues` 的可观测提醒。

    调用场景：
        `_normalize_period_section_plan()` 完成基本来源过滤后调用。
    """

    period_duration = period.end_ts - period.start_ts
    is_large_period = (
        len(period.subtitle_ids) >= _SECTION_PLAN_SINGLE_SECTION_SUBTITLE_THRESHOLD
        or period_duration >= _SECTION_PLAN_SINGLE_SECTION_DURATION_THRESHOLD_SECONDS
    )
    if len(planned_sections) == 1 and is_large_period:
        issues.append(
            "Section planner produced a single section for a large period and may miss "
            "teacher emphasis allocation: "
            f"period_id={period.period_id}, subtitle_count={len(period.subtitle_ids)}, "
            f"duration_seconds={period_duration:.1f}"
        )

    valid_subtitle_count = len(valid_subtitle_ids)
    for section in planned_sections:
        section_subtitle_ids = set(section.source_subtitle_ids) & valid_subtitle_ids
        if not section_subtitle_ids and not section.source_slide_ids:
            issues.append(
                "Section plan item has no valid planning sources: "
                f"period_id={period.period_id}, section_id={section.section_id}"
            )
        if (
            valid_subtitle_count > 0
            and len(planned_sections) > 1
            and len(section_subtitle_ids) / valid_subtitle_count
            >= _SECTION_PLAN_LARGE_SECTION_SUBTITLE_RATIO
        ):
            issues.append(
                "Section plan item covers most subtitles and may collapse multiple "
                "teacher emphasis points: "
                f"period_id={period.period_id}, section_id={section.section_id}, "
                f"covered_subtitle_count={len(section_subtitle_ids)}, "
                f"period_subtitle_count={valid_subtitle_count}"
            )
        _record_low_information_section_issue(
            period=period,
            section=section,
            section_subtitle_ids=section_subtitle_ids,
            chunks=chunks,
            issues=issues,
        )


def _record_low_information_section_issue(
    *,
    period: Period,
    section: PlannedSection,
    section_subtitle_ids: set[str],
    chunks: list[Chunk],
    issues: list[str],
) -> None:
    """在 section 稳定映射到低信息 chunk 时记录提醒。

    作用：
        通过 chunk 覆盖关系保守判断某个 base section 是否主要承载行政、
        闲聊或转场内容，避免把课堂噪声误作为主线学习锚点。

    关键输入输出：
        输入为单个 section 的字幕来源和当前 period 的 chunks；输出为可选 issue。

    调用场景：
        `_record_section_plan_emphasis_issues()` 遍历 planned sections 时使用。
    """

    if not section_subtitle_ids or not chunks:
        return
    overlapping_chunks = [
        chunk for chunk in chunks if section_subtitle_ids & set(chunk.subtitle_ids)
    ]
    if not overlapping_chunks:
        return
    low_information_chunks = [
        chunk for chunk in overlapping_chunks if chunk.chunk_type in _LOW_INFORMATION_CHUNK_TYPES
    ]
    if len(low_information_chunks) != len(overlapping_chunks):
        return
    chunk_types = ", ".join(sorted({chunk.chunk_type.value for chunk in low_information_chunks}))
    issues.append(
        "Section plan item is primarily backed by low-information chunk types: "
        f"period_id={period.period_id}, section_id={section.section_id}, "
        f"chunk_types={chunk_types}"
    )


def build_period_section_plan(state: GraphState, settings: AppSettings) -> GraphState:
    """为每个 period 生成稳定 base section plan。

    作用：
        在普通策略执行前建立 period 内学习目标锚点，使策略和 composer 都围绕
        同一组 base sections 工作。

    关键输入输出：
        输入为 `content_core` 和字幕索引；输出为 `period_section_plans`。

    调用场景：
        assembly 子图在原始资料解释层之后、策略编排与执行之前调用。
    """

    content_core = state["content_core"]
    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    chunk_lookup = build_chunk_lookup(content_core.chunks)
    issues = list(state.get("validation_issues", []))
    plans: list[PeriodSectionPlan] = []
    for period in content_core.periods:
        context = build_section_planning_context(
            period=period,
            chunks=chunk_lookup.get(period.period_id, []),
            subtitle_lookup=subtitle_lookup,
        )
        route = resolve_model_route(
            settings,
            model_role="text",
            operation_name="period_section_plan",
        )
        writing_style = resolve_llm_writing_style(
            settings,
            operation_name="period_section_plan",
            model_role="text",
            route_override=route,
        )
        prompt = build_period_section_planning_prompt(
            context=context,
            style_instruction=writing_style.style_instruction,
        )
        response = invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMPeriodSectionPlanResponse,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name="period_section_plan",
            model_role="text",
            cache_input_payload={
                "period_id": period.period_id,
                "prompt": prompt,
                "writing_style": writing_style.to_cache_payload(),
            },
        )
        plans.append(
            _normalize_period_section_plan(
                period=period,
                response=response,
                subtitle_lookup=subtitle_lookup,
                chunks=chunk_lookup.get(period.period_id, []),
                issues=issues,
            )
        )
        logger.info(
            "Built period section plan",
            period_id=period.period_id,
            section_count=len(plans[-1].sections),
        )
    return {
        "period_section_plans": plans,
        "validation_issues": issues,
    }


def review_period_section_emphasis(state: GraphState, settings: AppSettings) -> GraphState:
    """为每个 period 的 planned sections 生成强调度与展开预算审校。

    作用：
        在策略执行前把老师侧重点、证据强度和 section 级策略预算固化为结构化契约。

    关键输入输出：
        输入为 content core、period section plans、字幕和全局老师侧重点；
        输出为 `period_section_emphasis_plans` 以及新增 warning/issue。

    调用场景：
        assembly 子图在 `build_period_section_plan` 之后、策略编排和执行之前调用。
    """

    content_core = state["content_core"]
    section_plan_lookup = _build_period_section_plan_lookup(state.get("period_section_plans", []))
    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    chunk_lookup = build_chunk_lookup(content_core.chunks)
    registry = build_default_strategy_registry(settings)
    strategy_catalog_text = registry.build_catalog_for_prompt(input_scope="single_period")
    registered_strategy_names = registry.names()
    issues = list(state.get("validation_issues", []))
    generation_warnings = list(state.get("generation_warnings", []))
    global_teacher_emphasis = (
        state.get("course_overview").content if state.get("course_overview") else ""
    )
    plans: list[PeriodSectionEmphasisPlan] = []
    for period in content_core.periods:
        section_plan = section_plan_lookup.get(period.period_id)
        if section_plan is None:
            warning = (
                "Section emphasis review skipped because section plan is missing: "
                f"period_id={period.period_id}"
            )
            issues.append(warning)
            generation_warnings.append(warning)
            continue
        context = build_section_planning_context(
            period=period,
            chunks=chunk_lookup.get(period.period_id, []),
            subtitle_lookup=subtitle_lookup,
        )
        route = resolve_model_route(
            settings,
            model_role="text",
            operation_name="period_section_emphasis_review",
        )
        writing_style = resolve_llm_writing_style(
            settings,
            operation_name="period_section_emphasis_review",
            model_role="text",
            route_override=route,
        )
        prompt = build_period_section_emphasis_review_prompt(
            context=context,
            section_plan=section_plan,
            strategy_catalog_text=strategy_catalog_text,
            global_teacher_emphasis=global_teacher_emphasis,
            style_instruction=writing_style.style_instruction,
        )
        response = invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMPeriodSectionEmphasisReviewResponse,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name="period_section_emphasis_review",
            model_role="text",
            cache_input_payload={
                "period_id": period.period_id,
                "prompt": prompt,
                "writing_style": writing_style.to_cache_payload(),
            },
        )
        if not isinstance(response, LLMPeriodSectionEmphasisReviewResponse):
            warning = (
                "Section emphasis review received unexpected response schema; "
                f"using conservative defaults: period_id={period.period_id}, "
                f"response_type={type(response).__name__}"
            )
            issues.append(warning)
            generation_warnings.append(warning)
            response = LLMPeriodSectionEmphasisReviewResponse()
        normalized_plan, warnings = _normalize_period_section_emphasis_plan(
            period=period.period_id,
            plan=section_plan,
            response=response,
            registered_strategy_names=registered_strategy_names,
        )
        plans.append(normalized_plan)
        issues.extend(warnings)
        generation_warnings.extend(warnings)
        logger.info(
            "Built period section emphasis review",
            period_id=period.period_id,
            section_count=len(normalized_plan.sections),
            warning_count=len(warnings),
        )

    return {
        "period_section_emphasis_plans": plans,
        "validation_issues": issues,
        "generation_warnings": generation_warnings,
    }


def build_period_section_emphasis_review(
    state: GraphState,
    settings: AppSettings,
) -> GraphState:
    """兼容旧命名的 section emphasis review 节点包装函数。"""

    return review_period_section_emphasis(state, settings)


def orchestrate_strategies(state: GraphState, settings: AppSettings) -> GraphState:
    """使用 LLM-A 为当前内容内核生成策略计划。"""

    content_core = state["content_core"]
    registry = build_default_strategy_registry(settings)
    logger.info(
        "Starting strategy orchestration",
        period_count=len(content_core.periods),
        chunk_count=len(content_core.chunks),
        strategy_count=len(registry.names()),
    )
    strategy_plan = plan_strategies_with_llm(
        content_core=content_core,
        registry=registry,
        settings=settings,
    )
    assigned_count = sum(1 for names in strategy_plan.period_strategy_map.values() if names)
    logger.info(
        "Orchestrated strategies",
        global_strategy_count=len(strategy_plan.global_strategy_names),
        assigned_period_count=assigned_count,
        total_period_strategy_count=sum(
            len(names) for names in strategy_plan.period_strategy_map.values()
        ),
    )
    return {"strategy_plan": strategy_plan}


def _build_period_section_plan_lookup(
    plans: list[PeriodSectionPlan],
) -> dict[str, PeriodSectionPlan]:
    """按 period_id 建立 section plan 查找表。

    作用：
        让策略执行、contribution 适配和 composition 都能快速读取当前 period 的计划。

    关键输入输出：
        输入为 section plan 列表；输出为 period_id 到 plan 的映射。

    调用场景：
        `execute_strategies()` 和 `compose_fragments()` 入口处调用。
    """

    return {plan.period_id: plan for plan in plans}


def _build_period_section_emphasis_plan_lookup(
    plans: list[PeriodSectionEmphasisPlan],
) -> dict[str, PeriodSectionEmphasisPlan]:
    """按 period_id 建立 section emphasis review 查找表。

    作用：
        让策略执行和 composer 前过滤器能快速读取当前 period 的预算契约。

    关键输入输出：
        输入为 review plan 列表；输出为 period_id 到 review plan 的映射。

    调用场景：
        `execute_strategies()` 与 `compose_fragments()` 入口处调用。
    """

    return {plan.period_id: plan for plan in plans}


def _clamp_section_budget(
    *,
    budget: SectionExpansionBudget,
    maximum: SectionExpansionBudget,
) -> SectionExpansionBudget:
    """把展开预算限制到不超过指定档位。"""

    if _SECTION_EXPANSION_BUDGET_ORDER[budget] <= _SECTION_EXPANSION_BUDGET_ORDER[maximum]:
        return budget
    return maximum


def _normalize_strategy_name_list(
    *,
    names: list[str],
    registered_strategy_names: set[str],
    warning_prefix: str,
    warnings: list[str],
) -> list[str]:
    """清洗 LLM 返回的策略名列表，只保留已注册策略。"""

    normalized: list[str] = []
    for raw_name in names:
        strategy_name = raw_name.strip()
        if not strategy_name:
            continue
        if strategy_name not in registered_strategy_names:
            warnings.append(f"{warning_prefix}: unknown strategy={strategy_name}")
            continue
        if strategy_name not in normalized:
            normalized.append(strategy_name)
    return normalized


def _default_section_emphasis_review(
    *,
    section: PlannedSection,
    registered_strategy_names: set[str],
    reason: str,
) -> SectionEmphasisReview:
    """为缺失 review 的 section 构造保守默认预算。"""

    allowed = ["statement"] if "statement" in registered_strategy_names else []
    disallowed = sorted(_SECTION_EXPANSIVE_STRATEGY_NAMES & registered_strategy_names)
    return SectionEmphasisReview(
        period_id=section.period_id,
        section_id=section.section_id,
        emphasis_level="low",
        evidence_strength="weak",
        expansion_budget="one_paragraph",
        allowed_strategy_names=allowed,
        disallowed_strategy_names=disallowed,
        rationale=reason,
        warnings=[reason],
        clamp_reasons=[reason],
    )


def _normalize_period_section_emphasis_plan(
    *,
    period: str,
    plan: PeriodSectionPlan,
    response: LLMPeriodSectionEmphasisReviewResponse,
    registered_strategy_names: list[str],
) -> tuple[PeriodSectionEmphasisPlan, list[str]]:
    """清洗并兜底单个 period 的 section emphasis review。

    作用：
        让 LLM review 输出只覆盖已有 planned sections，只使用已注册策略名，
        并对缺失项和无来源项做保守预算夹断。

    关键输入输出：
        输入为 section plan、LLM 响应和策略注册表；
        输出为可落盘的 `PeriodSectionEmphasisPlan` 与新增 warning 列表。

    调用场景：
        `review_period_section_emphasis()` 调用 LLM 后使用；单元测试也直接覆盖该函数。
    """

    warnings: list[str] = []
    registered_names = {name.strip() for name in registered_strategy_names if name.strip()}
    section_by_id = {section.section_id: section for section in plan.sections}
    raw_review_by_section_id = {}
    for item in response.sections:
        section_id = item.section_id.strip()
        if section_id not in section_by_id:
            warnings.append(
                "Section emphasis review ignored unknown section: "
                f"period_id={period}, section_id={section_id}"
            )
            continue
        if section_id in raw_review_by_section_id:
            warnings.append(
                "Section emphasis review ignored duplicate section: "
                f"period_id={period}, section_id={section_id}"
            )
            continue
        raw_review_by_section_id[section_id] = item

    reviews: list[SectionEmphasisReview] = []
    for section in sorted(plan.sections, key=lambda item: item.order):
        raw_review = raw_review_by_section_id.get(section.section_id)
        if raw_review is None:
            reason = (
                "Section emphasis review missing review; using conservative default: "
                f"period_id={period}, section_id={section.section_id}"
            )
            warnings.append(reason)
            reviews.append(
                _default_section_emphasis_review(
                    section=section,
                    registered_strategy_names=registered_names,
                    reason=reason,
                )
            )
            continue

        review_warnings: list[str] = []
        allowed = _normalize_strategy_name_list(
            names=list(raw_review.allowed_strategy_names),
            registered_strategy_names=registered_names,
            warning_prefix=(
                "Section emphasis review ignored unknown allowed strategy "
                f"period_id={period}, section_id={section.section_id}"
            ),
            warnings=warnings,
        )
        disallowed = _normalize_strategy_name_list(
            names=list(raw_review.disallowed_strategy_names),
            registered_strategy_names=registered_names,
            warning_prefix=(
                "Section emphasis review ignored unknown disallowed strategy "
                f"period_id={period}, section_id={section.section_id}"
            ),
            warnings=warnings,
        )
        budget = raw_review.expansion_budget
        evidence_strength = raw_review.evidence_strength
        emphasis_level = raw_review.emphasis_level
        clamp_reasons: list[str] = []
        if not section.source_subtitle_ids and not section.source_slide_ids:
            evidence_strength = "weak"
            budget = _clamp_section_budget(budget=budget, maximum="one_paragraph")
            reason = (
                "Section emphasis review clamped because section has no valid sources: "
                f"period_id={period}, section_id={section.section_id}"
            )
            clamp_reasons.append(reason)
            review_warnings.append(reason)
        if budget in _SECTION_LOW_BUDGETS:
            disallowed = sorted(
                set(disallowed) | (_SECTION_EXPANSIVE_STRATEGY_NAMES & registered_names)
            )
            if not allowed and "statement" in registered_names and budget != "skip":
                allowed = ["statement"]
        reviews.append(
            SectionEmphasisReview(
                period_id=period,
                section_id=section.section_id,
                emphasis_level=emphasis_level,
                evidence_strength=evidence_strength,
                expansion_budget=budget,
                allowed_strategy_names=allowed,
                disallowed_strategy_names=disallowed,
                rationale=raw_review.rationale.strip(),
                warnings=review_warnings,
                clamp_reasons=clamp_reasons,
            )
        )
        warnings.extend(review_warnings)

    return PeriodSectionEmphasisPlan(
        period_id=period, sections=reviews, warnings=warnings
    ), warnings


def _default_contribution_role(fragment: StrategyFragment) -> ContributionRole:
    """根据策略片段推断 section contribution 的默认角色。

    作用：
        为尚未原生输出 `contribution_role` 的旧策略提供受控回退值。

    关键输入输出：
        输入为策略 fragment；输出为合法 `ContributionRole`。

    调用场景：
        `_build_section_contributions_from_fragments()` 适配旧 fragment 时调用。
    """

    if fragment.strategy_name == "rhetorical_question":
        return "rhetorical_check"
    if fragment.strategy_name in {"intuitive_explanation", "multi_perspective"}:
        return "supplement"
    if fragment.strategy_name == "statement":
        return "mainline"
    if "例" in fragment.content_type or "案例" in fragment.content_type:
        return "example"
    if "误区" in fragment.content_type or "辨析" in fragment.content_type:
        return "clarification"
    return "supplement"


def _select_section_for_fragment(
    *,
    fragment: StrategyFragment,
    plan: PeriodSectionPlan,
) -> PlannedSection | None:
    """为旧 fragment 选择最合适的 planned section。

    作用：
        在策略尚未完全迁移到 section-scoped 输出时，根据显式 section id 或来源重叠
        提供兼容挂载，避免阻断第一版链路。

    关键输入输出：
        输入为 fragment 和当前 period 的 section plan；输出为命中的 `PlannedSection`。

    调用场景：
        `_build_section_contributions_from_fragments()` 适配旧策略产物时调用。
    """

    if fragment.target_section_id:
        for section in plan.sections:
            if section.section_id == fragment.target_section_id:
                return section
        return None

    best_section: PlannedSection | None = None
    best_score = 0
    fragment_subtitles = set(fragment.source_subtitle_ids)
    fragment_slides = set(fragment.source_slide_ids)
    for section in plan.sections:
        score = len(fragment_subtitles & set(section.source_subtitle_ids)) + len(
            fragment_slides & set(section.source_slide_ids)
        )
        if score > best_score:
            best_score = score
            best_section = section
    if best_section is not None:
        return best_section
    return plan.sections[0] if plan.sections else None


def _build_section_contributions_from_fragments(
    *,
    fragments: list[StrategyFragment],
    plan_lookup: dict[str, PeriodSectionPlan],
    emphasis_plan_lookup: dict[str, PeriodSectionEmphasisPlan],
    issues: list[str],
    generation_warnings: list[str],
) -> list[SectionContribution]:
    """把普通 fragment 适配为 section-scoped contributions。

    作用：
        为新 section 级 composer 提供输入，同时保留旧策略 fragment 的 cite/provenance 链路。

    关键输入输出：
        输入为已分配 cite id 的 fragments 和 section plan；输出为 contributions 列表。

    调用场景：
        `execute_strategies()` 完成策略执行和 cite id 分配后调用。
    """

    contributions: list[SectionContribution] = []
    for fragment in fragments:
        if (
            fragment.period_id is None
            or fragment.composition_mode == "preserve_as_interactive_block"
        ):
            continue
        plan = plan_lookup.get(fragment.period_id)
        if plan is None:
            continue
        section = _select_section_for_fragment(fragment=fragment, plan=plan)
        if section is None:
            issues.append(
                "Strategy fragment cannot be assigned to any planned section: "
                f"period_id={fragment.period_id}, strategy={fragment.strategy_name}"
            )
            continue
        emphasis_plan = emphasis_plan_lookup.get(fragment.period_id)
        if emphasis_plan is not None:
            section_review = next(
                (item for item in emphasis_plan.sections if item.section_id == section.section_id),
                None,
            )
            if section_review is not None:
                if section_review.expansion_budget == "skip":
                    warning = (
                        "Skipping contribution for skip-budget section: "
                        f"period_id={fragment.period_id}, strategy={fragment.strategy_name}, "
                        f"section_id={section.section_id}"
                    )
                    generation_warnings.append(warning)
                    issues.append(warning)
                    continue
                if section_review.allowed_strategy_names and (
                    fragment.strategy_name not in section_review.allowed_strategy_names
                ):
                    warning = (
                        "Skipping contribution not allowed by section emphasis review: "
                        f"period_id={fragment.period_id}, strategy={fragment.strategy_name}, "
                        f"section_id={section.section_id}"
                    )
                    generation_warnings.append(warning)
                    issues.append(warning)
                    continue
                if fragment.strategy_name in section_review.disallowed_strategy_names:
                    warning = (
                        "Skipping contribution explicitly disallowed by section emphasis review: "
                        f"period_id={fragment.period_id}, strategy={fragment.strategy_name}, "
                        f"section_id={section.section_id}"
                    )
                    generation_warnings.append(warning)
                    issues.append(warning)
                    continue
                if (
                    section_review.expansion_budget == "one_paragraph"
                    and fragment.strategy_name in _SECTION_EXPANSIVE_STRATEGY_NAMES
                ):
                    warning = (
                        "Skipping expansive contribution for one_paragraph section: "
                        f"period_id={fragment.period_id}, strategy={fragment.strategy_name}, "
                        f"section_id={section.section_id}"
                    )
                    generation_warnings.append(warning)
                    issues.append(warning)
                    continue
        if fragment.target_section_id is None and fragment.strategy_name != "statement":
            warning = (
                "Section contribution compatibility adapter used: "
                f"period_id={fragment.period_id}, strategy={fragment.strategy_name}, "
                f"section_id={section.section_id}"
            )
            generation_warnings.append(warning)
            issues.append(warning)
        contribution_id = f"C{len(contributions) + 1:04d}"
        contributions.append(
            SectionContribution(
                contribution_id=contribution_id,
                period_id=fragment.period_id,
                section_id=section.section_id,
                strategy_name=fragment.strategy_name,
                contribution_role=fragment.contribution_role
                or _default_contribution_role(fragment),
                content=fragment.content,
                source_subtitle_ids=list(fragment.source_subtitle_ids),
                source_slide_ids=list(fragment.source_slide_ids),
                source_subtitles=list(fragment.source_subtitles),
                source_slides=list(fragment.source_slides),
                source_fragment_ids=[fragment.cite_id] if fragment.cite_id else [],
            )
        )
    return contributions


def execute_strategies(state: GraphState, settings: AppSettings) -> GraphState:
    """按照策略计划执行全部教学策略。

    作用：
        先串行执行全局策略，再对 single-period 策略做可控并行执行，同时保留原有结果顺序。

    关键输入输出：
        输入为内容内核、策略计划与字幕/slide 辅助数据，输出为按既定顺序归并后的策略片段列表。

    调用场景：
        assembly 子图在完成 LLM-A 编排后调用，是策略产物进入后续结构润色前的主执行节点。
    """

    content_core = state["content_core"]
    strategy_plan = state["strategy_plan"]
    registry = build_default_strategy_registry(settings)
    chunk_lookup = build_chunk_lookup(content_core.chunks)
    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    section_plan_lookup = _build_period_section_plan_lookup(state.get("period_section_plans", []))
    emphasis_plan_lookup = _build_period_section_emphasis_plan_lookup(
        state.get("period_section_emphasis_plans", [])
    )
    all_periods_context = build_all_periods_context(content_core)
    logger.info(
        "Starting strategy execution",
        global_strategy_count=len(strategy_plan.global_strategy_names),
        period_count=len(content_core.periods),
        allow_strategy_raw_transcript=settings.allow_strategy_raw_transcript,
        allow_strategy_slide_images=settings.allow_strategy_slide_images,
        max_parallel_calls=settings.llm_max_parallel_calls,
    )
    logger.info(
        "Prepared all-periods strategy context",
        period_brief_count=len(all_periods_context.period_briefs),
        period_ids=[item.period.period_id for item in all_periods_context.period_briefs],
    )

    fragments = []
    issues = list(state.get("validation_issues", []))
    generation_warnings = list(state.get("generation_warnings", []))
    for strategy_name in strategy_plan.global_strategy_names:
        strategy = registry.get(strategy_name)
        logger.info(
            "Executing global strategy",
            strategy_name=strategy_name,
            input_scope=strategy.input_scope,
            output_placement=strategy.output_placement,
            requires_raw_transcript=getattr(strategy, "requires_raw_transcript", False),
            requires_slide_images=getattr(strategy, "requires_slide_images", False),
        )
        produced_fragments = strategy.run(all_periods_context)
        fragments.extend(produced_fragments)
        logger.info(
            "Executed global strategy",
            strategy_name=strategy_name,
            fragment_count=len(produced_fragments),
            cumulative_fragment_count=len(fragments),
        )

    period_strategy_entries: list[tuple[int, Period, list[str]]] = []
    for period_index, period in enumerate(content_core.periods):
        strategy_names = strategy_plan.period_strategy_map.get(period.period_id, [])
        if "statement" in registry.names():
            strategy_names = [name for name in strategy_names if name != "statement"]
            strategy_names.insert(0, "statement")
        if not strategy_names:
            logger.debug("No strategies assigned for period", period_id=period.period_id)
            continue
        period_strategy_entries.append((period_index, period, strategy_names))

    statement_task_specs: list[_PeriodStrategyTaskSpec] = []
    for period_index, period, strategy_names in period_strategy_entries:
        context_cache: dict[tuple[bool, bool], SinglePeriodStrategyContext] = {}
        logger.info(
            "Preparing statement baseline strategy for parallel execution",
            period_id=period.period_id,
            period_title=period.title,
            strategy_names=strategy_names,
            chunk_count=len(chunk_lookup.get(period.period_id, [])),
            slide_count=len(period.slide_units),
            subtitle_count=len(period.subtitle_ids),
        )
        for strategy_index, strategy_name in enumerate(strategy_names):
            if strategy_name != "statement":
                continue
            strategy = registry.get(strategy_name)
            include_raw_transcript = settings.allow_strategy_raw_transcript and getattr(
                strategy, "requires_raw_transcript", False
            )
            include_slide_images = settings.allow_strategy_slide_images and getattr(
                strategy, "requires_slide_images", False
            )
            cache_key = (include_raw_transcript, include_slide_images)
            if cache_key not in context_cache:
                logger.info(
                    "Building strategy context variant",
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    include_raw_transcript=include_raw_transcript,
                    include_slide_images=include_slide_images,
                )
                context_kwargs = {
                    "period": period,
                    "chunks": chunk_lookup.get(period.period_id, []),
                    "subtitle_lookup": subtitle_lookup,
                    "include_raw_transcript": include_raw_transcript,
                    "include_slide_images": include_slide_images,
                    "section_plan": section_plan_lookup.get(period.period_id),
                }
                section_emphasis_plan = emphasis_plan_lookup.get(period.period_id)
                if section_emphasis_plan is not None:
                    context_kwargs["section_emphasis_plan"] = section_emphasis_plan
                context_cache[cache_key] = build_single_period_context(**context_kwargs)
                built_context = context_cache[cache_key]
                logger.info(
                    "Built strategy context variant",
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    include_raw_transcript=include_raw_transcript,
                    include_slide_images=include_slide_images,
                    raw_transcript_length=(
                        len(built_context.raw_transcript)
                        if built_context.raw_transcript is not None
                        else 0
                    ),
                    chunk_summary_count=len(built_context.content_briefs.chunk_summaries),
                    slide_count=len(built_context.period.slide_units),
                )
            else:
                logger.info(
                    "Reusing cached strategy context variant",
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    include_raw_transcript=include_raw_transcript,
                    include_slide_images=include_slide_images,
                )
            context = context_cache[cache_key]
            logger.info(
                "Queueing period strategy",
                period_id=period.period_id,
                strategy_name=strategy_name,
                input_scope=strategy.input_scope,
                output_placement=strategy.output_placement,
                requires_raw_transcript=getattr(strategy, "requires_raw_transcript", False),
                requires_slide_images=getattr(strategy, "requires_slide_images", False),
                include_raw_transcript=include_raw_transcript,
                include_slide_images=include_slide_images,
                raw_transcript_length=(
                    len(context.raw_transcript) if context.raw_transcript is not None else 0
                ),
                slide_count=len(context.period.slide_units),
            )
            statement_task_specs.append(
                _PeriodStrategyTaskSpec(
                    period_index=period_index,
                    strategy_index=strategy_index,
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    strategy=strategy,
                    context=context,
                )
            )

    # 第一档并行方案直接复用 registry 中的策略实例，默认假设策略对象是可重入的。
    # 已知缺陷：如果某个策略在 `self` 上保存运行时可变状态，跨 period 并行时可能互相污染。
    # 第二档更稳的方案是把 registry 改为工厂化注册表，为每个任务提供独立策略实例。
    statement_results = run_parallel(
        tasks=[
            lambda spec=spec: _execute_single_period_strategy_task(spec)
            for spec in statement_task_specs
        ],
        max_workers=settings.llm_max_parallel_calls,
    )
    statement_baseline_by_period_id: dict[str, list[StrategyFragment]] = {
        result.period_id: list(result.fragments)
        for result in statement_results
        if result.strategy_name == "statement"
    }

    non_statement_task_specs: list[_PeriodStrategyTaskSpec] = []
    for period_index, period, strategy_names in period_strategy_entries:
        context_cache: dict[tuple[bool, bool], SinglePeriodStrategyContext] = {}
        baseline_fragments = statement_baseline_by_period_id.get(period.period_id, [])
        logger.info(
            "Preparing non-statement period strategies for parallel execution",
            period_id=period.period_id,
            period_title=period.title,
            strategy_names=[name for name in strategy_names if name != "statement"],
            baseline_fragment_count=len(baseline_fragments),
            chunk_count=len(chunk_lookup.get(period.period_id, [])),
            slide_count=len(period.slide_units),
            subtitle_count=len(period.subtitle_ids),
        )
        for strategy_index, strategy_name in enumerate(strategy_names):
            if strategy_name == "statement":
                continue
            strategy = registry.get(strategy_name)
            include_raw_transcript = settings.allow_strategy_raw_transcript and getattr(
                strategy, "requires_raw_transcript", False
            )
            include_slide_images = settings.allow_strategy_slide_images and getattr(
                strategy, "requires_slide_images", False
            )
            cache_key = (include_raw_transcript, include_slide_images)
            if cache_key not in context_cache:
                logger.info(
                    "Building baseline-aware strategy context variant",
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    include_raw_transcript=include_raw_transcript,
                    include_slide_images=include_slide_images,
                    baseline_fragment_count=len(baseline_fragments),
                )
                context_kwargs = {
                    "period": period,
                    "chunks": chunk_lookup.get(period.period_id, []),
                    "subtitle_lookup": subtitle_lookup,
                    "include_raw_transcript": include_raw_transcript,
                    "include_slide_images": include_slide_images,
                    "section_plan": section_plan_lookup.get(period.period_id),
                    "baseline_fragments": baseline_fragments,
                }
                section_emphasis_plan = emphasis_plan_lookup.get(period.period_id)
                if section_emphasis_plan is not None:
                    context_kwargs["section_emphasis_plan"] = section_emphasis_plan
                context_cache[cache_key] = build_single_period_context(**context_kwargs)
                built_context = context_cache[cache_key]
                logger.info(
                    "Built baseline-aware strategy context variant",
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    include_raw_transcript=include_raw_transcript,
                    include_slide_images=include_slide_images,
                    raw_transcript_length=(
                        len(built_context.raw_transcript)
                        if built_context.raw_transcript is not None
                        else 0
                    ),
                    chunk_summary_count=len(built_context.content_briefs.chunk_summaries),
                    slide_count=len(built_context.period.slide_units),
                    baseline_fragment_count=len(built_context.baseline_fragments),
                )
            else:
                logger.info(
                    "Reusing cached baseline-aware strategy context variant",
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    include_raw_transcript=include_raw_transcript,
                    include_slide_images=include_slide_images,
                    baseline_fragment_count=len(baseline_fragments),
                )
            context = context_cache[cache_key]
            logger.info(
                "Queueing baseline-aware period strategy",
                period_id=period.period_id,
                strategy_name=strategy_name,
                input_scope=strategy.input_scope,
                output_placement=strategy.output_placement,
                requires_raw_transcript=getattr(strategy, "requires_raw_transcript", False),
                requires_slide_images=getattr(strategy, "requires_slide_images", False),
                include_raw_transcript=include_raw_transcript,
                include_slide_images=include_slide_images,
                raw_transcript_length=(
                    len(context.raw_transcript) if context.raw_transcript is not None else 0
                ),
                slide_count=len(context.period.slide_units),
                baseline_fragment_count=len(context.baseline_fragments),
            )
            non_statement_task_specs.append(
                _PeriodStrategyTaskSpec(
                    period_index=period_index,
                    strategy_index=strategy_index,
                    period_id=period.period_id,
                    strategy_name=strategy_name,
                    strategy=strategy,
                    context=context,
                )
            )

    non_statement_results = run_parallel(
        tasks=[
            lambda spec=spec: _execute_single_period_strategy_task(spec)
            for spec in non_statement_task_specs
        ],
        max_workers=settings.llm_max_parallel_calls,
    )
    ordered_period_results = sorted(
        [*statement_results, *non_statement_results],
        key=lambda item: (item.period_index, item.strategy_index),
    )
    for result in ordered_period_results:
        fragments.extend(result.fragments)
        issues.extend(result.issues)
        if result.warnings:
            generation_warnings.extend(result.warnings)
            issues.extend(result.warnings)
        logger.info(
            "Executed period strategy",
            period_id=result.period_id,
            strategy_name=result.strategy_name,
            fragment_count=len(result.fragments),
            cumulative_fragment_count=len(fragments),
        )

    logger.info(
        "Executed strategies",
        fragment_count=len(fragments),
        global_strategy_count=len(strategy_plan.global_strategy_names),
        period_strategy_count=sum(
            len(names) for names in strategy_plan.period_strategy_map.values()
        ),
    )
    assigned_fragments = _assign_fragment_cite_ids(fragments)
    section_contributions = _build_section_contributions_from_fragments(
        fragments=assigned_fragments,
        plan_lookup=section_plan_lookup,
        emphasis_plan_lookup=emphasis_plan_lookup,
        issues=issues,
        generation_warnings=generation_warnings,
    )
    return {
        "strategy_fragments": assigned_fragments,
        "section_contributions": section_contributions,
        "validation_issues": issues,
        "generation_warnings": generation_warnings,
    }


def _execute_single_period_strategy_task(
    spec: _PeriodStrategyTaskSpec,
) -> _PeriodStrategyTaskResult:
    """执行单个 period 策略任务。

    作用：
        让 worker 只负责调用策略并返回结果，避免并行阶段直接修改主线程的片段列表。

    关键输入输出：
        输入为已经准备好的策略任务规格，输出为带顺序元数据的片段执行结果。

    调用场景：
        `execute_strategies()` 在 single-period 策略阶段并行执行任务时调用。
    """
    try:
        produced_fragments = spec.strategy.run(spec.context)
    except Exception as error:
        if not _should_skip_failed_period_strategy(spec):
            raise
        issue = _build_skipped_period_strategy_warning(spec=spec, error=error)
        logger.warning(
            "Skipping failed non-core multi-image strategy",
            period_id=spec.period_id,
            strategy_name=spec.strategy_name,
            error_type=type(error).__name__,
            error_message=str(error),
            image_candidate_count=_count_potential_strategy_slide_images(spec.context),
        )
        return _PeriodStrategyTaskResult(
            period_index=spec.period_index,
            strategy_index=spec.strategy_index,
            period_id=spec.period_id,
            strategy_name=spec.strategy_name,
            fragments=[],
            issues=[],
            warnings=[issue],
        )
    normalized_fragments, issues = _normalize_period_strategy_fragments(
        fragments=produced_fragments,
        context=spec.context,
    )
    return _PeriodStrategyTaskResult(
        period_index=spec.period_index,
        strategy_index=spec.strategy_index,
        period_id=spec.period_id,
        strategy_name=spec.strategy_name,
        fragments=normalized_fragments,
        issues=issues,
        warnings=[],
    )


def _should_skip_failed_period_strategy(spec: _PeriodStrategyTaskSpec) -> bool:
    """判断单 period 策略失败是否允许降级为跳过。

    作用：
        只允许非核心、声明需要图片且本次确实开启图片上下文的策略失败后继续。

    关键输入输出：
        输入为策略任务规格；输出为布尔值，表示是否记录 warning 并跳过。

    调用场景：
        `_execute_single_period_strategy_task()` 捕获策略异常后调用。
    """

    return (
        spec.strategy_name not in _CORE_PERIOD_STRATEGY_NAMES
        and getattr(spec.strategy, "requires_slide_images", False)
        and spec.context.include_slide_images
        and _count_potential_strategy_slide_images(spec.context) > 1
    )


def _count_potential_strategy_slide_images(context: SinglePeriodStrategyContext) -> int:
    """统计当前策略上下文中理论上会被附带的 slide 图片数量。

    作用：
        复用策略执行的图片过滤口径，只把非 other 且 `graphic_rich` 的 slide 计入多图判定。

    关键输入输出：
        输入为单 period 策略上下文；输出为不读取文件系统的候选图片数量。

    调用场景：
        非核心策略失败降级时判断这次是否属于多图视觉调用。
    """

    return sum(
        1
        for unit in context.period.slide_units
        if unit.slide_type.strip().lower() != "other"
        and unit.visual_content_type == SlideVisualContentType.GRAPHIC_RICH
    )


def _build_skipped_period_strategy_warning(
    *,
    spec: _PeriodStrategyTaskSpec,
    error: Exception,
) -> str:
    """构造非核心多图策略跳过时写入产物的警告文本。

    作用：
        统一生成面向日志、JSON 与 Markdown 的可读说明，避免最终材料静默缺失补充策略。

    关键输入输出：
        输入为失败任务和异常对象；输出为单行 warning 字符串。

    调用场景：
        `_execute_single_period_strategy_task()` 将可跳过失败转换为结果对象时调用。
    """

    error_message = str(error).strip() or type(error).__name__
    return (
        "Non-core multi-image strategy skipped: "
        f"period_id={spec.period_id}, strategy={spec.strategy_name}, "
        f"image_candidate_count={_count_potential_strategy_slide_images(spec.context)}, "
        f"error={error_message}"
    )


def _normalize_period_strategy_fragments(
    *,
    fragments: list[StrategyFragment],
    context: SinglePeriodStrategyContext,
) -> tuple[list[StrategyFragment], list[str]]:
    """校验并富化普通策略 fragment 的 provenance。

    作用：
        只对普通单 period 策略产物做来源校验与快照补齐，
        保证最终落盘的 provenance 既合法又足够支撑 viewer 弹窗展示。

    关键输入输出：
        输入为策略原始片段列表和对应的单 period 上下文；
        输出为富化后的片段列表，以及需要写入 `validation_issues` 的问题描述。

    调用场景：
        `_execute_single_period_strategy_task()` 在单策略执行完成后调用。
    """

    if not fragments:
        return [], []

    subtitle_lookup = {item.subtitle_id: item for item in context.subtitle_units}
    slide_lookup = {item.slide_id: item for item in context.period.slide_units}
    normalized_fragments: list[StrategyFragment] = []
    issues: list[str] = []

    for fragment in fragments:
        valid_subtitle_ids: list[str] = []
        valid_slide_ids: list[str] = []
        invalid_subtitle_ids = [
            item for item in fragment.source_subtitle_ids if item not in subtitle_lookup
        ]
        invalid_slide_ids = [item for item in fragment.source_slide_ids if item not in slide_lookup]

        for item in fragment.source_subtitle_ids:
            if item in subtitle_lookup and item not in valid_subtitle_ids:
                valid_subtitle_ids.append(item)
        for item in fragment.source_slide_ids:
            if item in slide_lookup and item not in valid_slide_ids:
                valid_slide_ids.append(item)

        if invalid_subtitle_ids:
            issues.append(
                "Strategy fragment provenance contains unknown subtitle ids: "
                f"strategy={fragment.strategy_name}, period_id={context.period.period_id}, "
                f"ids={', '.join(invalid_subtitle_ids)}"
            )
        if invalid_slide_ids:
            issues.append(
                "Strategy fragment provenance contains unknown slide ids: "
                f"strategy={fragment.strategy_name}, period_id={context.period.period_id}, "
                f"ids={', '.join(invalid_slide_ids)}"
            )

        normalized_fragments.append(
            fragment.model_copy(
                update={
                    "source_subtitle_ids": valid_subtitle_ids,
                    "source_slide_ids": valid_slide_ids,
                    "source_subtitles": [
                        StrategySubtitleProvenance(
                            subtitle_id=subtitle_lookup[item].subtitle_id,
                            start_ts=subtitle_lookup[item].start_ts,
                            end_ts=subtitle_lookup[item].end_ts,
                            text=subtitle_lookup[item].text,
                        )
                        for item in valid_subtitle_ids
                    ],
                    "source_slides": [
                        StrategySlideProvenance(
                            slide_id=slide_lookup[item].slide_id,
                            page_index=slide_lookup[item].page_index,
                            vlm_summary=slide_lookup[item].vlm_summary,
                            extracted_text=slide_lookup[item].extracted_text,
                            visual_entities=list(slide_lookup[item].visual_entities),
                            formula_notes=list(slide_lookup[item].formula_notes),
                        )
                        for item in valid_slide_ids
                    ],
                }
            )
        )

    return normalized_fragments, issues


def _assign_fragment_cite_ids(fragments: list[StrategyFragment]) -> list[StrategyFragment]:
    """为策略片段分配稳定 cite id。

    作用：
        在进入融合阶段前为所有 fragment 生成可引用的来源 id，
        让后续 LLM-B 和渲染层都可以稳定追踪 provenance。

    关键输入输出：
        输入为按执行顺序排列的片段列表；输出为补齐 `cite_id` 的新片段列表。

    调用场景：
        `execute_strategies()` 在收集完全部策略结果后调用。
    """

    width = max(4, len(str(len(fragments))))
    assigned: list[StrategyFragment] = []
    for index, fragment in enumerate(fragments, start=1):
        assigned.append(
            fragment.model_copy(
                update={
                    "cite_id": f"F{index:0{width}d}",
                    # 这里在 cite id 分配前顺手清洗片段正文，
                    # 让后续 LLM-B、最终 JSON 和 viewer 都基于同一份规范化内容工作。
                    "content": sanitize_markdown_text(fragment.content),
                }
            )
        )
    return assigned


def _group_fragments_by_placement(
    *,
    fragments,
    registry: StrategyRegistry,
) -> tuple[list, dict[str, list], list]:
    """按照策略声明的 placement 对片段进行分组。"""

    before_all = []
    within_period: dict[str, list] = {}
    after_all = []
    for fragment in fragments:
        placement = registry.get(fragment.strategy_name).output_placement
        if placement == "before_all":
            before_all.append(fragment)
            continue
        if placement == "after_all":
            after_all.append(fragment)
            continue
        if fragment.period_id is None:
            logger.warning(
                "Ignoring within-period fragment without period_id: "
                f"strategy={fragment.strategy_name}"
            )
            continue
        within_period.setdefault(fragment.period_id, []).append(fragment)
    return before_all, within_period, after_all


def _compose_single_period_sections(
    *,
    period,
    fragments,
    registry: StrategyRegistry,
    settings: AppSettings,
) -> _PeriodCompositionTaskResult:
    """执行单个 period 的结构润色并返回局部问题列表。

    作用：
        把 LLM-B 调用与问题收集封装成独立任务，便于 `compose_fragments()` 以并行方式调度。

    关键输入输出：
        输入为单个 period、该 period 的策略片段、注册表与全局配置，
        输出为当前 period 的最终段落和局部校验问题。

    调用场景：
        `compose_fragments()` 在按 period 拆分任务后调用。
    """

    local_issues: list[str] = []
    try:
        sections = compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=local_issues,
        )
    except CompositionFailureError as error:
        if error.to_issue() not in local_issues:
            local_issues.append(error.to_issue())
        logger.warning(
            "Period composition failed",
            period_id=error.period_id,
            fragment_count=error.fragment_count,
            stage=error.stage,
            reason=error.reason,
            error_type=type(error).__name__,
        )
        return _PeriodCompositionTaskResult(sections=[], issues=local_issues, failed=True)
    return _PeriodCompositionTaskResult(sections=sections, issues=local_issues)


def _group_contributions_by_section(
    contributions: list[SectionContribution],
) -> dict[str, list[SectionContribution]]:
    """按 section_id 聚合 strategy contributions。"""

    grouped: dict[str, list[SectionContribution]] = {}
    for contribution in contributions:
        grouped.setdefault(contribution.section_id, []).append(contribution)
    return grouped


def _section_review_lookup(
    emphasis_plan: PeriodSectionEmphasisPlan | None,
) -> dict[str, SectionEmphasisReview]:
    """把单个 period 的 section review 转为 section_id 查找表。"""

    if emphasis_plan is None:
        return {}
    return {item.section_id: item for item in emphasis_plan.sections}


def _filter_section_contributions_by_emphasis_review(
    *,
    contributions: list[SectionContribution],
    emphasis_plan: PeriodSectionEmphasisPlan | None,
) -> tuple[list[SectionContribution], list[str]]:
    """按 section emphasis review 过滤 composer 前的 contribution。

    作用：
        作为 prompt 约束之后的代码防线，阻止禁止策略、skip section 和低预算多策略堆叠
        被最终 composer 融合成高价值正文。

    关键输入输出：
        输入为同一 period 的 contributions 和可选 review plan；
        输出为过滤后的 contributions 以及诊断 warning。

    调用场景：
        `compose_fragments()` 在调用 section composer 前使用；单元测试直接覆盖该函数。
    """

    review_by_section_id = _section_review_lookup(emphasis_plan)
    if not review_by_section_id:
        return list(contributions), []

    kept: list[SectionContribution] = []
    warnings: list[str] = []
    low_budget_kept_by_section: dict[str, int] = {}
    for contribution in contributions:
        review = review_by_section_id.get(contribution.section_id)
        if review is None:
            kept.append(contribution)
            continue
        warning_context = (
            f"period_id={contribution.period_id}, section_id={contribution.section_id}, "
            f"strategy={contribution.strategy_name}, contribution_id={contribution.contribution_id}"
        )
        if review.expansion_budget == "skip":
            warnings.append(f"Section contribution filtered by skip budget: {warning_context}")
            continue
        if review.allowed_strategy_names and (
            contribution.strategy_name not in review.allowed_strategy_names
        ):
            warnings.append(
                f"Section contribution filtered because strategy is not allowed: {warning_context}"
            )
            continue
        if contribution.strategy_name in review.disallowed_strategy_names:
            warnings.append(
                f"Section contribution filtered because strategy is disallowed: {warning_context}"
            )
            continue
        if (
            review.expansion_budget == "one_paragraph"
            and contribution.strategy_name in _SECTION_EXPANSIVE_STRATEGY_NAMES
        ):
            warnings.append(
                "Section contribution filtered because one_paragraph budget forbids "
                f"expansive strategy: {warning_context}"
            )
            continue
        if review.expansion_budget in {"one_paragraph", "concise"}:
            kept_count = low_budget_kept_by_section.get(contribution.section_id, 0)
            if kept_count >= 1 and contribution.strategy_name in _SECTION_EXPANSIVE_STRATEGY_NAMES:
                warnings.append(
                    "Section contribution filtered to avoid low-budget multi-strategy "
                    f"amplification: {warning_context}"
                )
                continue
            low_budget_kept_by_section[contribution.section_id] = kept_count + 1
        kept.append(contribution)
    return kept, warnings


def _compose_single_period_planned_sections(
    *,
    period,
    plan: PeriodSectionPlan,
    emphasis_plan: PeriodSectionEmphasisPlan | None,
    contributions: list[SectionContribution],
    registry: StrategyRegistry,
    settings: AppSettings,
) -> _PlannedPeriodCompositionTaskResult:
    """按 planned sections 组合单个 period。

    作用：
        保证最终 base sections 与 section plan 一一对应，不让 composer 重切 period。

    关键输入输出：
        输入为 period、section plan 和 contributions；输出为最终 sections 与局部 issues。

    调用场景：
        `compose_fragments()` 在新 section plan 模式下调度。
    """

    local_issues: list[str] = []
    filtered_contributions, filter_warnings = _filter_section_contributions_by_emphasis_review(
        contributions=contributions,
        emphasis_plan=emphasis_plan,
    )
    local_issues.extend(filter_warnings)
    grouped = _group_contributions_by_section(filtered_contributions)
    planned_section_ids = {section.section_id for section in plan.sections}
    for contribution in filtered_contributions:
        if contribution.section_id not in planned_section_ids:
            local_issues.append(
                "Section contribution cannot be assigned to planned section: "
                f"period_id={period.period_id}, contribution_id={contribution.contribution_id}, "
                f"section_id={contribution.section_id}"
            )
    sections: list[ComposedSection] = []
    try:
        for planned_section in sorted(plan.sections, key=lambda item: item.order):
            sections.append(
                compose_section_contributions_with_llm(
                    period=period,
                    planned_section=planned_section,
                    contributions=grouped.get(planned_section.section_id, []),
                    registry=registry,
                    settings=settings,
                    issues=local_issues,
                )
            )
    except CompositionFailureError as error:
        if error.to_issue() not in local_issues:
            local_issues.append(error.to_issue())
        return _PlannedPeriodCompositionTaskResult(
            sections=sections,
            issues=local_issues,
            failed=True,
        )
    return _PlannedPeriodCompositionTaskResult(sections=sections, issues=local_issues)


def _interaction_type_for_fragment(fragment: StrategyFragment) -> str | None:
    """根据策略名推断 adaptive block 的交互类型。"""

    if fragment.strategy_name in {"faq", "quiz", "drawing_explanation"}:
        return fragment.strategy_name
    if fragment.strategy_name == "rhetorical_question":
        return "rhetorical_check"
    return None


def _build_adaptive_blocks_from_fragments(
    fragments: list[StrategyFragment],
) -> list[AdaptivePeriodBlock]:
    """把交互型 fragments 转换为 adaptive period blocks。

    作用：
        将 FAQ、quiz 等内容从主线 composition 中剥离，作为可选交互层挂载。

    关键输入输出：
        输入为已分配 cite id 的策略 fragments；输出为 adaptive blocks。

    调用场景：
        `compose_fragments()` 在组合正文前构造 adaptive block 通道。
    """

    blocks: list[AdaptivePeriodBlock] = []
    for fragment in fragments:
        if (
            fragment.period_id is None
            or fragment.composition_mode != "preserve_as_interactive_block"
        ):
            continue
        if fragment.structured_payload is not None and fragment.structured_payload.kind == "quiz":
            continue
        block_index = len(blocks) + 1
        anchor_section_id = fragment.target_section_id
        blocks.append(
            AdaptivePeriodBlock(
                block_id=f"adaptive_{fragment.period_id}_{block_index:03d}",
                period_id=fragment.period_id,
                placement="inside_section" if anchor_section_id else "period_supplement",
                purpose=fragment.content_type,
                content=fragment.content,
                anchor_section_id=anchor_section_id,
                interaction_type=_interaction_type_for_fragment(fragment),  # type: ignore[arg-type]
                source_subtitle_ids=list(fragment.source_subtitle_ids),
                source_slide_ids=list(fragment.source_slide_ids),
                source_fragment_ids=[fragment.cite_id] if fragment.cite_id else [],
            )
        )
    return blocks


def compose_fragments(state: GraphState, settings: AppSettings) -> GraphState:
    """把策略片段整合为最终段落对象。"""

    content_core = state["content_core"]
    fragments = state.get("strategy_fragments", [])
    section_plan_lookup = _build_period_section_plan_lookup(state.get("period_section_plans", []))
    emphasis_plan_lookup = _build_period_section_emphasis_plan_lookup(
        state.get("period_section_emphasis_plans", [])
    )
    contributions_by_period: dict[str, list[SectionContribution]] = {}
    for contribution in state.get("section_contributions", []):
        contributions_by_period.setdefault(contribution.period_id, []).append(contribution)
    registry = build_default_strategy_registry(settings)
    before_all, within_period, after_all = _group_fragments_by_placement(
        fragments=fragments,
        registry=registry,
    )
    logger.info(
        "Grouped fragments by placement",
        fragment_count=len(fragments),
        before_all_count=len(before_all),
        within_period_group_count=len(within_period),
        after_all_count=len(after_all),
    )

    issues = list(state.get("validation_issues", []))
    adaptive_blocks = list(state.get("adaptive_period_blocks", []))
    adaptive_blocks.extend(_build_adaptive_blocks_from_fragments(fragments))
    sections = build_mechanical_sections(
        fragments=before_all,
        placement="before_all",
        section_id_prefix="section_before_all",
        registry=registry,
    )
    period_tasks = []
    for period in content_core.periods:
        plan = section_plan_lookup.get(period.period_id)
        if plan is not None:
            period_contributions = contributions_by_period.get(period.period_id, [])
            emphasis_plan = emphasis_plan_lookup.get(period.period_id)
            logger.info(
                "Composing planned sections for period",
                period_id=period.period_id,
                planned_section_count=len(plan.sections),
                contribution_count=len(period_contributions),
            )
            period_tasks.append(
                lambda period=period, plan=plan, emphasis_plan=emphasis_plan, period_contributions=period_contributions: (
                    _compose_single_period_planned_sections(
                        period=period,
                        plan=plan,
                        emphasis_plan=emphasis_plan,
                        contributions=period_contributions,
                        registry=registry,
                        settings=settings,
                    )
                )
            )
            continue
        period_fragments = within_period.get(period.period_id, [])
        logger.info(
            "Composing sections for period",
            period_id=period.period_id,
            fragment_count=len(period_fragments),
        )
        period_tasks.append(
            lambda period=period, period_fragments=period_fragments: (
                _compose_single_period_sections(
                    period=period,
                    fragments=period_fragments,
                    registry=registry,
                    settings=settings,
                )
            )
        )
    period_results = run_parallel(
        tasks=period_tasks,
        max_workers=settings.llm_max_parallel_calls,
    )
    for result in period_results:
        sections.extend(result.sections)
        issues.extend(result.issues)
    composition_failed = any(result.failed for result in period_results)
    sections.extend(
        build_mechanical_sections(
            fragments=after_all,
            placement="after_all",
            section_id_prefix="section_after_all",
            registry=registry,
        )
    )
    if not sections and not adaptive_blocks:
        issues.append("Learning material contains no composed sections.")
    logger.info(
        "Composed fragments",
        fragment_count=len(fragments),
        section_count=len(sections),
        issue_count=len(issues),
        composition_failed=composition_failed,
    )
    return {
        "composed_sections": sections,
        "adaptive_period_blocks": adaptive_blocks,
        "validation_issues": issues,
        "composition_failed": composition_failed,
    }


def _build_ppt_patch_base_material(state: GraphState) -> LearningMaterial:
    """构造仅供 PPT line patch 节点使用的临时学习材料。

    作用：
        复用 `MaterialLinePatchService` 的版本、行快照和 batch 原子应用能力，
        避免 PPT 节点自己维护另一套编辑状态。

    关键输入输出：
        输入为 graph state；输出为包含最终 composed sections 和已有 line patches 的材料对象。

    调用场景：
        `insert_ppt_line_patches()` 在 render 前规划并应用 PPT 插入补丁。
    """

    return LearningMaterial(
        material_id="learning_material_v1",
        title="System A Learning Material Draft",
        content_core=state["content_core"],
        strategy_plan=state.get("strategy_plan", StrategyPlan()),
        fragments=state.get("strategy_fragments", []),
        period_section_plans=state.get("period_section_plans", []),
        period_section_emphasis_plans=state.get("period_section_emphasis_plans", []),
        section_contributions=state.get("section_contributions", []),
        adaptive_period_blocks=state.get("adaptive_period_blocks", []),
        sections=state.get("composed_sections", []),
        line_patches=state.get("line_patches", []),
        course_overview=state.get("course_overview"),
        raw_material_explanation_layer=state.get("raw_material_explanation_layer"),
        generation_warnings=list(state.get("generation_warnings", [])),
    )


def _build_ppt_period_contexts(
    *,
    state: GraphState,
    material: LearningMaterial,
    service: MaterialLinePatchService,
    settings: AppSettings,
) -> tuple[list[PPTPeriodInsertionContext], list[str]]:
    """按 period 构造 PPT 插入 LLM 上下文。

    作用：
        从 latest projection 读取最终正文行快照，并把当前 period 已分类 PPT 转成带 URL 的候选。

    关键输入输出：
        输入为 graph state、临时材料、patch 服务和配置；输出为上下文列表和非阻断问题。

    调用场景：
        `insert_ppt_line_patches()` 调用 LLM 前使用。
    """

    projection = service.build_latest_projection(material)
    sections_by_period: dict[str, list] = {}
    for section in projection.sections:
        if not section.period_id:
            continue
        sections_by_period.setdefault(section.period_id, []).append(section)

    project_root = Path.cwd()
    issues: list[str] = []
    contexts: list[PPTPeriodInsertionContext] = []
    for period in state["content_core"].periods:
        line_snapshots: list[PPTLineSnapshot] = []
        period_sections = sorted(
            sections_by_period.get(period.period_id, []),
            key=lambda item: item.order,
        )
        for section in period_sections:
            for line in section.line_snapshots:
                line_snapshots.append(
                    PPTLineSnapshot(
                        period_id=line.period_id,
                        section_id=line.section_id,
                        line_number=line.line_number,
                        text=line.text,
                    )
                )
        if not line_snapshots:
            continue

        slide_candidates: list[PPTInsertionSlideCandidate] = []
        for slide in period.slide_units:
            if is_low_value_slide(slide):
                continue
            try:
                image_url = build_asset_url(
                    slide.image_path,
                    project_root=project_root,
                    public_asset_base_url=settings.public_asset_base_url,
                )
            except ValueError as error:
                issues.append(
                    "PPT line insertion skipped slide outside project root: "
                    f"period_id={period.period_id}, slide_id={slide.slide_id}, error={error}"
                )
                continue
            if not image_url:
                issues.append(
                    "PPT line insertion skipped slide missing image URL: "
                    f"period_id={period.period_id}, slide_id={slide.slide_id}"
                )
                continue
            slide_candidates.append(
                PPTInsertionSlideCandidate(
                    slide_id=slide.slide_id,
                    page_index=slide.page_index,
                    slide_type=slide.slide_type,
                    visual_content_type=slide.visual_content_type.value,
                    image_url=image_url,
                    summary=slide.vlm_summary.strip(),
                    extracted_text=slide.extracted_text.strip(),
                    visual_entities=list(slide.visual_entities),
                    formula_notes=list(slide.formula_notes),
                )
            )
        if not slide_candidates:
            continue
        contexts.append(
            PPTPeriodInsertionContext(
                period_id=period.period_id,
                period_title=period.title,
                period_teaching_goal=period.teaching_goal,
                line_snapshots=line_snapshots,
                slide_candidates=slide_candidates,
            )
        )
    return contexts, issues


def _validate_ppt_line_insertion_response(
    *,
    context: PPTPeriodInsertionContext,
    response: LLMPPTLineInsertionResponse,
) -> None:
    """校验 LLM 输出只引用当前 period 的候选 PPT URL。

    作用：
        防止模型生成未授权图片 URL、跨 period slide id 或 Markdown 中的本地/错误地址。

    关键输入输出：
        输入为当前 period 上下文和结构化响应；校验失败时抛出 `ValueError`。

    调用场景：
        `insert_ppt_line_patches()` 将 LLM 输出转换为 line patch 前调用。
    """

    candidate_url_by_slide_id = {
        slide.slide_id: slide.image_url for slide in context.slide_candidates
    }
    for insertion in response.insertions:
        expected_url = candidate_url_by_slide_id.get(insertion.slide_id)
        if expected_url is None:
            raise ValueError(f"slide id is not a candidate: slide_id={insertion.slide_id}")
        if insertion.slide_url != expected_url:
            raise ValueError(
                "slide URL is not a candidate: "
                f"slide_id={insertion.slide_id}, slide_url={insertion.slide_url}"
            )
        if expected_url not in insertion.markdown:
            raise ValueError(
                f"markdown does not use candidate slide URL: slide_id={insertion.slide_id}"
            )


def insert_ppt_line_patches(state: GraphState, settings: AppSettings) -> GraphState:
    """在最终正文中插入 PPT Markdown line patches。

    作用：
        按 period 调用 `ppt_line_insertion` LLM operation，把返回的 Markdown 图片插入计划
        转换为共享 line patch，并通过 batch 原子应用后写回 state。

    关键输入输出：
        输入为已完成 `composed_sections` 的 graph state；输出为新增的 `line_patches`
        和追加后的 `validation_issues`。

    调用场景：
        assembly graph 在 `compose_fragments` 之后、`render_artifacts` 之前调用。
    """

    material = _build_ppt_patch_base_material(state)
    issues = list(state.get("validation_issues", []))
    service = MaterialLinePatchService()
    contexts, context_issues = _build_ppt_period_contexts(
        state=state,
        material=material,
        service=service,
        settings=settings,
    )
    issues.extend(context_issues)
    if not contexts:
        return {"line_patches": list(material.line_patches), "validation_issues": issues}

    current_material = material
    batch_sequence = len({patch.batch_id for patch in material.line_patches})
    for context in contexts:
        prompt = build_ppt_line_insertion_prompt(context)
        logger.info(
            "Invoking LLM for PPT line insertion",
            period_id=context.period_id,
            line_count=len(context.line_snapshots),
            slide_candidate_count=len(context.slide_candidates),
        )
        try:
            response = invoke_structured_output_with_cache(
                settings=settings,
                schema=LLMPPTLineInsertionResponse,
                model_factory=build_text_model,
                invoke_input=prompt,
                operation_name="ppt_line_insertion",
                model_role="text",
                cache_input_payload={
                    "period_id": context.period_id,
                    "prompt": prompt,
                },
            )
            _validate_ppt_line_insertion_response(context=context, response=response)
            requests = apply_ppt_insertions_to_current_snapshot(
                material=current_material,
                response=response,
                service=service,
            )
            if not requests:
                issues.append(
                    f"PPT line insertion produced empty plan: period_id={context.period_id}"
                )
                continue
            batch_sequence += 1
            batch = service.build_patch_batch(
                material=current_material,
                requests=requests,
                batch_id=f"ppt_line_insertion_{context.period_id}_{batch_sequence:04d}",
                batch_sequence=batch_sequence,
            )
            current_material, _projection = service.apply_patch_batch(current_material, batch)
        except (MaterialLinePatchConflictError, ValueError) as error:
            issues.append(
                f"PPT line insertion batch rejected: period_id={context.period_id}, error={error}"
            )
            logger.warning(
                "Rejected PPT line insertion batch",
                period_id=context.period_id,
                error=str(error),
            )

    return {
        "line_patches": list(current_material.line_patches),
        "validation_issues": issues,
    }


def _build_source_coverage(state: GraphState) -> dict[str, int | float]:
    """计算最终学习材料的来源覆盖统计。"""

    content_core = state["content_core"]
    return {
        "subtitle_count": len(state.get("subtitle_units", [])),
        "period_count": len(content_core.periods),
        "chunk_count": len(content_core.chunks),
        "slide_count": len(state.get("slide_units", [])),
    }


def _group_within_period_sections(
    sections: list[ComposedSection],
) -> dict[str, list[ComposedSection]]:
    """按 period 聚合同一层级的最终正文段落。

    作用：
        为 period metadata 统计提供稳定输入，只收集真正属于 `within_period`
        的最终段落，避免课程前后置段落干扰单个 period 的阅读统计。

    调用场景：
        `_build_period_metadata()` 在计算每个 period 的输出统计前调用。
    """

    grouped: dict[str, list[ComposedSection]] = {}
    for section in sections:
        if section.placement != "within_period" or section.period_id is None:
            continue
        grouped.setdefault(section.period_id, []).append(section)
    return grouped


def _normalize_text_for_period_metadata(content: str) -> str:
    """把最终 Markdown 正文规整为适合统计阅读单位的纯文本。

    作用：
        去掉 cite 标记和主要 Markdown 展示语法，尽量贴近阅读者真正看到的正文，
        避免标题符号、链接语法或围栏标记污染“输出字数”统计。

    调用场景：
        `_count_period_text_units()` 在统计 period 输出文本单位前调用。
    """

    normalized = sanitize_markdown_text(content)
    normalized = _CITE_TAG_PATTERN.sub(" ", normalized)
    normalized = _FENCED_BLOCK_PATTERN.sub(" ", normalized)
    normalized = _INLINE_CODE_PATTERN.sub(" ", normalized)
    normalized = _MARKDOWN_HEADING_PATTERN.sub("", normalized)
    normalized = _BLOCKQUOTE_MARKER_PATTERN.sub("", normalized)
    normalized = _IMAGE_PATTERN.sub(" ", normalized)
    normalized = _LINK_PATTERN.sub(r"\1", normalized)
    normalized = _EMPHASIS_PATTERN.sub("", normalized)
    return _WHITESPACE_PATTERN.sub(" ", normalized).strip()


def _count_period_text_units(content: str) -> int:
    """按中英混排统一口径统计单段文本的阅读单位数。

    作用：
        中文按单字计数，英文与数字序列按词计数，
        用统一规则表达 viewer 与下游都能复用的 period 输出规模。

    调用场景：
        `_build_period_metadata()` 为每个 period 统计 `output_text_unit_count` 时调用。
    """

    normalized = _normalize_text_for_period_metadata(content)
    return len(_CJK_CHARACTER_PATTERN.findall(normalized)) + len(
        _LATIN_TOKEN_PATTERN.findall(normalized)
    )


def _build_period_metadata(state: GraphState, settings: AppSettings) -> list[PeriodMetadata]:
    """为最终 learning material 生成每个 period 的派生 metadata/metrics。

    作用：
        统一计算课程真实时长、输出文本单位数和基于固定速率的预测用时，
        把 period 级统计固化到产物中，而不是让 viewer 或下游各自重复计算。

    调用场景：
        `render_artifacts()` 在落盘 learning material 前调用。
    """

    sections_by_period = _group_within_period_sections(state.get("composed_sections", []))
    estimated_units_per_second = settings.period_metadata_estimated_units_per_second
    if estimated_units_per_second <= 0:
        raise ValueError("period_metadata_estimated_units_per_second must be positive.")

    metadata_items: list[PeriodMetadata] = []
    for period in state["content_core"].periods:
        period_sections = sections_by_period.get(period.period_id, [])
        merged_content = "\n\n".join(
            (section.content_with_cite or section.content) for section in period_sections
        )
        output_text_unit_count = _count_period_text_units(merged_content)
        metadata_items.append(
            PeriodMetadata(
                period_id=period.period_id,
                actual_duration_seconds=round(period.end_ts - period.start_ts, 3),
                output_text_unit_count=output_text_unit_count,
                estimated_duration_seconds=round(
                    output_text_unit_count / estimated_units_per_second,
                    3,
                ),
                text_count_method=_PERIOD_TEXT_COUNT_METHOD,
                duration_estimation_method=_PERIOD_DURATION_ESTIMATION_METHOD,
            )
        )
    return metadata_items


def _render_markdown(learning_material: LearningMaterial) -> str:
    """把最终学习材料渲染为最简 Markdown。"""

    projected_content_by_section_id = _build_projected_section_content_lookup(learning_material)
    sections_by_placement: dict[str, list] = {
        "before_all": [],
        "within_period": [],
        "after_all": [],
    }
    for section in learning_material.sections:
        sections_by_placement[section.placement].append(section)

    lines = [f"# {learning_material.title}", ""]
    if learning_material.generation_warnings:
        lines.extend(["## 生成说明", ""])
        for warning in learning_material.generation_warnings:
            lines.append(f"- {warning}")
        lines.append("")

    for section in sections_by_placement["before_all"]:
        lines.extend([projected_content_by_section_id.get(section.section_id, section.content), ""])

    for period in learning_material.content_core.periods:
        lines.extend([f"## {period.title}", ""])
        for section in sections_by_placement["within_period"]:
            if section.period_id != period.period_id:
                continue
            lines.extend(
                [projected_content_by_section_id.get(section.section_id, section.content), ""]
            )

    for section in sections_by_placement["after_all"]:
        lines.extend([projected_content_by_section_id.get(section.section_id, section.content), ""])
    return "\n".join(lines).strip() + "\n"


def _build_projected_section_content_lookup(
    learning_material: LearningMaterial,
) -> dict[str, str]:
    """构造应用 line patches 后的 section 正文查找表。

    作用：
        保持 `LearningMaterial.sections[].content` 源正文不变，
        只在 Markdown artifact 和 viewer 输出时使用最新投影视图。

    关键输入输出：
        输入为完整学习材料；输出为 `section_id -> patched content`。

    调用场景：
        `_render_markdown()` 和 viewer BFF 在渲染最终阅读流前调用。
    """

    if not learning_material.line_patches:
        return {}
    projection = MaterialLinePatchService().rebuild_latest_projection(learning_material)
    return {section.section_id: section.content for section in projection.sections}


def _require_course_overview(state: GraphState) -> CourseOverview:
    """读取新产物必须具备的课程梗概层。

    作用：
        在最终落盘前强制校验固定课程背景已经生成，避免新产物静默缺失梗概。

    关键输入输出：
        输入为图状态；输出为非空 `CourseOverview`。

    调用场景：
        `render_artifacts()` 构造 `LearningMaterial` 前调用。
    """

    overview = state.get("course_overview")
    if overview is None or not overview.content.strip():
        raise RuntimeError("Course overview is required before rendering learning material.")
    return overview


def _resolve_render_course_scope(
    *,
    material_key: str | None,
    output_dir: Path,
) -> CourseScope | None:
    """根据显式材料 key 解析课程作用域。

    作用：
        让新生成的学习材料在可定位课程注册表时固化 `course_scope`，
        并避免从 artifact 物理路径反推材料业务身份。

    关键输入输出：
        输入为显式材料 key 和最终输出目录；若存在项目级注册表且 material_key 已登记则输出作用域，
        没有注册表的临时输出目录且未提供 material_key 时返回 None。

    调用场景：
        `render_artifacts()` 构造 `LearningMaterial` 前调用。
    """

    resolved_output = output_dir.resolve()
    parts = resolved_output.parts
    if "artifacts" not in parts:
        return None
    artifacts_index = len(parts) - 1 - list(reversed(parts)).index("artifacts")
    project_root = Path(*parts[:artifacts_index])
    registry_path = project_root / "courses" / "course_registry.json"
    if not registry_path.exists():
        if material_key:
            raise RuntimeError(f"Course registry not found for material key: {material_key}")
        return None
    if not material_key or not material_key.strip():
        return None
    normalized_key = material_key.strip()
    try:
        return CourseRegistry.load(registry_path).resolve(normalized_key)
    except CourseRegistryError as error:
        raise RuntimeError(
            f"Course registry does not contain material key: {normalized_key}"
        ) from error


def render_artifacts(state: GraphState, settings: AppSettings) -> GraphState:
    """把最终学习材料对象和 Markdown 产物写入磁盘。"""

    output_dir = resolve_output_dir(state)
    output_dir.mkdir(parents=True, exist_ok=True)
    if state.get("composition_failed"):
        issues = state.get("validation_issues", [])
        if issues:
            issues_path = output_dir / "validation_issues.json"
            issues_path.write_text(
                json.dumps(issues, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        logger.error(
            "Refusing to render learning material because composition failed",
            issue_count=len(issues),
            output_dir=str(output_dir),
        )
        raise RuntimeError("Learning material composition failed; refusing to render artifacts.")

    course_overview = _require_course_overview(state)
    learning_material = LearningMaterial(
        material_id="learning_material_v1",
        title="System A Learning Material Draft",
        course_scope=_resolve_render_course_scope(
            material_key=state.get("material_key"),
            output_dir=output_dir,
        ),
        content_core=state["content_core"],
        strategy_plan=state["strategy_plan"],
        fragments=state.get("strategy_fragments", []),
        period_section_plans=state.get("period_section_plans", []),
        period_section_emphasis_plans=state.get("period_section_emphasis_plans", []),
        section_contributions=state.get("section_contributions", []),
        adaptive_period_blocks=state.get("adaptive_period_blocks", []),
        sections=state.get("composed_sections", []),
        line_patches=state.get("line_patches", []),
        course_overview=course_overview,
        raw_material_explanation_layer=state.get("raw_material_explanation_layer"),
        period_metadata=_build_period_metadata(state, settings),
        source_coverage=_build_source_coverage(state),
        generation_warnings=list(state.get("generation_warnings", [])),
        generation_metadata={
            "mode": "strategy_pipeline",
            "fragment_count": len(state.get("strategy_fragments", [])),
            "section_contribution_count": len(state.get("section_contributions", [])),
            "adaptive_block_count": len(state.get("adaptive_period_blocks", [])),
            "section_count": len(state.get("composed_sections", [])),
            "generation_warning_count": len(state.get("generation_warnings", [])),
        },
    )

    artifact_paths: list[str] = []
    json_path = output_dir / "learning_material.json"
    json_path.write_text(
        json.dumps(learning_material.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    artifact_paths.append(str(json_path))

    markdown_path = output_dir / "learning_material.md"
    markdown_path.write_text(_render_markdown(learning_material), encoding="utf-8")
    artifact_paths.append(str(markdown_path))

    issues = state.get("validation_issues", [])
    if issues:
        issues_path = output_dir / "validation_issues.json"
        issues_path.write_text(json.dumps(issues, ensure_ascii=False, indent=2), encoding="utf-8")
        artifact_paths.append(str(issues_path))

    logger.info(
        "Persisted learning material artifacts",
        artifact_count=len(artifact_paths),
        output_dir=str(output_dir),
        artifact_paths=artifact_paths,
        issue_count=len(issues),
    )
    return {
        "learning_material": learning_material,
        "artifact_paths": artifact_paths,
    }
