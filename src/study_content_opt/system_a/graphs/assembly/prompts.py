"""系统 A 组装阶段 prompt 渲染模块。

作用：
    负责把内容内核、策略上下文和中间片段渲染成适合 LLM 消费的 prompt 文本。

调用场景：
    编排器、具体教学策略和结构性润色器在调用模型前都会复用这里的模板函数。
"""

from __future__ import annotations

from study_content_opt.domain.models import SlideUnit, SubtitleUnit
from study_content_opt.prompts.structured_output_examples import (
    COMPOSED_SECTION_EXAMPLE,
    FAQ_FRAGMENT_EXAMPLE,
    GLOBAL_STRATEGY_PLAN_EXAMPLE,
    PERIOD_STRATEGY_PLAN_EXAMPLE,
    PERIOD_SUMMARY_EXAMPLE,
    QUIZ_FRAGMENT_EXAMPLE,
    RAW_MATERIAL_EXPLANATION_EXAMPLE,
    RAW_MATERIAL_RESTATEMENT_EXAMPLE,
    STRATEGY_FRAGMENT_EXAMPLE,
    render_structured_output_example,
)
from study_content_opt.system_a.graphs.assembly.models import (
    AllPeriodsStrategyContext,
    PeriodBrief,
    PeriodSectionEmphasisPlan,
    PeriodSectionPlan,
    SectionPlanningContext,
    SinglePeriodStrategyContext,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.ppt_line_insertion import (
    PPTPeriodInsertionContext,
)


def build_period_summary_prompt(context: SinglePeriodStrategyContext) -> str:
    """构造固定 period 摘要生成 prompt。"""

    chunk_lines = "\n".join(
        f"- {item.chunk_id} | type={item.chunk_type.value} | summary={item.summary}"
        for item in context.content_briefs.chunk_summaries
    )
    raw_transcript_block = (
        context.raw_transcript.strip()
        if context.raw_transcript and context.raw_transcript.strip()
        else "未提供原始字幕。"
    )
    return f"""
你是一名大学课程学习材料编辑。请为单个 period 生成一段固定摘要，供阅读器在切换 period 时直接展示。

## 当前 period
- period_id: {context.period.period_id}
- title: {context.period.title}
- teaching_goal: {context.period.teaching_goal}

## chunk 摘要
{chunk_lines or "无 chunk 摘要。"}

## 原始字幕
{raw_transcript_block}

## 输出要求
1. 只返回一个 `summary` 字段，不要输出额外说明。
2. 使用中文自然段，不要用列表。
3. 摘要必须同时说明“这段在讲什么”和“这段希望学生学会什么/理解什么”。
4. 摘要正文长度必须在 50 到 300 字之间。
5. 不要重复抄写标题，要把信息组织成适合阅读器直接展示的概括文本。
6. 不要使用 Markdown 标题、引用标记或代码块。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=PERIOD_SUMMARY_EXAMPLE,
    extra_notes=(
        "不要只返回裸摘要文本，必须返回一个 JSON 对象，且顶层只能包含 `summary` 字段。",
    ),
)}
""".strip()


def render_writing_style_requirements(style_instruction: str) -> str:
    """渲染写作风格约束文本。

    作用：
        将 resolver 解析后的文风提示整理成 prompt 中可直接拼接的独立段落。

    关键输入输出：
        输入为最终文风字符串；若为空则返回空串，否则返回带标题的约束块。

    调用场景：
        正文生成和结构润色阶段都会复用，确保模型遵循统一文风。
    """

    normalized = style_instruction.strip()
    if not normalized:
        return ""
    return f"""
## 文风要求
{normalized}
""".strip()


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
    section_plan_block = (
        render_period_section_plan_for_prompt(context.section_plan)
        if context.section_plan is not None
        else "尚未提供 section plan。"
    )
    emphasis_plan_block = (
        render_period_section_emphasis_plan_for_prompt(context.section_emphasis_plan)
        if context.section_emphasis_plan is not None
        else "尚未提供 section emphasis budget review。"
    )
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

当前 period 的 base section plan：
{section_plan_block}

当前 period 的 section emphasis budget review：
{emphasis_plan_block}

原始字幕：
{raw_transcript_block}
""".strip()


def render_period_section_plan_for_prompt(section_plan: PeriodSectionPlan | None) -> str:
    """把 period section plan 渲染为策略和 composer 可读文本。

    作用：
        给策略提供稳定 section 锚点清单，使其可以按需选择目标 section 填充。

    关键输入输出：
        输入为可选 `PeriodSectionPlan`；输出为包含 section id、角色和学习目标的文本。

    调用场景：
        普通策略 prompt、section composer prompt 和调试日志需要展示 section plan 时使用。
    """

    if section_plan is None or not section_plan.sections:
        return "无 section plan。"
    lines: list[str] = []
    for section in sorted(section_plan.sections, key=lambda item: item.order):
        lines.append(
            "- "
            f"section_id: {section.section_id} | order: {section.order} | "
            f"role: {section.section_role} | title: {section.title} | "
            f"learning_goal: {section.learning_goal}"
        )
        if section.topic_label:
            lines.append(f"  topic_label: {section.topic_label}")
        if section.facets:
            lines.append(f"  facets: {', '.join(section.facets)}")
        lines.append(f"  boundary_rationale: {section.boundary_rationale}")
        if section.source_subtitle_ids:
            lines.append(f"  source_subtitle_ids: {', '.join(section.source_subtitle_ids)}")
        if section.source_slide_ids:
            lines.append(f"  source_slide_ids: {', '.join(section.source_slide_ids)}")
    return "\n".join(lines)


def render_period_section_emphasis_plan_for_prompt(
    emphasis_plan: PeriodSectionEmphasisPlan | None,
) -> str:
    """把 section emphasis review 渲染为策略可读预算文本。

    作用：
        让单 period 策略在生成 contribution 前知道每个 section 的允许策略和展开档位。

    关键输入输出：
        输入为可选 `PeriodSectionEmphasisPlan`；输出为包含 emphasis、evidence、
        budget 和策略边界的文本。

    调用场景：
        `render_single_period_context()` 和相关 prompt 测试使用。
    """

    if emphasis_plan is None or not emphasis_plan.sections:
        return "无 section emphasis budget review。"
    lines: list[str] = []
    for section in emphasis_plan.sections:
        lines.append(
            "- "
            f"section_id: {section.section_id} | "
            f"emphasis_level: {section.emphasis_level} | "
            f"evidence_strength: {section.evidence_strength} | "
            f"expansion_budget: {section.expansion_budget}"
        )
        if section.allowed_strategy_names:
            lines.append(
                f"  allowed_strategy_names: {', '.join(section.allowed_strategy_names)}"
            )
        if section.disallowed_strategy_names:
            lines.append(
                f"  disallowed_strategy_names: {', '.join(section.disallowed_strategy_names)}"
            )
        if section.rationale:
            lines.append(f"  rationale: {section.rationale}")
        if section.warnings:
            lines.append(f"  warnings: {'; '.join(section.warnings)}")
    if emphasis_plan.warnings:
        lines.append(f"period_warnings: {'; '.join(emphasis_plan.warnings)}")
    return "\n".join(lines)


def _format_timestamp(seconds: float) -> str:
    """把秒数格式化为 `MM:SS` 形式的引用时间戳。"""

    total_seconds = max(int(seconds), 0)
    minutes, remain_seconds = divmod(total_seconds, 60)
    return f"{minutes:02d}:{remain_seconds:02d}"


def render_subtitle_units_for_reference(subtitle_units: list[SubtitleUnit]) -> str:
    """把字幕单元渲染成逐条引用列表。

    作用：
        为需要精确引用字幕的策略提供稳定、可追踪的原始输入视图。

    关键输入输出：
        输入为按原顺序排列的字幕对象列表；输出为包含 id、时间戳和原文的文本块。

    调用场景：
        `raw_material_restatement` 等覆盖型引用策略在构造 prompt 时使用。
    """

    if not subtitle_units:
        return "无可引用字幕。"
    return "\n".join(
        (
            f"- subtitle_id: {item.subtitle_id} | "
            f"time: {_format_timestamp(item.start_ts)}-{_format_timestamp(item.end_ts)} | "
            f"text: {item.text.strip() or '（空字幕）'}"
        )
        for item in subtitle_units
    )


def render_slide_units_for_reference(slide_units: list[SlideUnit]) -> str:
    """把 PPT 页渲染成逐页引用列表。

    作用：
        为需要逐页覆盖 PPT 的策略提供统一的页级文本输入视图。

    关键输入输出：
        输入为 period 关联的 slide 列表；输出为包含页码、slide_id 和文字摘要的文本块。

    调用场景：
        `raw_material_restatement` 等需要逐页解释课件的策略在构造 prompt 时使用。
    """

    if not slide_units:
        return "无可引用 PPT 页。"

    rendered_lines: list[str] = []
    for unit in slide_units:
        rendered_lines.append(
            f"- slide_id: {unit.slide_id} | page_index: {unit.page_index} | slide_type: {unit.slide_type}"
        )
        rendered_lines.append(f"  vlm_summary: {unit.vlm_summary.strip() or '无 VLM 摘要。'}")
        rendered_lines.append(f"  extracted_text: {unit.extracted_text.strip() or '无抽取文字。'}")
        if unit.visual_entities:
            rendered_lines.append(f"  visual_entities: {', '.join(unit.visual_entities)}")
        if unit.formula_notes:
            rendered_lines.append(f"  formula_notes: {', '.join(unit.formula_notes)}")
    return "\n".join(rendered_lines)


def build_ppt_line_insertion_prompt(context: PPTPeriodInsertionContext) -> str:
    """构造 PPT 正文行级插入 prompt。

    作用：
        要求模型基于当前 period 的最终正文行快照和已分类 PPT 候选，
        输出可转换为 line patch 的 Markdown 图片插入计划。

    关键输入输出：
        输入为单个 period 的正文行快照和 PPT 候选；输出为纯文本 prompt。

    调用场景：
        `insert_ppt_line_patches()` 在 `compose_fragments` 后、`render_artifacts` 前调用。
    """

    line_block = "\n".join(
        (
            f"- section_id: {line.section_id} | line {line.line_number} | "
            f"text: {line.text or '（空行）'}"
        )
        for line in context.line_snapshots
    )
    slide_lines: list[str] = []
    for slide in context.slide_candidates:
        slide_lines.append(
            "- "
            f"slide_id: {slide.slide_id} | page_index: {slide.page_index} | "
            f"slide_type: {slide.slide_type} | visual_content_type: {slide.visual_content_type}"
        )
        slide_lines.append(f"  image_url: {slide.image_url}")
        slide_lines.append(f"  summary: {slide.summary or '无摘要。'}")
        if slide.extracted_text:
            slide_lines.append(f"  extracted_text: {slide.extracted_text}")
        if slide.visual_entities:
            slide_lines.append(f"  visual_entities: {', '.join(slide.visual_entities)}")
        if slide.formula_notes:
            slide_lines.append(f"  formula_notes: {', '.join(slide.formula_notes)}")
    slide_block = "\n".join(slide_lines)
    return f"""
你是一名课程学习材料编辑，正在把 PPT 图片以 Markdown 图片语法插入最终正文。

## 当前 period
- period_id: {context.period_id}
- title: {context.period_title}
- teaching_goal: {context.period_teaching_goal}

## 当前 period 的最终正文行快照
{line_block or "无正文行。"}

## 当前 period 已分类 PPT 候选
{slide_block or "无 PPT 候选。"}

## 任务
1. 只在当前 period 的正文行快照内选择插入位置。
   PPT 已经按 period 分类，不要重新判断 slide 属于哪个 period。
2. 输出 `insertions` 数组；没有强相关、能提升理解的 PPT 时返回空数组。
3. 只允许 `insert_before` 或 `insert_after`。
4. 每条插入必须指向一个真实 section 的单行：`start_line` 等于 `end_line`。
5. `match_text` 必须逐字等于目标行的 `text`。
6. `markdown` 必须使用完整 Markdown 图片语法，图片地址必须使用给定 `image_url`，不得写本地路径。
7. 同一页 PPT 可以在不同相关位置多次插入；不设置严格最大插入数量。
8. 跳过标题页、过渡页、纯目录页、`other`、弱相关或没有视觉增益的 slide。
9. 优先插入含公式、图形、曲线、框图、流程或关键视觉对照的 slide，并放在解释同一概念的正文行附近。
10. 不要紧贴 section 标题后插入，除非该行已经直接介绍对应概念。

## 输出格式
只返回符合 schema 的 JSON，不要输出额外解释。每条插入包含：
- op
- target.period_id / target.section_id / target.start_line / target.end_line
- match_text
- markdown
- slide_id
- slide_url
- reason
""".strip()


def render_fragment_provenance_reference_block(context: SinglePeriodStrategyContext) -> str:
    """渲染普通策略可引用的 provenance 清单。

    作用：
        为普通教学策略提供稳定的字幕 / PPT 引用视图，
        让模型能在生成 fragment 时返回可校验的来源 id，而不是自由提及来源。

    关键输入输出：
        输入为单 period 策略上下文；输出为包含字幕与 PPT 引用列表的文本块。

    调用场景：
        普通策略与 FAQ 策略在构造执行 prompt 时都会复用。
    """

    return f"""
## 可引用字幕列表
{render_subtitle_units_for_reference(context.subtitle_units)}

## 可引用 PPT 列表
{render_slide_units_for_reference(context.period.slide_units)}
    """.strip()


def render_section_planning_reference_block(context: SectionPlanningContext) -> str:
    """渲染 section planner 可引用来源边界。

    作用：
        展示 planner 选择 `source_subtitle_ids` 与 `source_slide_ids` 所需的
        稳定标识、轻量定位信息和原始证据内容，避免额外重复注入自由文本块。

    关键输入输出：
        输入为 `SectionPlanningContext`；输出为可直接拼入 planner prompt 的
        可引用来源证据列表。

    调用场景：
        `build_period_section_planning_prompt()` 构造 base section plan prompt 时使用。
    """

    subtitle_lines = "\n".join(
        (
            f"- subtitle_id: {item.subtitle_id} | "
            f"time: {_format_timestamp(item.start_ts)}-{_format_timestamp(item.end_ts)} | "
            f"text: {item.text.strip() or '（空字幕）'}"
        )
        for item in context.subtitle_references
    )
    slide_blocks: list[str] = []
    for item in context.slide_references:
        slide_blocks.append(
            f"- slide_id: {item.slide_id} | "
            f"page_index: {item.page_index} | slide_type: {item.slide_type}"
        )
        slide_blocks.append(f"  vlm_summary: {item.vlm_summary.strip() or '无 VLM 摘要。'}")
        slide_blocks.append(f"  extracted_text: {item.extracted_text.strip() or '无抽取文字。'}")
        if item.visual_entities:
            slide_blocks.append(f"  visual_entities: {', '.join(item.visual_entities)}")
        if item.formula_notes:
            slide_blocks.append(f"  formula_notes: {', '.join(item.formula_notes)}")
    return f"""
## 可引用字幕列表
{subtitle_lines or "无可引用字幕。"}

## 可引用 PPT 列表
{chr(10).join(slide_blocks) or "无可引用 PPT 页。"}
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


def render_statement_baseline_block(
    *,
    strategy_name: str,
    context: SinglePeriodStrategyContext,
) -> str:
    """渲染非陈述策略可读取的 statement baseline。

    作用：
        把同 period 已生成的陈述策略片段作为“已覆盖主线”提供给后续策略，
        并约束后续策略贡献互补内容而不是重写基础正文。

    关键输入输出：
        输入为当前策略名和单 period 上下文；若当前策略是 `statement` 则返回空串，
        否则返回 baseline 说明块。

    调用场景：
        普通策略、FAQ 和 Quiz prompt 在上下文前渲染该块。
    """

    if strategy_name == "statement":
        return ""

    if not context.baseline_fragments:
        baseline_text = "当前没有可用的 statement baseline；请直接基于已提供素材生成互补内容。"
    else:
        lines: list[str] = []
        for index, fragment in enumerate(context.baseline_fragments, start=1):
            content_type = fragment.content_type.strip() or "陈述片段"
            content = fragment.content.strip() or "（空内容）"
            lines.append(f"{index}. [{content_type}] {content}")
        baseline_text = "\n".join(lines)

    return f"""
## statement baseline
下面是 statement 策略已经覆盖的基础正文和主线内容：
{baseline_text}

## 基于 baseline 的互补要求
1. 你的任务是生成当前策略独有的互补内容，而不是重写 statement baseline。
2. 可以简短承接 statement baseline 中的必要概念，但要把篇幅放在新角度、新问题、新图景、边界条件、误区辨析或理解检查上。
3. 避免重复 statement 已经给出的定义、推导、段落结构和主线解释。
4. 如果当前策略在 statement baseline 之外没有明显互补价值，可以返回空 fragments。
""".strip()


def build_strategy_execution_prompt(
    *,
    strategy_name: str,
    description: str,
    applicability_hint: str,
    source_tag: str,
    task_instruction: str,
    context: SinglePeriodStrategyContext | AllPeriodsStrategyContext,
    style_instruction: str = "",
) -> str:
    """构造教学策略执行 prompt。"""

    context_block = (
        render_single_period_context(context)
        if isinstance(context, SinglePeriodStrategyContext)
        else render_all_periods_context(context)
    )
    provenance_reference_block = (
        render_fragment_provenance_reference_block(context)
        if isinstance(context, SinglePeriodStrategyContext)
        else ""
    )
    baseline_block = (
        render_statement_baseline_block(strategy_name=strategy_name, context=context)
        if isinstance(context, SinglePeriodStrategyContext)
        else ""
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
    writing_style_block = render_writing_style_requirements(style_instruction)
    return f"""
你是一名大学课程教学内容专家。你需要用通俗易懂、全面且详尽的方式来解释和组织教学内容。
假设学生对所有新概念一无所知，请尽可能详细地解释每一个知识点。如果涉及专业术语，请同时附上易于理解的通俗解释。
但你的第一职责不是自由扩写，而是先提炼老师这一段真正想推进的思路；所有展开都必须围绕这条主线服务。

## 当前策略
- name: {strategy_name}
- source_tag: {source_tag}
- description: {description}
- applicability_hint: {applicability_hint}

## 任务要求
{task_instruction}

## 输出要求
1. 以{available_inputs}为核心素材生成内容，鼓励引入相关的补充知识、背景信息和关联概念来帮助学生更好地理解，但必须始终围绕老师的主线。
2. 返回 1 到 4 个 fragments，优先覆盖最核心的教学主线，避免一次输出过多片段。如果明确不适用，可以返回空列表。
3. content_type 用中文短语描述当前片段形态。
4. content 使用 Markdown，内容要详尽、有层次。
5. 如果涉及公式，必须使用 MathJax 定界符 `\\(...\\)`、`\\[...\\]` 或 `$$...$$`；禁止把公式放进 ```markdown```、```tex``` 或其他 fenced code block。
6. 不要在正文里解释"这是某某策略产出"。
7. 对于每个概念，不仅要给出定义，还要解释其直觉含义、物理意义或实际应用。
8. 对于每个 fragment，额外返回 `source_subtitle_ids` 与 `source_slide_ids`，表示这段内容实际参考了哪些原字幕和 PPT 页。
9. `source_subtitle_ids` 与 `source_slide_ids` 只能从下方“可引用字幕列表”和“可引用 PPT 列表”中选择，禁止编造不存在的 id。
10. provenance 应尽量克制，只保留支撑当前 fragment 的最小必要来源；如果没有使用某类来源，可以返回空列表。
11. 对老师没有明确强调的内容可以展开，但必须明确说明这只是补充说明、相关背景或帮助理解，不是本节重点。
12. 不要把老师只是顺带提到的内容写成新的主线，也不要把补充解释伪装成老师的重点。
13. 每一处展开都必须明确说明这是补充说明、相关背景或帮助理解，不是本节重点。
14. 如果上下文提供了 base section plan，每个 fragment 必须额外返回 `section_id`，只能从 section plan 中选择；`section_id` 只是内容归属锚点，不表示必须覆盖所有 section。若该策略不适合任何 section，可以返回空 fragments。
15. `contribution_role` 使用受控值：`mainline`、`supplement`、`clarification`、`example`、`rhetorical_check`、`transition`。不确定时使用 `supplement`。
16. 如果上下文提供了 section emphasis budget review，必须遵守每个 section 的 `allowed_strategy_names`、`disallowed_strategy_names` 和 `expansion_budget`。
17. 对 `skip` section 不要生成 fragment；对 `one_paragraph` 或 `concise` section 只生成必要的短说明或澄清，不要使用展开型讲解把它放大成主线。

{writing_style_block}

{baseline_block}

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=STRATEGY_FRAGMENT_EXAMPLE,
    empty_payload={"fragments": []},
    empty_result_note="如果当前 period 明确不适用该策略，请保留 JSON 外壳并返回空 fragments 列表。",
)}

## 上下文
{context_block}

{provenance_reference_block}
""".strip()


def build_faq_strategy_execution_prompt(
    *,
    strategy_name: str,
    description: str,
    applicability_hint: str,
    source_tag: str,
    task_instruction: str,
    context: SinglePeriodStrategyContext,
    style_instruction: str = "",
) -> str:
    """构造 FAQ 策略的结构化问答 prompt。"""

    available_parts = ["period 摘要", "chunk 摘要"]
    if context.period.slide_units:
        available_parts.append("课件参考")
    if context.raw_transcript:
        available_parts.append("原始字幕")
    available_inputs = "、".join(available_parts)
    writing_style_block = render_writing_style_requirements(style_instruction)
    context_block = render_single_period_context(context)
    provenance_reference_block = render_fragment_provenance_reference_block(context)
    baseline_block = render_statement_baseline_block(
        strategy_name=strategy_name,
        context=context,
    )
    return f"""
你是一名大学课程教学内容专家。你需要站在学生视角，为当前 period 预设最真实、最容易卡住学生的问题，并给出完整答案。

## 当前策略
- name: {strategy_name}
- source_tag: {source_tag}
- description: {description}
- applicability_hint: {applicability_hint}

## 任务要求
{task_instruction}

## 输出要求
1. 以{available_inputs}为核心素材生成 1 到 3 个 FAQ fragments，每个 fragment 只包含一个问题和对应答案。
2. `content_type` 使用中文短语描述当前问答主题，例如“概念辨析问答”“公式理解问答”。
3. `question` 只写问题本身，不要包含 `Q1`、Markdown 标题或“问题：”前缀。
4. `answer` 使用 Markdown，内容要详尽、有层次，可以使用列表、小标题和公式。
5. `answer` 需要先解释直觉理解，再补充更严谨的专业说明；如果涉及误区，也要明确指出。
6. 如果涉及公式，必须使用 MathJax 定界符 `\\(...\\)`、`\\[...\\]` 或 `$$...$$`；禁止把公式放进 ```markdown```、```tex``` 或其他 fenced code block。
7. 不要在答案中解释“这是 FAQ 策略产出”，只回答问题本身。
8. 对于每个 FAQ fragment，额外返回 `source_subtitle_ids` 与 `source_slide_ids`，表示这个问答实际参考了哪些原字幕和 PPT 页。
9. `source_subtitle_ids` 与 `source_slide_ids` 只能从下方“可引用字幕列表”和“可引用 PPT 列表”中选择，禁止编造新的 id。
10. provenance 应尽量克制，只保留支撑当前问答的最小必要来源；如果没有使用某类来源，可以返回空列表。
11. 如果提供了 statement baseline，FAQ 必须围绕 statement baseline 做澄清、误区辨析或理解补洞，避免把答案写成 statement 正文的重复版本。
12. 如果上下文提供了 section emphasis budget review，必须遵守 `allowed_strategy_names`、`disallowed_strategy_names` 和 `expansion_budget`；对 `skip`、`one_paragraph` 或 `concise` section 不要生成长 FAQ。

{writing_style_block}

{baseline_block}

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=FAQ_FRAGMENT_EXAMPLE,
    empty_payload={"fragments": []},
    empty_result_note="如果当前 period 不适合生成 FAQ，请保留 JSON 外壳并返回空 fragments 列表。",
)}

## 上下文
{context_block}

{provenance_reference_block}
""".strip()


def build_quiz_strategy_execution_prompt(
    *,
    strategy_name: str,
    description: str,
    applicability_hint: str,
    source_tag: str,
    task_instruction: str,
    context: SinglePeriodStrategyContext,
    style_instruction: str = "",
) -> str:
    """构造 Quiz 策略的结构化练习卡 prompt。

    作用：
        指导模型生成一个快速理解检查练习卡，并把答案、提示和解析放入结构化字段。

    关键输入输出：
        输入为策略元数据、单 period 上下文与文风要求；
        输出为可直接送入结构化模型的完整 prompt。

    调用场景：
        `QuizStrategy.build_prompt()` 在执行模型调用前使用。
    """

    available_parts = ["period 摘要", "chunk 摘要"]
    if context.period.slide_units:
        available_parts.append("课件参考")
    if context.raw_transcript:
        available_parts.append("原始字幕")
    available_inputs = "、".join(available_parts)
    writing_style_block = render_writing_style_requirements(style_instruction)
    context_block = render_single_period_context(context)
    provenance_reference_block = render_fragment_provenance_reference_block(context)
    baseline_block = render_statement_baseline_block(
        strategy_name=strategy_name,
        context=context,
    )
    return f"""
你是一名大学课程学习检查设计助手。你需要为当前 period 生成一个短小、清晰、可以快速完成的 Quiz 练习卡。

## 当前策略
- name: {strategy_name}
- source_tag: {source_tag}
- description: {description}
- applicability_hint: {applicability_hint}

## 任务要求
{task_instruction}

## 输出要求
1. 以{available_inputs}为核心素材生成 0 到 1 个 Quiz fragment；如果当前 period 不适合快速检查，可以返回空列表。
2. 每个 Quiz fragment 是一个练习卡，包含 1 到 4 个可独立作答的小问。
3. 第一版每个小问只能是 single_choice 单选题，每题至少 2 个选项，且只能有 1 个正确选项。
4. 小问应能快速理解、快速解决，避免长推导、综合大题或需要额外资料的题目。
5. 小问之间可以递进，也可以围绕不同理解点展开；不要套用固定模板。
6. `hint` 写成作答前可看的轻提示，不要直接暴露正确答案。
7. `explanation` 写清为什么正确选项成立，以及常见误解在哪里。
8. 对于每个 Quiz fragment，额外返回 `source_subtitle_ids` 与 `source_slide_ids`，表示练习卡实际参考了哪些原字幕和 PPT 页。
9. `source_subtitle_ids` 与 `source_slide_ids` 只能从下方“可引用字幕列表”和“可引用 PPT 列表”中选择，禁止编造新的 id。
10. provenance 应尽量克制，只保留支撑当前练习卡的最小必要来源；如果没有使用某类来源，可以返回空列表。
11. 不要在题干、选项、提示或解析中解释“这是 Quiz 策略产出”。
12. 如果提供了 statement baseline，Quiz 必须围绕 statement baseline 设计理解检查、误区辨析和边界判断，避免把解析写成 statement 正文的重复版本。
13. 如果上下文提供了 section emphasis budget review，必须遵守 `allowed_strategy_names`、`disallowed_strategy_names` 和 `expansion_budget`；对 `skip`、`one_paragraph` 或 `concise` section 不要生成 Quiz。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=QUIZ_FRAGMENT_EXAMPLE,
    empty_payload={"fragments": []},
    empty_result_note="如果当前 period 不适合出题，请保留 JSON 外壳并返回空 fragments 列表。",
    extra_notes=(
        "真实输出必须基于当前 period 的材料生成，并且只能返回一个 JSON 对象，顶层字段必须是 `fragments`。",
        "每个题目必须使用 `question_id`、`question_type`、`prompt`、`options`、`correct_option_id`、`hint`、`explanation` 这些字段。",
        "每个选项必须是包含 `option_id` 和 `text` 的对象，不要把选项写成字符串数组，也不要改用其他字段名表达同一含义。",
    ),
)}

{writing_style_block}

{baseline_block}

## 上下文
{context_block}

{provenance_reference_block}
""".strip()


def build_raw_material_restatement_prompt(
    *,
    context: SinglePeriodStrategyContext,
    style_instruction: str = "",
) -> str:
    """构造“原始课程资料重述”策略的专用 prompt。

    作用：
        指导模型按字幕单元与 PPT 页逐条覆盖原始资料，并返回可机械校验的结构化结果。

    关键输入输出：
        输入为单个 period 上下文与可选文风要求；
        输出为专供 `raw_material_restatement` 使用的 prompt 字符串。

    调用场景：
        `RawMaterialRestatementStrategy.run()` 在调用结构化模型前使用。
    """

    writing_style_block = render_writing_style_requirements(style_instruction)
    return f"""
你是一名课程资料引用解说助手。你的任务是把当前 period 的原始课程资料整理成“逐条引用 + 解说”的覆盖结果。

## 当前 period
- period_id: {context.period.period_id}
- title: {context.period.title}
- teaching_goal: {context.period.teaching_goal}
- period_summary: {context.content_briefs.period_summary}

## 工作目标
1. 逐条覆盖每个字幕单元，而不是按自然语言自由拆句。
2. 逐页覆盖每个 PPT 页面。
3. 对于每一条字幕或每一页 PPT，要么给出解释，要么给出 omission_reason。
4. 允许对纯重复、寒暄、过渡句或与当前 period 弱相关的 PPT 不展开，但必须明确说明原因。
5. 不要使用原始图片信息，只能依据这里提供的字幕原文与 PPT 文字化信息。

## 结构化输出要求
1. `subtitle_coverages` 中必须覆盖下面出现的每个 `subtitle_id`，且每个 id 只出现一次。
2. `slide_coverages` 中必须覆盖下面出现的每个 `slide_id`，且每个 id 只出现一次。
3. 如果某项需要解释：
   - `explanation` 写清“这句话/这一页在讲什么、为什么重要、该如何理解”。
   - `omission_reason` 留空。
4. 如果某项不展开：
   - `explanation` 留空。
   - `omission_reason` 必须具体说明为什么略过，例如“与上一条重复”“仅为课堂寒暄”“只是章节过渡”“与当前 period 弱相关”。
5. 不要遗漏任何输入项，不要新增列表外的 id。
6. 解释要忠实于原始资料，可以整理表达，但不要引入原始资料中没有根据的新事实。

{writing_style_block}

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=RAW_MATERIAL_RESTATEMENT_EXAMPLE,
)}

## 字幕单元列表
{render_subtitle_units_for_reference(context.subtitle_units)}

## PPT 页列表
{render_slide_units_for_reference(context.period.slide_units)}
""".strip()


def build_raw_material_explanation_prompt(
    *,
    context: SinglePeriodStrategyContext,
    style_instruction: str = "",
) -> str:
    """构造原始资料解释层的字幕解释 prompt。

    作用：
        指导模型按字幕单元逐条生成 explanation / omission 结果，
        并明确 slide 解释继续复用已有 canonical semantics，不新增第二份输出。

    关键输入输出：
        输入为单个 period 上下文与可选文风要求；
        输出为专供原始资料解释层字幕说明生成使用的 prompt 字符串。

    调用场景：
        `RawMaterialExplanationBuilder` 在生成字幕 explanation units 前调用。
    """

    writing_style_block = render_writing_style_requirements(style_instruction)
    return f"""
你是一名课程资料解释助手。你的任务是把当前 period 的原始字幕整理成“逐条原文 + 解释”的覆盖结果。

## 当前 period
- period_id: {context.period.period_id}
- title: {context.period.title}
- teaching_goal: {context.period.teaching_goal}
- period_summary: {context.content_briefs.period_summary}

## 工作目标
1. 逐条覆盖每个字幕单元，而不是按自然语言自由拆句。
2. 对于每一条字幕，要么给出解释，要么给出 omission_reason。
3. 允许对纯重复、寒暄、过渡句等不值得展开的字幕略讲，但必须明确说明原因。
4. 不需要为 PPT 额外生成第二份解释；slide 的解释将继续复用已有 canonical semantics。

## 结构化输出要求
1. `subtitle_coverages` 中必须覆盖下面出现的每个 `subtitle_id`，且每个 id 只出现一次。
2. 如果某项需要解释：
   - `explanation` 写清“这句话在讲什么、为什么重要、该如何理解”。
   - `omission_reason` 留空。
3. 如果某项不展开：
   - `explanation` 留空。
   - `omission_reason` 必须具体说明为什么略过，例如“与上一条重复”“仅为课堂寒暄”“只是章节过渡”。
4. 不要遗漏任何输入项，不要新增列表外的 id。
5. 解释要忠实于原始资料，可以整理表达，但不要引入原始资料中没有根据的新事实。

{writing_style_block}

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=RAW_MATERIAL_EXPLANATION_EXAMPLE,
)}

## 字幕单元列表
{render_subtitle_units_for_reference(context.subtitle_units)}
""".strip()


def build_period_section_planning_prompt(
    *,
    context: SectionPlanningContext,
    style_instruction: str = "",
) -> str:
    """构造 period section plan 生成 prompt。

    作用：
        要求模型在策略填充前给当前 period 规划稳定 base sections，
        并明确来源范围和划分依据。

    关键输入输出：
        输入为 section planner 专用上下文和文风要求；输出为送入结构化模型的
        prompt 字符串。

    调用场景：
        `build_period_section_plan()` 节点逐个 period 调用。
    """

    writing_style_block = render_writing_style_requirements(style_instruction)
    chunk_lines = "\n".join(
        (
            f"- {item.chunk_id} | type={item.chunk_type.value} | summary={item.summary}"
        )
        for item in context.content_briefs.chunk_summaries
    )
    provenance_reference_block = render_section_planning_reference_block(context)
    return f"""
你是一名课程结构规划 Agent。你的任务是为当前 period 规划稳定的 base section plan。

base section 不是字幕、slide 或策略 fragment 的机械切分，而是完成该 period 学习目标过程中的可解释锚点。
如果一个 period 的学习过程自然只有一个锚点，可以只输出一个 section；如果需要多个概念、推理步骤、方法阶段或例题应用共同完成目标，就拆成多个 section。

## 老师强调与讲授时长
1. section 数量应优先反映老师真正推进的教学重点、概念密度、推理步骤、例题复杂度、纠错澄清和明确强调。
2. 讲授时长只能作为辅助证据，不是 section 数量的硬规则；不要仅因为某段字幕持续时间长就增加 section。
3. 长时间高信息内容如果包含多个独立教学动作，例如定义、推导、例题、纠错或总结，可以拆成多个 section。
4. 长时间低信息内容如果主要来自重复表达、课堂互动、行政事务、等待、闲聊或低信息密度说明，不要机械拆分，应合并到合适的学习锚点或作为非主线内容处理。
5. `boundary_rationale` 必须说明拆分依据；如果长时间内容没有拆分，也要解释它为什么仍属于单一学习动作、重复说明或低信息内容。

## section_role 受控枚举
- orientation: 导入、定位、主线框架、学习目标。
- exposition: 概念、定义、原理、规则、条件的主体讲解。
- reasoning: 推导、证明、计算、因果解释。
- procedure: 方法、流程、建模步骤、作图步骤、解题框架。
- application: 例题、练习、案例、工程应用。
- clarification: 误区、边界、对比、易混点、反例。
- synthesis: 总结、串联、复盘、知识体系收束。

## 输出要求
1. 只输出 `sections` 数组。
2. 每个 section 必须包含 `period_id`、`order`、`title`、`learning_goal`、`section_role`、`source_subtitle_ids`、`source_slide_ids`、`boundary_rationale`。
3. `section_id` 可以留空；系统会按 period 和 order 生成稳定 id。
4. `source_subtitle_ids` 和 `source_slide_ids` 只能从可引用列表中选择，禁止编造。
5. `boundary_rationale` 说明为什么这个锚点足以承载学习过程中的这一段，而不是按时长或字幕数量机械切分。
6. 不要读取或要求 slide 原始图片，只能使用 period summary、chunk 摘要和下方可引用来源证据。
7. `facets` 可选，用来标记视觉直觉、分类、边界条件、作图规范、质量检查等次级特征。

{writing_style_block}

## 当前 period 上下文
- period_id: {context.period.period_id}
- title: {context.period.title}
- teaching_goal: {context.period.teaching_goal}
- period_summary: {context.content_briefs.period_summary}

## chunk 摘要
{chunk_lines or "无 chunk 摘要。"}

{provenance_reference_block}
""".strip()


def build_period_section_emphasis_review_prompt(
    *,
    context: SectionPlanningContext,
    section_plan: PeriodSectionPlan,
    strategy_catalog_text: str,
    global_teacher_emphasis: str = "",
    style_instruction: str = "",
) -> str:
    """构造 section emphasis budget review prompt。

    作用：
        在 section plan 已经固定后，让 LLM 审阅每个 planned section 的强调等级、
        证据强度、展开预算和允许策略边界。

    关键输入输出：
        输入为当前 period 的规划上下文、section plan 和策略目录；
        输出为 `period_section_emphasis_review` 调用使用的 prompt 字符串。

    调用场景：
        `review_period_section_emphasis()` 节点逐 period 调用。
    """

    writing_style_block = render_writing_style_requirements(style_instruction)
    chunk_lines = "\n".join(
        (
            f"- {item.chunk_id} | type={item.chunk_type.value} | summary={item.summary}"
        )
        for item in context.content_briefs.chunk_summaries
    )
    global_emphasis_block = global_teacher_emphasis.strip() or "无额外全局老师侧重点摘要。"
    return f"""
你是一名 section emphasis budget reviewer。你的任务不是重新切 section，而是审阅当前 period 已有的 planned sections，并判断每个 section 应该获得多少展开预算。

## 核心判断
1. 区分“老师只是提了一嘴”和“老师反复推进的教学重点”。
2. 判断依据包括语义推进、反复强调、板书或 slide 支撑、例题推进、纠错澄清、学生互动中的概念密度。
3. 字幕数量和讲授时长只能作为辅助证据，不能机械决定预算。
4. 不设置硬性字符数上限；预算通过策略类型、contribution 数量、contribution 角色和 composer 指令体现。
5. 如果内容主要是行政事务、闲聊、等待、课堂转场或低信息重复，必须保守压缩。
6. 如果内容很短但包含关键定义、边界条件、考试提醒或解题转折，可以给 normal 或 high。

## 预算枚举
- full: 主线推导、核心例题、关键概念簇，可接受多策略覆盖。
- normal: 常规重点，可接受常规策略覆盖，但不鼓励堆叠多个展开型策略。
- concise: 只允许 statement、必要澄清或短解释类策略。
- one_paragraph: 最终正文只应是一段短说明，禁止 worked_example、multi_perspective、quiz、长 FAQ 等展开型策略。
- skip: 不应生成主正文 contribution，只保留诊断或必要过渡。

## 当前 period
- period_id: {context.period.period_id}
- title: {context.period.title}
- teaching_goal: {context.period.teaching_goal}
- period_summary: {context.content_briefs.period_summary}

## 全局老师侧重点
{global_emphasis_block}

## chunk 摘要
{chunk_lines or "无 chunk 摘要。"}

## planned sections
{render_period_section_plan_for_prompt(section_plan)}

## 可用策略目录
{strategy_catalog_text or "无策略目录。"}

{render_section_planning_reference_block(context)}

## 输出要求
1. 只输出 `sections` 数组。
2. 每个 planned section 必须输出一条 review，禁止遗漏。
3. `section_id` 必须来自 planned sections，禁止新增 section。
4. `emphasis_level` 只能是 high、normal、low、administrative。
5. `evidence_strength` 只能是 strong、medium、weak。
6. `expansion_budget` 只能是 full、normal、concise、one_paragraph、skip。
7. `allowed_strategy_names` 和 `disallowed_strategy_names` 只能使用策略目录中的策略名。
8. `rationale` 简短说明为什么该 section 应获得这个预算，尤其说明是“顺手提及”还是“反复推进的重点”。

{writing_style_block}
""".strip()


def build_section_composition_prompt(
    *,
    period_id: str,
    period_title: str,
    planned_section_text: str,
    contribution_text: str,
    integration_hint_text: str,
    style_instruction: str = "",
) -> str:
    """构造单个 planned section 内的组合 prompt。

    作用：
        把 composer 的职责限制在一个 planned section 内，避免重新切分 period。

    关键输入输出：
        输入为 planned section、该 section contributions 和融合提示；
        输出为结构化润色模型使用的 prompt 字符串。

    调用场景：
        `compose_section_contributions_with_llm()` 调用 LLM-B 前使用。
    """

    writing_style_block = render_writing_style_requirements(style_instruction)
    return f"""
你是教学内容 section 内组合器。你只能处理当前 planned section 和其 contributions，不得新增、删除、合并、拆分或重排 base sections。
你的任务不是改写文风，也不是重新摘要，而是在不改动 fragment 原文内容的前提下，按照阅读顺序把材料组织顺畅。

当前 period：
- period_id: {period_id}
- title: {period_title}

当前 planned section：
{planned_section_text}

融合提示：
{integration_hint_text}

输入 contributions：
{contribution_text}

输出要求：
1. 只输出当前 planned section 的正文，不要输出其他 section。
2. 只允许做三类操作：重排现有片段、增加过渡句、补充必要的连接性说明。
3. 不得改写、压缩、删减、替换或重述任何 fragment 原文内容；fragment 的信息点、措辞顺序和表达密度都要原样保留。
4. 如果需要插入新内容，只能用于承上启下、解释段落关系或补足阅读衔接，不能改变 fragment 的原意。
5. 不要把 FAQ、quiz、drawing explanation 等交互内容融合进正文。
6. 每个自然段末尾使用输入中已有的 cite id，格式为 `[cite:F0001]`。
7. cite 只能引用输入 contributions 中给出的 cite id，禁止编造。
8. 每个 contribution 的独立信息点都必须在最终正文中可见，不能因为重排就丢失；也就是说，正文里不能只剩骨架，信息点本身要还在。
9. 只有重复或近重复表达可以通过并列排列来减少重复感，但不能把其中一条改写成另一条。
10. 每个输入 contribution 对应的 cite id 都必须至少出现一次。
11. 如果没有可用 contribution，请围绕 planned section 的标题和学习目标生成一段占位正文，不要编造来源 cite。
12. Markdown 层次要清晰，建议以 `###` 标题开始，但标题本身也不要改写 fragment 的原意。

{writing_style_block}

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=COMPOSED_SECTION_EXAMPLE,
    empty_payload={"sections": []},
    empty_result_note="如果输入 contribution 没有可保留内容，请保留 JSON 外壳并返回空 sections 列表。",
)}
""".strip()


def build_period_strategy_orchestration_prompt(
    *,
    period_brief_text: str,
    strategy_catalog_text: str,
    optional_strategy_catalog_text: str = "",
) -> str:
    """构造单 period 策略编排 prompt。

    作用：
        告诉编排器只判断当前 period 的默认策略排除项和 optional 策略启用项。

    关键输入输出：
        输入为单个 period 摘要、默认策略目录和可选策略目录；
        输出为只适用于 `period_strategy_orchestration` 的 prompt。

    调用场景：
        `plan_strategies_with_llm()` 为每个 period 并发调用策略编排器前使用。
    """

    return f"""
你是教学策略编排器。你的任务是只阅读当前这一个 period 的内容摘要，
判断默认启用的 single_period 策略中是否有不适合执行的例外，
以及默认关闭的 optional single_period 策略是否有明确需要启用。
你不能判断其他 period，也不能决定全局 all_periods 策略。

默认启用 single_period 策略列表：
{strategy_catalog_text or "无"}

可选 single_period 策略列表：
{optional_strategy_catalog_text or "无"}

编排要求：
1. 只从给定 single_period 策略列表中选择。
2. 默认启用的策略默认保留；如需排除，请放入 period_exclusions。
3. 可选策略默认不分配；如需启用，请放入 period_inclusions。
4. 每个排除或启用项必须使用当前 period 的 period_id，并提供非空原因。
5. 不要返回 global_strategy_names，不要判断 all_periods 策略。
6. 保持老师主线优先；可排除不适合当前 period 的补充策略，但不能排除强制基线策略。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=PERIOD_STRATEGY_PLAN_EXAMPLE,
)}

当前 period 摘要：
{period_brief_text}
""".strip()


def build_global_strategy_orchestration_prompt(
    *,
    period_brief_text: str,
    global_strategy_catalog_text: str = "",
) -> str:
    """构造全局策略编排 prompt。

    作用：
        告诉编排器只判断整课级 all_periods 策略是否执行。

    关键输入输出：
        输入为整课 period 摘要和全局策略目录；输出为只返回
        `global_strategy_names` 的 prompt。

    调用场景：
        `plan_strategies_with_llm()` 在存在 all_periods 策略时调用一次。
    """

    return f"""
你是教学策略编排器。你的任务是阅读整课 period 摘要，只判断是否需要执行全局 all_periods 策略。
你不能判断单个 period 的策略排除项或 optional 启用项。

全局 all_periods 策略列表：
{global_strategy_catalog_text or "无"}

编排要求：
1. 只从给定 all_periods 策略列表中选择。
2. 适合整课统一生成一次的策略放入 global_strategy_names。
3. 不要返回 period_exclusions 或 period_inclusions。
4. 如果没有合适的全局策略，请返回空的 global_strategy_names 列表。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=GLOBAL_STRATEGY_PLAN_EXAMPLE,
    empty_payload={"global_strategy_names": []},
    empty_result_note="如果没有合适的全局策略，请保留 JSON 外壳并返回空列表。",
)}

课程 period 摘要：
{period_brief_text}
""".strip()


def build_within_period_composition_prompt(
    *,
    period_id: str,
    period_title: str,
    teaching_goal: str,
    fragment_text: str,
    integration_hint_text: str,
    style_instruction: str = "",
) -> str:
    """构造 period 内部结构性润色 prompt。

    作用：
        告诉润色器如何在单个 period 内融合多策略片段，
        并对特殊片段类型施加稳定的排序与保留规则。

    关键输入输出：
        输入为 period 元信息、片段文本、融合提示与可选文风要求；
        输出为可直接送入 LLM-B 的完整 prompt 字符串。

    调用场景：
        `compose_within_period_fragments_with_llm()` 在调用结构性润色模型前使用。
    """

    writing_style_block = render_writing_style_requirements(style_instruction)
    return f"""
你是教学内容结构性润色器。你的任务是把同一个 period 下的多个策略片段整合成最终段落。
你的目标不是把所有片段都平均摊开，而是先提炼老师这一段真正想推进的思路，再围绕这条思路组织内容。

当前 period：
- period_id: {period_id}
- title: {period_title}
- teaching_goal: {teaching_goal}

融合提示：
{integration_hint_text}

输入片段：
{fragment_text}

输出要求：
1. 你只能做结构性整合：重排序、分组、补充少量过渡句和小标题，使行文更顺畅。
2. 正文的首要任务是组织学习主线，帮助读者顺畅理解“这一段在讲什么、为什么重要、应该建立什么认识”。
3. 允许去除不同策略之间明显重复或近重复的句子、段落与问答；如果多个片段表达相近，请融合保留主线所需信息，并在该段结尾保留所有相关来源的 cite。
4. 优先把语义相近、服务同一理解目标的片段融合成更少但更完整的 section，不要为了保留片段边界而生成过多只对应单个 cite 的 section。
5. 正文需要保留支撑理解主线的关键解释、关键区别与必要结论，但不必把所有补充细节都展开在正文里。
6. 对首次阅读不是必需的补充说明、延伸例子或次级细节，可以不在正文完全展开；只要通过 cite 保持可追溯即可。
7. 可以重写、压缩和重组表达，但应保持原始教学意图不变；不要把正文压缩成只有空泛结论的提纲，也不要丢失支撑主线理解所必需的信息。
8. 如果需要调整结构，可以重排内容、合并相近片段，并补充少量过渡句或小标题；过渡句应服务于衔接，不要喧宾夺主。
9. section 数量由内容需要决定；优先追求连贯、清楚，而不是机械对应输入片段数量。
10. 你只需要在 `content` 中输出 Markdown 正文，并在每个自然段末尾追加 cite 标记，格式为 `[cite:F0001]` 或 `[cite:F0001,F0002]`。
11. 合理组织段落，保证用户能够流畅阅读，抓住重点。
12. 每个自然段至少以一个 cite 结尾；cite 覆盖范围是“从上一个 cite 之后到当前 cite 为止”的文本。
13. cite 只能引用输入片段里已经给出的 `cite_id`，禁止编造新的 cite id。
14. 如果一段内容综合了多个输入片段，请在该段结尾同时列出多个 cite id。
15. `content_type` 使用中文短语描述当前 section 的主要内容形态。
16. `content` 必须使用有层次的 Markdown 输出。每个 section 应有清晰标题，应使用 `###` 小标题、列表或引用块组织内容，避免整段平铺。
17. Markdown 层次要服务于阅读清晰度：先总述，再分点展开，再给必要的例子或说明。
18. `content` 应清楚、紧凑且有层次，重点保留支撑主线理解的关键信息。
19. 如果涉及公式，必须使用 MathJax 定界符 `\\(...\\)`、`\\[...\\]` 或 `$$...$$`；禁止把公式放进 ```markdown```、```tex``` 或其他 fenced code block。
20. 对于补充说明、延伸例子或背景信息，要明确标示它们的从属关系，不能让它们看起来像老师这一段的唯一主旨。
21. 如果某段内容是补充而非重点，应在语义上主动说明“这是帮助理解的补充，不是本节重点”。
22. 每一处展开都必须明确说明这是补充说明、相关背景或帮助理解，不是本节重点。
23. 如果输入包含 `strategy_name: intuitive_explanation`，直观解释片段不能只被压缩成公式讲解；至少保留一个可见的直观图景、心理模型、物理画面或合理类比。
24. 保留直观解释时，应优先保留“像什么、如何在脑中想象、这个图景解释了什么”的内容；公式可以作为回扣，但不能替代直觉段落。

{writing_style_block}

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=COMPOSED_SECTION_EXAMPLE,
    empty_payload={"sections": []},
    empty_result_note="如果输入片段没有可保留内容，请保留 JSON 外壳并返回空 sections 列表。",
)}
""".strip()


def render_fragments_for_composition(fragments: list[StrategyFragment]) -> str:
    """把策略片段渲染成融合 prompt 所需文本。

    作用：
        为 LLM-B 提供带 cite id 的稳定输入视图，让模型只负责引用现有来源 id。

    关键输入输出：
        输入为已经分配 cite id 的策略片段列表；输出为带元数据的 prompt 文本块。

    调用场景：
        `build_within_period_composition_prompt()` 在组织输入片段时调用。
    """

    return "\n\n".join(
        (
            f"- cite_id: {item.cite_id}\n"
            f"  strategy_name: {item.strategy_name}\n"
            f"  source_tag: {item.source_tag}\n"
            f"  content_type: {item.content_type}\n"
            f"  content:\n{item.content}"
        )
        for item in fragments
    )
