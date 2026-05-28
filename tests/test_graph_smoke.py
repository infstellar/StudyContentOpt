"""系统 A 主图冒烟测试模块。

作用：
    在不依赖真实外部模型调用的前提下，验证主图能够串起 segmentation、
    slide_processing 和 assembly 三个阶段，并生成最终学习材料产物。

调用场景：
    作为图级最小回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

from pathlib import Path

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Chunk, ChunkType, Period
from study_content_opt.system_a.builder import build_graph
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    StrategyFragment,
    StrategyPlan,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMPeriodSectionPlanResponse,
    LLMPeriodSummaryResponse,
    LLMRawMaterialSubtitleExplanationResponse,
)
from study_content_opt.system_a.graphs.assembly.strategies.registry import StrategyRegistry


class _FakeStatementStrategy:
    """最小陈述策略桩对象。"""

    name = "statement"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "exposition"
    description = "test statement"
    applicability_hint = "test"
    integration_hint = "test"

    def run(self, context) -> list[StrategyFragment]:
        """为单个 period 返回一段固定正文。"""

        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=context.period.period_id,
                content_type="基础陈述",
                source_tag=self.source_tag,
                content=f"讲解 {context.period.title} 的核心内容。",
            )
        ]


class _FakeOverviewStrategy:
    """最小梗概策略桩对象。"""

    name = "overview"
    input_scope = "all_periods"
    output_placement = "before_all"
    source_tag = "overview"
    description = "test overview"
    applicability_hint = "test"
    integration_hint = "test"

    def run(self, context) -> list[StrategyFragment]:
        """返回一段固定全局导读。"""

        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=None,
                content_type="学习目标",
                source_tag=self.source_tag,
                content=f"本讲共有 {len(context.period_briefs)} 个主题。",
            )
        ]


def _write_transcript(path: Path) -> None:
    """写入一份最小可解析字幕文件。"""

    path.write_text(
        "\n".join(
            [
                "[00:00:00,000 --> 00:00:10,000] First topic introduction.",
                "[00:00:10,000 --> 00:00:20,000] First topic detail.",
                "[00:00:20,000 --> 00:00:30,000] Second topic introduction.",
                "[00:00:30,000 --> 00:00:40,000] Second topic detail.",
            ]
        ),
        encoding="utf-8",
    )


def _fake_segment_periods_with_llm(*args, **kwargs) -> list[Period]:
    """返回固定的两个 period。"""

    subtitle_units = args[0]
    return [
        Period(
            period_id="period_001",
            start_ts=subtitle_units[0].start_ts,
            end_ts=subtitle_units[1].end_ts,
            title="第一段",
            teaching_goal="介绍第一段内容",
            boundary_reason="test",
            confidence=0.9,
            subtitle_ids=[subtitle_units[0].subtitle_id, subtitle_units[1].subtitle_id],
        ),
        Period(
            period_id="period_002",
            start_ts=subtitle_units[2].start_ts,
            end_ts=subtitle_units[3].end_ts,
            title="第二段",
            teaching_goal="介绍第二段内容",
            boundary_reason="test",
            confidence=0.9,
            subtitle_ids=[subtitle_units[2].subtitle_id, subtitle_units[3].subtitle_id],
        ),
    ]


def _fake_segment_chunks_with_llm(*args, **kwargs) -> list[Chunk]:
    """返回固定的两个 chunk。"""

    periods = args[0]
    subtitle_lookup = args[1]
    return [
        Chunk(
            chunk_id="chunk_0001",
            period_id=periods[0].period_id,
            start_ts=subtitle_lookup[periods[0].subtitle_ids[0]].start_ts,
            end_ts=subtitle_lookup[periods[0].subtitle_ids[-1]].end_ts,
            chunk_type=ChunkType.OVERVIEW,
            micro_topic="第一段概述",
            speaker_intent="introduce",
            summary="介绍第一段核心内容。",
            subtitle_ids=periods[0].subtitle_ids,
        ),
        Chunk(
            chunk_id="chunk_0002",
            period_id=periods[1].period_id,
            start_ts=subtitle_lookup[periods[1].subtitle_ids[0]].start_ts,
            end_ts=subtitle_lookup[periods[1].subtitle_ids[-1]].end_ts,
            chunk_type=ChunkType.SUMMARY,
            micro_topic="第二段概述",
            speaker_intent="summarize",
            summary="介绍第二段核心内容。",
            subtitle_ids=periods[1].subtitle_ids,
        ),
    ]


def _fake_compose_within_period_fragments_with_llm(*, period, fragments, **kwargs):
    """把 period 内片段直接折叠成一段最终内容。"""

    return [
        ComposedSection(
            section_id=f"section_{period.period_id}_001",
            placement="within_period",
            period_id=period.period_id,
            order=1,
            content="\n\n".join(item.content for item in fragments),
            fused=len(fragments) > 1,
            source_strategy=None if len(fragments) > 1 else fragments[0].strategy_name,
            source_tag=None if len(fragments) > 1 else fragments[0].source_tag,
            content_type=None if len(fragments) > 1 else fragments[0].content_type,
        )
    ]


def _fake_raw_material_explanation_invoke(**kwargs):
    """返回固定的字幕解释结构化结果，避免冒烟测试触发真实模型。"""

    return LLMRawMaterialSubtitleExplanationResponse(
        subtitle_coverages=[
            {
                "subtitle_id": "sub_0001",
                "explanation": "这里补充第一段字幕的解释。",
            },
            {
                "subtitle_id": "sub_0002",
                "omission_reason": "该句与上一句重复，省略展开。",
            },
            {
                "subtitle_id": "sub_0003",
                "explanation": "这里补充第二段字幕的解释。",
            },
            {
                "subtitle_id": "sub_0004",
                "omission_reason": "该句作为收束语句，不单独展开。",
            },
        ],
    )


def _fake_assembly_invoke(**kwargs):
    """按 operation 返回固定结构化结果，避免冒烟测试触发真实模型。"""

    if kwargs["operation_name"] == "period_section_plan":
        period_id = kwargs["cache_input_payload"]["period_id"]
        return LLMPeriodSectionPlanResponse(
            sections=[
                {
                    "period_id": period_id,
                    "order": 1,
                    "title": "主线讲解",
                    "learning_goal": "理解当前 period 的核心内容。",
                    "section_role": "exposition",
                    "source_subtitle_ids": [],
                    "source_slide_ids": [],
                    "boundary_rationale": "冒烟测试中用单个 section 承载当前 period。",
                }
            ]
        )

    period_id = kwargs["cache_input_payload"]["period_id"]
    if period_id == "period_001":
        return LLMPeriodSummaryResponse(
            summary="这一段先介绍第一部分的核心概念与问题背景，帮助学生理解后续正文为什么要围绕这些基础定义展开分析，并为接下来的细节说明建立统一前提。"
        )
    return LLMPeriodSummaryResponse(
        summary="这一段负责收束第二部分的主要结论与理解目标，帮助学生把前文信息整理成一套能够复述、迁移并用于判断新问题的整体认识。"
    )


def test_graph_smoke(tmp_path: Path, monkeypatch) -> None:
    """主图在使用桩策略和桩编排器时应能生成最终学习材料。"""

    import study_content_opt.system_a.graphs.assembly.nodes as assembly_nodes
    import study_content_opt.system_a.graphs.segmentation.nodes as segmentation_nodes

    transcript_path = tmp_path / "sample_transcript.txt"
    _write_transcript(transcript_path)

    monkeypatch.setattr(
        segmentation_nodes,
        "segment_periods_with_llm",
        _fake_segment_periods_with_llm,
    )
    monkeypatch.setattr(
        segmentation_nodes,
        "segment_chunks_with_llm",
        _fake_segment_chunks_with_llm,
    )
    monkeypatch.setattr(
        assembly_nodes,
        "build_default_strategy_registry",
        lambda settings: StrategyRegistry([_FakeStatementStrategy(), _FakeOverviewStrategy()]),
    )
    monkeypatch.setattr(
        assembly_nodes,
        "build_course_overview_strategy",
        lambda settings: _FakeOverviewStrategy(),
    )
    monkeypatch.setattr(
        assembly_nodes,
        "plan_strategies_with_llm",
        lambda *, content_core, registry, settings: StrategyPlan(
            period_strategy_map={
                "period_001": ["statement"],
                "period_002": ["statement"],
            },
            global_strategy_names=["overview"],
        ),
    )
    monkeypatch.setattr(
        assembly_nodes,
        "compose_within_period_fragments_with_llm",
        _fake_compose_within_period_fragments_with_llm,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.raw_material_restatement.invoke_structured_output_with_cache",
        _fake_raw_material_explanation_invoke,
    )
    monkeypatch.setattr(
        assembly_nodes,
        "invoke_structured_output_with_cache",
        _fake_assembly_invoke,
    )

    graph = build_graph(AppSettings(output_dir=tmp_path, llm_model="test-model"))
    result = graph.invoke(
        {
            "transcript_path": str(transcript_path),
            "slide_path": None,
            "output_dir": str(tmp_path),
        }
    )

    assert result["learning_material"].sections
    assert (tmp_path / "learning_material.json").exists()
    assert (tmp_path / "learning_material.md").exists()
