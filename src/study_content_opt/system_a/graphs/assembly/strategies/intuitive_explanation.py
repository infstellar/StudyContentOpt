"""直观解释策略模块。

作用：
    围绕老师讲解中的抽象概念、公式和图景，生成物理直观、几何意义或合理类比说明，
    帮助学生先建立可感知的理解，再回到严谨表述。

调用场景：
    LLM-A 判断某个 period 存在公式密集、概念抽象或仅靠定义难以理解的内容时，
    会选择性分配该策略执行。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class IntuitiveExplanationStrategy(BaseLLMTeachingStrategy):
    """直观解释策略实现。

    作用：
        针对抽象知识点补充基于物理直观、几何图景、变量角色和合理类比的解释。

    核心字段含义：
        `name` 作为编排器和执行器识别策略的稳定标识；
        `source_tag` 用于最终 fragment 和 cite 来源追踪。

    调用场景：
        适合在公式、抽象概念、隐含机制或易混边界出现时作为正文补充片段参与融合。
    """

    name = "intuitive_explanation"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "intuitive_explanation"
    description = "从物理直观、几何图景、变量角色或合理类比出发解释抽象内容，避免只堆砌公式。"
    applicability_hint = (
        "适合公式较多、概念抽象、变量意义不直观、物理/几何图景重要或学生容易只记符号的 period；"
        "不适合纯过渡、寒暄或已经非常直白的事实陈述。"
    )
    integration_hint = "适合放在基础陈述之后或关键公式附近，作为帮助理解的补充说明，不能替代严谨结论。"
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回直观解释策略的专属任务说明。

        作用：
            约束模型优先生成直观图景和有边界的合理类比，而不是重复公式推导。

        关键输入输出：
            无额外输入；输出为拼入通用策略 prompt 的任务说明文本。

        调用场景：
            `BaseLLMTeachingStrategy.build_prompt()` 构造策略执行 prompt 时调用。
        """

        return """
请为当前 period 生成“直观解释”内容，帮助学生在严谨定义或公式之外建立可理解的图景。要求：

1. 优先解释直觉：
   - 先说明这个知识点在直观上“在描述什么”“为什么要这样刻画”。
   - 如果涉及公式，重点解释公式整体在表达的关系、变量各自扮演的角色和变化趋势，不要把正文写成推导步骤堆叠。
2. 使用物理直观、几何图景或实际机制：
   - 如果课程内容本身有物理、几何或工程背景，要优先使用这些背景来解释。
   - 如果课件中有图、坐标、流程或结构，要结合这些视觉线索说明它们如何帮助理解。
3. 类比必须合理、有依据：
   - 只有当类比和当前知识点存在明确结构对应时才使用类比，不能为了生动而随意类比。
   - 使用类比时必须说明“对应关系是什么”，例如哪个对象对应哪个变量、哪个过程对应哪个机制。
   - 必须同时说明“类比的边界在哪里”，指出它在哪些地方不完全等同于原知识点。
4. 避免误导：
   - 不要让类比替代严谨定义；类比之后要回到课程中的概念、公式或结论。
   - 对老师没有明确强调的补充直觉，要标明这是帮助理解的补充，不是本节重点。
5. 内容组织：
   - 每个 fragment 聚焦一个核心理解障碍，例如“公式直觉”“物理图景”“变量含义”或“合理类比”。
   - 如果当前 period 不存在抽象概念、公式或需要直观解释的内容，可以返回空列表。
""".strip()
