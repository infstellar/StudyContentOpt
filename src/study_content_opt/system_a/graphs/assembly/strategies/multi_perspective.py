"""多角度分析策略模块。

作用：
    从正反面、关联知识、直觉理解等多个维度对知识点进行深度分析，
    帮助学生建立全面的理解。

调用场景：
    LLM-A 认为某个 period 的概念需要多维度剖析时，会分配该策略执行。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class MultiPerspectiveStrategy(BaseLLMTeachingStrategy):
    """多角度分析策略实现。"""

    name = "multi_perspective"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "multi_perspective"
    description = "从正反面、关联知识、直觉理解等多个维度对知识点进行深度分析和扩展。"
    applicability_hint = "适合有条件判断、定理适用范围、易混淆概念或需要深入理解的 period。"
    integration_hint = "适合放在陈述性正文之后，作为深度理解的补充分析。"
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回多角度分析策略的专属任务说明。"""

        return """
请对该 period 的核心知识点进行多角度的深度分析。要求：

1. 正反面分析：
   - 对于涉及条件的内容，分析条件成立时的情况，也要分析条件不成立时会怎样。
   - 对于定理或结论，讨论其适用范围和边界条件，指出什么情况下不适用。
2. 扩展延伸：
   - 结合与当前知识点相关的其他概念进行关联分析。
   - 指出当前知识点在更大知识体系中的位置和作用。
3. 直觉理解与物理意义：
   - 不仅给出理论分析，还要结合直觉理解来解释。
   - 如果涉及抽象概念，用具体的类比、图景或实际场景来辅助说明。
4. 含义与应用：
   - 阐述知识点的实际含义和应用场景。
   - 说明为什么要学这个知识点，它能解决什么问题。
5. 常见误区：
   - 指出学生容易犯的错误或常见的误解。
   - 解释为什么会产生这些误解，以及正确的理解方式。
""".strip()
