"""字幕分段节点模块。

作用：
    提供 transcript 读取、边界候选生成、period/chunk 切分等图节点薄层。

调用场景：
    字幕分段子图在运行时会依次调用这里的节点，具体分段实现委托给子模块。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import BoundaryCandidate
from study_content_opt.io.transcript import parse_subtitles
from study_content_opt.system_a.graphs.segmentation.constants import BOUNDARY_HINT_RE
from study_content_opt.system_a.graphs.segmentation.heuristics import (
    segment_chunks_heuristic,
    segment_periods_heuristic,
)
from study_content_opt.system_a.graphs.segmentation.llm_segmentation import (
    segment_chunks_with_llm,
    segment_periods_with_llm,
)
from study_content_opt.system_a.state import GraphState


def _append_issue(state: GraphState, issue: str) -> list[str]:
    """向已有问题列表追加一条新问题。

    作用：
        统一处理状态里 `validation_issues` 的追加逻辑。

    关键输入输出：
        输入为当前图状态和待追加问题，输出为新的问题列表副本。

    调用场景：
        period/chunk 的 LLM 回退逻辑在记录错误时使用。
    """

    issues = list(state.get("validation_issues", []))
    issues.append(issue)
    return issues


def _build_fallback_issue(stage_name: str, settings: AppSettings, exc: Exception) -> str:
    """构造显眼的 fallback 问题描述。

    作用：
        把 LLM 失败和启发式回退信息整理成一条便于排查的日志文本。

    关键输入输出：
        输入为阶段名、配置和异常对象，输出为一条完整问题描述字符串。

    调用场景：
        period/chunk 的 LLM 调用失败时记录到 `validation_issues`。
    """

    return (
        "CRITICAL FALLBACK USED | "
        f"stage={stage_name} | "
        f"timeout={settings.llm_request_timeout_seconds}s | "
        "LLM segmentation failed and heuristic fallback was used | "
        f"error={exc}"
    )


def _run_with_llm_fallback(
    *,
    state: GraphState,
    settings: AppSettings,
    stage_name: str,
    result_key: str,
    count_key: str,
    unit_label: str,
    llm_fn: Callable[[], Sequence[object]],
    heuristic_fn: Callable[[], Sequence[object]],
) -> GraphState:
    """统一执行带启发式回退的 LLM 分段逻辑。

    作用：
        抽掉重复的 try/except、日志和 fallback issue 追加流程。

    关键输入输出：
        输入为阶段名、结果字段名和两套执行函数，输出为可直接合并进图状态的字典。

    调用场景：
        `segment_periods()` 与 `segment_chunks_for_period()` 会复用该 helper。
    """

    if not settings.llm_model:
        heuristic_result = heuristic_fn()
        logger.info(
            f"Segmented {unit_label} with heuristic fallback",
            **{count_key: len(heuristic_result)},
        )
        return {result_key: heuristic_result}

    try:
        llm_result = llm_fn()
        logger.info(f"Segmented {unit_label} with LLM", **{count_key: len(llm_result)})
        return {result_key: llm_result}
    except Exception as exc:
        fallback_issue = _build_fallback_issue(stage_name, settings, exc)
        logger.error("!!! {} !!!", fallback_issue)
        heuristic_result = heuristic_fn()
        return {
            result_key: heuristic_result,
            "validation_issues": _append_issue(state, fallback_issue),
        }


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
    return {
        "raw_transcript_text": transcript_path.read_text(encoding="utf-8"),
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
    logger.info("Parsed subtitle units", subtitle_count=len(subtitle_units))
    issues = list(state.get("validation_issues", []))
    if not subtitle_units:
        issues.append("No subtitle units were parsed from the transcript file.")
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
        if BOUNDARY_HINT_RE.search(current.text):
            candidates.append(
                BoundaryCandidate(
                    subtitle_id=current.subtitle_id,
                    ts=current.start_ts,
                    reason="boundary_hint",
                    score=0.6,
                )
            )
    logger.info("Proposed boundary candidates", candidate_count=len(candidates))
    return {"boundary_candidates": candidates}


def segment_periods(state: GraphState, settings: AppSettings) -> GraphState:
    """把完整字幕流切成 period。

    作用：
        根据配置选择 LLM 或启发式策略，生成教学主题级时间段。

    关键输入输出：
        输入为字幕列表和候选边界，输出为 `periods`，失败时会补充问题列表。

    调用场景：
        boundary 候选生成完成后执行。
    """

    subtitle_units = state.get("subtitle_units", [])
    candidates = state.get("boundary_candidates", [])
    if not subtitle_units:
        return {}
    return _run_with_llm_fallback(
        state=state,
        settings=settings,
        stage_name="segment_periods",
        result_key="periods",
        count_key="period_count",
        unit_label="periods",
        llm_fn=lambda: segment_periods_with_llm(subtitle_units, candidates, settings),
        heuristic_fn=lambda: segment_periods_heuristic(subtitle_units, candidates, settings),
    )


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
    for period in state.get("periods", []):
        duration = period.end_ts - period.start_ts
        if duration < 120:
            issues.append(f"{period.period_id} is shorter than 120 seconds.")
        if duration > settings.default_period_max_seconds + 120:
            issues.append(f"{period.period_id} exceeds the maximum period budget.")
    logger.info("Validated periods", issue_count=len(issues))
    return {"validation_issues": issues}


def segment_chunks_for_period(state: GraphState, settings: AppSettings) -> GraphState:
    """在每个 period 内继续切分 chunk。

    作用：
        根据配置选择 LLM 或启发式策略，在每个 period 内生成细粒度教学块。

    关键输入输出：
        输入为 `periods`、`subtitle_units` 和候选边界，输出为 `chunks`。

    调用场景：
        period 校验完成后执行。
    """

    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    periods = state.get("periods", [])
    candidates = state.get("boundary_candidates", [])
    if not periods:
        return {}
    return _run_with_llm_fallback(
        state=state,
        settings=settings,
        stage_name="segment_chunks_for_period",
        result_key="chunks",
        count_key="chunk_count",
        unit_label="chunks",
        llm_fn=lambda: segment_chunks_with_llm(periods, subtitle_lookup, candidates, settings),
        heuristic_fn=lambda: segment_chunks_heuristic(
            periods,
            subtitle_lookup,
            candidates,
            settings,
        ),
    )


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
    for chunk in state.get("chunks", []):
        duration = chunk.end_ts - chunk.start_ts
        if duration > settings.default_chunk_max_seconds + 60:
            issues.append(f"{chunk.chunk_id} exceeds the chunk duration budget.")
    logger.info("Validated chunks", issue_count=len(issues))
    return {"validation_issues": issues}
