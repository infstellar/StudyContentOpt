"""系统 A 组装阶段结构化输出 schema 模块。

作用：
    定义编排器、策略执行器和结构性润色器的 LLM 结构化输出契约。

调用场景：
    assembly 阶段各类 LLM 调用都会通过 `with_structured_output()` 复用这里的 schema。
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field, model_validator


class LLMPeriodStrategyAssignment(BaseModel):
    """单个 period 的策略分配项。"""

    period_id: str
    strategy_names: list[str] = Field(default_factory=list)


class LLMStrategyPlanResponse(BaseModel):
    """LLM-A 编排器的结构化输出。"""

    period_assignments: list[LLMPeriodStrategyAssignment] = Field(default_factory=list)
    global_strategy_names: list[str] = Field(default_factory=list)


class LLMPeriodSummaryResponse(BaseModel):
    """固定 period 摘要生成结果。"""

    summary: str = Field(min_length=50, max_length=300)

    @model_validator(mode="after")
    def validate_summary_content(self) -> "LLMPeriodSummaryResponse":
        """校验摘要去掉首尾空白后仍满足长度约束。"""

        normalized = self.summary.strip()
        if len(normalized) < 50 or len(normalized) > 300:
            raise ValueError("summary must be between 50 and 300 characters after strip.")
        self.summary = normalized
        return self


class LLMStrategyFragmentItem(BaseModel):
    """单个策略片段项。"""

    content_type: str
    content: str
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)


class LLMStrategyFragmentResponse(BaseModel):
    """单个策略执行结果。"""

    fragments: list[LLMStrategyFragmentItem] = Field(default_factory=list, max_length=3)


class LLMFAQStrategyFragmentItem(BaseModel):
    """FAQ 单个问答片段项。"""

    content_type: str
    question: str
    answer: str
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)


class LLMFAQStrategyFragmentResponse(BaseModel):
    """FAQ 策略执行结果。"""

    fragments: list[LLMFAQStrategyFragmentItem] = Field(default_factory=list, max_length=3)


class LLMQuizOptionItem(BaseModel):
    """Quiz 单选题选项项。"""

    option_id: str
    text: str


class LLMQuizQuestionItem(BaseModel):
    """Quiz 单个小问题项。"""

    question_id: str
    question_type: str = "single_choice"
    prompt: str
    options: list[LLMQuizOptionItem] = Field(min_length=2)
    correct_option_id: str
    hint: str | None = None
    explanation: str

    @model_validator(mode="after")
    def validate_single_choice_contract(self) -> LLMQuizQuestionItem:
        """校验小问必须是单选题，且正确答案来自选项列表。"""

        if self.question_type != "single_choice":
            raise ValueError("question_type must be single_choice.")
        option_ids = {item.option_id for item in self.options}
        if self.correct_option_id not in option_ids:
            raise ValueError("correct_option_id must match one of the option ids.")
        return self


class LLMQuizStrategyFragmentItem(BaseModel):
    """Quiz 单个练习卡片段项。"""

    content_type: str
    title: str
    purpose: str | None = None
    questions: list[LLMQuizQuestionItem] = Field(min_length=1, max_length=4)
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)


class LLMQuizStrategyFragmentResponse(BaseModel):
    """Quiz 策略执行结果。"""

    fragments: list[LLMQuizStrategyFragmentItem] = Field(default_factory=list, max_length=1)


class LLMComposedSectionItem(BaseModel):
    """单个融合段落项。"""

    content: str
    fused: bool = False
    source_strategy: str | None = None
    source_tag: str | None = None
    content_type: str | None = None


class LLMComposedSectionResponse(BaseModel):
    """LLM-B 润色器的结构化输出。"""

    sections: list[LLMComposedSectionItem] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def normalize_compat_payload(cls, value: Any) -> Any:
        """兼容不同模型返回的 section 负载形态。

        作用：
            兼容 Gemini 等模型偶尔返回的“顶层数组”或 fenced JSON 字符串，
            统一归一成 `{"sections": [...]}` 结构，减少 provider 差异对业务层的影响。

        关键输入输出：
            输入为 Pydantic 校验前的任意对象；
            输出为可被 `LLMComposedSectionResponse` 正常校验的对象。

        调用场景：
            `with_structured_output()` 返回裸数组或 JSON 字符串时，
            在 schema 层进行一次轻量兼容处理。
        """

        if isinstance(value, str):
            stripped = value.strip()
            # 兼容 ```json ... ``` 形式的包裹输出，避免 provider 在文本模式下多包一层。
            fenced_match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", stripped, re.DOTALL)
            if fenced_match:
                stripped = fenced_match.group(1).strip()
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError:
                return value

        if isinstance(value, list):
            return {"sections": value}
        return value


class LLMRawMaterialSubtitleCoverageItem(BaseModel):
    """单条字幕引用覆盖项。"""

    subtitle_id: str
    explanation: str | None = None
    omission_reason: str | None = None


class LLMRawMaterialSlideCoverageItem(BaseModel):
    """单页 PPT 引用覆盖项。"""

    slide_id: str
    explanation: str | None = None
    omission_reason: str | None = None


class LLMRawMaterialRestatementResponse(BaseModel):
    """原始课程资料重述策略的结构化输出。"""

    subtitle_coverages: list[LLMRawMaterialSubtitleCoverageItem] = Field(default_factory=list)
    slide_coverages: list[LLMRawMaterialSlideCoverageItem] = Field(default_factory=list)


class LLMRawMaterialSubtitleExplanationResponse(BaseModel):
    """原始资料解释层的字幕解释结构化输出。"""

    subtitle_coverages: list[LLMRawMaterialSubtitleCoverageItem] = Field(default_factory=list)
