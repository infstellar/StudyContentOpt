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
from study_content_opt.providers.parallel import run_parallel
from study_content_opt.system_a.graphs.assembly.context_builders import build_period_briefs
from study_content_opt.system_a.graphs.assembly.models import (
    ContentCore,
    PeriodBrief,
    StrategyExclusion,
    StrategyInclusion,
    StrategyPlan,
)
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_global_strategy_orchestration_prompt,
    build_period_strategy_orchestration_prompt,
    render_period_brief,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMGlobalStrategyPlanResponse,
    LLMPeriodStrategyPlanResponse,
    LLMStrategyPlanResponse,
)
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
        for strategy_names in period_strategy_map.values():
            if strategy_name in strategy_names:
                strategy_names.remove(strategy_name)
            strategy_names.insert(0, strategy_name)


def _build_default_period_strategy_map(
    *,
    content_core: ContentCore,
    registry: StrategyRegistry,
) -> dict[str, list[str]]:
    """构造默认全量 period 策略计划。

    作用：
        在 LLM-A 排除项生效前，为每个 period 分配全部自动 single-period 策略。

    关键输入输出：
        输入为内容内核与策略注册表；输出为 period_id 到策略名列表的映射。

    调用场景：
        `normalize_strategy_plan()` 在清洗 LLM-A 排除项前调用。
    """

    auto_period_strategy_names = [
        strategy.name
        for strategy in registry.list_all()
        if strategy.input_scope == "single_period"
        and getattr(strategy, "automatic_assignment_enabled", True)
    ]
    return {
        period.period_id: list(auto_period_strategy_names)
        for period in content_core.periods
    }


def _sort_period_strategy_names(
    *,
    strategy_names: list[str],
    registry: StrategyRegistry,
) -> list[str]:
    """按注册表顺序稳定排列 period 策略名。

    作用：
        optional 策略被 inclusion 加回后，仍保持和 registry 一致的执行顺序。

    关键输入输出：
        输入为某个 period 已清洗后的策略名列表；输出为去重且按注册顺序排列的列表。

    调用场景：
        `normalize_strategy_plan()` 在应用 inclusion/exclusion 后、补齐 mandatory 策略前调用。
    """

    order = {name: index for index, name in enumerate(registry.names())}
    seen: set[str] = set()
    unique_names: list[str] = []
    for strategy_name in strategy_names:
        if strategy_name in seen:
            continue
        seen.add(strategy_name)
        unique_names.append(strategy_name)
    return sorted(unique_names, key=lambda name: order.get(name, len(order)))


def normalize_strategy_plan(
    *,
    content_core: ContentCore,
    registry: StrategyRegistry,
    response: LLMStrategyPlanResponse,
) -> StrategyPlan:
    """清洗并约束 LLM-A 输出的策略计划。"""

    valid_period_ids = {period.period_id for period in content_core.periods}
    period_strategy_map = _build_default_period_strategy_map(
        content_core=content_core,
        registry=registry,
    )
    logger.info(
        "Normalizing strategy plan",
        raw_period_assignment_count=len(response.period_assignments),
        raw_period_exclusion_count=len(response.period_exclusions),
        raw_period_inclusion_count=len(response.period_inclusions),
        raw_global_strategy_count=len(response.global_strategy_names),
        valid_period_count=len(valid_period_ids),
    )

    period_exclusions: list[StrategyExclusion] = []
    seen_exclusions: set[tuple[str, str]] = set()
    for exclusion in response.period_exclusions:
        period_id = exclusion.period_id.strip()
        strategy_name = exclusion.strategy_name.strip()
        reason = exclusion.reason.strip()
        if period_id not in valid_period_ids:
            logger.warning(f"Ignoring unknown period strategy exclusion: period_id={period_id}")
            continue
        if strategy_name not in registry.names():
            logger.warning(f"Ignoring unknown strategy exclusion name: {strategy_name}")
            continue
        strategy = registry.get(strategy_name)
        if strategy.input_scope != "single_period":
            logger.warning(
                f"Ignoring non-single-period strategy exclusion: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        if not getattr(strategy, "automatic_assignment_enabled", True):
            logger.warning(
                f"Ignoring non-automatic strategy exclusion: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        if strategy_name in MANDATORY_PERIOD_STRATEGY_NAMES:
            logger.warning(
                f"Ignoring mandatory strategy exclusion: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        if not reason:
            logger.warning(
                f"Ignoring strategy exclusion without reason: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        exclusion_key = (period_id, strategy_name)
        if exclusion_key in seen_exclusions:
            logger.warning(
                f"Ignoring duplicate strategy exclusion: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        seen_exclusions.add(exclusion_key)
        if strategy_name in period_strategy_map[period_id]:
            period_strategy_map[period_id].remove(strategy_name)
        period_exclusions.append(
            StrategyExclusion(
                period_id=period_id,
                strategy_name=strategy_name,
                reason=reason,
            )
        )

    period_inclusions: list[StrategyInclusion] = []
    seen_inclusions: set[tuple[str, str]] = set()
    for inclusion in response.period_inclusions:
        period_id = inclusion.period_id.strip()
        strategy_name = inclusion.strategy_name.strip()
        reason = inclusion.reason.strip()
        if period_id not in valid_period_ids:
            logger.warning(f"Ignoring unknown period strategy inclusion: period_id={period_id}")
            continue
        if strategy_name not in registry.names():
            logger.warning(f"Ignoring unknown strategy inclusion name: {strategy_name}")
            continue
        strategy = registry.get(strategy_name)
        if strategy.input_scope != "single_period":
            logger.warning(
                f"Ignoring non-single-period strategy inclusion: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        if getattr(strategy, "automatic_assignment_enabled", True):
            logger.warning(
                f"Ignoring default-enabled strategy inclusion: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        if not reason:
            logger.warning(
                f"Ignoring strategy inclusion without reason: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        inclusion_key = (period_id, strategy_name)
        if inclusion_key in seen_inclusions:
            logger.warning(
                f"Ignoring duplicate strategy inclusion: "
                f"strategy={strategy_name} period={period_id}"
            )
            continue
        seen_inclusions.add(inclusion_key)
        if strategy_name not in period_strategy_map[period_id]:
            period_strategy_map[period_id].append(strategy_name)
        period_inclusions.append(
            StrategyInclusion(
                period_id=period_id,
                strategy_name=strategy_name,
                reason=reason,
            )
        )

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

    for period_id, strategy_names in period_strategy_map.items():
        period_strategy_map[period_id] = _sort_period_strategy_names(
            strategy_names=strategy_names,
            registry=registry,
        )

    _ensure_mandatory_period_strategies(
        period_strategy_map=period_strategy_map,
        registry=registry,
    )

    logger.info(
        "Normalized strategy plan",
        assigned_period_count=sum(1 for names in period_strategy_map.values() if names),
        total_period_strategy_count=sum(len(names) for names in period_strategy_map.values()),
        period_exclusion_count=len(period_exclusions),
        period_inclusion_count=len(period_inclusions),
        global_strategy_count=len(global_strategy_names),
    )
    return StrategyPlan(
        period_strategy_map=period_strategy_map,
        global_strategy_names=global_strategy_names,
        period_exclusions=period_exclusions,
        period_inclusions=period_inclusions,
    )


def plan_strategies_with_llm(
    *,
    content_core: ContentCore,
    registry: StrategyRegistry,
    settings: AppSettings,
) -> StrategyPlan:
    """使用 LLM-A 逐 period 生成策略编排计划。

    作用：
        将 single-period 策略例外判断拆成每个 period 独立调用，
        并把 all-periods 策略判断拆成单独的全局调用。

    关键输入输出：
        输入为内容内核、策略注册表和应用配置；输出仍为下游兼容的 `StrategyPlan`。

    调用场景：
        `orchestrate_strategies()` 节点在普通策略执行前调用。
    """

    period_briefs = build_period_briefs(content_core)
    period_brief_text = (
        "\n\n".join(render_period_brief(item) for item in period_briefs)
        or "无 period 摘要。"
    )
    default_strategy_catalog_text = registry.build_catalog_for_prompt(
        input_scope="single_period",
        automatic_assignment_enabled=True,
    )
    optional_strategy_catalog_text = registry.build_catalog_for_prompt(
        input_scope="single_period",
        automatic_assignment_enabled=False,
    )
    global_strategy_catalog_text = registry.build_catalog_for_prompt(
        input_scope="all_periods",
    )
    logger.info(
        "Invoking LLM for split strategy orchestration",
        period_count=len(content_core.periods),
        chunk_count=len(content_core.chunks),
        strategy_count=len(registry.names()),
    )

    period_responses = run_parallel(
        tasks=[
            lambda period_brief=period_brief: _invoke_period_strategy_orchestration(
                period_brief=period_brief,
                strategy_catalog_text=default_strategy_catalog_text,
                optional_strategy_catalog_text=optional_strategy_catalog_text,
                settings=settings,
            )
            for period_brief in period_briefs
        ],
        max_workers=settings.llm_max_parallel_calls,
    )
    global_response = _invoke_global_strategy_orchestration(
        period_brief_text=period_brief_text,
        global_strategy_catalog_text=global_strategy_catalog_text,
        settings=settings,
    )

    response = _merge_split_orchestration_responses(
        period_briefs=period_briefs,
        period_responses=period_responses,
        global_response=global_response,
    )
    logger.info(
        "Received split LLM strategy orchestration response",
        period_assignment_count=len(response.period_assignments),
        period_exclusion_count=len(response.period_exclusions),
        period_inclusion_count=len(response.period_inclusions),
        global_strategy_count=len(response.global_strategy_names),
    )
    return normalize_strategy_plan(
        content_core=content_core,
        registry=registry,
        response=response,
    )


def _invoke_period_strategy_orchestration(
    *,
    period_brief: PeriodBrief,
    strategy_catalog_text: str,
    optional_strategy_catalog_text: str,
    settings: AppSettings,
) -> LLMPeriodStrategyPlanResponse:
    """调用单个 period 的策略编排器。

    作用：
        为一个 period 生成默认策略排除项和 optional 策略启用项。

    关键输入输出：
        输入为当前 period brief、策略目录和配置；
        输出为仅属于该 period 的结构化编排响应。

    调用场景：
        `plan_strategies_with_llm()` 通过 `run_parallel()` 并发调用。
    """

    period_id = period_brief.period.period_id
    prompt = build_period_strategy_orchestration_prompt(
        period_brief_text=render_period_brief(period_brief),
        strategy_catalog_text=strategy_catalog_text,
        optional_strategy_catalog_text=optional_strategy_catalog_text,
    )
    logger.info(
        "Invoking LLM for period strategy orchestration",
        period_id=period_id,
    )
    return invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMPeriodStrategyPlanResponse,
        model_factory=build_text_model,
        invoke_input=prompt,
        operation_name="period_strategy_orchestration",
        model_role="text",
        cache_input_payload={
            "period_id": period_id,
            "prompt": prompt,
        },
    )


def _invoke_global_strategy_orchestration(
    *,
    period_brief_text: str,
    global_strategy_catalog_text: str,
    settings: AppSettings,
) -> LLMGlobalStrategyPlanResponse:
    """调用整课级全局策略编排器。

    作用：
        只判断 all-periods 策略是否需要执行；没有全局策略目录时直接返回空结果。

    关键输入输出：
        输入为整课 period brief 文本、全局策略目录和配置；
        输出为全局策略名列表的结构化响应。

    调用场景：
        `plan_strategies_with_llm()` 在 period 级编排完成后调用。
    """

    if not global_strategy_catalog_text.strip():
        logger.info("Skipping global strategy orchestration because catalog is empty")
        return LLMGlobalStrategyPlanResponse()

    prompt = build_global_strategy_orchestration_prompt(
        period_brief_text=period_brief_text,
        global_strategy_catalog_text=global_strategy_catalog_text,
    )
    logger.info("Invoking LLM for global strategy orchestration")
    return invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMGlobalStrategyPlanResponse,
        model_factory=build_text_model,
        invoke_input=prompt,
        operation_name="global_strategy_orchestration",
        model_role="text",
        cache_input_payload={
            "prompt": prompt,
        },
    )


def _merge_split_orchestration_responses(
    *,
    period_briefs: list[PeriodBrief],
    period_responses: list[LLMPeriodStrategyPlanResponse],
    global_response: LLMGlobalStrategyPlanResponse,
) -> LLMStrategyPlanResponse:
    """合并拆分后的 period 级和全局编排响应。

    作用：
        只保留属于当前 period 的 period 级输出，再汇总成旧归一化函数可消费的结构。

    关键输入输出：
        输入为按 period 顺序排列的响应和全局响应；
        输出为兼容 `normalize_strategy_plan()` 的响应对象。

    调用场景：
        `plan_strategies_with_llm()` 在并发调用完成后、执行归一化前调用。
    """

    period_exclusions = []
    period_inclusions = []
    for period_brief, response in zip(period_briefs, period_responses, strict=True):
        period_id = period_brief.period.period_id
        period_exclusions.extend(
            item for item in response.period_exclusions if item.period_id.strip() == period_id
        )
        period_inclusions.extend(
            item for item in response.period_inclusions if item.period_id.strip() == period_id
        )

    return LLMStrategyPlanResponse(
        period_exclusions=period_exclusions,
        period_inclusions=period_inclusions,
        global_strategy_names=list(global_response.global_strategy_names),
    )
