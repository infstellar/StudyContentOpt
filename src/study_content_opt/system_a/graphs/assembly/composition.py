"""系统 A 片段组合模块。

作用：
    封装 LLM-B 的结构性润色逻辑，以及前置/后置片段的机械转换规则。

调用场景：
    `compose_fragments()` 节点在拿到策略片段后调用这里生成最终段落。
"""

from __future__ import annotations

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Period
from study_content_opt.providers.llm import build_text_model
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    Placement,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_within_period_composition_prompt,
    render_fragments_for_composition,
)
from study_content_opt.system_a.graphs.assembly.schemas import LLMComposedSectionResponse
from study_content_opt.system_a.graphs.assembly.strategies.registry import StrategyRegistry


def sort_fragments_by_registry_order(
    *,
    fragments: list[StrategyFragment],
    registry: StrategyRegistry,
) -> list[StrategyFragment]:
    """按照策略注册顺序稳定排序片段。"""

    order_lookup = {name: index for index, name in enumerate(registry.names())}
    ordered_items = sorted(
        enumerate(fragments),
        key=lambda item: (
            order_lookup.get(item[1].strategy_name, len(order_lookup)),
            item[0],
        ),
    )
    return [fragment for _, fragment in ordered_items]


def build_mechanical_sections(
    *,
    fragments: list[StrategyFragment],
    placement: Placement,
    section_id_prefix: str,
    registry: StrategyRegistry,
    period_id: str | None = None,
) -> list[ComposedSection]:
    """把片段直接机械映射为最终段落。"""

    ordered_items = sort_fragments_by_registry_order(fragments=fragments, registry=registry)
    logger.info(
        "Building mechanical sections",
        placement=placement,
        fragment_count=len(fragments),
        period_id=period_id,
    )
    sections: list[ComposedSection] = []
    for order, fragment in enumerate(ordered_items, start=1):
        sections.append(
            ComposedSection(
                section_id=f"{section_id_prefix}_{order:03d}",
                placement=placement,
                period_id=period_id,
                order=order,
                content=fragment.content,
                fused=False,
                source_strategy=fragment.strategy_name,
                source_tag=fragment.source_tag,
                content_type=fragment.content_type,
            )
        )
    return sections


def compose_within_period_fragments_with_llm(
    *,
    period: Period,
    fragments: list[StrategyFragment],
    registry: StrategyRegistry,
    settings: AppSettings,
    issues: list[str] | None = None,
) -> list[ComposedSection]:
    """使用 LLM-B 对单个 period 的片段做结构性整合。"""

    if not fragments:
        logger.info(
            "Skipping within-period composition because fragment list is empty",
            period_id=period.period_id,
        )
        return []

    integration_hints = []
    for fragment in fragments:
        hint = registry.get(fragment.strategy_name).integration_hint
        if hint not in integration_hints:
            integration_hints.append(hint)

    prompt = build_within_period_composition_prompt(
        period_id=period.period_id,
        period_title=period.title,
        teaching_goal=period.teaching_goal,
        fragment_text=render_fragments_for_composition(fragments),
        integration_hint_text=(
            "\n".join(f"- {item}" for item in integration_hints) or "- 无额外提示。"
        ),
        style_instruction=settings.llm_writing_style_prompt,
    )
    logger.info(
        "Invoking LLM for within-period composition",
        period_id=period.period_id,
        fragment_count=len(fragments),
        integration_hint_count=len(integration_hints),
    )
    response = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=build_text_model,
        invoke_input=prompt,
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": period.period_id,
            "prompt": prompt,
        },
    )
    sections: list[ComposedSection] = []
    for order, item in enumerate(response.sections, start=1):
        content = item.content.strip()
        if not content:
            continue
        sections.append(
            ComposedSection(
                section_id=f"section_{period.period_id}_{order:03d}",
                placement="within_period",
                period_id=period.period_id,
                order=order,
                content=content,
                fused=item.fused,
                source_strategy=item.source_strategy,
                source_tag=item.source_tag,
                content_type=item.content_type,
            )
        )
    logger.info(
        "Completed within-period composition",
        period_id=period.period_id,
        section_count=len(sections),
        llm_section_count=len(response.sections),
    )

    # 这里保留一个保守回退，避免结构化润色阶段把已生成的内容全部丢失。
    if not sections:
        msg = (
            "LLM-B composition returned no sections for period "
            f"'{period.period_id}', fell back to mechanical mapping."
        )
        logger.warning(msg)
        if issues is not None:
            issues.append(msg)
        return build_mechanical_sections(
            fragments=fragments,
            placement="within_period",
            section_id_prefix=f"section_{period.period_id}",
            registry=registry,
            period_id=period.period_id,
        )
    return sections
