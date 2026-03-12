from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field


class SubtitleUnit(BaseModel):
    subtitle_id: str
    start_ts: float
    end_ts: float
    text: str
    raw_index: int


class BoundaryCandidate(BaseModel):
    subtitle_id: str
    ts: float
    reason: str
    score: float = 0.5


class Period(BaseModel):
    period_id: str
    start_ts: float
    end_ts: float
    title: str
    teaching_goal: str
    topic_tags: list[str] = Field(default_factory=list)
    boundary_reason: str
    confidence: float = 0.5
    subtitle_ids: list[str] = Field(default_factory=list)


class Chunk(BaseModel):
    chunk_id: str
    period_id: str
    start_ts: float
    end_ts: float
    chunk_type: str
    micro_topic: str
    speaker_intent: str
    summary: str
    subtitle_ids: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)


class SlideUnit(BaseModel):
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
    alignment_id: str
    slide_id: str
    target_type: str
    target_id: str
    score: float
    evidence: str


class LectureSection(BaseModel):
    section_id: str
    title: str
    summary: str
    chunk_ids: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class StructuredLecture(BaseModel):
    lecture_id: str
    title: str
    periods: list[Period] = Field(default_factory=list)
    chunks: list[Chunk] = Field(default_factory=list)
    aligned_slides: list[Alignment] = Field(default_factory=list)
    sections: list[LectureSection] = Field(default_factory=list)
    source_coverage: dict[str, int | float] = Field(default_factory=dict)
    generation_metadata: dict[str, str | int | float] = Field(default_factory=dict)

