"""反问策略模块。

作用：
    基于老师讲解中的关键概念生成引导性反问，帮助学生主动确认理解。

调用场景：
    LLM-A 认为某个 period 适合通过提问强化概念辨析时，会分配该策略执行。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class RhetoricalQuestionStrategy(BaseLLMTeachingStrategy):
    """反问策略实现。"""

    name = "rhetorical_question"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "rhetorical_question"
    description = "围绕老师当前讲解内容提出深度问题，并给出详细的分析和解答，帮助学生从多角度理解概念。"
    applicability_hint = "适合定义辨析、易混点、推导关键转折、例题理解和概念深化。"
    integration_hint = "适合穿插在正文附近，作为深度理解的补充和思考引导。"
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回反问策略的专属任务说明。"""

        return """
请生成面向学生的问题式教学内容，帮助读者深入理解当前知识点。要求：

1. 提出有深度的问题，紧扣给定内容的核心概念和关键转折点。
2. 每个问题后必须给出详细的解答和分析，不要只给简短点拨。
3. 分析时要考虑正反两面：
   - 如果某个条件成立会怎样？如果不成立又会怎样？
   - 某个结论的适用范围和边界条件是什么？
4. 可以设置递进式问题链，从浅入深引导学生思考。
5. 解答中结合直觉理解和严谨分析，让学生既知其然也知其所以然。
""".strip()
