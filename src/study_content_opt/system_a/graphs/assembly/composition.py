"""系统 A 片段组合模块。

作用：
    封装 LLM-B 的结构性润色逻辑，以及前置/后置片段的机械转换规则。

调用场景：
    `compose_fragments()` 节点在拿到策略片段后调用这里生成最终段落。
"""

from __future__ import annotations

import re

from langchain_core.exceptions import OutputParserException
from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Period
from study_content_opt.providers.llm import build_text_model, resolve_model_route
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.providers.llm_writing_styles import resolve_llm_writing_style
from study_content_opt.system_a.graphs.assembly.markdown_normalization import (
    sanitize_markdown_text,
)
from study_content_opt.system_a.graphs.assembly.models import (
    CitationSpan,
    ComposedSection,
    Placement,
    PlannedSection,
    SectionContribution,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_section_composition_prompt,
    build_within_period_composition_prompt,
    render_fragments_for_composition,
)
from study_content_opt.system_a.graphs.assembly.schemas import LLMComposedSectionResponse
from study_content_opt.system_a.graphs.assembly.strategies.registry import StrategyRegistry

_CITE_PATTERN = re.compile(r"\[cite:([A-Z]\d+(?:,[A-Z]\d+)*)\]")
_TRAILING_CITE_PUNCTUATION_PATTERN = re.compile(
    r"^[\s.,;:!?，。；：！？、…）\]\}》」』”’\"')]*$"
)


def _is_only_trailing_cite_punctuation(text: str) -> bool:
    """判断 cite 后剩余内容是否只是标点或空白。

    作用：
        允许中文写作中常见的 `[cite:F0001]。` 形式，
        避免把可恢复的标点尾巴误判为无来源正文。

    关键输入输出：
        输入为最后一个 cite marker 后的尾部文本；输出为布尔值，
        `True` 表示该尾部不携带新的正文语义。

    调用场景：
        `_validate_cite_blocks()` 和 `_parse_citation_spans()` 在判断
        段尾 cite 合法性与尾部裸文本时调用。
    """

    return bool(text) and _TRAILING_CITE_PUNCTUATION_PATTERN.fullmatch(text)


def _ends_with_cite_or_trailing_punctuation(text: str) -> bool:
    """判断 Markdown block 是否以 cite 或 cite 后标点结束。"""

    matches = list(_CITE_PATTERN.finditer(text))
    if not matches:
        return False
    trailing_text = text[matches[-1].end() :]
    return not trailing_text.strip() or _is_only_trailing_cite_punctuation(trailing_text)


class CompositionFailureError(RuntimeError):
    """单个 period 的 LLM-B 组合失败。

    作用：
        把 LLM-B 组合失败从普通 validation issue 升级为显式领域错误，
        让上层节点可以阻止失败结果被当作完整学习材料接受。

    核心字段含义：
        `period_id` 标识失败的 period；`fragment_count` 表示本次参与 LLM-B
        组合的片段数；`stage` 标识失败阶段；`reason` 保存可读失败原因。

    调用场景：
        `compose_within_period_fragments_with_llm()` 在组合结果未通过接受条件时抛出，
        `compose_fragments()` 捕获后聚合为全局失败状态。
    """

    def __init__(
        self,
        *,
        period_id: str,
        fragment_count: int,
        stage: str,
        reason: str,
    ) -> None:
        """保存失败上下文并构造可读错误消息。"""

        self.period_id = period_id
        self.fragment_count = fragment_count
        self.stage = stage
        self.reason = reason
        super().__init__(self.to_issue())

    def to_issue(self) -> str:
        """把失败上下文转换为 validation issue 文案。"""

        return (
            "Composition failure for period "
            f"'{self.period_id}' at {self.stage}: {self.reason}"
        )


class EmptyCompositionSectionsError(ValueError):
    """LLM-B 返回了结构合法但不可用的空融合结果。

    作用：
        区分“JSON/schema 解析失败”和“业务语义上没有产出 section”的情况，
        让调用方可以显式拒绝本次组合，同时避免把空结果写入缓存。

    核心字段含义：
        该异常不携带额外字段，错误消息用于日志和调试 trace。

    调用场景：
        `compose_within_period_fragments_with_llm()` 传入缓存层的 response validator
        在发现无可用 section 时抛出。
    """


def _validate_non_empty_composition_response(
    response: LLMComposedSectionResponse,
) -> None:
    """校验 LLM-B 融合响应至少包含一个可用 section。

    作用：
        把 `{"sections": []}` 或只有空正文的响应视为语义失败，
        防止这类 provider 成功响应进入结构化缓存。

    关键输入输出：
        输入为 LLM-B 的结构化响应；输出为空，校验失败时抛出异常。

    调用场景：
        `compose_within_period_fragments_with_llm()` 调用缓存层时作为
        `response_validator` 传入。
    """

    if any(item.content.strip() for item in response.sections):
        return
    raise EmptyCompositionSectionsError("LLM-B composition response contains no usable sections.")


def _raise_composition_failure(
    *,
    period_id: str,
    fragment_count: int,
    stage: str,
    reason: str,
    issues: list[str] | None,
    error_type: str | None = None,
) -> None:
    """记录并抛出 LLM-B 组合失败。

    作用：
        统一 composition failure 的日志、validation issue 和异常对象，
        避免各失败分支自行拼接不一致的文案。

    关键输入输出：
        输入为失败 period、片段数量、阶段和原因；输出为抛出
        `CompositionFailureError`，不会正常返回。

    调用场景：
        `compose_within_period_fragments_with_llm()` 在解析、校验或空输出失败时调用。
    """

    error = CompositionFailureError(
        period_id=period_id,
        fragment_count=fragment_count,
        stage=stage,
        reason=reason,
    )
    logger.warning(
        "LLM-B composition failed",
        operation_name="within_period_composition",
        period_id=period_id,
        fragment_count=fragment_count,
        stage=stage,
        reason=reason,
        error_type=error_type or type(error).__name__,
    )
    if issues is not None:
        issues.append(error.to_issue())
    raise error


def _append_cite_to_markdown_blocks(content: str, cite_ids: list[str]) -> str:
    """为机械映射内容补充段末 cite 标记。

    作用：
        在不依赖 LLM 的机械路径中，把单一来源的 cite 追加到每个正文块结尾，
        让最终 section 与融合路径保持统一的 provenance 表达方式。

    关键输入输出：
        输入为原始 Markdown 内容和一个或多个 cite id；
        输出为带段末 cite 标记的 Markdown 文本。

    调用场景：
        `build_mechanical_sections()` 在 before_all / after_all 或回退路径中调用。
    """

    marker = f"[cite:{','.join(cite_ids)}]"
    parts = re.split(r"(\n\s*\n)", content.strip())
    rendered_parts: list[str] = []
    for part in parts:
        if not part:
            continue
        if re.fullmatch(r"\n\s*\n", part):
            rendered_parts.append(part)
            continue
        stripped = part.strip()
        if not stripped:
            rendered_parts.append(part)
            continue
        if stripped.startswith("#") and "\n" not in stripped:
            rendered_parts.append(part)
            continue
        rendered_parts.append(f"{part.rstrip()}{marker}")
    return "".join(rendered_parts)


def _validate_cite_blocks(
    *,
    content_with_cite: str,
    section_label: str,
    warnings: list[str] | None,
) -> None:
    """按自然段粒度收集 cite 格式提醒。

    作用：
        对 LLM 输出做轻量约束检查，尽早发现“自然段未以 cite 结尾”等
        格式问题，但不把这类问题升级为来源合法性失败。

    关键输入输出：
        输入为带 cite 的 Markdown 与 section 标识；输出通过 `warnings`
        追加非阻断问题描述。

    调用场景：
        `compose_within_period_fragments_with_llm()` 在解析引用前调用。
    """

    if warnings is None:
        return
    blocks = re.split(r"\n\s*\n", content_with_cite.strip())
    for block_index, block in enumerate(blocks, start=1):
        stripped = block.strip()
        if not stripped:
            continue
        # 允许独立标题块不带 cite，其余自然段应至少出现一个 cite 标记。
        if stripped.startswith("#") and "\n" not in stripped and "[cite:" not in stripped:
            continue
        if not _ends_with_cite_or_trailing_punctuation(stripped):
            warnings.append(
                f"Section '{section_label}' block {block_index} does not end with a cite marker."
            )


def _parse_citation_spans(
    *,
    content_with_cite: str,
    valid_cite_ids: set[str],
    section_label: str,
    issues: list[str] | None,
    warnings: list[str] | None = None,
) -> tuple[str, list[CitationSpan], list[str]]:
    """解析带 cite 标记的 Markdown 内容。

    作用：
        把 LLM 输出中的 `[cite:...]` 语法转换成干净正文与结构化引用区间，
        并在同一步中完成基础合法性校验与非阻断格式提醒收集。

    关键输入输出：
        输入为带 cite 的 Markdown、合法 cite id 集合、阻断问题列表和
        非阻断提醒列表；
        输出为清洗后的正文、citation spans 与按出现顺序收集的来源 id。

    调用场景：
        `compose_within_period_fragments_with_llm()` 和机械映射路径都会调用。
    """

    clean_parts: list[str] = []
    spans: list[CitationSpan] = []
    referenced_ids: list[str] = []
    cursor = 0
    clean_length = 0

    _validate_cite_blocks(
        content_with_cite=content_with_cite,
        section_label=section_label,
        warnings=warnings,
    )

    for match in _CITE_PATTERN.finditer(content_with_cite):
        text_segment = content_with_cite[cursor : match.start()]
        if text_segment:
            start = clean_length
            clean_parts.append(text_segment)
            clean_length += len(text_segment)
            cite_ids = [item.strip() for item in match.group(1).split(",") if item.strip()]
            invalid_ids = [item for item in cite_ids if item not in valid_cite_ids]
            if invalid_ids and issues is not None:
                issues.append(
                    f"Section '{section_label}' contains unknown cite ids: "
                    f"{', '.join(invalid_ids)}."
                )
            if text_segment.strip():
                spans.append(CitationSpan(start=start, end=clean_length, cite_ids=cite_ids))
                for cite_id in cite_ids:
                    if cite_id not in referenced_ids:
                        referenced_ids.append(cite_id)
        cursor = match.end()

    trailing_text = content_with_cite[cursor:]
    if trailing_text:
        clean_parts.append(trailing_text)
        clean_length += len(trailing_text)
        if (
            trailing_text.strip()
            and not _is_only_trailing_cite_punctuation(trailing_text)
            and issues is not None
        ):
            issues.append(
                f"Section '{section_label}' contains trailing text without a closing cite marker."
            )

    return "".join(clean_parts).strip(), spans, referenced_ids


def _build_composed_section(
    *,
    section_id: str,
    placement: Placement,
    period_id: str | None,
    order: int,
    content_type: str | None,
    content_with_cite: str,
    fragment_lookup: dict[str, StrategyFragment],
    planned_section_id: str | None = None,
    section_role: str | None = None,
    learning_goal: str | None = None,
    source_subtitle_ids: list[str] | None = None,
    source_slide_ids: list[str] | None = None,
    source_contribution_ids: list[str] | None = None,
    issues: list[str] | None = None,
    warnings: list[str] | None = None,
) -> ComposedSection:
    """根据 cite 解析结果构造最终段落对象。

    作用：
        统一把带 cite 的原始输出转换成最终 `ComposedSection`，
        并由程序确定性聚合来源字段，避免 provenance 依赖 LLM 填写；
        同时把来源合法性问题和格式提醒分离，避免格式偏好阻断产物。

    关键输入输出：
        输入为 section 基础元数据、带 cite 正文和 fragment 查找表；
        输出为包含清洗正文、引用区间和聚合来源的最终段落对象。

    调用场景：
        机械映射路径和 LLM 融合路径都会复用该函数。
    """

    sanitized_content_with_cite = sanitize_markdown_text(content_with_cite)
    content, citation_spans, referenced_ids = _parse_citation_spans(
        content_with_cite=sanitized_content_with_cite,
        valid_cite_ids=set(fragment_lookup),
        section_label=section_id,
        issues=issues,
        warnings=warnings,
    )
    source_fragment_ids = [cite_id for cite_id in referenced_ids if cite_id in fragment_lookup]
    aggregated_subtitle_ids: list[str] = []
    aggregated_slide_ids: list[str] = []
    source_strategies: list[str] = []
    source_tags: list[str] = []
    for cite_id in source_fragment_ids:
        fragment = fragment_lookup[cite_id]
        for subtitle_id in fragment.source_subtitle_ids:
            if subtitle_id not in aggregated_subtitle_ids:
                aggregated_subtitle_ids.append(subtitle_id)
        for slide_id in fragment.source_slide_ids:
            if slide_id not in aggregated_slide_ids:
                aggregated_slide_ids.append(slide_id)
        if fragment.strategy_name not in source_strategies:
            source_strategies.append(fragment.strategy_name)
        if fragment.source_tag and fragment.source_tag not in source_tags:
            source_tags.append(fragment.source_tag)

    return ComposedSection(
        section_id=section_id,
        placement=placement,
        period_id=period_id,
        order=order,
        content=content,
        content_with_cite=sanitized_content_with_cite,
        fused=len(source_fragment_ids) > 1,
        source_strategy=source_strategies[0] if len(source_strategies) == 1 else None,
        source_tag=source_tags[0] if len(source_tags) == 1 else None,
        content_type=content_type,
        planned_section_id=planned_section_id,
        section_role=section_role,  # type: ignore[arg-type]
        learning_goal=learning_goal,
        citation_spans=citation_spans,
        source_subtitle_ids=list(source_subtitle_ids or aggregated_subtitle_ids),
        source_slide_ids=list(source_slide_ids or aggregated_slide_ids),
        source_fragment_ids=source_fragment_ids,
        source_contribution_ids=list(source_contribution_ids or []),
        source_strategies=source_strategies,
        source_tags=source_tags,
    )


def _render_planned_section_for_composition(planned_section: PlannedSection) -> str:
    """把单个 planned section 渲染为 composer 输入。

    作用：
        为 section 级润色器提供稳定边界、学习目标和来源范围。

    关键输入输出：
        输入为 `PlannedSection`；输出为多行文本。

    调用场景：
        `compose_section_contributions_with_llm()` 构造 prompt 时调用。
    """

    lines = [
        f"- section_id: {planned_section.section_id}",
        f"- order: {planned_section.order}",
        f"- title: {planned_section.title}",
        f"- learning_goal: {planned_section.learning_goal}",
        f"- section_role: {planned_section.section_role}",
        f"- boundary_rationale: {planned_section.boundary_rationale}",
    ]
    if planned_section.topic_label:
        lines.append(f"- topic_label: {planned_section.topic_label}")
    if planned_section.facets:
        lines.append(f"- facets: {', '.join(planned_section.facets)}")
    if planned_section.source_subtitle_ids:
        lines.append(f"- source_subtitle_ids: {', '.join(planned_section.source_subtitle_ids)}")
    if planned_section.source_slide_ids:
        lines.append(f"- source_slide_ids: {', '.join(planned_section.source_slide_ids)}")
    return "\n".join(lines)


def _fragments_from_section_contributions(
    contributions: list[SectionContribution],
) -> list[StrategyFragment]:
    """把 section contribution 转为 composer 可复用的 cite 输入。

    作用：
        复用现有 citation parser，同时保留 final section 到 contribution 的回指。

    关键输入输出：
        输入为同一个 planned section 下的 contributions；
        输出为带 cite id 的轻量 `StrategyFragment` 列表，优先复用原 fragment cite id。

    调用场景：
        `compose_section_contributions_with_llm()` 调用旧 prompt 渲染与 cite 解析逻辑前使用。
    """

    fragments: list[StrategyFragment] = []
    for contribution in contributions:
        cite_id = (
            contribution.source_fragment_ids[0]
            if contribution.source_fragment_ids
            else contribution.contribution_id
        )
        fragments.append(
            StrategyFragment(
                cite_id=cite_id,
                strategy_name=contribution.strategy_name,
                period_id=contribution.period_id,
                content_type=contribution.contribution_role,
                source_tag=contribution.strategy_name,
                content=contribution.content,
                target_section_id=contribution.section_id,
                contribution_role=contribution.contribution_role,
                source_subtitle_ids=list(contribution.source_subtitle_ids),
                source_slide_ids=list(contribution.source_slide_ids),
                source_subtitles=list(contribution.source_subtitles),
                source_slides=list(contribution.source_slides),
            )
        )
    return fragments


def compose_section_contributions_with_llm(
    *,
    period: Period,
    planned_section: PlannedSection,
    contributions: list[SectionContribution],
    registry: StrategyRegistry,
    settings: AppSettings,
    issues: list[str] | None = None,
) -> ComposedSection:
    """使用 LLM-B 在单个 planned section 内组合 contributions。

    作用：
        将 composition 边界收窄到一个 base section，保证 composer 不重新切分 period。

    关键输入输出：
        输入为 period、一个 planned section 和归属该 section 的 contributions；
        输出为唯一的 `ComposedSection`，并保留 planned section 与 contribution 回指。

    调用场景：
        `compose_fragments()` 检测到 `period_section_plans` 后逐 section 调用。
    """

    source_contribution_ids = [item.contribution_id for item in contributions]
    fragments = _fragments_from_section_contributions(contributions)
    if not fragments:
        content = f"### {planned_section.title}\n\n{planned_section.learning_goal}"
        return ComposedSection(
            section_id=planned_section.section_id,
            placement="within_period",
            period_id=period.period_id,
            order=planned_section.order,
            content=content,
            content_with_cite=content,
            fused=False,
            content_type=planned_section.section_role,
            planned_section_id=planned_section.section_id,
            section_role=planned_section.section_role,
            learning_goal=planned_section.learning_goal,
            source_subtitle_ids=list(planned_section.source_subtitle_ids),
            source_slide_ids=list(planned_section.source_slide_ids),
            source_contribution_ids=source_contribution_ids,
        )

    integration_hints: list[str] = []
    fragment_lookup: dict[str, StrategyFragment] = {}
    for fragment in fragments:
        if not fragment.cite_id:
            raise ValueError("Section composition requires contribution cite id.")
        fragment_lookup[fragment.cite_id] = fragment
        try:
            hint = registry.get(fragment.strategy_name).integration_hint
        except KeyError:
            hint = "按当前 section 学习目标融合该 contribution。"
        if hint not in integration_hints:
            integration_hints.append(hint)

    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name="section_contribution_composition",
    )
    writing_style = resolve_llm_writing_style(
        settings,
        operation_name="section_contribution_composition",
        model_role="text",
        route_override=route,
    )
    prompt = build_section_composition_prompt(
        period_id=period.period_id,
        period_title=period.title,
        planned_section_text=_render_planned_section_for_composition(planned_section),
        contribution_text=render_fragments_for_composition(fragments),
        integration_hint_text=(
            "\n".join(f"- {item}" for item in integration_hints) or "- 无额外提示。"
        ),
        style_instruction=writing_style.style_instruction,
    )
    response = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=build_text_model,
        invoke_input=prompt,
        operation_name="section_contribution_composition",
        model_role="text",
        cache_input_payload={
            "period_id": period.period_id,
            "section_id": planned_section.section_id,
            "prompt": prompt,
            "writing_style": writing_style.to_cache_payload(),
        },
        response_validator=_validate_non_empty_composition_response,
    )
    content_with_cite = "\n\n".join(
        item.content.strip() for item in response.sections if item.content.strip()
    ).strip()
    if not content_with_cite:
        _raise_composition_failure(
            period_id=period.period_id,
            fragment_count=len(fragments),
            stage="response_validation",
            reason="Section composition returned no usable content.",
            issues=issues,
        )
    expected_fragment_ids = [item.cite_id for item in fragments if item.cite_id]
    section_issues: list[str] = []
    section_warnings: list[str] = []
    section = _build_composed_section(
        section_id=planned_section.section_id,
        placement="within_period",
        period_id=period.period_id,
        order=planned_section.order,
        content_type=planned_section.section_role,
        content_with_cite=content_with_cite,
        fragment_lookup=fragment_lookup,
        planned_section_id=planned_section.section_id,
        section_role=planned_section.section_role,
        learning_goal=planned_section.learning_goal,
        source_subtitle_ids=list(planned_section.source_subtitle_ids),
        source_slide_ids=list(planned_section.source_slide_ids),
        source_contribution_ids=source_contribution_ids,
        issues=section_issues,
        warnings=section_warnings,
    )
    missing_fragment_ids = [
        cite_id for cite_id in expected_fragment_ids if cite_id not in section.source_fragment_ids
    ]
    if missing_fragment_ids:
        warning = (
            "Section composition did not cite all input fragments: "
            f"period_id={period.period_id}, section_id={planned_section.section_id}, "
            f"missing_cite_ids={', '.join(missing_fragment_ids)}"
        )
        section_warnings.append(warning)
    if issues is not None:
        issues.extend(section_warnings)
    if section_issues:
        if issues is not None:
            issues.extend(section_issues)
        _raise_composition_failure(
            period_id=period.period_id,
            fragment_count=len(fragments),
            stage="citation_validation",
            reason="; ".join(section_issues),
            issues=issues,
        )
    return section


def _is_raw_material_fragment(fragment: StrategyFragment) -> bool:
    """判断片段是否属于必须机械保留的原始资料重述内容。

    作用：
        把 `raw_material_restatement` 从自由融合链路中剥离出来，
        避免覆盖型原始资料在结构润色阶段被摘要化压缩。

    关键输入输出：
        输入为单个策略片段；输出为布尔值，表示是否应跳过 LLM 融合。

    调用场景：
        `compose_within_period_fragments_with_llm()` 在组装融合输入前调用。
    """

    return (
        fragment.strategy_name == "raw_material_restatement"
        or fragment.source_tag == "raw_material_restatement"
    )


def _split_fragments_for_composition(
    fragments: list[StrategyFragment],
) -> tuple[list[StrategyFragment], list[StrategyFragment]]:
    """拆分“机械保留片段”和“允许融合片段”。

    作用：
        把覆盖型原始资料、交互块片段与其余解释型片段分开处理，
        减少润色阶段误删原文或泄露交互反馈内容的风险。

    关键输入输出：
        输入为单个 period 的全部片段；
        输出为 `(preserved_fragments, composable_fragments)` 二元组；
        交互块片段会留在 fragment 产物中，但不进入正文 section 构造。

    调用场景：
        `compose_within_period_fragments_with_llm()` 在真正调用模型前调用。
    """

    preserved_fragments: list[StrategyFragment] = []
    composable_fragments: list[StrategyFragment] = []
    for fragment in fragments:
        if fragment.composition_mode == "preserve_as_interactive_block":
            continue
        if _is_raw_material_fragment(fragment):
            preserved_fragments.append(fragment)
            continue
        composable_fragments.append(fragment)
    return preserved_fragments, composable_fragments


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
    start_order: int = 1,
) -> list[ComposedSection]:
    """把片段直接机械映射为最终段落。

    作用：
        对无需 LLM 融合的片段做确定性 section 构造，同时自动补充 cite 和聚合来源。

    关键输入输出：
        输入为片段列表、输出位置、section 前缀和注册表；
        输出为按顺序生成的最终段落列表。

    调用场景：
        `before_all` / `after_all` 机械映射，以及 preserved fragments 的保留路径。
    """

    ordered_items = sort_fragments_by_registry_order(fragments=fragments, registry=registry)
    logger.info(
        "Building mechanical sections",
        placement=placement,
        fragment_count=len(fragments),
        period_id=period_id,
    )
    sections: list[ComposedSection] = []
    for order, fragment in enumerate(ordered_items, start=start_order):
        if not fragment.cite_id:
            raise ValueError("Mechanical section construction requires fragment.cite_id.")
        sections.append(
            _build_composed_section(
                section_id=f"{section_id_prefix}_{order:03d}",
                placement=placement,
                period_id=period_id,
                order=order,
                content_type=fragment.content_type,
                content_with_cite=_append_cite_to_markdown_blocks(
                    fragment.content,
                    [fragment.cite_id],
                ),
                fragment_lookup={fragment.cite_id: fragment},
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
    """使用 LLM-B 对单个 period 的片段做结构性整合。

    作用：
        让模型专注于内容融合与 cite 标记，再由程序解析 cite 并恢复结构化 provenance。

    关键输入输出：
        输入为当前 period、片段列表、策略注册表和全局配置；
        输出为带引用区间和聚合来源信息的最终段落列表。

    调用场景：
        `compose_fragments()` 在处理 within-period 片段时调用。
    """

    if not fragments:
        logger.info(
            "Skipping within-period composition because fragment list is empty",
            period_id=period.period_id,
        )
        return []

    preserved_fragments, composable_fragments = _split_fragments_for_composition(fragments)
    sections = build_mechanical_sections(
        fragments=preserved_fragments,
        placement="within_period",
        section_id_prefix=f"section_{period.period_id}",
        registry=registry,
        period_id=period.period_id,
        start_order=1,
    )
    if not composable_fragments:
        logger.info(
            "Skipped LLM composition because all fragments were preserved mechanically",
            period_id=period.period_id,
            preserved_fragment_count=len(preserved_fragments),
        )
        return sections

    integration_hints = []
    fragment_lookup: dict[str, StrategyFragment] = {}
    for fragment in composable_fragments:
        if not fragment.cite_id:
            raise ValueError("LLM composition requires fragment.cite_id.")
        fragment_lookup[fragment.cite_id] = fragment
        hint = registry.get(fragment.strategy_name).integration_hint
        if hint not in integration_hints:
            integration_hints.append(hint)

    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name="within_period_composition",
    )
    writing_style = resolve_llm_writing_style(
        settings,
        operation_name="within_period_composition",
        model_role="text",
        route_override=route,
    )
    prompt = build_within_period_composition_prompt(
        period_id=period.period_id,
        period_title=period.title,
        teaching_goal=period.teaching_goal,
        fragment_text=render_fragments_for_composition(composable_fragments),
        integration_hint_text=(
            "\n".join(f"- {item}" for item in integration_hints) or "- 无额外提示。"
        ),
        style_instruction=writing_style.style_instruction,
    )
    logger.info(
        "Invoking LLM for within-period composition",
        period_id=period.period_id,
        fragment_count=len(composable_fragments),
        preserved_fragment_count=len(preserved_fragments),
        integration_hint_count=len(integration_hints),
    )
    try:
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
                "writing_style": writing_style.to_cache_payload(),
            },
            response_validator=_validate_non_empty_composition_response,
        )
    except EmptyCompositionSectionsError as error:
        _raise_composition_failure(
            period_id=period.period_id,
            fragment_count=len(composable_fragments),
            stage="response_validation",
            reason="LLM-B composition returned no usable sections.",
            issues=issues,
            error_type=type(error).__name__,
        )
    except OutputParserException as error:
        _raise_composition_failure(
            period_id=period.period_id,
            fragment_count=len(composable_fragments),
            stage="structured_output_parse",
            reason="LLM-B composition returned malformed structured output.",
            issues=issues,
            error_type=type(error).__name__,
        )
    llm_sections: list[ComposedSection] = []
    for order, item in enumerate(response.sections, start=1):
        content_with_cite = item.content.strip()
        if not content_with_cite:
            continue
        section_issues: list[str] = []
        section_warnings: list[str] = []
        section = _build_composed_section(
            section_id=f"section_{period.period_id}_{order + len(sections):03d}",
            placement="within_period",
            period_id=period.period_id,
            order=order + len(sections),
            content_type=item.content_type,
            content_with_cite=content_with_cite,
            fragment_lookup=fragment_lookup,
            issues=section_issues,
            warnings=section_warnings,
        )
        if section_warnings and issues is not None:
            issues.extend(section_warnings)
        if section_issues:
            if issues is not None:
                issues.extend(section_issues)
            _raise_composition_failure(
                period_id=period.period_id,
                fragment_count=len(composable_fragments),
                stage="citation_validation",
                reason="; ".join(section_issues),
                issues=issues,
            )
        llm_sections.append(section)
    logger.info(
        "Completed within-period composition",
        period_id=period.period_id,
        section_count=len(sections) + len(llm_sections),
        llm_section_count=len(response.sections),
    )

    if not llm_sections:
        _raise_composition_failure(
            period_id=period.period_id,
            fragment_count=len(composable_fragments),
            stage="response_validation",
            reason="LLM-B composition returned no usable sections.",
            issues=issues,
        )

    sections.extend(llm_sections)
    return sections
