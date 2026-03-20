"""预设问答策略模块。

作用：
    站在学生视角预设可能产生的疑问，并给出详细的解答，
    覆盖常见误解和易混淆点。

调用场景：
    LLM-A 认为某个 period 的内容容易引发疑问或存在理解障碍时，会分配该策略执行。
"""

from __future__ import annotations

from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class FAQStrategy(BaseLLMTeachingStrategy):
    """预设问答策略实现。"""

    name = "faq"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "faq"
    description = "站在学生视角预设可能的疑问，并给出详细、易懂的解答。"
    applicability_hint = "适合概念密集、容易产生困惑、有隐含前提或易混淆的 period。"
    integration_hint = "适合放在 period 内容末尾，作为答疑补充和理解巩固。"
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回预设问答策略的专属任务说明。"""

        return """
请站在学生的角度，想象他们在学习该 period 内容时可能产生的疑问，并逐一给出详细解答。要求：

1. 预设问题要真实、有代表性：
   - 想象一个零基础的学生会在哪些地方卡住或困惑。
   - 覆盖"为什么"、"怎么理解"、"和XX有什么区别"等常见问题类型。
2. 解答要详尽、易懂：
   - 每个问题都要给出完整的解答，不要敷衍。
   - 先用通俗语言解释，再给出严谨的专业说明。
   - 如果涉及公式或推导，要解释每一步的含义。
3. 覆盖常见误解：
   - 针对容易产生的错误理解，明确指出"常见误区"并纠正。
   - 解释为什么会产生这种误解。
4. 问题之间可以有递进关系，从基础到深入。
5. 以 Q&A 的形式组织，每个问答对作为一个独立的内容块。
""".strip()
