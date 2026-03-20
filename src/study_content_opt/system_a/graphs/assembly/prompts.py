"""系统 A 组装阶段 prompt 渲染模块。

作用：
    负责把内容内核、策略上下文和中间片段渲染成适合 LLM 消费的 prompt 文本。

调用场景：
    编排器、具体教学策略和结构性润色器在调用模型前都会复用这里的模板函数。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.models import (
    AllPeriodsStrategyContext,
    PeriodBrief,
    SinglePeriodStrategyContext,
    StrategyFragment,
)


def render_single_period_context(context: SinglePeriodStrategyContext) -> str:
    """把单 period 策略上下文渲染成 prompt 文本。"""

    chunk_lines = "\n".join(
        (
            f"- {item.chunk_id} | type={item.chunk_type.value} | summary={item.summary}"
        )
        for item in context.content_briefs.chunk_summaries
    )
    raw_transcript_block = (
        context.raw_transcript.strip()
        if context.raw_transcript and context.raw_transcript.strip()
        else "未提供原始字幕。"
    )
    slide_lines: list[str] = []
    for unit in context.period.slide_units:
        summary = unit.vlm_summary.strip() or "无课件文字摘要。"
        slide_lines.append(f"- Page {unit.page_index} [{unit.slide_type}]: {summary}")
        if unit.visual_entities:
            slide_lines.append(f"  实体: {', '.join(unit.visual_entities)}")
        if unit.formula_notes:
            slide_lines.append(f"  公式: {', '.join(unit.formula_notes)}")
    slide_block = "\n".join(slide_lines) or "无课件参考。"
    return f"""
当前 period：
- period_id: {context.period.period_id}
- title: {context.period.title}
- teaching_goal: {context.period.teaching_goal}
- period_summary: {context.content_briefs.period_summary}

chunk 摘要：
{chunk_lines or "无 chunk 摘要。"}

课件参考：
{slide_block}

原始字幕：
{raw_transcript_block}
""".strip()


def render_period_brief(period_brief: PeriodBrief) -> str:
    """把单个 period 概览渲染成紧凑文本。"""

    chunk_lines = "\n".join(
        (
            f"  - {item.chunk_id} | type={item.chunk_type.value} | summary={item.summary}"
        )
        for item in period_brief.content_briefs.chunk_summaries
    )
    return f"""
- period_id: {period_brief.period.period_id}
  title: {period_brief.period.title}
  teaching_goal: {period_brief.period.teaching_goal}
  period_summary: {period_brief.content_briefs.period_summary}
  chunks:
{chunk_lines or "  - 无 chunk 摘要。"}
""".strip()


def render_all_periods_context(context: AllPeriodsStrategyContext) -> str:
    """把跨 period 策略上下文渲染成 prompt 文本。"""

    rendered = "\n\n".join(render_period_brief(item) for item in context.period_briefs)
    return rendered or "无 period 摘要。"


def build_strategy_execution_prompt(
    *,
    strategy_name: str,
    description: str,
    applicability_hint: str,
    source_tag: str,
    task_instruction: str,
    context: SinglePeriodStrategyContext | AllPeriodsStrategyContext,
) -> str:
    """构造教学策略执行 prompt。"""

    context_block = (
        render_single_period_context(context)
        if isinstance(context, SinglePeriodStrategyContext)
        else render_all_periods_context(context)
    )
    if isinstance(context, SinglePeriodStrategyContext):
        available_parts = ["period 摘要", "chunk 摘要"]
        if context.period.slide_units:
            available_parts.append("课件参考")
        if context.raw_transcript:
            available_parts.append("原始字幕")
        available_inputs = "、".join(available_parts)
    else:
        available_inputs = "已提供的摘要信息"
    return f"""
你是一名大学课程教学内容专家。你需要用通俗易懂、全面且详尽的方式来解释和组织教学内容。
假设学生对所有新概念一无所知，请尽可能详细地解释每一个知识点。如果涉及专业术语，请同时附上易于理解的通俗解释。

## 当前策略
- name: {strategy_name}
- source_tag: {source_tag}
- description: {description}
- applicability_hint: {applicability_hint}

## 任务要求
{task_instruction}

## 输出要求
1. 以{available_inputs}为核心素材生成内容，鼓励引入相关的补充知识、背景信息和关联概念来帮助学生更好地理解。
2. 返回 1 到 8 个 fragments，尽可能充分地覆盖内容，不要吝惜篇幅。如果明确不适用，可以返回空列表。
3. content_type 用中文短语描述当前片段形态。
4. content 使用 Markdown，内容要详尽、有层次。
5. 不要在正文里解释"这是某某策略产出"。
6. 对于每个概念，不仅要给出定义，还要解释其直觉含义、物理意义或实际应用。

## 上下文
{context_block}
""".strip()


def build_orchestration_prompt(
    *,
    period_brief_text: str,
    strategy_catalog_text: str,
) -> str:
    """构造策略编排 prompt。"""

    return f"""
你是教学策略编排器。你的任务是阅读课程内容摘要，并为每个 period 充分分配教学策略，
确保学生能从多个维度理解内容；同时判断是否需要执行全局策略。

策略列表：
{strategy_catalog_text}

编排要求：
1. 只从给定策略列表中选择。
2. `single_period` 策略放入对应的 period_assignments。
3. `all_periods` 策略只能放入 global_strategy_names，且只执行一次。
4. 鼓励为每个 period 充分分配策略，让内容尽可能丰富和多角度。优先保证核心策略（如 statement）覆盖所有 period。
5. 只有当某个 period 的内容极度单薄（如仅含过渡语）时，才考虑减少分配。

课程摘要：
{period_brief_text}
""".strip()


def build_within_period_composition_prompt(
    *,
    period_id: str,
    period_title: str,
    teaching_goal: str,
    fragment_text: str,
    integration_hint_text: str,
) -> str:
    """构造 period 内部结构性润色 prompt。"""

    return f"""
你是教学内容结构性润色器。你的任务是把同一个 period 下的多个策略片段整合成最终段落。

当前 period：
- period_id: {period_id}
- title: {period_title}
- teaching_goal: {teaching_goal}

融合提示：
{integration_hint_text}

输入片段：
{fragment_text}

输出要求：
1. 做结构性整合：排序、过渡、去重、语气统一，并可补充必要的过渡性解释和衔接内容使行文流畅。
2. 可以输出 1 到 6 个最终 sections，确保内容充实完整。
3. 如果一个 section 融合了多个策略，`fused=true`，并把来源字段留空。
4. 如果一个 section 基本对应单一片段，`fused=false`，
   并保留 `source_strategy/source_tag/content_type`。
5. `content` 使用 Markdown，内容要详尽、有层次感。
""".strip()


def render_fragments_for_composition(fragments: list[StrategyFragment]) -> str:
    """把策略片段渲染成融合 prompt 所需文本。"""

    return "\n\n".join(
        (
            f"- strategy_name: {item.strategy_name}\n"
            f"  source_tag: {item.source_tag}\n"
            f"  content_type: {item.content_type}\n"
            f"  content:\n{item.content}"
        )
        for item in fragments
    )
