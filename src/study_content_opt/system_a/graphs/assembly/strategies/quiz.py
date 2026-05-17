"""快速理解检查策略模块。

作用：
    基于当前 period 的核心内容生成轻量 Quiz 练习卡，帮助学生快速确认理解。

调用场景：
    LLM-A 认为某个 period 适合进行即时理解检查时，会分配该策略执行。
"""

from __future__ import annotations

from typing import Any

from study_content_opt.system_a.graphs.assembly.models import (
    QuizOptionPayload,
    QuizQuestionPayload,
    QuizStructuredPayload,
    SinglePeriodStrategyContext,
    StrategyContext,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_quiz_strategy_execution_prompt,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMQuizStrategyFragmentResponse,
)
from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class QuizStrategy(BaseLLMTeachingStrategy):
    """快速理解检查策略实现。"""

    name = "quiz"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "quiz"
    composition_mode = "preserve_as_interactive_block"
    description = "生成短小、可快速完成的理解检查练习卡，帮助学生确认是否掌握当前 period。"
    applicability_hint = "适合核心概念、易混点、公式条件、边界判断或刚讲完的关键理解点。"
    integration_hint = "适合作为 period 阅读流中的独立练习卡，不应被融合进主正文。"
    requires_raw_transcript = True
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回 Quiz 策略的专属任务说明。"""

        return """
请为当前 period 生成一个快速理解检查练习卡。要求：

1. 练习卡面向刚读完当前 period 的学生，目标是快速确认是否理解关键点。
2. 每个小问必须短小清楚，避免长篇计算、综合大题或需要跨章节资料的问题。
3. 每个小问只能检查一个核心理解点，可以是概念识别、易混辨析、条件判断或轻量应用。
4. 可以根据内容自主决定小问之间是否递进，不要机械套用固定结构。
5. 每题必须提供有迷惑性但不过度刁钻的错误选项，并在 explanation 中解释误区。
6. 如果当前 period 只是过渡、寒暄或信息过少，不要硬出题，返回空列表。
""".strip()

    def build_prompt(self, context: StrategyContext) -> str:
        """构造 Quiz 策略的结构化练习卡 prompt。"""

        if not isinstance(context, SinglePeriodStrategyContext):
            raise TypeError(f"{self.name} requires SinglePeriodStrategyContext.")
        return build_quiz_strategy_execution_prompt(
            strategy_name=self.name,
            description=self.description,
            applicability_hint=self.applicability_hint,
            source_tag=self.source_tag,
            task_instruction=self.build_task_instruction(),
            context=context,
            style_instruction=self.settings.llm_writing_style_prompt,
        )

    def get_response_schema(self) -> type[LLMQuizStrategyFragmentResponse]:
        """返回 Quiz 策略使用的专用结构化 schema。"""

        return LLMQuizStrategyFragmentResponse

    def build_fragments_from_response(
        self,
        response: Any,
        *,
        period_id: str | None,
    ) -> list[StrategyFragment]:
        """把 Quiz 结构化结果转换为通用策略片段。"""

        fragments: list[StrategyFragment] = []
        for item in response.fragments[:1]:
            questions = [
                QuizQuestionPayload(
                    question_id=question.question_id.strip(),
                    prompt=question.prompt.strip(),
                    options=[
                        QuizOptionPayload(
                            option_id=option.option_id.strip(),
                            text=option.text.strip(),
                        )
                        for option in question.options
                        if option.option_id.strip() and option.text.strip()
                    ],
                    correct_option_id=question.correct_option_id.strip(),
                    hint=question.hint.strip() if question.hint and question.hint.strip() else None,
                    explanation=question.explanation.strip(),
                )
                for question in item.questions
                if question.question_id.strip()
                and question.prompt.strip()
                and question.explanation.strip()
            ]
            if not questions:
                continue
            title = item.title.strip() or "快速理解检查"
            purpose = item.purpose.strip() if item.purpose and item.purpose.strip() else None
            fragments.append(
                StrategyFragment(
                    strategy_name=self.name,
                    period_id=period_id,
                    content_type=item.content_type.strip() or self.name,
                    source_tag=self.source_tag,
                    content=self._synthesize_content(title=title, questions=questions),
                    target_section_id=(
                        item.section_id.strip()
                        if item.section_id and item.section_id.strip()
                        else None
                    ),
                    source_subtitle_ids=list(item.source_subtitle_ids),
                    source_slide_ids=list(item.source_slide_ids),
                    structured_payload=QuizStructuredPayload(
                        title=title,
                        purpose=purpose,
                        questions=questions,
                    ),
                    composition_mode=self.composition_mode,
                )
            )
        return fragments

    def _synthesize_content(
        self,
        *,
        title: str,
        questions: list[QuizQuestionPayload],
    ) -> str:
        """基于结构化题目合成不含答案解析的兼容 Markdown。"""

        lines = [f"### {title}", "", "请在练习卡中作答后查看反馈。"]
        for index, question in enumerate(questions, start=1):
            lines.extend(["", f"{index}. {question.prompt}"])
            for option in question.options:
                lines.append(f"   - {option.option_id}. {option.text}")
        return "\n".join(lines).strip()
