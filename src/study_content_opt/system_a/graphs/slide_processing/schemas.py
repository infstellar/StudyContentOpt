"""课件处理阶段结构化输出 schema 模块。

作用：
    定义 slide 理解和 slide→period 对齐所需的 VLM 结构化输出契约。

调用场景：
    slide_processing 阶段的多模态调用会通过 `with_structured_output()` 复用这里的 schema。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from study_content_opt.domain.models import SlideVisualContentType


class SlideUnderstandingResult(BaseModel):
    """单页 slide 理解结果。"""

    vlm_summary: str = ""
    visual_entities: list[str] = Field(default_factory=list)
    formula_notes: list[str] = Field(default_factory=list)
    slide_type: str = "other"
    visual_content_type: SlideVisualContentType = SlideVisualContentType.UNKNOWN
    confidence: float = 0.0


class SlideAlignmentItem(BaseModel):
    """单个 slide 对齐项。"""

    period_id: str
    score: float
    evidence: str


class SlideAlignmentResult(BaseModel):
    """单页 slide 的归属判断结果。"""

    alignments: list[SlideAlignmentItem] = Field(default_factory=list)
