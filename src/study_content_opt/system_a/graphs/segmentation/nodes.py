"""字幕分段节点模块。

作用：
    提供 transcript 读取、边界候选生成、period/chunk 切分等图节点薄层。

调用场景：
    字幕分段子图在运行时会依次调用这里的节点，具体分段实现委托给子模块。
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import BoundaryCandidate
from study_content_opt.io.transcript import parse_subtitles
from study_content_opt.system_a.graphs.segmentation.constants import BOUNDARY_HINT_RE
from study_content_opt.system_a.graphs.segmentation.llm_segmentation import (
    segment_chunks_with_llm,
    segment_periods_with_llm,
)
from study_content_opt.system_a.state import GraphState


def load_transcript(state: GraphState, _: AppSettings) -> GraphState:
    """读取原始字幕文件。

    作用：
        将 transcript 原文读入状态，供后续节点复用。

    关键输入输出：
        输入依赖 `transcript_path`，输出 `raw_transcript_text` 与空问题列表。

    调用场景：
        segmentation 子图的起始节点。
    """

    transcript_path = Path(state["transcript_path"])
    logger.info("Loading transcript", transcript_path=str(transcript_path))
    raw_text = transcript_path.read_text(encoding="utf-8")
    logger.info(
        "Loaded transcript text",
        transcript_path=str(transcript_path),
        char_count=len(raw_text),
        line_count=len(raw_text.splitlines()),
    )
    return {
        "raw_transcript_text": raw_text,
        "validation_issues": [],
    }


def normalize_subtitles(state: GraphState, _: AppSettings) -> GraphState:
    """把字幕文件标准化成 `SubtitleUnit` 列表。

    作用：
        解析 transcript 文件并生成后续分段可直接消费的字幕对象。

    关键输入输出：
        输入依赖 `transcript_path`，输出 `subtitle_units` 和可能的解析问题。

    调用场景：
        `load_transcript()` 之后紧接着执行。
    """

    transcript_path = Path(state["transcript_path"])
    subtitle_units = parse_subtitles(transcript_path)
    duration_seconds = (
        subtitle_units[-1].end_ts - subtitle_units[0].start_ts if subtitle_units else 0.0
    )
    logger.info(
        "Parsed subtitle units",
        subtitle_count=len(subtitle_units),
        duration_seconds=duration_seconds,
        first_subtitle_id=subtitle_units[0].subtitle_id if subtitle_units else None,
        last_subtitle_id=subtitle_units[-1].subtitle_id if subtitle_units else None,
    )
    issues = list(state.get("validation_issues", []))
    if not subtitle_units:
        issues.append("No subtitle units were parsed from the transcript file.")
        logger.warning(
            "Transcript parsing produced no subtitle units",
            transcript_path=str(transcript_path),
        )
    return {
        "subtitle_units": subtitle_units,
        "validation_issues": issues,
    }


def propose_boundary_candidates(state: GraphState, _: AppSettings) -> GraphState:
    """基于启发式规则生成候选切点。

    作用：
        结合长停顿和文本边界提示，为后续 period/chunk 切分提供软约束。

    关键输入输出：
        输入为 `subtitle_units`，输出为 `boundary_candidates`。

    调用场景：
        在真正执行 period 切分前先生成候选边界。
    """

    subtitle_units = state.get("subtitle_units", [])
    candidates: list[BoundaryCandidate] = []
    reason_counts = {"long_pause": 0, "boundary_hint": 0}
    for previous, current in zip(subtitle_units, subtitle_units[1:], strict=False):
        gap = current.start_ts - previous.end_ts
        if gap >= 20:
            candidates.append(
                BoundaryCandidate(
                    subtitle_id=current.subtitle_id,
                    ts=current.start_ts,
                    reason="long_pause",
                    score=0.8,
                )
            )
            reason_counts["long_pause"] += 1
        if BOUNDARY_HINT_RE.search(current.text):
            candidates.append(
                BoundaryCandidate(
                    subtitle_id=current.subtitle_id,
                    ts=current.start_ts,
                    reason="boundary_hint",
                    score=0.6,
                )
            )
            reason_counts["boundary_hint"] += 1
    logger.info(
        "Proposed boundary candidates",
        candidate_count=len(candidates),
        long_pause_count=reason_counts["long_pause"],
        boundary_hint_count=reason_counts["boundary_hint"],
    )
    return {"boundary_candidates": candidates}


def segment_periods(state: GraphState, settings: AppSettings) -> GraphState:
    """把完整字幕流切成 period。

    作用：
        调用真实 LLM 生成教学主题级时间段。

    关键输入输出：
        输入为字幕列表和候选边界，输出为 `periods`。

    调用场景：
        boundary 候选生成完成后执行。
    """

    subtitle_units = state.get("subtitle_units", [])
    candidates = state.get("boundary_candidates", [])
    if not subtitle_units:
        logger.warning("Skipping period segmentation because subtitle list is empty")
        return {}
    logger.info(
        "Starting period segmentation",
        subtitle_count=len(subtitle_units),
        candidate_count=len(candidates),
        duration_seconds=subtitle_units[-1].end_ts - subtitle_units[0].start_ts,
    )
    periods = segment_periods_with_llm(subtitle_units, candidates, settings)
    logger.info(
        "Segmented periods with LLM",
        period_count=len(periods),
        first_period_id=periods[0].period_id if periods else None,
        last_period_id=periods[-1].period_id if periods else None,
    )
    return {"periods": periods}


def validate_periods(state: GraphState, settings: AppSettings) -> GraphState:
    """检查 period 切分结果。

    作用：
        对 period 时长做基础约束校验，尽早暴露过短或过长的切分结果。

    关键输入输出：
        输入为 `periods` 和配置，输出为更新后的问题列表。

    调用场景：
        `segment_periods()` 之后执行。
    """

    issues = list(state.get("validation_issues", []))
    issue_count_before = len(issues)
    period_durations: list[float] = []
    for period in state.get("periods", []):
        duration = period.end_ts - period.start_ts
        period_durations.append(duration)
        if duration < 120:
            issues.append(f"{period.period_id} is shorter than 120 seconds.")
        if duration > settings.default_period_max_seconds + 120:
            issues.append(f"{period.period_id} exceeds the maximum period budget.")
    logger.info(
        "Validated periods",
        period_count=len(state.get("periods", [])),
        new_issue_count=len(issues) - issue_count_before,
        total_issue_count=len(issues),
        min_duration_seconds=min(period_durations) if period_durations else None,
        max_duration_seconds=max(period_durations) if period_durations else None,
    )
    return {"validation_issues": issues}


def segment_chunks_for_period(state: GraphState, settings: AppSettings) -> GraphState:
    """在每个 period 内继续切分 chunk。

    作用：
        调用真实 LLM 在每个 period 内生成细粒度教学块。

    关键输入输出：
        输入为 `periods`、`subtitle_units` 和候选边界，输出为 `chunks`。

    调用场景：
        period 校验完成后执行。
    """

    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    periods = state.get("periods", [])
    candidates = state.get("boundary_candidates", [])
    if not periods:
        logger.warning("Skipping chunk segmentation because period list is empty")
        return {}
    logger.info(
        "Starting chunk segmentation",
        period_count=len(periods),
        subtitle_lookup_size=len(subtitle_lookup),
        candidate_count=len(candidates),
    )
    chunks = segment_chunks_with_llm(periods, subtitle_lookup, candidates, settings)
    logger.info(
        "Segmented chunks with LLM",
        chunk_count=len(chunks),
        first_chunk_id=chunks[0].chunk_id if chunks else None,
        last_chunk_id=chunks[-1].chunk_id if chunks else None,
    )
    return {"chunks": chunks}


def validate_chunks(state: GraphState, settings: AppSettings) -> GraphState:
    """检查 chunk 切分结果。

    作用：
        对 chunk 时长做基础约束校验，及时发现异常切块结果。

    关键输入输出：
        输入为 `chunks` 和配置，输出为更新后的问题列表。

    调用场景：
        `segment_chunks_for_period()` 之后执行。
    """

    issues = list(state.get("validation_issues", []))
    issue_count_before = len(issues)
    chunk_durations: list[float] = []
    for chunk in state.get("chunks", []):
        duration = chunk.end_ts - chunk.start_ts
        chunk_durations.append(duration)
        if duration > settings.default_chunk_max_seconds + 60:
            issues.append(f"{chunk.chunk_id} exceeds the chunk duration budget.")
    logger.info(
        "Validated chunks",
        chunk_count=len(state.get("chunks", [])),
        new_issue_count=len(issues) - issue_count_before,
        total_issue_count=len(issues),
        min_duration_seconds=min(chunk_durations) if chunk_durations else None,
        max_duration_seconds=max(chunk_durations) if chunk_durations else None,
    )
    return {"validation_issues": issues}
