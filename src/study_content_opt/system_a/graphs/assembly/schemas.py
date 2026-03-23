"""系统 A 组装阶段结构化输出 schema 模块。

作用：
    定义编排器、策略执行器和结构性润色器的 LLM 结构化输出契约。

调用场景：
    assembly 阶段各类 LLM 调用都会通过 `with_structured_output()` 复用这里的 schema。
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LLMPeriodStrategyAssignment(BaseModel):
    """单个 period 的策略分配项。"""

    period_id: str
    strategy_names: list[str] = Field(default_factory=list)


class LLMStrategyPlanResponse(BaseModel):
    """LLM-A 编排器的结构化输出。"""

    period_assignments: list[LLMPeriodStrategyAssignment] = Field(default_factory=list)
    global_strategy_names: list[str] = Field(default_factory=list)


class LLMStrategyFragmentItem(BaseModel):
    """单个策略片段项。"""

    content_type: str
    content: str


class LLMStrategyFragmentResponse(BaseModel):
    """单个策略执行结果。"""

    fragments: list[LLMStrategyFragmentItem] = Field(default_factory=list)


class LLMComposedSectionItem(BaseModel):
    """单个融合段落项。"""

    content: str
    fused: bool
    source_strategy: str | None = None
    source_tag: str | None = None
    content_type: str | None = None


class LLMComposedSectionResponse(BaseModel):
    """LLM-B 润色器的结构化输出。"""

    sections: list[LLMComposedSectionItem] = Field(default_factory=list)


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
