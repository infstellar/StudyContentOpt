"""预设问答策略模块。

作用：
    站在学生视角预设可能产生的疑问，并给出详细的解答，
    覆盖常见误解和易混淆点。

调用场景：
    LLM-A 认为某个 period 的内容容易引发疑问或存在理解障碍时，会分配该策略执行。
"""

from __future__ import annotations

from typing import Any

from study_content_opt.system_a.graphs.assembly.models import (
    FAQStructuredPayload,
    SinglePeriodStrategyContext,
    StrategyContext,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_faq_strategy_execution_prompt,
)
from study_content_opt.providers.llm_writing_styles import resolve_llm_writing_style
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMFAQStrategyFragmentResponse,
)
from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class FAQStrategy(BaseLLMTeachingStrategy):
    """预设问答策略实现。

    该策略默认不参与 period 全量分配，仅在编排器认为存在明确答疑价值时启用。
    """

    name = "faq"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "faq"
    composition_mode = "preserve_as_interactive_block"
    description = "站在学生视角预设可能的疑问，并给出详细、易懂的解答。"
    applicability_hint = "适合概念密集、容易产生困惑、有隐含前提或易混淆的 period。"
    integration_hint = "适合放在 period 内容末尾，作为答疑补充和理解巩固。"
    requires_raw_transcript = True
    requires_slide_images = True
    automatic_assignment_enabled = False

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

    def build_prompt(
        self,
        context: StrategyContext,
        *,
        style_instruction: str | None = None,
    ) -> str:
        """构造 FAQ 策略的结构化问答 prompt。

        作用：
            使用解析后的文风提示渲染 FAQ prompt；直接测试调用时按文本主路由解析。

        关键输入输出：
            输入为单 period 策略上下文和可选文风提示；输出为完整 prompt。

        调用场景：
            `BaseLLMTeachingStrategy.run()` 或单元测试调用。
        """

        if not isinstance(context, SinglePeriodStrategyContext):
            raise TypeError(f"{self.name} requires SinglePeriodStrategyContext.")
        if style_instruction is None:
            style_instruction = resolve_llm_writing_style(
                self.settings,
                operation_name=f"strategy_execution_text_{self.name}",
                model_role="text",
            ).style_instruction
        return build_faq_strategy_execution_prompt(
            strategy_name=self.name,
            description=self.description,
            applicability_hint=self.applicability_hint,
            source_tag=self.source_tag,
            task_instruction=self.build_task_instruction(),
            context=context,
            style_instruction=style_instruction,
        )

    def get_response_schema(self) -> type[LLMFAQStrategyFragmentResponse]:
        """返回 FAQ 策略使用的专用结构化 schema。"""

        return LLMFAQStrategyFragmentResponse

    def build_fragments_from_response(
        self,
        response: Any,
        *,
        period_id: str | None,
    ) -> list[StrategyFragment]:
        """把 FAQ 结构化问答结果转换为通用策略片段。"""

        fragments: list[StrategyFragment] = []
        for item in response.fragments:
            question = item.question.strip()
            answer = item.answer.strip()
            if not question or not answer:
                continue
            fragments.append(
                StrategyFragment(
                    strategy_name=self.name,
                    period_id=period_id,
                    content_type=item.content_type.strip() or self.name,
                    source_tag=self.source_tag,
                    content=self._synthesize_content(question=question, answer=answer),
                    target_section_id=(
                        item.section_id.strip()
                        if item.section_id and item.section_id.strip()
                        else None
                    ),
                    source_subtitle_ids=list(item.source_subtitle_ids),
                    source_slide_ids=list(item.source_slide_ids),
                    structured_payload=FAQStructuredPayload(
                        question=question,
                        answer=answer,
                    ),
                    composition_mode=self.composition_mode,
                )
            )
        return fragments

    def _synthesize_content(self, *, question: str, answer: str) -> str:
        """基于结构化问答稳定合成兼容 Markdown 文本。"""

        return f"### 问题\n\n{question}\n\n### 回答\n\n{answer}".strip()
