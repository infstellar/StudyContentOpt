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
    return f"""
当前 period：
- period_id: {context.period.period_id}
- title: {context.period.title}
- teaching_goal: {context.period.teaching_goal}
- period_summary: {context.content_briefs.period_summary}

chunk 摘要：
{chunk_lines or "无 chunk 摘要。"}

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
    available_inputs = (
        "period 摘要、chunk 摘要和原始字幕"
        if isinstance(context, SinglePeriodStrategyContext) and context.raw_transcript
        else "已提供的摘要信息"
    )
    return f"""
你是一名教学内容策略执行助手。

当前策略：
- name: {strategy_name}
- source_tag: {source_tag}
- description: {description}
- applicability_hint: {applicability_hint}

任务要求：
{task_instruction}

输出要求：
1. 只根据{available_inputs}生成内容，不引入额外知识点。
2. 返回 1 到 3 个 fragments；如果明确不适用，可以返回空列表。
3. content_type 用中文短语描述当前片段形态。
4. content 使用 Markdown。
5. 不要在正文里解释“这是某某策略产出”。

上下文：
{context_block}
""".strip()


def build_orchestration_prompt(
    *,
    period_brief_text: str,
    strategy_catalog_text: str,
) -> str:
    """构造策略编排 prompt。"""

    return f"""
你是教学策略编排器。你的任务是阅读课程内容摘要，并为每个 period 选择合适的教学策略；
同时判断是否需要执行一次全局策略。

策略列表：
{strategy_catalog_text}

编排要求：
1. 只从给定策略列表中选择。
2. `single_period` 策略放入对应的 period_assignments。
3. `all_periods` 策略只能放入 global_strategy_names，且只执行一次。
4. 策略分配应尽量克制，避免所有 period 都机械套满全部策略。
5. 如果某个 period 的内容过于单薄，可以少分配甚至不分配。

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
1. 只做结构性整合：排序、过渡、轻度去重、语气统一。
2. 不要引入新的知识点，不要扩展原片段中没有的事实。
3. 可以输出 1 到 3 个最终 sections。
4. 如果一个 section 融合了多个策略，`fused=true`，并把来源字段留空。
5. 如果一个 section 基本对应单一片段，`fused=false`，
   并保留 `source_strategy/source_tag/content_type`。
6. `content` 使用 Markdown。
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
