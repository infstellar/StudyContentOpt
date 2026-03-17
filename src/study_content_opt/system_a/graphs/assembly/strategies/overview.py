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
    description = "基于全部 period 的梗概信息，生成学习目标和整体阅读导航。"
    applicability_hint = "适合课程有清晰阶段结构，或读者需要先理解整体路线时。"
    integration_hint = "放在最前面，作为整份学习材料的目标列表或阅读导引。"
    requires_raw_transcript = False

    def build_task_instruction(self) -> str:
        """返回梗概策略的专属任务说明。"""

        return """
请从全局视角提炼这份材料的学习目标、章节主线和阅读重点。
输出应适合作为全文开头的导读，不要把各个 period 的内容简单重复一遍。
优先帮助读者建立“这节课整体在讲什么”的认知。
""".strip()
