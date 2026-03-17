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
    description = "围绕老师当前讲解内容提出反问或自检问题，帮助学生确认概念边界。"
    applicability_hint = "适合定义辨析、易混点、推导关键转折和例题理解。"
    integration_hint = "适合穿插在正文附近，作为理解提醒或思考停顿。"
    requires_raw_transcript = True

    def build_task_instruction(self) -> str:
        """返回反问策略的专属任务说明。"""

        return """
请生成面向学生的反问式内容，帮助读者自我检查是否真正理解了当前知识点。
问题应紧扣给定内容，不要脱离老师原始讲解，不要变成完整习题。
可以在问题后附一句非常短的点拨，但不要写详细答案。
""".strip()
