"""学习材料组装节点模块。

作用：
    提供内容内核构建、策略编排、策略执行、片段整合和最终产物持久化相关节点函数。

调用场景：
    assembly 子图在运行时会依次调用这里的节点，完成第二层和第三层的主流程。
"""

from __future__ import annotations

import json

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.assembly.composition import (
    build_mechanical_sections,
    compose_within_period_fragments_with_llm,
)
from study_content_opt.system_a.graphs.assembly.context_builders import (
    build_all_periods_context,
    build_chunk_lookup,
    build_single_period_context,
)
from study_content_opt.system_a.graphs.assembly.models import (
    ContentCore,
    LearningMaterial,
    SinglePeriodStrategyContext,
)
from study_content_opt.system_a.graphs.assembly.orchestration import plan_strategies_with_llm
from study_content_opt.system_a.graphs.assembly.strategies.registry import (
    StrategyRegistry,
    build_default_strategy_registry,
)
from study_content_opt.system_a.state import GraphState, resolve_output_dir


def build_content_core(state: GraphState, _: AppSettings) -> GraphState:
    """从图状态构造稳定内容内核。"""

    content_core = ContentCore(
        periods=state.get("periods", []),
        chunks=state.get("chunks", []),
        slide_units=state.get("slide_units", []),
        alignments=state.get("alignments", []),
    )
    logger.info(
        f"Built content core: periods={len(content_core.periods)} "
        f"chunks={len(content_core.chunks)} slides={len(content_core.slide_units)} "
        f"alignments={len(content_core.alignments)}"
    )
    return {"content_core": content_core}


def orchestrate_strategies(state: GraphState, settings: AppSettings) -> GraphState:
    """使用 LLM-A 为当前内容内核生成策略计划。"""

    content_core = state["content_core"]
    registry = build_default_strategy_registry(settings)
    strategy_plan = plan_strategies_with_llm(
        content_core=content_core,
        registry=registry,
        settings=settings,
    )
    assigned_count = sum(1 for names in strategy_plan.period_strategy_map.values() if names)
    logger.info(
        f"Orchestrated strategies: global={len(strategy_plan.global_strategy_names)} "
        f"assigned_periods={assigned_count}"
    )
    return {"strategy_plan": strategy_plan}


def execute_strategies(state: GraphState, settings: AppSettings) -> GraphState:
    """按照策略计划执行全部教学策略。"""

    content_core = state["content_core"]
    strategy_plan = state["strategy_plan"]
    registry = build_default_strategy_registry(settings)
    chunk_lookup = build_chunk_lookup(content_core.chunks)
    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    all_periods_context = build_all_periods_context(content_core)

    fragments = []
    for strategy_name in strategy_plan.global_strategy_names:
        strategy = registry.get(strategy_name)
        fragments.extend(strategy.run(all_periods_context))

    for period in content_core.periods:
        strategy_names = strategy_plan.period_strategy_map.get(period.period_id, [])
        if not strategy_names:
            continue
        context_cache: dict[bool, SinglePeriodStrategyContext] = {}
        for strategy_name in strategy_names:
            strategy = registry.get(strategy_name)
            include_raw_transcript = (
                settings.allow_strategy_raw_transcript
                and getattr(strategy, "requires_raw_transcript", False)
            )
            if include_raw_transcript not in context_cache:
                context_cache[include_raw_transcript] = build_single_period_context(
                    period=period,
                    chunks=chunk_lookup.get(period.period_id, []),
                    subtitle_lookup=subtitle_lookup,
                    include_raw_transcript=include_raw_transcript,
                )
            context = context_cache[include_raw_transcript]
            fragments.extend(strategy.run(context))

    logger.info(
        f"Executed strategies: fragments={len(fragments)} "
        f"global_strategies={len(strategy_plan.global_strategy_names)}"
    )
    return {"strategy_fragments": fragments}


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


def compose_fragments(state: GraphState, settings: AppSettings) -> GraphState:
    """把策略片段整合为最终段落对象。"""

    content_core = state["content_core"]
    fragments = state.get("strategy_fragments", [])
    registry = build_default_strategy_registry(settings)
    before_all, within_period, after_all = _group_fragments_by_placement(
        fragments=fragments,
        registry=registry,
    )

    issues = list(state.get("validation_issues", []))

    sections = build_mechanical_sections(
        fragments=before_all,
        placement="before_all",
        section_id_prefix="section_before_all",
        registry=registry,
    )
    for period in content_core.periods:
        sections.extend(
            compose_within_period_fragments_with_llm(
                period=period,
                fragments=within_period.get(period.period_id, []),
                registry=registry,
                settings=settings,
                issues=issues,
            )
        )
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
    logger.info(f"Composed fragments: fragments={len(fragments)} sections={len(sections)}")
    return {
        "composed_sections": sections,
        "validation_issues": issues,
    }


def _build_source_coverage(state: GraphState) -> dict[str, int | float]:
    """计算最终学习材料的来源覆盖统计。"""

    content_core = state["content_core"]
    return {
        "subtitle_count": len(state.get("subtitle_units", [])),
        "period_count": len(content_core.periods),
        "chunk_count": len(content_core.chunks),
        "slide_count": len(content_core.slide_units),
    }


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


def render_artifacts(state: GraphState, _: AppSettings) -> GraphState:
    """把最终学习材料对象和 Markdown 产物写入磁盘。"""

    output_dir = resolve_output_dir(state)
    output_dir.mkdir(parents=True, exist_ok=True)

    learning_material = LearningMaterial(
        material_id="learning_material_v1",
        title="System A Learning Material Draft",
        content_core=state["content_core"],
        strategy_plan=state["strategy_plan"],
        fragments=state.get("strategy_fragments", []),
        sections=state.get("composed_sections", []),
        source_coverage=_build_source_coverage(state),
        generation_metadata={
            "mode": "strategy_pipeline",
            "fragment_count": len(state.get("strategy_fragments", [])),
            "section_count": len(state.get("composed_sections", [])),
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
        f"Persisted learning material artifacts: count={len(artifact_paths)} dir={output_dir}"
    )
    return {
        "learning_material": learning_material,
        "artifact_paths": artifact_paths,
    }
