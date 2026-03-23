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
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.system_a.graphs.assembly.context_builders import build_period_briefs
from study_content_opt.system_a.graphs.assembly.models import ContentCore, StrategyPlan
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_orchestration_prompt,
    render_period_brief,
)
from study_content_opt.system_a.graphs.assembly.schemas import LLMStrategyPlanResponse
from study_content_opt.system_a.graphs.assembly.strategies.registry import (
    MANDATORY_PERIOD_STRATEGY_NAMES,
    StrategyRegistry,
)


def _ensure_mandatory_period_strategies(
    *,
    period_strategy_map: dict[str, list[str]],
    registry: StrategyRegistry,
) -> None:
    """为每个 period 补齐必须执行的基线策略。

    作用：
        保证像“原始课程资料重述”这类基础策略不会因 LLM-A 漏分配而缺失，
        同时通过前插顺序让它们在单个 period 内先执行。

    关键输入输出：
        输入为已经清洗过的 `period_strategy_map` 与策略注册表；
        该函数原地修改映射，把已注册的必选单 period 策略插入到每个 period 的列表首位。

    调用场景：
        `normalize_strategy_plan()` 在完成 LLM 输出过滤与兜底策略后调用。
    """

    for strategy_name in reversed(MANDATORY_PERIOD_STRATEGY_NAMES):
        if strategy_name not in registry.names():
            continue
        strategy = registry.get(strategy_name)
        if strategy.input_scope != "single_period":
            continue
        for period_id, strategy_names in period_strategy_map.items():
            if strategy_name in strategy_names:
                strategy_names.remove(strategy_name)
            strategy_names.insert(0, strategy_name)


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

    _ensure_mandatory_period_strategies(
        period_strategy_map=period_strategy_map,
        registry=registry,
    )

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
    response = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyPlanResponse,
        model_factory=build_text_model,
        invoke_input=prompt,
        operation_name="strategy_orchestration",
        model_role="text",
        cache_input_payload={
            "prompt": prompt,
        },
    )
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
