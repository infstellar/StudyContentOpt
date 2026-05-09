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
from typing import TYPE_CHECKING

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import SlideVisualContentType
from study_content_opt.providers.llm import build_text_model
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.providers.parallel import run_parallel
from study_content_opt.system_a.graphs.assembly.composition import (
    CompositionFailureError,
    build_mechanical_sections,
    compose_within_period_fragments_with_llm,
)
from study_content_opt.system_a.graphs.assembly.context_builders import (
    build_all_periods_context,
    build_chunk_lookup,
    build_single_period_context,
)
from study_content_opt.system_a.graphs.assembly.prompts import build_period_summary_prompt
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    ContentCore,
    CourseOverview,
    LearningMaterial,
    PeriodMetadata,
    RawMaterialExplanationLayer,
    SinglePeriodStrategyContext,
    StrategySlideProvenance,
    StrategyFragment,
    StrategySubtitleProvenance,
)
from study_content_opt.system_a.graphs.assembly.markdown_normalization import (
    sanitize_markdown_text,
)
from study_content_opt.system_a.graphs.assembly.orchestration import plan_strategies_with_llm
from study_content_opt.system_a.graphs.assembly.schemas import LLMPeriodSummaryResponse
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
    from study_content_opt.domain.models import Chunk, Period, SubtitleUnit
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
    return {
        "raw_material_explanation_layer": RawMaterialExplanationLayer(periods=explanations)
    }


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

    period_task_specs: list[_PeriodStrategyTaskSpec] = []
    for period_index, period in enumerate(content_core.periods):
        strategy_names = strategy_plan.period_strategy_map.get(period.period_id, [])
        if not strategy_names:
            logger.debug("No strategies assigned for period", period_id=period.period_id)
            continue
        context_cache: dict[tuple[bool, bool], SinglePeriodStrategyContext] = {}
        logger.info(
            "Preparing period strategies for parallel execution",
            period_id=period.period_id,
            period_title=period.title,
            strategy_names=strategy_names,
            chunk_count=len(chunk_lookup.get(period.period_id, [])),
            slide_count=len(period.slide_units),
            subtitle_count=len(period.subtitle_ids),
        )
        for strategy_index, strategy_name in enumerate(strategy_names):
            strategy = registry.get(strategy_name)
            include_raw_transcript = (
                settings.allow_strategy_raw_transcript
                and getattr(strategy, "requires_raw_transcript", False)
            )
            include_slide_images = (
                settings.allow_strategy_slide_images
                and getattr(strategy, "requires_slide_images", False)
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
                context_cache[cache_key] = build_single_period_context(
                    period=period,
                    chunks=chunk_lookup.get(period.period_id, []),
                    subtitle_lookup=subtitle_lookup,
                    include_raw_transcript=include_raw_transcript,
                    include_slide_images=include_slide_images,
                )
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
            period_task_specs.append(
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
    period_results = run_parallel(
        tasks=[
            lambda spec=spec: _execute_single_period_strategy_task(spec)
            for spec in period_task_specs
        ],
        max_workers=settings.llm_max_parallel_calls,
    )
    ordered_period_results = sorted(
        period_results,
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
    return {
        "strategy_fragments": _assign_fragment_cite_ids(fragments),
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


def compose_fragments(state: GraphState, settings: AppSettings) -> GraphState:
    """把策略片段整合为最终段落对象。"""

    content_core = state["content_core"]
    fragments = state.get("strategy_fragments", [])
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
    sections = build_mechanical_sections(
        fragments=before_all,
        placement="before_all",
        section_id_prefix="section_before_all",
        registry=registry,
    )
    period_tasks = []
    for period in content_core.periods:
        period_fragments = within_period.get(period.period_id, [])
        logger.info(
            "Composing sections for period",
            period_id=period.period_id,
            fragment_count=len(period_fragments),
        )
        period_tasks.append(
            lambda period=period, period_fragments=period_fragments: _compose_single_period_sections(
                period=period,
                fragments=period_fragments,
                registry=registry,
                settings=settings,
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
    if not sections:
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
        "validation_issues": issues,
        "composition_failed": composition_failed,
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
        lines.extend([section.content, ""])

    for period in learning_material.content_core.periods:
        lines.extend([f"## {period.title}", ""])
        for section in sections_by_placement["within_period"]:
            if section.period_id != period.period_id:
                continue
            lines.extend([section.content, ""])

    for section in sections_by_placement["after_all"]:
        lines.extend([section.content, ""])
    return "\n".join(lines).strip() + "\n"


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
        content_core=state["content_core"],
        strategy_plan=state["strategy_plan"],
        fragments=state.get("strategy_fragments", []),
        sections=state.get("composed_sections", []),
        course_overview=course_overview,
        raw_material_explanation_layer=state.get("raw_material_explanation_layer"),
        period_metadata=_build_period_metadata(state, settings),
        source_coverage=_build_source_coverage(state),
        generation_warnings=list(state.get("generation_warnings", [])),
        generation_metadata={
            "mode": "strategy_pipeline",
            "fragment_count": len(state.get("strategy_fragments", [])),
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
