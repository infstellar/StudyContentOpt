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
    description = "基于老师的讲解内容，生成详尽、全面、易于理解的陈述性教学正文。"
    applicability_hint = "适合绝大多数核心知识讲解 period，尤其是定义、推导、总结性内容。"
    integration_hint = "通常作为该 period 的主线正文，可与问题类片段交替出现。"
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回陈述策略的专属任务说明。"""

        return """
请把该 period 的内容整理成详尽、准确、易于理解的教学陈述。要求：

1. 对每个概念、定义、定理都要充分展开解释，不要只给结论。
   - 给出严谨的专业解释后，再附上通俗易懂的直觉说明。
   - 如果涉及公式或推导，要解释每一步的含义和动机，不要跳步。
2. 保留并详细阐述关键因果关系和推导链条，让学生能跟上思路。
3. 结合物理直觉、几何意义或实际场景来辅助理解抽象概念。
4. 可以引入相关的背景知识和关联概念，帮助学生建立知识网络。
5. 用自然流畅的段落组织内容，避免干巴巴的条目堆砌。
""".strip()
