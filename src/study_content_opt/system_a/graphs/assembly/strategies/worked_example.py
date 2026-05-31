"""逐步示例策略模块。

作用：
    为适合举例的新概念、抽象流程、公式含义或结构关系生成小而完整的 step-by-step 示例，
    帮助学生把抽象知识映射到具体过程。

调用场景：
    LLM-A 判断某个 period 存在新概念、抽象定义、流程方法或公式结构需要落地理解时，
    会选择性分配该策略执行，并把结果作为普通正文片段交给 section composer 融合。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class WorkedExampleStrategy(BaseLLMTeachingStrategy):
    """逐步示例策略实现。

    作用：
        生成围绕当前 period 核心概念的小型 worked example，按步骤说明具体例子如何对应抽象结构。

    核心字段含义：
        `name` 是策略编排、执行和观测使用的稳定标识；
        `source_tag` 用于 citation source 追踪该片段来自逐步示例策略。

    调用场景：
        适合新概念、公式变量、算法流程或结构映射首次出现时作为正文中的示例补充参与融合。
    """

    name = "worked_example"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "worked_example"
    description = (
        "为新概念、抽象流程、公式含义或结构关系生成小而具体的 step-by-step worked example，"
        "把抽象知识映射到可跟着走一遍的具体过程。"
    )
    applicability_hint = (
        "适合新概念首次出现、定义较抽象、流程/算法需要落地、公式变量关系不直观或学生需要具体例子跟随理解的 period；"
        "不适合纯过渡、寒暄、信息过少、已经有充分逐步示例或只需要直观类比的内容。"
    )
    integration_hint = (
        "适合放在相关概念、流程或公式解释之后，作为正文中的 worked example 融合；"
        "应使用 example 贡献角色，不能替代主线定义或推导。"
    )
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回逐步示例策略的专属任务说明。

        作用：
            约束模型生成小而具体、步骤清楚、能映射回抽象概念的 worked example。

        关键输入输出：
            无额外输入；输出为拼入通用策略 prompt 的任务说明文本。

        调用场景：
            `BaseLLMTeachingStrategy.build_prompt()` 构造策略执行 prompt 时调用。
        """

        return """
请为当前 period 生成“逐步示例”内容，用一个小而具体的 worked example 帮学生把抽象概念落到具体过程。要求：

1. 只在确实有帮助时生成：
   - 适合新概念、抽象定义、流程方法、算法步骤、公式变量关系或结构映射首次出现的内容。
   - 如果 statement baseline 已经给出清楚、具体且逐步的示例，或者当前 period 只是过渡、寒暄、信息过少，可以返回空列表。
2. 示例必须小而具体：
   - 每个 fragment 只服务一个核心理解点，不要把多个概念混成综合大题。
   - 选择最少的对象、变量或场景，让学生能很快跟上。
   - 不要引入老师主线之外的新知识点作为示例核心。
3. 使用 step-by-step 结构：
   - 每个示例包含 2 到 5 个步骤。
   - 每一步都要说明“这一步在做什么”“为什么这样做”“对应抽象概念中的哪一部分”。
   - 步骤之间要有清楚递进，不要只罗列结果。
4. 明确映射关系：
   - 必须说明例子里的对象、变量、动作或状态分别对应抽象概念中的什么。
   - 如果涉及公式，要解释示例中的数值、符号或变量如何体现公式结构，而不是写成长篇推导。
5. 回到当前概念：
   - 结尾必须回到当前概念，总结这个例子展示的可迁移模式。
   - 明确说明该示例只是帮助理解的补充，不是本节新增主线。
6. 避免重复 baseline：
   - 读取 statement baseline 后，只补充 worked example 独有价值。
   - 不要重写 baseline 中已有的定义、主线推导、段落结构或充分示例。
7. 输出角色：
   - 如果上下文提供 base section plan，必须选择最相关的 section_id。
   - contribution_role 必须使用 `example`。
""".strip()
