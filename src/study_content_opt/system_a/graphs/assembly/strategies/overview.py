"""梗概策略模块。

作用：
    从全局视角提炼课程目标和学习主线，生成放在全文最前面的总览片段。

调用场景：
    LLM-A 判断整门课需要先给学生一个阅读导航时，会执行该策略一次。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class OverviewStrategy(BaseLLMTeachingStrategy):
    """梗概策略实现。"""

    name = "overview"
    input_scope = "all_periods"
    output_placement = "before_all"
    source_tag = "overview"
    description = "基于全部 period 的信息，生成详尽的学习目标、整体路线图和核心概念预览。"
    applicability_hint = "适合课程有清晰阶段结构，或读者需要先理解整体路线时。"
    integration_hint = "放在最前面，作为整份学习材料的目标列表、阅读导引和概念预览。"
    requires_raw_transcript = False

    def build_task_instruction(self) -> str:
        """返回梗概策略的专属任务说明。"""

        return """
请从全局视角为这份学习材料生成一份详尽的导读内容。要求：

1. 明确列出本节课的学习目标，说明学完后学生应该掌握什么。
2. 梳理各个 period 之间的逻辑关系和递进结构，帮助学生理解知识的演进脉络。
3. 预览核心概念和关键术语，让学生对即将学习的内容有整体认知。
4. 指出学习重点和难点，提示学生需要特别关注的部分。
5. 如果有前置知识要求，简要说明需要哪些基础知识。
""".strip()
