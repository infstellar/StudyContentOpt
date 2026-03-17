"""陈述策略模块。

作用：
    基于老师原始讲解生成面向学生的基础陈述性内容，帮助搭建核心知识骨架。

调用场景：
    LLM-A 认为某个 period 需要稳定正文承载时，会分配该策略执行。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class StatementStrategy(BaseLLMTeachingStrategy):
    """陈述策略实现。"""

    name = "statement"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "exposition"
    description = "基于老师的讲解内容，生成简洁、稳定、可直接阅读的陈述性正文。"
    applicability_hint = "适合绝大多数核心知识讲解 period，尤其是定义、推导、总结性内容。"
    integration_hint = "通常作为该 period 的主线正文，可与问题类片段交替出现。"
    requires_raw_transcript = True

    def build_task_instruction(self) -> str:
        """返回陈述策略的专属任务说明。"""

        return """
请把该 period 的核心内容整理成自然、准确、克制的教学陈述。
优先保留概念、结论、关键因果和最必要的推导关系。
不要写成条目堆砌，也不要扩写成教材式长文。
""".strip()
