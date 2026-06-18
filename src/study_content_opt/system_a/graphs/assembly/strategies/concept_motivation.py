"""概念动机策略模块。

作用：
    为新概念、术语、定义、公式或方法补充“为什么需要引入它”的前置说明，
    帮助学生在正式定义和主体解释前理解该概念要解决的问题。

调用场景：
    LLM-A 判断某个 period 存在概念引入突兀、术语抽象或学生可能不理解提出动机时，
    会选择性分配该策略执行，并把结果作为普通正文片段交给 section composer 融合。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class ConceptMotivationStrategy(BaseLLMTeachingStrategy):
    """概念动机策略实现。

    作用：
        生成围绕当前 period 核心概念的前置动机说明，解释该概念解决的问题、旧视角局限
        和新概念的组织作用。

    核心字段含义：
        `name` 是策略编排、执行和观测使用的稳定标识；
        `source_tag` 用于 citation source 追踪该片段来自概念动机策略。

    调用场景：
        适合新概念、术语、定义、公式或方法首次出现或突然转入时作为正文中的前置补充参与融合。
    """

    name = "concept_motivation"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "concept_motivation"
    description = (
        "解释新概念、术语、定义、公式或方法为什么需要引入，说明它要解决的问题、"
        "旧视角的局限以及新概念的组织作用。"
    )
    applicability_hint = (
        "适合新概念首次出现、术语突然转入、定义显得突兀、公式或方法需要先说明提出动机的 period；"
        "不适合纯过渡、寒暄、信息过少、老师已经充分说明动机或只需要例子/直观类比的内容。"
    )
    integration_hint = (
        "适合放在相关概念正式定义、主体解释、例题或推导之前，作为 concept_motivation 的前置动机 supplement；"
        "应使用 supplement 贡献角色，不能替代主线定义、推导或 worked example。"
    )
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回概念动机策略的专属任务说明。

        作用：
            约束模型聚焦概念提出动机，说明问题、旧视角局限、新概念作用和当前材料回扣。

        关键输入输出：
            无额外输入；输出为拼入通用策略 prompt 的任务说明文本。

        调用场景：
            `BaseLLMTeachingStrategy.build_prompt()` 构造策略执行 prompt 时调用。
        """

        return """
请为当前 period 生成“概念动机”内容，帮助学生在正式定义或主体解释前理解为什么需要引入这个概念。要求：

1. 只在确实有帮助时生成：
   - 适合新概念、术语、定义、公式或方法首次出现，或者老师突然转入某个概念而学生可能不理解动机的内容。
   - 如果 statement baseline 已经充分说明该概念的提出动机、问题背景和作用，或者当前 period 只是过渡、寒暄、信息过少，可以返回空列表。
2. 聚焦概念本身的提出动机：
   - 说明这个概念主要为了解决什么问题而提出。
   - 说明如果没有这个概念，已有说法、变量、直觉或方法会在哪里变得模糊、啰嗦、难以判断或难以统一。
   - 说明新概念如何压缩、区分、统一、命名或组织关键结构。
3. 可以补充材料之外的背景：
   - 允许引入相关学科背景、典型问题、概念发展逻辑和必要补充知识来辅助理解。
   - 补充内容必须服务当前 period 的主线概念和学习目标，不要另开一条无关主线。
4. 回到当前 period：
   - 必须说明本节引入该概念是为了支撑后续哪条推导、例题、公式、判断或方法。
   - 结尾要把补充背景回扣到当前材料，避免停留在泛泛介绍。
5. 避免变成其他策略：
   - 不要把动机段落写成正式定义、完整推导、长篇历史介绍或 worked example。
   - 不要只写“这个概念很重要”，必须说明它具体解决的问题。
6. 避免重复 statement：
   - 读取 statement baseline 后，只补充 concept_motivation 独有价值。
   - 不要重写 baseline 中已有的正式定义、主线推导、主体解释或完整示例。
7. 输出角色：
   - 如果上下文提供 base section plan，必须选择最相关的 section_id。
   - contribution_role 必须使用 `supplement`。
""".strip()
