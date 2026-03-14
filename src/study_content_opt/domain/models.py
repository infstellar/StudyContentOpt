"""领域对象定义模块。

作用：
    用 Pydantic 定义整条离线链路里的标准数据结构。

调用场景：
    解析层生成基础对象，图节点在中间态里传递这些对象，最终产物也基于它们输出。
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field


class SubtitleUnit(BaseModel):
    """字幕最小单元。

    作用：
        表示一条带时间戳的字幕记录，是后续分 period/chunk 的基础输入。

    调用场景：
        `parse_subtitles()` 输出该对象，图节点据此做切分和引用。
    """

    subtitle_id: str
    start_ts: float
    end_ts: float
    text: str
    raw_index: int


class BoundaryCandidate(BaseModel):
    """候选切点对象。

    作用：
        表示某个字幕位置可能是教学段落边界。

    调用场景：
        `propose_boundary_candidates()` 生成它，供后续 period/chunk 切分参考。
    """

    subtitle_id: str
    ts: float
    reason: str
    score: float = 0.5


class Period(BaseModel):
    """教学主题级时间段。

    作用：
        表示一段相对完整的教学主题，通常长度在 5~20 分钟。

    调用场景：
        `segment_periods()` 产出它，后续 chunk 切分和 PPT 对齐都以它为主骨架。
    """

    period_id: str
    start_ts: float
    end_ts: float
    title: str
    teaching_goal: str
    topic_tags: list[str] = Field(default_factory=list)
    boundary_reason: str
    confidence: float = 0.5
    subtitle_ids: list[str] = Field(default_factory=list)


class ChunkType(StrEnum):
    """讲义内容块类型枚举。

    作用：
        统一约束 chunk 的分类标签，避免在不同模块间漂移成裸字符串。

    调用场景：
        segmentation 阶段生成 chunk、后续讲义组装读取 chunk_type 时都应复用该枚举。
    """

    OVERVIEW = "overview"
    DEFINITION = "definition"
    DERIVATION_STEP = "derivation_step"
    EXAMPLE = "example"
    CORRECTION = "correction"
    QA_OR_CLARIFICATION = "qa_or_clarification"
    TRANSITION = "transition"
    SUMMARY = "summary"
    CLASSROOM_CHATTER = "classroom_chatter"
    ADMINISTRATIVE = "administrative"


class Chunk(BaseModel):
    """讲义生成级内容块。

    作用：
        把 period 进一步拆成更细的知识表达单元，便于后续讲义生成。

    调用场景：
        `segment_chunks_for_period()` 生成它，讲义 section 通常由多个 chunk 组合而成。
    """

    chunk_id: str
    period_id: str
    start_ts: float
    end_ts: float
    chunk_type: ChunkType
    micro_topic: str
    speaker_intent: str
    summary: str
    subtitle_ids: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)


class SlideUnit(BaseModel):
    """单页课件对象。

    作用：
        表示一页 PPT/PDF 的抽取结果，兼容文本层和视觉理解结果。

    调用场景：
        `extract_slides()` 和 `understand_slides()` 会逐步补全这个对象。
    """

    slide_id: str
    page_index: int
    start_ts_optional: float | None = None
    end_ts_optional: float | None = None
    source_path: Path | None = None
    extracted_text: str = ""
    ocr_text: str = ""
    vlm_summary: str = ""
    visual_entities: list[str] = Field(default_factory=list)
    formula_notes: list[str] = Field(default_factory=list)
    slide_type: str = "unknown"
    confidence: float = 0.0


class Alignment(BaseModel):
    """对齐结果对象。

    作用：
        表示一页课件和某个 period/chunk 之间的对应关系。

    调用场景：
        `align_slides_to_periods_or_chunks()` 输出它，供讲义生成和调试使用。
    """

    alignment_id: str
    slide_id: str
    target_type: str
    target_id: str
    score: float
    evidence: str


class LectureSection(BaseModel):
    """讲义章节对象。

    作用：
        表示最终 Markdown 讲义中的一个 section。

    调用场景：
        `draft_structured_lecture()` 组装 `StructuredLecture` 时会创建该对象。
    """

    section_id: str
    title: str
    summary: str
    chunk_ids: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class StructuredLecture(BaseModel):
    """基础结构化讲义对象。

    作用：
        聚合整条链路的核心结果，是当前 V1 的主要输出对象。

    调用场景：
        在图末端生成，并被持久化成 JSON 和 Markdown 两种产物。
    """

    lecture_id: str
    title: str
    periods: list[Period] = Field(default_factory=list)
    chunks: list[Chunk] = Field(default_factory=list)
    aligned_slides: list[Alignment] = Field(default_factory=list)
    sections: list[LectureSection] = Field(default_factory=list)
    source_coverage: dict[str, int | float] = Field(default_factory=dict)
    generation_metadata: dict[str, str | int | float] = Field(default_factory=dict)
