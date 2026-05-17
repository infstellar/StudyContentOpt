"""课件处理阶段 prompt 模板模块。

作用：
    定义 slide 理解和 slide→period 对齐所需的多模态提示词。

调用场景：
    `understand_slides()` 和 `align_slides_to_periods_or_chunks()` 在调用 VLM 前复用这里的模板。
"""

from __future__ import annotations

from study_content_opt.domain.models import Period, SlideUnit
from study_content_opt.prompts.structured_output_examples import (
    SLIDE_ALIGNMENT_EXAMPLE,
    SLIDE_UNDERSTANDING_EXAMPLE,
    render_structured_output_example,
)


def build_slide_understanding_prompt(slide: SlideUnit) -> str:
    """构造单页 slide 理解 prompt。

    作用：
        引导 VLM 输出稳定的结构化课件摘要，供后续策略层和语义对齐复用。

    关键输入输出：
        输入为单个 `SlideUnit`，输出为传给 VLM 的纯文本提示词。

    调用场景：
        `understand_slides()` 在逐页理解时调用。
    """

    extracted_text = slide.extracted_text.strip() or "无可用文本层。"
    return f"""
请你阅读这张课程 slide 图片，并结合提供的文本层信息，输出结构化理解结果。

slide 元信息：
- slide_id: {slide.slide_id}
- page_index: {slide.page_index}

文本层参考：
{extracted_text}

输出要求：
1. `vlm_summary` 用 2 到 5 句话详细描述本页核心教学内容。
2. `visual_entities` 只列关键实体，如概念名、图表名、坐标轴、变量名、关键词。
3. `formula_notes` 只列应保留的数学公式，优先使用 LaTeX。
4. `slide_type` 从 title/content/diagram/formula/example/summary/other 中选择最贴近的一类。
5. `visual_content_type` 只能从 text_only/graphic_rich 中二选一：
   - `text_only`：页面主要由标题、段落、项目符号、表格、公式或简单排版构成，文本层和文字摘要已经足以表达主要信息。
   - `graphic_rich`：页面包含图形、示意图、流程图、关系图、坐标图、几何图、电路图、结构图等，视觉布局或图形本身对理解有关键作用。
   - 如果只是普通文字排版或公式展示，而不是依赖图形关系表达含义，优先选择 `text_only`。
6. `confidence` 返回 0 到 1 的小数。
7. 只根据图片和给定文本层作答，不要臆造页面里不存在的内容。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=SLIDE_UNDERSTANDING_EXAMPLE,
)}
""".strip()


def build_slide_alignment_prompt(slide: SlideUnit, periods: list[Period]) -> str:
    """构造无时间戳 slide 的归属判断 prompt。

    作用：
        引导 VLM 只在给定的 period 范围内选择 slide 归属，避免输出游离 ID。

    关键输入输出：
        输入为待对齐 slide 和全部候选 `Period`，输出为传给 VLM 的纯文本提示词。

    调用场景：
        `align_slides_to_periods_or_chunks()` 在处理无时间戳 slide 时调用。
    """

    period_lines = "\n".join(
        (
            f"- period_id: {period.period_id}\n"
            f"  title: {period.title}\n"
            f"  teaching_goal: {period.teaching_goal}\n"
            f"  time_range: {period.start_ts:.3f} - {period.end_ts:.3f}"
        )
        for period in periods
    )
    extracted_text = slide.extracted_text.strip() or "无可用文本层。"
    return f"""
请判断这张课程 slide 应归属到哪些教学 period。

slide 元信息：
- slide_id: {slide.slide_id}
- page_index: {slide.page_index}

文本层参考：
{extracted_text}

候选 period 列表：
{period_lines or "无可用 period。"}

输出要求：
1. 只能从上面给出的 `period_id` 中选择。
2. 如果这张 slide 与多个 period 都明显相关，可以返回多个 alignment。
3. 如果这张 slide 与任何 period 都无明显关系，可以返回空列表。
4. `score` 返回 0 到 1 的小数，`evidence` 用一句中文解释判断依据。
5. 不要输出候选列表之外的 period_id。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=SLIDE_ALIGNMENT_EXAMPLE,
    empty_payload={"alignments": []},
    empty_result_note="如果这张 slide 与任何候选 period 都无明显关系，请保留 JSON 外壳并返回空 alignments 列表。",
)}
""".strip()
