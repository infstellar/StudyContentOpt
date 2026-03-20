"""系统 A 策略编排模块。

作用：
    封装 LLM-A 的 prompt 构造、结构化解析和策略分配结果清洗逻辑。

调用场景：
    `orchestrate_strategies()` 节点在内容内核构建完成后调用这里生成策略计划。
"""

from __future__ import annotations

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import build_text_model
from study_content_opt.system_a.graphs.assembly.context_builders import build_period_briefs
from study_content_opt.system_a.graphs.assembly.models import ContentCore, StrategyPlan
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_orchestration_prompt,
    render_period_brief,
)
from study_content_opt.system_a.graphs.assembly.schemas import LLMStrategyPlanResponse
from study_content_opt.system_a.graphs.assembly.strategies.registry import StrategyRegistry


def normalize_strategy_plan(
    *,
    content_core: ContentCore,
    registry: StrategyRegistry,
    response: LLMStrategyPlanResponse,
) -> StrategyPlan:
    """清洗并约束 LLM-A 输出的策略计划。"""

    valid_period_ids = {period.period_id for period in content_core.periods}
    period_strategy_map = {period.period_id: [] for period in content_core.periods}
    logger.info(
        "Normalizing strategy plan",
        raw_period_assignment_count=len(response.period_assignments),
        raw_global_strategy_count=len(response.global_strategy_names),
        valid_period_count=len(valid_period_ids),
    )

    for assignment in response.period_assignments:
        if assignment.period_id not in valid_period_ids:
            logger.warning(f"Ignoring unknown period assignment: period_id={assignment.period_id}")
            continue
        normalized_names: list[str] = []
        for name in assignment.strategy_names:
            if name not in registry.names():
                logger.warning(f"Ignoring unknown strategy name: {name}")
                continue
            strategy = registry.get(name)
            if strategy.input_scope != "single_period":
                logger.warning(
                    f"Ignoring non-single-period strategy in period assignment: "
                    f"strategy={name} period={assignment.period_id}"
                )
                continue
            if name not in normalized_names:
                normalized_names.append(name)
        period_strategy_map[assignment.period_id] = normalized_names

    global_strategy_names: list[str] = []
    for name in response.global_strategy_names:
        if name not in registry.names():
            logger.warning(f"Ignoring unknown global strategy name: {name}")
            continue
        strategy = registry.get(name)
        if strategy.input_scope != "all_periods":
            logger.warning(
                f"Ignoring non-global strategy in global assignment: strategy={name}"
            )
            continue
        if name not in global_strategy_names:
            global_strategy_names.append(name)

    # 这里给出最保守兜底：如果编排器完全没有给出可用计划，则至少让每个 period 有正文策略。
    if (
        content_core.periods
        and not any(period_strategy_map.values())
        and not global_strategy_names
        and "statement" in registry.names()
    ):
        logger.warning("Falling back to default statement strategy for all periods")
        for period in content_core.periods:
            period_strategy_map[period.period_id] = ["statement"]

    logger.info(
        "Normalized strategy plan",
        assigned_period_count=sum(1 for names in period_strategy_map.values() if names),
        total_period_strategy_count=sum(len(names) for names in period_strategy_map.values()),
        global_strategy_count=len(global_strategy_names),
    )
    return StrategyPlan(
        period_strategy_map=period_strategy_map,
        global_strategy_names=global_strategy_names,
    )


def plan_strategies_with_llm(
    *,
    content_core: ContentCore,
    registry: StrategyRegistry,
    settings: AppSettings,
) -> StrategyPlan:
    """使用 LLM-A 生成策略编排计划。"""

    model = build_text_model(settings).with_structured_output(LLMStrategyPlanResponse)
    period_brief_text = "\n\n".join(
        render_period_brief(item) for item in build_period_briefs(content_core)
    ) or "无 period 摘要。"
    logger.info(
        "Invoking LLM for strategy orchestration",
        period_count=len(content_core.periods),
        chunk_count=len(content_core.chunks),
        strategy_count=len(registry.names()),
    )
    prompt = build_orchestration_prompt(
        period_brief_text=period_brief_text,
        strategy_catalog_text=registry.build_catalog_for_prompt(),
    )
    response = model.invoke(prompt)
    logger.info(
        "Received LLM strategy orchestration response",
        period_assignment_count=len(response.period_assignments),
        global_strategy_count=len(response.global_strategy_names),
    )
    return normalize_strategy_plan(
        content_core=content_core,
        registry=registry,
        response=response,
    )
