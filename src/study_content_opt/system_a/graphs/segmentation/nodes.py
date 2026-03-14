"""字幕分段节点模块。

作用：
    提供 transcript 读取、边界候选生成、period/chunk 切分等节点函数。

调用场景：
    字幕分段子图在运行时会依次调用这里的节点。
"""

from __future__ import annotations

import re
from pathlib import Path

from loguru import logger
from pydantic import BaseModel, Field

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import BoundaryCandidate, Chunk, Period, SubtitleUnit
from study_content_opt.io.transcript import parse_subtitles
from study_content_opt.providers.llm import build_text_model
from study_content_opt.system_a.state import GraphState

BOUNDARY_HINT_RE = re.compile(
    r"\b(let's|another|finally|first|second|third|review|continue|turn to|method|case)\b",
    flags=re.IGNORECASE,
)

ALLOWED_CHUNK_TYPES = {
    "overview",
    "definition",
    "derivation_step",
    "example",
    "correction",
    "qa_or_clarification",
    "transition",
    "summary",
    "classroom_chatter",
    "administrative",
}

# chunk_type 在语义上分成两层：
# 第一层是“核心教学内容”，默认会被后续讲义生成重点消费；
# 第二层是“非核心课堂内容”，会在后续组装阶段被优先过滤或降权。
CORE_TEACHING_CHUNK_TYPES = {
    "overview",
    "definition",
    "derivation_step",
    "example",
    "correction",
    "qa_or_clarification",
    "summary",
}

NON_CORE_CLASSROOM_CHUNK_TYPES = {
    "transition",
    "classroom_chatter",
    "administrative",
}


class LLMPeriodItem(BaseModel):
    """LLM 产出的单个 period 规划项。"""

    start_subtitle_id: str
    end_subtitle_id: str
    title: str
    teaching_goal: str
    topic_tags: list[str] = Field(default_factory=list)
    boundary_reason: str
    confidence: float = 0.5


class LLMPeriodResponse(BaseModel):
    """LLM 产出的 period 切分结果。"""

    periods: list[LLMPeriodItem] = Field(default_factory=list)


class LLMChunkItem(BaseModel):
    """LLM 产出的单个 chunk 规划项。"""

    start_subtitle_id: str
    end_subtitle_id: str
    chunk_type: str
    micro_topic: str
    speaker_intent: str
    summary: str


class LLMChunkResponse(BaseModel):
    """LLM 产出的 chunk 切分结果。"""

    chunks: list[LLMChunkItem] = Field(default_factory=list)


def _format_seconds(seconds: float) -> str:
    """把秒数格式化成便于 LLM 阅读的时间字符串。"""

    total_milliseconds = int(seconds * 1000)
    hours = total_milliseconds // 3_600_000
    minutes = (total_milliseconds % 3_600_000) // 60_000
    secs = (total_milliseconds % 60_000) // 1000
    milliseconds = total_milliseconds % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{milliseconds:03d}"


def _render_subtitles_for_prompt(subtitle_units: list[SubtitleUnit]) -> str:
    """把字幕列表渲染成 LLM 可消费的文本块。"""

    return "\n".join(
        (
            f"{item.subtitle_id} | "
            f"{_format_seconds(item.start_ts)} -> {_format_seconds(item.end_ts)} | "
            f"{item.text}"
        )
        for item in subtitle_units
    )


def _render_candidate_hints(candidates: list[BoundaryCandidate]) -> str:
    """把候选切点整理成紧凑提示文本。"""

    if not candidates:
        return "none"
    return ", ".join(f"{item.subtitle_id}({item.reason})" for item in candidates)


def _append_issue(state: GraphState, issue: str) -> list[str]:
    """向已有问题列表追加一条新问题。"""

    issues = list(state.get("validation_issues", []))
    issues.append(issue)
    return issues


def _build_fallback_issue(stage_name: str, settings: AppSettings, exc: Exception) -> str:
    """构造显眼的 fallback 问题描述。"""

    return (
        "CRITICAL FALLBACK USED | "
        f"stage={stage_name} | "
        f"timeout={settings.llm_request_timeout_seconds}s | "
        "LLM segmentation failed and heuristic fallback was used | "
        f"error={exc}"
    )


def load_transcript(state: GraphState, _: AppSettings) -> GraphState:
    """读取原始字幕文件。"""

    transcript_path = Path(state["transcript_path"])
    logger.info("Loading transcript", transcript_path=str(transcript_path))
    return {
        "raw_transcript_text": transcript_path.read_text(encoding="utf-8"),
        "validation_issues": [],
    }


def normalize_subtitles(state: GraphState, _: AppSettings) -> GraphState:
    """把字幕文件标准化成 `SubtitleUnit` 列表。"""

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
    """基于启发式规则生成候选切点。"""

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


def _build_period(
    period_index: int,
    subtitle_slice: list[SubtitleUnit],
    boundary_reason: str,
) -> Period:
    """根据一段字幕切片构造 `Period` 对象。"""

    start_ts = subtitle_slice[0].start_ts
    end_ts = subtitle_slice[-1].end_ts
    title = subtitle_slice[0].text[:80] or f"Period {period_index}"
    return Period(
        period_id=f"period_{period_index:03d}",
        start_ts=start_ts,
        end_ts=end_ts,
        title=title,
        teaching_goal="Placeholder teaching goal.",
        boundary_reason=boundary_reason,
        confidence=0.4,
        subtitle_ids=[item.subtitle_id for item in subtitle_slice],
    )


def _segment_periods_heuristic(
    subtitle_units: list[SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Period]:
    """使用启发式策略切分 period。"""

    candidate_ids = {candidate.subtitle_id for candidate in candidates}
    periods: list[Period] = []
    start_index = 0
    for index in range(1, len(subtitle_units)):
        current_duration = subtitle_units[index].end_ts - subtitle_units[start_index].start_ts
        should_cut = False
        boundary_reason = "max_duration"
        if (
            current_duration >= settings.default_period_min_seconds
            and subtitle_units[index].subtitle_id in candidate_ids
        ):
            should_cut = True
            boundary_reason = "candidate_boundary"
        elif current_duration >= settings.default_period_target_seconds:
            should_cut = True
        elif current_duration >= settings.default_period_max_seconds:
            should_cut = True
        if should_cut:
            periods.append(
                _build_period(
                    period_index=len(periods) + 1,
                    subtitle_slice=subtitle_units[start_index:index],
                    boundary_reason=boundary_reason,
                )
            )
            start_index = index
    if start_index < len(subtitle_units):
        periods.append(
            _build_period(
                period_index=len(periods) + 1,
                subtitle_slice=subtitle_units[start_index:],
                boundary_reason="final_span",
            )
        )
    return periods


def _resolve_periods_from_llm(
    period_items: list[LLMPeriodItem],
    subtitle_units: list[SubtitleUnit],
) -> list[Period]:
    """把 LLM 返回的 period 规划项转成内部 `Period` 对象。"""

    if not period_items:
        raise ValueError("LLM period response is empty.")

    subtitle_index = {item.subtitle_id: index for index, item in enumerate(subtitle_units)}
    periods: list[Period] = []
    expected_start_index = 0

    for period_index, item in enumerate(period_items, start=1):
        if (
            item.start_subtitle_id not in subtitle_index
            or item.end_subtitle_id not in subtitle_index
        ):
            raise ValueError("LLM returned unknown subtitle ids for period segmentation.")
        start_index = subtitle_index[item.start_subtitle_id]
        end_index = subtitle_index[item.end_subtitle_id]
        if start_index != expected_start_index:
            raise ValueError("LLM period segmentation is not contiguous from the expected start.")
        if end_index < start_index:
            raise ValueError("LLM period segmentation produced an invalid range.")
        subtitle_slice = subtitle_units[start_index : end_index + 1]
        periods.append(
            Period(
                period_id=f"period_{period_index:03d}",
                start_ts=subtitle_slice[0].start_ts,
                end_ts=subtitle_slice[-1].end_ts,
                title=item.title.strip() or f"Period {period_index}",
                teaching_goal=item.teaching_goal.strip() or "LLM generated teaching goal.",
                topic_tags=item.topic_tags,
                boundary_reason=item.boundary_reason.strip() or "llm_segmentation",
                confidence=max(0.0, min(1.0, item.confidence)),
                subtitle_ids=[subtitle.subtitle_id for subtitle in subtitle_slice],
            )
        )
        expected_start_index = end_index + 1

    if expected_start_index != len(subtitle_units):
        raise ValueError("LLM period segmentation did not cover all subtitles.")

    return periods


def _segment_periods_with_llm(
    subtitle_units: list[SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Period]:
    """使用真实 LLM 完成全局 period 切分。"""

    model = build_text_model(settings).with_structured_output(LLMPeriodResponse)
    prompt = f"""
你是教学内容分段助手。你的任务是把一整段课堂字幕切成多个 period。

目标：
1. 每个 period 表示一个相对完整的教学主题。
2. 优先让 period 时长落在 5 到 20 分钟之间。你也可以自主决定。
3. 必须按字幕原顺序完整覆盖全部字幕，不能重叠，不能跳过。
4. 只能使用给定的 subtitle_id 作为边界。
5. 候选切点只是提示，不是硬约束。

输出要求：
1. 返回的 periods 必须从第一条字幕开始，到最后一条字幕结束。
2. 每个 period 都要有 title、teaching_goal、boundary_reason、confidence。
3. title 用中文，尽量简洁。
4. 如果遇到过短转场，可以并入前后主题，而不是强行单独成段。

候选切点：
{_render_candidate_hints(candidates)}

字幕：
{_render_subtitles_for_prompt(subtitle_units)}
""".strip()
    result = model.invoke(prompt)
    return _resolve_periods_from_llm(result.periods, subtitle_units)


def segment_periods(state: GraphState, settings: AppSettings) -> GraphState:
    """把完整字幕流切成 period。"""

    subtitle_units = state.get("subtitle_units", [])
    candidates = state.get("boundary_candidates", [])
    if not subtitle_units:
        return {}
    if not settings.llm_model:
        periods = _segment_periods_heuristic(subtitle_units, candidates, settings)
        logger.info(
            "Segmented periods with heuristic fallback",
            period_count=len(periods),
        )
        return {"periods": periods}

    try:
        periods = _segment_periods_with_llm(subtitle_units, candidates, settings)
        logger.info("Segmented periods with LLM", period_count=len(periods))
        return {"periods": periods}
    except Exception as exc:
        fallback_issue = _build_fallback_issue("segment_periods", settings, exc)
        logger.error("!!! {} !!!", fallback_issue)
        periods = _segment_periods_heuristic(subtitle_units, candidates, settings)
        return {
            "periods": periods,
            "validation_issues": _append_issue(state, fallback_issue),
        }


def validate_periods(state: GraphState, settings: AppSettings) -> GraphState:
    """检查 period 切分结果。"""

    issues = list(state.get("validation_issues", []))
    for period in state.get("periods", []):
        duration = period.end_ts - period.start_ts
        if duration < 120:
            issues.append(f"{period.period_id} is shorter than 120 seconds.")
        if duration > settings.default_period_max_seconds + 120:
            issues.append(f"{period.period_id} exceeds the maximum period budget.")
    logger.info("Validated periods", issue_count=len(issues))
    return {"validation_issues": issues}


def dispatch_periods(state: GraphState, _: AppSettings) -> GraphState:
    """预留的 period 派发节点。"""

    return {}


def _detect_chunk_type(text: str) -> str:
    """基于关键词推断 chunk 类型。"""

    lowered = text.lower()
    if any(
        keyword in lowered
        for keyword in (
            "homework",
            "assignment",
            "exam",
            "midterm",
            "final",
            "quiz",
            "deadline",
            "due",
            "office hour",
            "attendance",
            "grading",
            "grade",
            "submit",
            "next class",
            "announcement",
        )
    ):
        return "administrative"
    if any(
        keyword in lowered
        for keyword in (
            "good morning",
            "how are you",
            "thank you",
            "thanks",
            "by the way",
            "joke",
            "laugh",
            "funny",
        )
    ):
        return "classroom_chatter"
    if "mistake" in lowered or "correct" in lowered or "sorry" in lowered:
        return "correction"
    if "example" in lowered:
        return "example"
    if "review" in lowered or "recall" in lowered:
        return "overview"
    if "define" in lowered or "definition" in lowered:
        return "definition"
    if "so" in lowered or "therefore" in lowered or "suppose" in lowered:
        return "derivation_step"
    if "let's turn to" in lowered or "continue" in lowered:
        return "transition"
    return "summary"


def _normalize_chunk_type(value: str, fallback_text: str) -> str:
    """把 LLM 返回的 chunk 类型归一化到允许集合中。"""

    normalized = value.strip().lower()
    if normalized in ALLOWED_CHUNK_TYPES:
        return normalized
    return _detect_chunk_type(fallback_text)


def _segment_chunks_heuristic(
    periods: list[Period],
    subtitle_lookup: dict[str, SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Chunk]:
    """使用启发式策略切分 chunk。"""

    boundary_ids = {candidate.subtitle_id for candidate in candidates}
    chunks: list[Chunk] = []
    for period in periods:
        period_subtitles = [subtitle_lookup[item_id] for item_id in period.subtitle_ids]
        start_index = 0
        for index in range(1, len(period_subtitles)):
            current_duration = (
                period_subtitles[index].end_ts - period_subtitles[start_index].start_ts
            )
            current_subtitle = period_subtitles[index]
            if (
                current_duration >= settings.default_chunk_target_seconds
                and current_subtitle.subtitle_id in boundary_ids
            ) or current_duration >= settings.default_chunk_max_seconds:
                chunk_slice = period_subtitles[start_index:index]
                if chunk_slice:
                    seed_text = chunk_slice[0].text
                    chunks.append(
                        Chunk(
                            chunk_id=f"chunk_{len(chunks) + 1:04d}",
                            period_id=period.period_id,
                            start_ts=chunk_slice[0].start_ts,
                            end_ts=chunk_slice[-1].end_ts,
                            chunk_type=_detect_chunk_type(seed_text),
                            micro_topic=seed_text[:80],
                            speaker_intent="heuristic_placeholder",
                            summary=seed_text[:160],
                            subtitle_ids=[item.subtitle_id for item in chunk_slice],
                        )
                    )
                start_index = index
        tail_slice = period_subtitles[start_index:]
        if tail_slice:
            seed_text = tail_slice[0].text
            chunks.append(
                Chunk(
                    chunk_id=f"chunk_{len(chunks) + 1:04d}",
                    period_id=period.period_id,
                    start_ts=tail_slice[0].start_ts,
                    end_ts=tail_slice[-1].end_ts,
                    chunk_type=_detect_chunk_type(seed_text),
                    micro_topic=seed_text[:80],
                    speaker_intent="heuristic_placeholder",
                    summary=seed_text[:160],
                    subtitle_ids=[item.subtitle_id for item in tail_slice],
                )
            )
    return chunks


def _resolve_chunks_from_llm(
    chunk_items: list[LLMChunkItem],
    period: Period,
    period_subtitles: list[SubtitleUnit],
    chunk_offset: int,
) -> list[Chunk]:
    """把 LLM 返回的 chunk 规划项转成内部 `Chunk` 对象。"""

    if not chunk_items:
        raise ValueError(f"LLM chunk response is empty for {period.period_id}.")

    subtitle_index = {item.subtitle_id: index for index, item in enumerate(period_subtitles)}
    chunks: list[Chunk] = []
    expected_start_index = 0

    for item in chunk_items:
        if (
            item.start_subtitle_id not in subtitle_index
            or item.end_subtitle_id not in subtitle_index
        ):
            raise ValueError("LLM returned unknown subtitle ids for chunk segmentation.")
        start_index = subtitle_index[item.start_subtitle_id]
        end_index = subtitle_index[item.end_subtitle_id]
        if start_index != expected_start_index:
            raise ValueError("LLM chunk segmentation is not contiguous from the expected start.")
        if end_index < start_index:
            raise ValueError("LLM chunk segmentation produced an invalid range.")
        subtitle_slice = period_subtitles[start_index : end_index + 1]
        seed_text = subtitle_slice[0].text
        chunks.append(
            Chunk(
                chunk_id=f"chunk_{chunk_offset + len(chunks) + 1:04d}",
                period_id=period.period_id,
                start_ts=subtitle_slice[0].start_ts,
                end_ts=subtitle_slice[-1].end_ts,
                chunk_type=_normalize_chunk_type(item.chunk_type, seed_text),
                micro_topic=item.micro_topic.strip() or seed_text[:80],
                speaker_intent=item.speaker_intent.strip() or "llm_generated",
                summary=item.summary.strip() or seed_text[:160],
                subtitle_ids=[subtitle.subtitle_id for subtitle in subtitle_slice],
            )
        )
        expected_start_index = end_index + 1

    if expected_start_index != len(period_subtitles):
        raise ValueError(
            f"LLM chunk segmentation did not cover all subtitles in {period.period_id}."
        )

    return chunks


def _segment_single_period_chunks_with_llm(
    period: Period,
    period_subtitles: list[SubtitleUnit],
    period_candidates: list[BoundaryCandidate],
    settings: AppSettings,
    chunk_offset: int,
) -> list[Chunk]:
    """使用真实 LLM 完成单个 period 的 chunk 切分。"""

    model = build_text_model(settings).with_structured_output(LLMChunkResponse)
    core_chunk_types = ", ".join(sorted(CORE_TEACHING_CHUNK_TYPES))
    non_core_chunk_types = ", ".join(sorted(NON_CORE_CLASSROOM_CHUNK_TYPES))
    allowed_chunk_types = ", ".join(sorted(ALLOWED_CHUNK_TYPES))
    prompt = f"""
你是教学内容切块助手。你的任务是把一个 period 内的字幕继续切成多个 chunk。

目标：
1. 每个 chunk 只表达一个局部教学意图。
2. chunk 应适合后续讲义生成，通常控制在 30 秒到 3 分钟左右。
3. 必须按字幕原顺序完整覆盖全部字幕，不能重叠，不能跳过。
4. 只能使用给定的 subtitle_id 作为边界。

chunk_type 的语义分两层：
1. 核心教学内容：
{core_chunk_types}
2. 非核心课堂内容：
{non_core_chunk_types}

分类原则：
1. 如果内容直接服务于知识讲解、推导、例子、纠错或概念澄清，优先标成核心教学内容。
2. 如果内容主要是课堂闲话、寒暄、玩笑、与知识主线弱相关的互动，标成 classroom_chatter。
3. 如果内容主要是作业、考试、出勤、DDL、下次上课安排等教学行政事务，标成 administrative。
4. transition 只用于简短转场，不要把大量非教学内容都塞进 transition。

可选 chunk_type：
{allowed_chunk_types}

输出要求：
1. 从当前 period 的第一条字幕开始，到最后一条字幕结束。
2. 每个 chunk 都要给出 chunk_type、micro_topic、speaker_intent、summary。
3. micro_topic 和 summary 用中文，尽量简洁。
4. 如果一个片段明显不适合进入讲义正文，也要正常切块，但要用非核心课堂内容类型标出来。

当前 period：
- period_id: {period.period_id}
- title: {period.title}
- teaching_goal: {period.teaching_goal}
- boundary_hints: {_render_candidate_hints(period_candidates)}

字幕：
{_render_subtitles_for_prompt(period_subtitles)}
""".strip()
    result = model.invoke(prompt)
    return _resolve_chunks_from_llm(result.chunks, period, period_subtitles, chunk_offset)


def _segment_chunks_with_llm(
    periods: list[Period],
    subtitle_lookup: dict[str, SubtitleUnit],
    candidates: list[BoundaryCandidate],
    settings: AppSettings,
) -> list[Chunk]:
    """使用真实 LLM 完成所有 period 的 chunk 切分。"""

    candidate_lookup = {candidate.subtitle_id: candidate for candidate in candidates}
    all_chunks: list[Chunk] = []
    for period in periods:
        period_subtitles = [subtitle_lookup[item_id] for item_id in period.subtitle_ids]
        period_candidates = [
            candidate_lookup[item.subtitle_id]
            for item in period_subtitles
            if item.subtitle_id in candidate_lookup
        ]
        all_chunks.extend(
            _segment_single_period_chunks_with_llm(
                period=period,
                period_subtitles=period_subtitles,
                period_candidates=period_candidates,
                settings=settings,
                chunk_offset=len(all_chunks),
            )
        )
    return all_chunks


def segment_chunks_for_period(state: GraphState, settings: AppSettings) -> GraphState:
    """在每个 period 内继续切分 chunk。"""

    subtitle_lookup = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    periods = state.get("periods", [])
    candidates = state.get("boundary_candidates", [])
    if not periods:
        return {}
    if not settings.llm_model:
        chunks = _segment_chunks_heuristic(periods, subtitle_lookup, candidates, settings)
        logger.info("Segmented chunks with heuristic fallback", chunk_count=len(chunks))
        return {"chunks": chunks}

    try:
        chunks = _segment_chunks_with_llm(periods, subtitle_lookup, candidates, settings)
        logger.info("Segmented chunks with LLM", chunk_count=len(chunks))
        return {"chunks": chunks}
    except Exception as exc:
        fallback_issue = _build_fallback_issue("segment_chunks_for_period", settings, exc)
        logger.error("!!! {} !!!", fallback_issue)
        chunks = _segment_chunks_heuristic(periods, subtitle_lookup, candidates, settings)
        return {
            "chunks": chunks,
            "validation_issues": _append_issue(state, fallback_issue),
        }


def validate_chunks(state: GraphState, settings: AppSettings) -> GraphState:
    """检查 chunk 切分结果。"""

    issues = list(state.get("validation_issues", []))
    for chunk in state.get("chunks", []):
        duration = chunk.end_ts - chunk.start_ts
        if duration > settings.default_chunk_max_seconds + 60:
            issues.append(f"{chunk.chunk_id} exceeds the chunk duration budget.")
    logger.info("Validated chunks", issue_count=len(issues))
    return {"validation_issues": issues}
