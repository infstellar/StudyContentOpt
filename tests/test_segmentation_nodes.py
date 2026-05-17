"""segmentation 拆分后的核心行为测试。

作用：
    验证启发式分类修复和 LLM 结果解析约束在模块拆分后仍然成立。

调用场景：
    作为 segmentation 重构的回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

import pytest

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Chunk, ChunkType, Period, SubtitleUnit
from study_content_opt.prompts.structured_output_examples import (
    STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER,
)
from study_content_opt.system_a.graphs.segmentation.heuristics import (
    detect_chunk_type,
    normalize_chunk_type,
)
from study_content_opt.system_a.graphs.segmentation.llm_segmentation import (
    resolve_chunks_from_llm,
    resolve_periods_from_llm,
    segment_periods_with_llm,
    segment_single_period_chunks_with_llm,
)
from study_content_opt.system_a.graphs.segmentation.prompts import (
    build_chunk_segmentation_prompt,
    build_period_segmentation_prompt,
)
from study_content_opt.system_a.graphs.segmentation.schemas import (
    LLMChunkItem,
    LLMChunkResponse,
    LLMPeriodItem,
    LLMPeriodResponse,
)


def _build_subtitles() -> list[SubtitleUnit]:
    """构造一组连续字幕样本。

    作用：
        为 segmentation 单测提供稳定、可复用的字幕输入。

    关键输入输出：
        无输入，输出四条按顺序排列的 `SubtitleUnit`。

    调用场景：
        period/chunk 解析相关测试都会复用。
    """

    return [
        SubtitleUnit(
            subtitle_id="sub_0001",
            start_ts=0.0,
            end_ts=10.0,
            text="We review the problem setting.",
            raw_index=0,
        ),
        SubtitleUnit(
            subtitle_id="sub_0002",
            start_ts=10.0,
            end_ts=20.0,
            text="Here is an example for the first concept.",
            raw_index=1,
        ),
        SubtitleUnit(
            subtitle_id="sub_0003",
            start_ts=20.0,
            end_ts=30.0,
            text="Therefore we can derive the next result.",
            raw_index=2,
        ),
        SubtitleUnit(
            subtitle_id="sub_0004",
            start_ts=30.0,
            end_ts=40.0,
            text="Finally we summarize the conclusion.",
            raw_index=3,
        ),
    ]


def _build_period(period_id: str = "period_001") -> Period:
    """构造一个覆盖全部样本字幕的 period。

    作用：
        为 chunk 解析测试提供最小可用的 period 上下文。

    关键输入输出：
        输入为可选的 period_id，输出为引用全部样本字幕的 `Period`。

    调用场景：
        `resolve_chunks_from_llm()` 相关测试复用。
    """

    return Period(
        period_id=period_id,
        start_ts=0.0,
        end_ts=40.0,
        title="测试主题",
        teaching_goal="测试 chunk 解析",
        boundary_reason="test",
        confidence=0.9,
        subtitle_ids=[subtitle.subtitle_id for subtitle in _build_subtitles()],
    )


@pytest.mark.parametrize(
    "text",
    [
        "We also discuss the background.",
        "Some context first.",
        "One person asks a question.",
        "Finally we summarize the conclusion.",
    ],
)
def test_detect_chunk_type_does_not_misclassify_so_substrings(text: str) -> None:
    """带有 `so` 子串的普通文本不应被误判成推导步骤。"""

    assert detect_chunk_type(text) is not ChunkType.DERIVATION_STEP


@pytest.mark.parametrize(
    "text",
    ["Therefore we conclude the proof.", "Suppose x is positive."],
)
def test_detect_chunk_type_keeps_derivation_signals(text: str) -> None:
    """真正的推导提示词仍应被识别为推导步骤。"""

    assert detect_chunk_type(text) is ChunkType.DERIVATION_STEP


def test_normalize_chunk_type_preserves_allowed_value() -> None:
    """合法的 chunk_type 应被原样保留。"""

    assert normalize_chunk_type("example", "rule_based_text") is ChunkType.EXAMPLE


def test_normalize_chunk_type_uses_rule_based_classification_for_invalid_value() -> None:
    """非法的 chunk_type 应回退到规则分类。"""

    assert normalize_chunk_type("unsupported_type", "Here is an example.") is ChunkType.EXAMPLE


def test_chunk_type_serializes_as_plain_string_in_json_mode() -> None:
    """内部枚举类型在 JSON 导出时仍应保持字符串兼容。"""

    chunk = Chunk(
        chunk_id="chunk_0001",
        period_id="period_001",
        start_ts=0.0,
        end_ts=10.0,
        chunk_type=ChunkType.EXAMPLE,
        micro_topic="例子",
        speaker_intent="test",
        summary="测试枚举序列化。",
    )

    assert chunk.model_dump(mode="json")["chunk_type"] == "example"


def test_period_segmentation_prompt_includes_structured_output_example() -> None:
    """period segmentation prompt 应展示 periods 顶层字段和关键边界字段。"""

    prompt = build_period_segmentation_prompt(_build_subtitles(), [])

    assert '"periods"' in prompt
    assert '"start_subtitle_id"' in prompt
    assert '"end_subtitle_id"' in prompt
    assert '"title"' in prompt
    assert '"teaching_goal"' in prompt
    assert '"boundary_reason"' in prompt
    assert '"confidence"' in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_chunk_segmentation_prompt_includes_structured_output_example() -> None:
    """chunk segmentation prompt 应展示 chunks 顶层字段和局部摘要字段。"""

    prompt = build_chunk_segmentation_prompt(_build_period(), _build_subtitles(), [])

    assert '"chunks"' in prompt
    assert '"start_subtitle_id"' in prompt
    assert '"end_subtitle_id"' in prompt
    assert '"chunk_type"' in prompt
    assert '"micro_topic"' in prompt
    assert '"speaker_intent"' in prompt
    assert '"summary"' in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_resolve_periods_from_llm_accepts_contiguous_ranges() -> None:
    """连续覆盖全部字幕的 period 规划应能成功落地。"""

    subtitles = _build_subtitles()
    periods = resolve_periods_from_llm(
        [
            LLMPeriodItem(
                start_subtitle_id="sub_0001",
                end_subtitle_id="sub_0002",
                title="第一段",
                teaching_goal="介绍背景",
                topic_tags=["intro"],
                boundary_reason="candidate_boundary",
                confidence=0.8,
            ),
            LLMPeriodItem(
                start_subtitle_id="sub_0003",
                end_subtitle_id="sub_0004",
                title="第二段",
                teaching_goal="完成推导",
                topic_tags=["derivation"],
                boundary_reason="llm_segmentation",
                confidence=0.9,
            ),
        ],
        subtitles,
    )

    assert [period.period_id for period in periods] == ["period_001", "period_002"]
    assert periods[0].subtitle_ids == ["sub_0001", "sub_0002"]
    assert periods[1].subtitle_ids == ["sub_0003", "sub_0004"]


@pytest.mark.parametrize(
    ("period_items", "error_message"),
    [
        (
            [
                LLMPeriodItem(
                    start_subtitle_id="sub_0002",
                    end_subtitle_id="sub_0003",
                    title="非法起点",
                    teaching_goal="test",
                    boundary_reason="test",
                    confidence=0.5,
                )
            ],
            "not contiguous",
        ),
        (
            [
                LLMPeriodItem(
                    start_subtitle_id="sub_0002",
                    end_subtitle_id="sub_0001",
                    title="范围倒置",
                    teaching_goal="test",
                    boundary_reason="test",
                    confidence=0.5,
                )
            ],
            "invalid range",
        ),
        (
            [
                LLMPeriodItem(
                    start_subtitle_id="sub_0001",
                    end_subtitle_id="sub_0003",
                    title="未覆盖最后字幕",
                    teaching_goal="test",
                    boundary_reason="test",
                    confidence=0.5,
                )
            ],
            "did not cover all subtitles",
        ),
    ],
)
def test_resolve_periods_from_llm_rejects_invalid_ranges(
    period_items: list[LLMPeriodItem],
    error_message: str,
) -> None:
    """不连续或不完整的 period 规划应被拒绝。"""

    with pytest.raises(ValueError, match=error_message):
        resolve_periods_from_llm(period_items, _build_subtitles())


def test_resolve_chunks_from_llm_accepts_contiguous_ranges() -> None:
    """连续覆盖一个 period 的 chunk 规划应能成功落地。"""

    subtitles = _build_subtitles()
    period = _build_period()
    chunks = resolve_chunks_from_llm(
        [
            LLMChunkItem(
                start_subtitle_id="sub_0001",
                end_subtitle_id="sub_0002",
                chunk_type="overview",
                micro_topic="背景介绍",
                speaker_intent="introduce",
                summary="介绍问题背景和例子。",
            ),
            LLMChunkItem(
                start_subtitle_id="sub_0003",
                end_subtitle_id="sub_0004",
                chunk_type="summary",
                micro_topic="推导与总结",
                speaker_intent="wrap_up",
                summary="完成推导并总结结论。",
            ),
        ],
        period,
        subtitles,
        chunk_offset=0,
    )

    assert [chunk.chunk_id for chunk in chunks] == ["chunk_0001", "chunk_0002"]
    assert chunks[0].chunk_type is ChunkType.OVERVIEW
    assert chunks[1].chunk_type is ChunkType.SUMMARY
    assert chunks[0].subtitle_ids == ["sub_0001", "sub_0002"]
    assert chunks[1].subtitle_ids == ["sub_0003", "sub_0004"]


@pytest.mark.parametrize(
    ("chunk_items", "error_message"),
    [
        (
            [
                LLMChunkItem(
                    start_subtitle_id="sub_0002",
                    end_subtitle_id="sub_0003",
                    chunk_type="overview",
                    micro_topic="非法起点",
                    speaker_intent="test",
                    summary="test",
                )
            ],
            "not contiguous",
        ),
        (
            [
                LLMChunkItem(
                    start_subtitle_id="sub_0003",
                    end_subtitle_id="sub_0002",
                    chunk_type="overview",
                    micro_topic="范围倒置",
                    speaker_intent="test",
                    summary="test",
                )
            ],
            "invalid range",
        ),
        (
            [
                LLMChunkItem(
                    start_subtitle_id="sub_0001",
                    end_subtitle_id="sub_0003",
                    chunk_type="overview",
                    micro_topic="未覆盖最后字幕",
                    speaker_intent="test",
                    summary="test",
                )
            ],
            "did not cover all subtitles",
        ),
    ],
)
def test_resolve_chunks_from_llm_rejects_invalid_ranges(
    chunk_items: list[LLMChunkItem],
    error_message: str,
) -> None:
    """不连续或不完整的 chunk 规划应被拒绝。"""

    with pytest.raises(ValueError, match=error_message):
        resolve_chunks_from_llm(chunk_items, _build_period(), _build_subtitles(), chunk_offset=0)


def test_segment_periods_with_llm_retries_semantic_validation_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """period 分段遇到业务级非法结果时应继续重试直到成功。"""

    subtitles = _build_subtitles()
    settings = AppSettings(llm_model="test-model", _env_file=None)
    responses = [
        LLMPeriodResponse(
            periods=[
                LLMPeriodItem(
                    start_subtitle_id="sub_0001",
                    end_subtitle_id="sub_0003",
                    title="未完整覆盖",
                    teaching_goal="test",
                    boundary_reason="test",
                    confidence=0.5,
                )
            ]
        ),
        LLMPeriodResponse(
            periods=[
                LLMPeriodItem(
                    start_subtitle_id="sub_0001",
                    end_subtitle_id="sub_0002",
                    title="第一段",
                    teaching_goal="介绍背景",
                    boundary_reason="test",
                    confidence=0.8,
                ),
                LLMPeriodItem(
                    start_subtitle_id="sub_0003",
                    end_subtitle_id="sub_0004",
                    title="第二段",
                    teaching_goal="完成推导",
                    boundary_reason="test",
                    confidence=0.9,
                ),
            ]
        ),
    ]
    invoke_calls = 0

    def _fake_invoke_structured_output_with_cache(**kwargs) -> LLMPeriodResponse:
        """模拟 provider 层在 validator 失败后直接抛错的真实行为。"""

        nonlocal invoke_calls
        response = responses[min(invoke_calls, len(responses) - 1)]
        invoke_calls += 1
        response_validator = kwargs.get("response_validator")
        if response_validator is not None:
            response_validator(response)
        return response

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.segmentation.llm_segmentation.invoke_structured_output_with_cache",
        _fake_invoke_structured_output_with_cache,
    )

    periods = segment_periods_with_llm(subtitles, [], settings)

    assert invoke_calls == 2
    assert [period.period_id for period in periods] == ["period_001", "period_002"]


def test_segment_periods_with_llm_raises_after_semantic_retry_budget_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """period 分段若持续返回业务非法结果，应在重试耗尽后抛出最后错误。"""

    settings = AppSettings(llm_model="test-model", _env_file=None)
    invoke_calls = 0

    def _fake_invoke_structured_output_with_cache(**kwargs) -> LLMPeriodResponse:
        """始终返回未覆盖全部字幕的结构化结果。"""

        nonlocal invoke_calls
        invoke_calls += 1
        response = LLMPeriodResponse(
            periods=[
                LLMPeriodItem(
                    start_subtitle_id="sub_0001",
                    end_subtitle_id="sub_0003",
                    title="未完整覆盖",
                    teaching_goal="test",
                    boundary_reason="test",
                    confidence=0.5,
                )
            ]
        )
        response_validator = kwargs.get("response_validator")
        if response_validator is not None:
            response_validator(response)
        return response

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.segmentation.llm_segmentation.invoke_structured_output_with_cache",
        _fake_invoke_structured_output_with_cache,
    )

    with pytest.raises(ValueError, match="did not cover all subtitles"):
        segment_periods_with_llm(_build_subtitles(), [], settings)

    assert invoke_calls == 5


def test_segment_single_period_chunks_with_llm_retries_semantic_validation_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """chunk 分段遇到业务级非法结果时应继续重试直到成功。"""

    period = _build_period()
    subtitles = _build_subtitles()
    settings = AppSettings(llm_model="test-model", _env_file=None)
    responses = [
        LLMChunkResponse(
            chunks=[
                LLMChunkItem(
                    start_subtitle_id="sub_0001",
                    end_subtitle_id="sub_0003",
                    chunk_type="overview",
                    micro_topic="未完整覆盖",
                    speaker_intent="test",
                    summary="test",
                )
            ]
        ),
        LLMChunkResponse(
            chunks=[
                LLMChunkItem(
                    start_subtitle_id="sub_0001",
                    end_subtitle_id="sub_0002",
                    chunk_type="overview",
                    micro_topic="背景介绍",
                    speaker_intent="introduce",
                    summary="介绍背景。",
                ),
                LLMChunkItem(
                    start_subtitle_id="sub_0003",
                    end_subtitle_id="sub_0004",
                    chunk_type="summary",
                    micro_topic="总结",
                    speaker_intent="wrap_up",
                    summary="总结结论。",
                ),
            ]
        ),
    ]
    invoke_calls = 0

    def _fake_invoke_structured_output_with_cache(**kwargs) -> LLMChunkResponse:
        """模拟 chunk validator 失败后重新发起调用。"""

        nonlocal invoke_calls
        response = responses[min(invoke_calls, len(responses) - 1)]
        invoke_calls += 1
        response_validator = kwargs.get("response_validator")
        if response_validator is not None:
            response_validator(response)
        return response

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.segmentation.llm_segmentation.invoke_structured_output_with_cache",
        _fake_invoke_structured_output_with_cache,
    )

    chunks = segment_single_period_chunks_with_llm(period, subtitles, [], settings, chunk_offset=0)

    assert invoke_calls == 2
    assert [chunk.chunk_id for chunk in chunks] == ["chunk_0001", "chunk_0002"]
