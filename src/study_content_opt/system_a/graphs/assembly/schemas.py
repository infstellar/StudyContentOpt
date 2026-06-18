"""系统 A 组装阶段结构化输出 schema 模块。

作用：
    定义编排器、策略执行器和结构性润色器的 LLM 结构化输出契约。

调用场景：
    assembly 阶段各类 LLM 调用都会通过 `with_structured_output()` 复用这里的 schema。
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

_LOCAL_PATH_PATTERN = re.compile(
    r"(?i)(?:^|[\s(])(?!(?:/api/assets\b|https?://))"
    r"(?:/(?:home|Users|var|tmp|mnt|media|opt|srv|root|workspace|workspaces)/|[A-Z]:[\\/])"
)


class LLMPeriodStrategyAssignment(BaseModel):
    """单个 period 的策略分配项。"""

    period_id: str
    strategy_names: list[str] = Field(default_factory=list)


class LLMPeriodStrategyExclusion(BaseModel):
    """单个 period 的策略排除项。

    作用：
        表达 LLM-A 认为当前 period 不需要执行某个自动策略的例外理由。

    调用场景：
        `period_strategy_orchestration` 结构化输出阶段使用该对象承载排除语义。
    """

    period_id: str
    strategy_name: str
    reason: str = ""


class LLMPeriodStrategyInclusion(BaseModel):
    """单个 period 的可选策略启用项。

    作用：
        表达 LLM-A 认为当前 period 需要额外执行某个非默认策略的理由。

    调用场景：
        `period_strategy_orchestration` 结构化输出阶段使用该对象承载可选策略 opt-in 语义。
    """

    period_id: str
    strategy_name: str
    reason: str = ""


class LLMStrategyPlanResponse(BaseModel):
    """兼容旧整课编排器的结构化输出。"""

    period_exclusions: list[LLMPeriodStrategyExclusion] = Field(default_factory=list)
    period_inclusions: list[LLMPeriodStrategyInclusion] = Field(default_factory=list)
    period_assignments: list[LLMPeriodStrategyAssignment] = Field(default_factory=list)
    global_strategy_names: list[str] = Field(default_factory=list)


class LLMPeriodStrategyPlanResponse(BaseModel):
    """单 period 策略编排器的结构化输出。

    作用：
        只承载当前 period 的默认策略排除项和 optional 策略启用项。

    调用场景：
        `period_strategy_orchestration` 每个 period 调用一次时使用。
    """

    period_exclusions: list[LLMPeriodStrategyExclusion] = Field(default_factory=list)
    period_inclusions: list[LLMPeriodStrategyInclusion] = Field(default_factory=list)


class LLMGlobalStrategyPlanResponse(BaseModel):
    """全局策略编排器的结构化输出。

    作用：
        只承载整课级 `all_periods` 策略启用列表，避免混入 period 级例外。

    调用场景：
        `global_strategy_orchestration` 在课程级判断全局策略时使用。
    """

    global_strategy_names: list[str] = Field(default_factory=list)


class LLMPPTLinePatchTarget(BaseModel):
    """PPT 插入 patch 的目标行坐标。"""

    period_id: str
    section_id: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_single_section_line_range(self) -> LLMPPTLinePatchTarget:
        """校验行号范围必须有效。"""

        if self.start_line > self.end_line:
            raise ValueError("start_line must be <= end_line.")
        return self


class LLMPPTLineInsertionItem(BaseModel):
    """LLM 输出的单条 PPT 行级插入计划。"""

    op: Literal["insert_before", "insert_after"]
    target: LLMPPTLinePatchTarget
    match_text: str
    markdown: str
    slide_id: str
    slide_url: str
    reason: str = ""

    @model_validator(mode="after")
    def validate_markdown_image_contract(self) -> LLMPPTLineInsertionItem:
        """校验 PPT 插入内容必须是 URL Markdown 图片。"""

        if "![" not in self.markdown or "](" not in self.markdown:
            raise ValueError("markdown must contain Markdown image syntax.")
        values_to_check = [self.markdown, self.slide_url]
        for value in values_to_check:
            if _LOCAL_PATH_PATTERN.search(value):
                raise ValueError("PPT insertion image URL must not contain local file paths.")
        return self


class LLMPPTLineInsertionResponse(BaseModel):
    """PPT 行级插入计划结构化响应。"""

    insertions: list[LLMPPTLineInsertionItem] = Field(default_factory=list)


class LLMPeriodSummaryResponse(BaseModel):
    """固定 period 摘要生成结果。"""

    summary: str = Field(min_length=50, max_length=300)

    @model_validator(mode="after")
    def validate_summary_content(self) -> LLMPeriodSummaryResponse:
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
    section_id: str | None = None
    contribution_role: str | None = None
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)


class LLMStrategyFragmentResponse(BaseModel):
    """单个策略执行结果。"""

    fragments: list[LLMStrategyFragmentItem] = Field(default_factory=list, max_length=4)


class LLMFAQStrategyFragmentItem(BaseModel):
    """FAQ 单个问答片段项。"""

    content_type: str
    question: str
    answer: str
    section_id: str | None = None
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
    section_id: str | None = None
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


class LLMPeriodSectionPlanItem(BaseModel):
    """section planner 输出的单个 base section 项。"""

    section_id: str | None = None
    period_id: str
    order: int
    title: str
    learning_goal: str
    section_role: Literal[
        "orientation",
        "exposition",
        "reasoning",
        "procedure",
        "application",
        "clarification",
        "synthesis",
    ]
    topic_label: str | None = None
    facets: list[str] = Field(default_factory=list)
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    boundary_rationale: str


class LLMPeriodSectionPlanResponse(BaseModel):
    """section planner 的结构化输出。"""

    sections: list[LLMPeriodSectionPlanItem] = Field(default_factory=list)


class LLMSectionEmphasisReviewItem(BaseModel):
    """section emphasis reviewer 输出的单个 section 审校项。

    作用：
        承载 LLM 对 planned section 的强调等级、证据强度、展开预算和策略边界判断。

    调用场景：
        `period_section_emphasis_review` 结构化输出阶段使用。
    """

    period_id: str
    section_id: str
    emphasis_level: Literal["high", "normal", "low", "administrative"]
    evidence_strength: Literal["strong", "medium", "weak"]
    expansion_budget: Literal["full", "normal", "concise", "one_paragraph", "skip"]
    allowed_strategy_names: list[str] = Field(default_factory=list)
    disallowed_strategy_names: list[str] = Field(default_factory=list)
    rationale: str = ""


class LLMPeriodSectionEmphasisReviewResponse(BaseModel):
    """section emphasis reviewer 的结构化输出。"""

    sections: list[LLMSectionEmphasisReviewItem] = Field(default_factory=list)


class LLMSectionContributionItem(BaseModel):
    """策略输出的 section-scoped contribution 项。"""

    section_id: str
    contribution_role: Literal[
        "mainline",
        "supplement",
        "clarification",
        "example",
        "rhetorical_check",
        "transition",
    ] = "mainline"
    content: str
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)


class LLMSectionContributionResponse(BaseModel):
    """策略 section contribution 结构化输出。"""

    contributions: list[LLMSectionContributionItem] = Field(default_factory=list, max_length=6)


class LLMAdaptivePeriodBlockItem(BaseModel):
    """adaptive block 结构化输出项。"""

    placement: Literal[
        "inside_section",
        "between_sections",
        "period_supplement",
        "derived_section",
    ]
    purpose: str
    content: str
    anchor_section_id: str | None = None
    insertion_after_section_id: str | None = None
    insertion_before_section_id: str | None = None
    base_section_ids: list[str] = Field(default_factory=list)
    interaction_type: Literal[
        "faq",
        "quiz",
        "drawing_explanation",
        "rhetorical_check",
    ] | None = None
    is_derived: bool = False
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)


class LLMAdaptivePeriodBlockResponse(BaseModel):
    """adaptive block 结构化输出。"""

    blocks: list[LLMAdaptivePeriodBlockItem] = Field(default_factory=list)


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
