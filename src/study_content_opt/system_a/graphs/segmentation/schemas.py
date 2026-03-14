"""字幕分段 LLM schema 模块。

作用：
    定义 segmentation 阶段和结构化输出配套的请求响应模型。

调用场景：
    `llm_segmentation.py` 调用结构化输出时，会用这里的模型约束返回字段。
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LLMPeriodItem(BaseModel):
    """LLM 产出的单个 period 规划项。

    作用：
        描述一个教学主题级时间段的字幕范围和元信息。

    关键输入输出：
        输入是 LLM 结构化输出字段，输出会被转换成内部 `Period` 对象。

    调用场景：
        `resolve_periods_from_llm()` 读取该对象并完成结果落地。
    """

    start_subtitle_id: str
    end_subtitle_id: str
    title: str
    teaching_goal: str
    topic_tags: list[str] = Field(default_factory=list)
    boundary_reason: str
    confidence: float = 0.5


class LLMPeriodResponse(BaseModel):
    """LLM 产出的 period 切分结果。

    作用：
        包装多条 `LLMPeriodItem`，作为全局 period 切分的结构化响应。

    关键输入输出：
        输出字段 `periods` 会被 `segment_periods_with_llm()` 读取。

    调用场景：
        文本模型开启 structured output 时作为响应 schema 使用。
    """

    periods: list[LLMPeriodItem] = Field(default_factory=list)


class LLMChunkItem(BaseModel):
    """LLM 产出的单个 chunk 规划项。

    作用：
        描述一个 period 内局部教学单元的字幕范围和标签。

    关键输入输出：
        输入是 LLM 结构化输出字段，输出会被转换成内部 `Chunk` 对象。

    调用场景：
        `resolve_chunks_from_llm()` 读取该对象并完成结果落地。
    """

    start_subtitle_id: str
    end_subtitle_id: str
    chunk_type: str
    micro_topic: str
    speaker_intent: str
    summary: str


class LLMChunkResponse(BaseModel):
    """LLM 产出的 chunk 切分结果。

    作用：
        包装多条 `LLMChunkItem`，作为 period 内 chunk 切分的结构化响应。

    关键输入输出：
        输出字段 `chunks` 会被 `segment_single_period_chunks_with_llm()` 读取。

    调用场景：
        文本模型开启 structured output 时作为响应 schema 使用。
    """

    chunks: list[LLMChunkItem] = Field(default_factory=list)
