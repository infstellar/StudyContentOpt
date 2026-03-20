"""assembly 阶段核心行为测试模块。

作用：
    验证第二层策略契约的关键边界，包括内容内核构造、策略计划清洗、
    原始字幕注入以及最终学习材料落盘。

调用场景：
    作为 assembly 重构后的最小回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

from pathlib import Path

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import (
    Chunk,
    ChunkType,
    Period,
    SlideUnit,
    SubtitleUnit,
)
from study_content_opt.system_a.graphs.assembly.context_builders import build_single_period_context
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    ContentCore,
    StrategyFragment,
    StrategyPlan,
)
from study_content_opt.system_a.graphs.assembly.nodes import (
    build_content_core,
    execute_strategies,
    render_artifacts,
)
from study_content_opt.system_a.graphs.assembly.orchestration import normalize_strategy_plan
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMPeriodStrategyAssignment,
    LLMStrategyPlanResponse,
)
from study_content_opt.system_a.graphs.assembly.strategies.registry import (
    StrategyRegistry,
    build_default_strategy_registry,
)


def _build_periods() -> list[Period]:
    """构造两段最小 period 样本。"""

    return [
        Period(
            period_id="period_001",
            start_ts=0.0,
            end_ts=20.0,
            title="第一段",
            teaching_goal="介绍核心概念",
            boundary_reason="test",
            confidence=0.9,
            subtitle_ids=["sub_0001", "sub_0002"],
        ),
        Period(
            period_id="period_002",
            start_ts=20.0,
            end_ts=40.0,
            title="第二段",
            teaching_goal="总结核心结论",
            boundary_reason="test",
            confidence=0.9,
            subtitle_ids=["sub_0003", "sub_0004"],
        ),
    ]


def _build_chunks() -> list[Chunk]:
    """构造与 period 对应的最小 chunk 样本。"""

    return [
        Chunk(
            chunk_id="chunk_0001",
            period_id="period_001",
            start_ts=0.0,
            end_ts=20.0,
            chunk_type=ChunkType.OVERVIEW,
            micro_topic="概念引入",
            speaker_intent="introduce",
            summary="介绍核心概念。",
            subtitle_ids=["sub_0001", "sub_0002"],
        ),
        Chunk(
            chunk_id="chunk_0002",
            period_id="period_002",
            start_ts=20.0,
            end_ts=40.0,
            chunk_type=ChunkType.SUMMARY,
            micro_topic="结论总结",
            speaker_intent="summarize",
            summary="总结核心结论。",
            subtitle_ids=["sub_0003", "sub_0004"],
        ),
    ]


def _build_subtitles() -> list[SubtitleUnit]:
    """构造与样本 period 对应的字幕对象。"""

    return [
        SubtitleUnit(
            subtitle_id="sub_0001",
            start_ts=0.0,
            end_ts=10.0,
            text="First part introduction.",
            raw_index=0,
        ),
        SubtitleUnit(
            subtitle_id="sub_0002",
            start_ts=10.0,
            end_ts=20.0,
            text="First part detail.",
            raw_index=1,
        ),
        SubtitleUnit(
            subtitle_id="sub_0003",
            start_ts=20.0,
            end_ts=30.0,
            text="Second part introduction.",
            raw_index=2,
        ),
        SubtitleUnit(
            subtitle_id="sub_0004",
            start_ts=30.0,
            end_ts=40.0,
            text="Second part detail.",
            raw_index=3,
        ),
    ]


class _RecordingSinglePeriodStrategy:
    """记录收到的上下文形态，用于验证按策略注入原始字幕。"""

    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "test"
    description = "test"
    applicability_hint = "test"
    integration_hint = "test"

    def __init__(
        self,
        *,
        name: str,
        requires_raw_transcript: bool,
        requires_slide_images: bool,
    ) -> None:
        """保存策略名和上下文需求，并记录运行时收到的字幕状态。"""

        self.name = name
        self.requires_raw_transcript = requires_raw_transcript
        self.requires_slide_images = requires_slide_images
        self.seen_raw_transcripts: list[str | None] = []
        self.seen_include_slide_images: list[bool] = []

    def run(self, context) -> list[StrategyFragment]:
        """记录上下文并返回一个最小片段。"""

        self.seen_raw_transcripts.append(context.raw_transcript)
        self.seen_include_slide_images.append(context.include_slide_images)
        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=context.period.period_id,
                content_type="测试片段",
                source_tag=self.source_tag,
                content="测试内容。",
            )
        ]


def test_build_content_core_collects_stable_outputs() -> None:
    """内容内核节点应只保留 period/chunk 两类稳定输出。"""

    periods = _build_periods()
    periods[0] = periods[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    extracted_text="Slide text",
                )
            ]
        }
    )

    state = build_content_core(
        {
            "periods": periods,
            "chunks": _build_chunks(),
        },
        AppSettings(llm_model="test-model"),
    )

    assert state["content_core"].periods
    assert len(state["content_core"].chunks) == 2
    assert len(state["content_core"].periods[0].slide_units) == 1


def test_normalize_strategy_plan_separates_period_and_global_assignments() -> None:
    """编排结果清洗时应正确过滤作用域不匹配的策略。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    plan = normalize_strategy_plan(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        response=LLMStrategyPlanResponse(
            period_assignments=[
                LLMPeriodStrategyAssignment(
                    period_id="period_001",
                    strategy_names=["statement", "overview", "unknown"],
                )
            ],
            global_strategy_names=["overview", "statement", "unknown"],
        ),
    )

    assert plan.period_strategy_map["period_001"] == ["statement"]
    assert plan.period_strategy_map["period_002"] == []
    assert plan.global_strategy_names == ["overview"]


def test_build_single_period_context_can_include_raw_transcript() -> None:
    """单 period 上下文在启用开关时应注入原始字幕拼接文本和图片标记。"""

    period = _build_periods()[0]
    chunks = _build_chunks()[:1]
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}

    context = build_single_period_context(
        period=period,
        chunks=chunks,
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=True,
    )

    assert context.raw_transcript == "First part introduction. First part detail."
    assert context.include_slide_images is True


def test_execute_strategies_injects_raw_transcript_per_strategy(monkeypatch) -> None:
    """执行层应按策略声明决定是否注入原始字幕和 slide 图片标记。"""

    raw_strategy = _RecordingSinglePeriodStrategy(
        name="needs_raw",
        requires_raw_transcript=True,
        requires_slide_images=True,
    )
    summary_only_strategy = _RecordingSinglePeriodStrategy(
        name="summary_only",
        requires_raw_transcript=False,
        requires_slide_images=False,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([raw_strategy, summary_only_strategy]),
    )

    periods = _build_periods()[:1]
    periods[0] = periods[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="Slide summary",
                )
            ]
        }
    )

    state = execute_strategies(
        {
            "content_core": ContentCore(periods=periods, chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={
                    "period_001": ["needs_raw", "summary_only"],
                },
                global_strategy_names=[],
            ),
            "subtitle_units": _build_subtitles()[:2],
        },
        AppSettings(
            llm_model="test-model",
            allow_strategy_raw_transcript=True,
            allow_strategy_slide_images=True,
        ),
    )

    assert len(state["strategy_fragments"]) == 2
    assert raw_strategy.seen_raw_transcripts == ["First part introduction. First part detail."]
    assert summary_only_strategy.seen_raw_transcripts == [None]
    assert raw_strategy.seen_include_slide_images == [True]
    assert summary_only_strategy.seen_include_slide_images == [False]


def test_render_artifacts_persists_learning_material(tmp_path: Path) -> None:
    """最终渲染节点应写出 JSON 和 Markdown 两类产物。"""

    content_core = ContentCore(periods=_build_periods(), chunks=_build_chunks())
    state = render_artifacts(
        {
            "output_dir": str(tmp_path),
            "content_core": content_core,
            "strategy_plan": StrategyPlan(
                period_strategy_map={
                    "period_001": ["statement"],
                    "period_002": ["statement"],
                },
                global_strategy_names=["overview"],
            ),
            "strategy_fragments": [
                StrategyFragment(
                    strategy_name="overview",
                    period_id=None,
                    content_type="学习目标",
                    source_tag="overview",
                    content="课程导读。",
                )
            ],
            "composed_sections": [
                ComposedSection(
                    section_id="section_before_all_001",
                    placement="before_all",
                    period_id=None,
                    order=1,
                    content="课程导读。",
                    fused=False,
                    source_strategy="overview",
                    source_tag="overview",
                    content_type="学习目标",
                ),
                ComposedSection(
                    section_id="section_period_001_001",
                    placement="within_period",
                    period_id="period_001",
                    order=1,
                    content="第一段正文。",
                    fused=False,
                    source_strategy="statement",
                    source_tag="exposition",
                    content_type="基础陈述",
                ),
            ],
            "subtitle_units": _build_subtitles(),
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    assert state["learning_material"].sections
    assert (tmp_path / "learning_material.json").exists()
    assert (tmp_path / "learning_material.md").exists()
    assert "课程导读。" in (tmp_path / "learning_material.md").read_text(encoding="utf-8")
