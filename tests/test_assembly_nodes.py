"""assembly 阶段核心行为测试模块。

作用：
    验证第二层策略契约的关键边界，包括内容内核构造、策略计划清洗、
    原始字幕注入以及最终学习材料落盘。

调用场景：
    作为 assembly 重构后的最小回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import pytest
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage
from pydantic import ValidationError

from study_content_opt.config import AppSettings, LLMOperationOverride, LLMWritingStylePrompts
from study_content_opt.domain.models import (
    Chunk,
    ChunkType,
    Period,
    SlideUnit,
    SlideVisualContentType,
    SubtitleUnit,
)
from study_content_opt.material_editing import (
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRecord,
    LinePatchRequest,
    LinePatchTarget,
    MaterialLinePatchService,
)
from study_content_opt.prompts.structured_output_examples import (
    STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER,
)
from study_content_opt.system_a.graphs.assembly import orchestration as assembly_orchestration
from study_content_opt.system_a.graphs.assembly.composition import (
    CompositionFailureError,
    build_mechanical_sections,
    compose_section_contributions_with_llm,
    compose_within_period_fragments_with_llm,
)
from study_content_opt.system_a.graphs.assembly.context_builders import (
    build_section_planning_context,
    build_single_period_context,
)
from study_content_opt.system_a.graphs.assembly.markdown_normalization import (
    sanitize_markdown_text,
)
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    ContentCore,
    CourseOverview,
    LearningMaterial,
    PeriodSectionEmphasisPlan,
    PeriodSectionPlan,
    PlannedSection,
    QuizOptionPayload,
    QuizQuestionPayload,
    QuizStructuredPayload,
    RawMaterialExplanationLayer,
    RawMaterialPeriodExplanation,
    RawMaterialSubtitleExplanation,
    SectionContribution,
    SectionEmphasisReview,
    StrategyFragment,
    StrategyPlan,
)
from study_content_opt.system_a.graphs.assembly.nodes import (
    _filter_section_contributions_by_emphasis_review,
    _normalize_period_section_emphasis_plan,
    build_content_core,
    build_course_overview_layer,
    build_period_section_emphasis_review,
    build_period_section_plan,
    build_period_summary_layer,
    build_raw_material_explanation_layer,
    compose_fragments,
    execute_strategies,
    insert_ppt_line_patches,
    render_artifacts,
)
from study_content_opt.system_a.graphs.assembly.orchestration import normalize_strategy_plan
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_faq_strategy_execution_prompt,
    build_global_strategy_orchestration_prompt,
    build_period_section_emphasis_review_prompt,
    build_period_section_planning_prompt,
    build_period_strategy_orchestration_prompt,
    build_period_summary_prompt,
    build_quiz_strategy_execution_prompt,
    build_raw_material_explanation_prompt,
    build_raw_material_restatement_prompt,
    build_section_composition_prompt,
    build_strategy_execution_prompt,
    build_within_period_composition_prompt,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMComposedSectionResponse,
    LLMFAQStrategyFragmentResponse,
    LLMGlobalStrategyPlanResponse,
    LLMPeriodSectionEmphasisReviewResponse,
    LLMPeriodSectionPlanResponse,
    LLMPeriodStrategyExclusion,
    LLMPeriodStrategyInclusion,
    LLMPeriodStrategyPlanResponse,
    LLMPeriodSummaryResponse,
    LLMPPTLineInsertionResponse,
    LLMRawMaterialSubtitleExplanationResponse,
    LLMStrategyFragmentResponse,
    LLMStrategyPlanResponse,
)
from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy
from study_content_opt.system_a.graphs.assembly.strategies.faq import FAQStrategy
from study_content_opt.system_a.graphs.assembly.strategies.intuitive_explanation import (
    IntuitiveExplanationStrategy,
)
from study_content_opt.system_a.graphs.assembly.strategies.raw_material_restatement import (
    RawMaterialExplanationBuilder,
)
from study_content_opt.system_a.graphs.assembly.strategies.registry import (
    StrategyRegistry,
    build_default_strategy_registry,
)


class _StaticStrategy:
    """测试用静态策略元数据。

    作用：
        为 fragment 分组和机械映射边界测试提供最小 TeachingStrategy 实现。

    核心字段含义：
        `name` 用于 registry 查找；`output_placement` 决定 fragment 归属。

    调用场景：
        仅在本测试模块中构造自定义 `StrategyRegistry` 时使用。
    """

    def __init__(self, *, name: str, output_placement: str) -> None:
        """保存策略名和输出位置。"""

        self.name = name
        self.input_scope = "single_period"
        self.output_placement = output_placement
        self.source_tag = name
        self.description = f"{name} 测试策略"
        self.applicability_hint = "测试使用。"
        self.integration_hint = "测试使用。"
        self.requires_raw_transcript = False
        self.requires_slide_images = False

    def run(self, context):
        """静态策略不会在测试中被执行。"""

        raise NotImplementedError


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


def _build_course_overview() -> CourseOverview:
    """构造测试用课程梗概对象。"""

    return CourseOverview(
        content=(
            "学习目标：掌握核心概念。\n"
            "整体路线图：先定义再应用。\n"
            "核心概念：自由度。\n"
            "重点难点：概念迁移。\n"
            "前置知识：基础代数。"
        ),
        source_period_ids=["period_001", "period_002"],
        generated_at="2026-01-01T00:00:00+00:00",
    )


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
        self.seen_section_plan_ids: list[str | None] = []
        self.seen_section_emphasis_plan_ids: list[str | None] = []
        self.seen_baseline_fragment_contents: list[list[str]] = []

    def run(self, context) -> list[StrategyFragment]:
        """记录上下文并返回一个最小片段。"""

        self.seen_raw_transcripts.append(context.raw_transcript)
        self.seen_include_slide_images.append(context.include_slide_images)
        self.seen_section_plan_ids.append(
            context.section_plan.period_id if context.section_plan is not None else None
        )
        self.seen_section_emphasis_plan_ids.append(
            context.section_emphasis_plan.period_id
            if context.section_emphasis_plan is not None
            else None
        )
        self.seen_baseline_fragment_contents.append(
            [fragment.content for fragment in context.baseline_fragments]
        )
        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=context.period.period_id,
                content_type="测试片段",
                source_tag=self.source_tag,
                content="测试内容。",
            )
        ]


class _FailingSinglePeriodStrategy:
    """模拟单个 period 策略调用底层模型失败的测试桩。"""

    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "test"
    description = "test"
    applicability_hint = "test"
    integration_hint = "test"
    requires_raw_transcript = True
    requires_slide_images = True

    def __init__(self, *, name: str) -> None:
        """保存策略名，便于验证核心和非核心策略的不同失败处理。"""

        self.name = name

    def run(self, context) -> list[StrategyFragment]:
        """抛出固定错误，模拟多图 LLM 调用失败。"""

        raise RuntimeError("vision request failed")


class _RecordingVisionModel:
    """记录多模态消息内容块的最小视觉模型桩对象。"""

    def __init__(self) -> None:
        self.last_messages = None

    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        self.last_messages = messages
        return LLMStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "测试片段",
                    "content": "测试内容。",
                }
            ]
        )


class _ImageAwareStrategy(BaseLLMTeachingStrategy):
    """用于验证视觉类 slide 过滤逻辑的最小策略实现。"""

    name = "image_aware"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "test"
    description = "test"
    applicability_hint = "test"
    integration_hint = "test"
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        return "生成测试内容。"


class _DelayedSinglePeriodStrategy:
    """用于验证并行执行后仍保持结果顺序的最小策略桩。"""

    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "test"
    description = "test"
    applicability_hint = "test"
    integration_hint = "test"
    requires_raw_transcript = False
    requires_slide_images = False

    def __init__(self, *, name: str, delay_by_period_id: dict[str, float]) -> None:
        """保存策略名和不同 period 的延迟配置。"""

        self.name = name
        self.delay_by_period_id = delay_by_period_id

    def run(self, context) -> list[StrategyFragment]:
        """按配置制造乱序完成，再返回可识别的片段内容。"""

        time.sleep(self.delay_by_period_id.get(context.period.period_id, 0.0))
        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=context.period.period_id,
                content_type="测试片段",
                source_tag=self.source_tag,
                content=f"{self.name}:{context.period.period_id}",
            )
        ]


class _OrderRecordingSinglePeriodStrategy:
    """记录策略执行顺序与 baseline，用于验证 statement 基线执行契约。"""

    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "test"
    description = "test"
    applicability_hint = "test"
    integration_hint = "test"
    requires_raw_transcript = False
    requires_slide_images = False

    def __init__(self, *, name: str, call_log: list[str]) -> None:
        """保存策略名和共享调用日志。"""

        self.name = name
        self.call_log = call_log
        self.seen_baseline_fragment_contents: list[list[str]] = []

    def run(self, context) -> list[StrategyFragment]:
        """记录调用顺序与 baseline 后返回可识别片段。"""

        self.call_log.append(f"{self.name}:{context.period.period_id}")
        self.seen_baseline_fragment_contents.append(
            [fragment.content for fragment in context.baseline_fragments]
        )
        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=context.period.period_id,
                content_type="测试片段",
                source_tag=self.source_tag,
                content=f"{self.name} content for {context.period.period_id}",
            )
        ]


class _ProvenanceSinglePeriodStrategy:
    """用于验证 fragment provenance 校验与富化的最小策略桩。"""

    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "test"
    description = "test"
    applicability_hint = "test"
    integration_hint = "test"
    requires_raw_transcript = True
    requires_slide_images = False

    def __init__(self, *, name: str) -> None:
        """保存策略名，便于在测试里识别产物。"""

        self.name = name

    def run(self, context) -> list[StrategyFragment]:
        """返回带合法与非法 provenance id 的最小片段。"""

        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=context.period.period_id,
                content_type="测试片段",
                source_tag=self.source_tag,
                content="测试内容。",
                source_subtitle_ids=["sub_0001", "sub_invalid"],
                source_slide_ids=["slide_001", "slide_invalid"],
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


def test_learning_material_keeps_section_plan_fields_optional() -> None:
    """新 section plan 字段应默认为空，确保历史产物仍可校验。"""

    material = LearningMaterial(
        material_id="material_test",
        title="测试材料",
        content_core=ContentCore(periods=_build_periods()[:1], chunks=[]),
        strategy_plan=StrategyPlan(period_strategy_map={}, global_strategy_names=[]),
    )

    assert material.period_section_plans == []
    assert material.section_contributions == []
    assert material.adaptive_period_blocks == []


def test_build_period_section_plan_filters_invalid_sources(monkeypatch) -> None:
    """section planner 应过滤非法来源，并把问题写入 validation issues。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(slide_id="slide_001", page_index=1, vlm_summary="第一页摘要。")
            ]
        }
    )

    def _fake_invoke(**kwargs):
        return LLMPeriodSectionPlanResponse(
            sections=[
                {
                    "section_id": "custom-id",
                    "period_id": "period_001",
                    "order": 1,
                    "title": "概念导入",
                    "learning_goal": "理解本段的核心概念入口。",
                    "section_role": "orientation",
                    "topic_label": "概念入口",
                    "facets": ["classification"],
                    "source_subtitle_ids": ["sub_0001", "sub_missing"],
                    "source_slide_ids": ["slide_001", "slide_missing"],
                    "boundary_rationale": "先建立学习目标，再进入后续解释。",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    state = build_period_section_plan(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "subtitle_units": _build_subtitles()[:2],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    plan = state["period_section_plans"][0]
    assert plan.sections[0].section_id == "section_period_001_001"
    assert plan.sections[0].source_subtitle_ids == ["sub_0001"]
    assert plan.sections[0].source_slide_ids == ["slide_001"]
    assert any("sub_missing" in item for item in state["validation_issues"])
    assert any("slide_missing" in item for item in state["validation_issues"])


def test_build_period_section_plan_records_emphasis_validation_issues(monkeypatch) -> None:
    """section planner 应为过粗、缺来源和低信息 section 记录非阻断提醒。"""

    subtitles = [
        SubtitleUnit(
            subtitle_id=f"sub_{index:04d}",
            start_ts=float((index - 1) * 60),
            end_ts=float(index * 60),
            text=f"subtitle {index}",
            raw_index=index - 1,
        )
        for index in range(1, 9)
    ]
    period = Period(
        period_id="period_long",
        start_ts=0.0,
        end_ts=480.0,
        title="长时间课堂段落",
        teaching_goal="区分真正重点和低信息课堂内容",
        boundary_reason="test",
        confidence=0.9,
        subtitle_ids=[item.subtitle_id for item in subtitles],
    )
    chunks = [
        Chunk(
            chunk_id="chunk_admin",
            period_id="period_long",
            start_ts=0.0,
            end_ts=480.0,
            chunk_type=ChunkType.ADMINISTRATIVE,
            micro_topic="作业安排",
            speaker_intent="announce_homework",
            summary="老师主要在说明作业与安排。",
            subtitle_ids=[item.subtitle_id for item in subtitles],
        )
    ]

    def _fake_invoke(**kwargs):
        return LLMPeriodSectionPlanResponse(
            sections=[
                {
                    "period_id": "period_long",
                    "order": 1,
                    "title": "作业安排",
                    "learning_goal": "了解作业要求。",
                    "section_role": "orientation",
                    "source_subtitle_ids": [item.subtitle_id for item in subtitles],
                    "source_slide_ids": [],
                    "boundary_rationale": "老师用了较长时间说明作业安排。",
                },
                {
                    "period_id": "period_long",
                    "order": 2,
                    "title": "无来源补充",
                    "learning_goal": "检查来源为空的提醒。",
                    "section_role": "clarification",
                    "source_subtitle_ids": [],
                    "source_slide_ids": [],
                    "boundary_rationale": "测试来源为空时记录 issue。",
                },
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    state = build_period_section_plan(
        {
            "content_core": ContentCore(periods=[period], chunks=chunks),
            "subtitle_units": subtitles,
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    issues = state["validation_issues"]
    assert any("covers most subtitles" in item for item in issues)
    assert any("no valid planning sources" in item for item in issues)
    assert any("low-information chunk types" in item for item in issues)


def test_build_period_section_plan_records_single_section_emphasis_issue(
    monkeypatch,
) -> None:
    """长 period 只产出一个 section 时应提示可能忽略重点分配。"""

    subtitles = [
        SubtitleUnit(
            subtitle_id=f"sub_{index:04d}",
            start_ts=float((index - 1) * 45),
            end_ts=float(index * 45),
            text=f"subtitle {index}",
            raw_index=index - 1,
        )
        for index in range(1, 8)
    ]
    period = Period(
        period_id="period_single",
        start_ts=0.0,
        end_ts=315.0,
        title="长段主体讲解",
        teaching_goal="理解多个教学动作是否被压缩。",
        boundary_reason="test",
        confidence=0.9,
        subtitle_ids=[item.subtitle_id for item in subtitles],
    )

    def _fake_invoke(**kwargs):
        return LLMPeriodSectionPlanResponse(
            sections=[
                {
                    "period_id": "period_single",
                    "order": 1,
                    "title": "整体讲解",
                    "learning_goal": "理解整体内容。",
                    "section_role": "exposition",
                    "source_subtitle_ids": [item.subtitle_id for item in subtitles],
                    "source_slide_ids": [],
                    "boundary_rationale": "整段作为一个学习锚点。",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    state = build_period_section_plan(
        {
            "content_core": ContentCore(periods=[period], chunks=[]),
            "subtitle_units": subtitles,
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    assert any(
        "may miss teacher emphasis allocation" in item for item in state["validation_issues"]
    )


def test_normalize_period_section_emphasis_plan_clamps_unknown_strategy_and_missing_section() -> (
    None
):
    """section emphasis review 归一化应忽略未知 section 并补齐缺失项。"""

    plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="重点讲解",
                learning_goal="理解重点。",
                section_role="exposition",
                boundary_rationale="重点内容。",
            ),
            PlannedSection(
                section_id="section_period_001_002",
                period_id="period_001",
                order=2,
                title="补充说明",
                learning_goal="理解补充说明。",
                section_role="clarification",
                boundary_rationale="补充内容。",
            ),
        ],
    )
    response = LLMPeriodSectionEmphasisReviewResponse(
        sections=[
            {
                "period_id": "period_001",
                "section_id": "section_period_001_001",
                "emphasis_level": "high",
                "evidence_strength": "strong",
                "expansion_budget": "full",
                "allowed_strategy_names": ["statement", "unknown"],
                "disallowed_strategy_names": ["quiz"],
                "rationale": "老师反复强调。",
            },
            {
                "period_id": "period_001",
                "section_id": "section_unknown",
                "emphasis_level": "low",
                "evidence_strength": "weak",
                "expansion_budget": "skip",
                "allowed_strategy_names": [],
                "disallowed_strategy_names": [],
                "rationale": "未知 section。",
            },
        ]
    )

    plan_result, warnings = _normalize_period_section_emphasis_plan(
        period=plan.period_id,
        plan=plan,
        response=response,
        registered_strategy_names=["statement", "quiz"],
    )

    assert [item.section_id for item in plan_result.sections] == [
        "section_period_001_001",
        "section_period_001_002",
    ]
    assert plan_result.sections[0].emphasis_level == "high"
    assert plan_result.sections[0].allowed_strategy_names == ["statement"]
    assert plan_result.sections[1].expansion_budget == "one_paragraph"
    assert any("unknown" in item for item in warnings)
    assert any("missing review" in item for item in warnings)


def test_period_level_emphasis_issue_does_not_clamp_specific_section_review() -> None:
    """period 级重点分配提醒不应误伤具体 section 的 review 预算。"""

    plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="核心推导",
                learning_goal="理解核心推导。",
                section_role="exposition",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="老师反复推进推导。",
            )
        ],
    )
    response = LLMPeriodSectionEmphasisReviewResponse(
        sections=[
            {
                "period_id": "period_001",
                "section_id": "section_period_001_001",
                "emphasis_level": "high",
                "evidence_strength": "strong",
                "expansion_budget": "full",
                "allowed_strategy_names": ["statement", "worked_example"],
                "disallowed_strategy_names": [],
                "rationale": "老师反复强调并推导。",
            }
        ]
    )

    plan_result, warnings = _normalize_period_section_emphasis_plan(
        period=plan.period_id,
        plan=plan,
        response=response,
        registered_strategy_names=["statement", "worked_example"],
    )

    assert plan_result.sections[0].emphasis_level == "high"
    assert plan_result.sections[0].expansion_budget == "full"
    assert warnings == []


def test_period_section_emphasis_review_prompt_ignores_validation_issues() -> None:
    """emphasis review prompt 不应再读取 validation issue 作为输入。"""

    period = _build_periods()[0]
    context = build_section_planning_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup={item.subtitle_id: item for item in _build_subtitles()},
    )
    section_plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="重点讲解",
                learning_goal="理解重点。",
                section_role="exposition",
                boundary_rationale="重点内容。",
            )
        ],
    )

    prompt = build_period_section_emphasis_review_prompt(
        context=context,
        section_plan=section_plan,
        strategy_catalog_text="statement, worked_example, quiz",
        global_teacher_emphasis="老师多次强调了这一段是重点。",
    )

    assert "validation issue" not in prompt
    assert "low-information chunk" not in prompt


def test_filter_section_contributions_by_emphasis_review_blocks_disallowed_and_skip_sections() -> (
    None
):
    """composer 前过滤应阻止 skip 和禁止策略被保留。"""

    emphasis_plan = PeriodSectionEmphasisPlan(
        period_id="period_001",
        sections=[
            SectionEmphasisReview(
                period_id="period_001",
                section_id="section_period_001_001",
                emphasis_level="low",
                evidence_strength="weak",
                expansion_budget="skip",
                allowed_strategy_names=["statement"],
                disallowed_strategy_names=["worked_example"],
                rationale="练习等待。",
            ),
            SectionEmphasisReview(
                period_id="period_001",
                section_id="section_period_001_002",
                emphasis_level="normal",
                evidence_strength="medium",
                expansion_budget="one_paragraph",
                allowed_strategy_names=["statement", "intuitive_explanation"],
                disallowed_strategy_names=["worked_example", "quiz"],
                rationale="补充说明。",
            ),
        ],
    )
    contributions = [
        SectionContribution(
            contribution_id="C0001",
            period_id="period_001",
            section_id="section_period_001_001",
            strategy_name="worked_example",
            content="should drop",
        ),
        SectionContribution(
            contribution_id="C0002",
            period_id="period_001",
            section_id="section_period_001_002",
            strategy_name="statement",
            content="keep",
        ),
        SectionContribution(
            contribution_id="C0003",
            period_id="period_001",
            section_id="section_period_001_002",
            strategy_name="quiz",
            content="drop",
        ),
    ]

    filtered, warnings = _filter_section_contributions_by_emphasis_review(
        contributions=contributions,
        emphasis_plan=emphasis_plan,
    )

    assert [item.contribution_id for item in filtered] == ["C0002"]
    assert any("skip" in item for item in warnings)
    assert any("worked_example" in item for item in warnings)
    assert any("quiz" in item for item in warnings)


def test_courses_64598_style_weak_evidence_section_is_not_amplified() -> None:
    """类似 64598 课堂练习等待的弱证据 section 不应被多策略放大。"""

    emphasis_plan = PeriodSectionEmphasisPlan(
        period_id="period_003",
        sections=[
            SectionEmphasisReview(
                period_id="period_003",
                section_id="section_period_003_002",
                emphasis_level="low",
                evidence_strength="weak",
                expansion_budget="one_paragraph",
                allowed_strategy_names=["statement"],
                disallowed_strategy_names=[
                    "worked_example",
                    "rhetorical_question",
                    "multi_perspective",
                    "quiz",
                ],
                rationale="老师只是让学生练习和等待，没有推进新的主线概念。",
            )
        ],
    )
    contributions = [
        SectionContribution(
            contribution_id="C0001",
            period_id="period_003",
            section_id="section_period_003_002",
            strategy_name="statement",
            content="保留一句必要说明。",
            source_subtitle_ids=["sub_0062", "sub_0063"],
            source_slide_ids=["slide_0050"],
        ),
        SectionContribution(
            contribution_id="C0002",
            period_id="period_003",
            section_id="section_period_003_002",
            strategy_name="worked_example",
            content="不应展开成例题。",
        ),
        SectionContribution(
            contribution_id="C0003",
            period_id="period_003",
            section_id="section_period_003_002",
            strategy_name="multi_perspective",
            content="不应多角度扩写。",
        ),
    ]

    filtered, warnings = _filter_section_contributions_by_emphasis_review(
        contributions=contributions,
        emphasis_plan=emphasis_plan,
    )

    assert [item.contribution_id for item in filtered] == ["C0001"]
    assert any("worked_example" in item for item in warnings)
    assert any("multi_perspective" in item for item in warnings)


def test_high_value_mainline_section_keeps_allowed_contributions() -> None:
    """高价值推导或例题 section 不应被预算过滤误删必要 contribution。"""

    emphasis_plan = PeriodSectionEmphasisPlan(
        period_id="period_010",
        sections=[
            SectionEmphasisReview(
                period_id="period_010",
                section_id="section_period_010_001",
                emphasis_level="high",
                evidence_strength="strong",
                expansion_budget="full",
                allowed_strategy_names=["statement", "worked_example", "multi_perspective"],
                disallowed_strategy_names=[],
                rationale="老师反复推导并结合例题讲解。",
            )
        ],
    )
    contributions = [
        SectionContribution(
            contribution_id="C0001",
            period_id="period_010",
            section_id="section_period_010_001",
            strategy_name="statement",
            content="主线定义。",
        ),
        SectionContribution(
            contribution_id="C0002",
            period_id="period_010",
            section_id="section_period_010_001",
            strategy_name="worked_example",
            content="关键例题。",
        ),
        SectionContribution(
            contribution_id="C0003",
            period_id="period_010",
            section_id="section_period_010_001",
            strategy_name="multi_perspective",
            content="多角度解释。",
        ),
    ]

    filtered, warnings = _filter_section_contributions_by_emphasis_review(
        contributions=contributions,
        emphasis_plan=emphasis_plan,
    )

    assert [item.contribution_id for item in filtered] == ["C0001", "C0002", "C0003"]
    assert warnings == []


def test_normalize_strategy_plan_defaults_to_all_default_enabled_single_period_strategies() -> None:
    """没有有效 inclusion 时，每个 period 应默认包含所有默认启用的 single_period 策略。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    plan = normalize_strategy_plan(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        response=LLMStrategyPlanResponse(
            period_exclusions=[
                LLMPeriodStrategyExclusion(
                    period_id="period_001",
                    strategy_name="overview",
                    reason="过渡段无需展开",
                )
            ],
            global_strategy_names=["overview", "statement", "unknown"],
        ),
    )

    assert plan.period_strategy_map["period_001"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
        "quiz",
    ]
    assert plan.period_strategy_map["period_002"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
        "quiz",
    ]
    assert plan.global_strategy_names == []
    assert plan.period_exclusions == []
    assert plan.period_inclusions == []


def test_normalize_strategy_plan_applies_reasoned_exclusions() -> None:
    """有效排除项应移除对应策略并保留排除原因。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    plan = normalize_strategy_plan(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        response=LLMStrategyPlanResponse(
            period_exclusions=[
                LLMPeriodStrategyExclusion(
                    period_id="period_001",
                    strategy_name="quiz",
                    reason="该段缺少明确考点",
                ),
            ],
            global_strategy_names=[],
        ),
    )

    assert plan.period_strategy_map["period_001"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
    ]
    assert plan.period_strategy_map["period_002"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
        "quiz",
    ]
    assert [item.strategy_name for item in plan.period_exclusions] == ["quiz"]
    assert [item.reason for item in plan.period_exclusions] == [
        "该段缺少明确考点",
    ]


def test_normalize_strategy_plan_applies_reasoned_optional_inclusions() -> None:
    """有效 inclusion 应把可选策略加入对应 period 并保留启用原因。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    plan = normalize_strategy_plan(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        response=LLMStrategyPlanResponse(
            period_inclusions=[
                LLMPeriodStrategyInclusion(
                    period_id="period_001",
                    strategy_name="faq",
                    reason="该段涉及常见误区，适合补充问答澄清",
                ),
            ],
            global_strategy_names=[],
        ),
    )

    assert plan.period_strategy_map["period_001"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
        "faq",
        "quiz",
    ]
    assert plan.period_strategy_map["period_002"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
        "quiz",
    ]
    assert [item.strategy_name for item in plan.period_inclusions] == ["faq"]
    assert [item.reason for item in plan.period_inclusions] == [
        "该段涉及常见误区，适合补充问答澄清",
    ]


def test_normalize_strategy_plan_ignores_invalid_exclusions() -> None:
    """无理由或非法排除项不应影响默认分配。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    plan = normalize_strategy_plan(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        response=LLMStrategyPlanResponse(
            period_exclusions=[
                LLMPeriodStrategyExclusion(
                    period_id="period_001",
                    strategy_name="statement",
                    reason="不应排除基线",
                ),
                LLMPeriodStrategyExclusion(
                    period_id="period_001",
                    strategy_name="unknown",
                    reason="未知策略",
                ),
                LLMPeriodStrategyExclusion(
                    period_id="period_999",
                    strategy_name="faq",
                    reason="未知 period",
                ),
                LLMPeriodStrategyExclusion(
                    period_id="period_001",
                    strategy_name="faq",
                    reason="",
                ),
            ],
            global_strategy_names=[],
        ),
    )

    assert plan.period_strategy_map["period_001"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
        "quiz",
    ]
    assert plan.period_strategy_map["period_002"] == [
        "statement",
        "concept_motivation",
        "intuitive_explanation",
        "worked_example",
        "rhetorical_question",
        "multi_perspective",
        "quiz",
    ]
    assert plan.period_exclusions == []


def test_normalize_strategy_plan_ignores_invalid_optional_inclusions() -> None:
    """无理由或非法 inclusion 不应把策略加入 period 计划。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    plan = normalize_strategy_plan(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        response=LLMStrategyPlanResponse(
            period_inclusions=[
                LLMPeriodStrategyInclusion(
                    period_id="period_001",
                    strategy_name="faq",
                    reason="",
                ),
                LLMPeriodStrategyInclusion(
                    period_id="period_001",
                    strategy_name="quiz",
                    reason="默认启用策略不应通过 optional inclusion 加入",
                ),
                LLMPeriodStrategyInclusion(
                    period_id="period_999",
                    strategy_name="faq",
                    reason="未知 period",
                ),
                LLMPeriodStrategyInclusion(
                    period_id="period_001",
                    strategy_name="unknown",
                    reason="未知策略",
                ),
            ],
            global_strategy_names=[],
        ),
    )

    assert "faq" not in plan.period_strategy_map["period_001"]
    assert "faq" not in plan.period_strategy_map["period_002"]
    assert plan.period_inclusions == []


def test_normalize_strategy_plan_skips_manual_only_auto_assignment_disabled_strategy() -> None:
    """自动分配关闭的策略不应进入默认 period 计划。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    manual_only = _StaticStrategy(name="manual_only_strategy", output_placement="within_period")
    manual_only.automatic_assignment_enabled = False
    manual_only.input_scope = "single_period"
    registry.register(manual_only)

    plan = normalize_strategy_plan(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        response=LLMStrategyPlanResponse(),
    )

    assert "manual_only_strategy" not in plan.period_strategy_map["period_001"]
    assert "manual_only_strategy" not in plan.period_strategy_map["period_002"]


def test_plan_strategies_with_llm_invokes_period_orchestration_in_parallel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """策略编排应逐 period 调用专用 operation，并沿用现有 LLM 并发配置。"""

    period_calls: list[dict[str, object]] = []
    parallel_call: dict[str, object] = {}

    def _fake_run_parallel(*, tasks, max_workers):
        """记录并发参数，并按输入顺序同步执行任务。"""

        parallel_call["task_count"] = len(tasks)
        parallel_call["max_workers"] = max_workers
        return [task() for task in tasks]

    def _fake_invoke(**kwargs):
        """按 operation 返回 period 级编排响应。"""

        period_id = kwargs["cache_input_payload"]["period_id"]
        period_calls.append(
            {
                "operation_name": kwargs["operation_name"],
                "schema": kwargs["schema"],
                "cache_input_payload": kwargs["cache_input_payload"],
            }
        )
        assert kwargs["operation_name"] == "period_strategy_orchestration"
        assert kwargs["schema"] is LLMPeriodStrategyPlanResponse
        exclusions = [
            LLMPeriodStrategyExclusion(
                period_id=period_id,
                strategy_name="quiz",
                reason="该段不适合出题。",
            )
        ]
        if period_id == "period_001":
            exclusions.append(
                LLMPeriodStrategyExclusion(
                    period_id="period_002",
                    strategy_name="multi_perspective",
                    reason="跨 period 输出不应生效。",
                )
            )
        return LLMPeriodStrategyPlanResponse(
            period_exclusions=exclusions,
            period_inclusions=[],
        )

    monkeypatch.setattr(assembly_orchestration, "run_parallel", _fake_run_parallel)
    monkeypatch.setattr(
        assembly_orchestration,
        "invoke_structured_output_with_cache",
        _fake_invoke,
    )

    plan = assembly_orchestration.plan_strategies_with_llm(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=build_default_strategy_registry(AppSettings(llm_model="test-model")),
        settings=AppSettings(
            llm_model="test-model",
            llm_cache_enabled=False,
            llm_max_parallel_calls=3,
        ),
    )

    assert parallel_call == {"task_count": 2, "max_workers": 3}
    assert [call["operation_name"] for call in period_calls] == [
        "period_strategy_orchestration",
        "period_strategy_orchestration",
    ]
    assert [call["cache_input_payload"]["period_id"] for call in period_calls] == [
        "period_001",
        "period_002",
    ]
    assert "quiz" not in plan.period_strategy_map["period_001"]
    assert "quiz" not in plan.period_strategy_map["period_002"]
    assert "multi_perspective" in plan.period_strategy_map["period_002"]


def test_plan_strategies_with_llm_uses_global_orchestration_for_all_periods(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """all_periods 策略应由独立全局 operation 判断，并跳过旧 operation。"""

    period_strategy = _StaticStrategy(name="statement", output_placement="within_period")
    global_strategy = _StaticStrategy(name="overview", output_placement="before_all")
    global_strategy.input_scope = "all_periods"
    registry = StrategyRegistry([period_strategy, global_strategy])
    operation_names: list[str] = []

    def _fake_run_parallel(*, tasks, max_workers):
        """按输入顺序同步执行 period 编排任务。"""

        return [task() for task in tasks]

    def _fake_invoke(**kwargs):
        """根据 operation 返回对应 schema 响应。"""

        operation_names.append(kwargs["operation_name"])
        if kwargs["operation_name"] == "period_strategy_orchestration":
            assert kwargs["schema"] is LLMPeriodStrategyPlanResponse
            return LLMPeriodStrategyPlanResponse()
        if kwargs["operation_name"] == "global_strategy_orchestration":
            assert kwargs["schema"] is LLMGlobalStrategyPlanResponse
            return LLMGlobalStrategyPlanResponse(global_strategy_names=["overview"])
        raise AssertionError(f"unexpected operation: {kwargs['operation_name']}")

    monkeypatch.setattr(assembly_orchestration, "run_parallel", _fake_run_parallel)
    monkeypatch.setattr(
        assembly_orchestration,
        "invoke_structured_output_with_cache",
        _fake_invoke,
    )

    plan = assembly_orchestration.plan_strategies_with_llm(
        content_core=ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        registry=registry,
        settings=AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    assert operation_names == [
        "period_strategy_orchestration",
        "period_strategy_orchestration",
        "global_strategy_orchestration",
    ]
    assert "strategy_orchestration" not in operation_names
    assert plan.global_strategy_names == ["overview"]


def test_route_chain_configs_remove_legacy_strategy_orchestration() -> None:
    """主配置和示例配置都不应继续保留旧策略编排路由。"""

    for path in [
        Path("config/llm_route_chains.yaml"),
        Path("config/llm_route_chains.example.yaml"),
    ]:
        text = path.read_text(encoding="utf-8")
        assert "\nstrategy_orchestration:" not in text
        assert "\nperiod_strategy_orchestration:" in text
        assert "\nglobal_strategy_orchestration:" in text
        assert "\nperiod_section_emphasis_review:" in text
        assert "model: gpt-5.5" in text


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
    assert [item.subtitle_id for item in context.subtitle_units] == ["sub_0001", "sub_0002"]
    assert context.include_slide_images is True
    assert context.baseline_fragments == []


def test_build_strategy_execution_prompt_includes_statement_baseline_for_non_statement() -> None:
    """非 statement 策略 prompt 应展示 statement baseline 并要求互补避重。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
        baseline_fragments=[
            StrategyFragment(
                strategy_name="statement",
                period_id="period_001",
                content_type="基础陈述",
                source_tag="exposition",
                content="statement 已经解释了核心定义和主线推导。",
            )
        ],
    )

    prompt = build_strategy_execution_prompt(
        strategy_name="intuitive_explanation",
        description="test",
        applicability_hint="test",
        source_tag="test",
        task_instruction="生成直观解释。",
        context=context,
        style_instruction="",
    )

    assert "## statement baseline" in prompt
    assert "statement 已经解释了核心定义和主线推导。" in prompt
    assert "互补内容" in prompt
    assert "避免重复 statement" in prompt
    assert "可以简短承接" in prompt


def test_strategy_execution_prompt_includes_section_emphasis_budget_review() -> None:
    """普通策略 prompt 应把 section emphasis review 变成明确输出约束。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    section_plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="低证据补充",
                learning_goal="理解它只是补充。",
                section_role="clarification",
                boundary_rationale="老师只是提了一嘴。",
            )
        ],
    )
    emphasis_plan = PeriodSectionEmphasisPlan(
        period_id="period_001",
        sections=[
            SectionEmphasisReview(
                period_id="period_001",
                section_id="section_period_001_001",
                emphasis_level="low",
                evidence_strength="weak",
                expansion_budget="one_paragraph",
                allowed_strategy_names=["statement"],
                disallowed_strategy_names=["worked_example"],
                rationale="老师只是提了一嘴。",
            )
        ],
    )
    context = build_single_period_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
        section_plan=section_plan,
        section_emphasis_plan=emphasis_plan,
    )

    prompt = build_strategy_execution_prompt(
        strategy_name="worked_example",
        description="test",
        applicability_hint="test",
        source_tag="test",
        task_instruction="生成例题。",
        context=context,
        style_instruction="",
    )

    assert "section emphasis budget review" in prompt
    assert "expansion_budget: one_paragraph" in prompt
    assert "disallowed_strategy_names: worked_example" in prompt
    assert "必须遵守每个 section" in prompt
    assert "不要使用展开型讲解" in prompt


def test_statement_prompt_does_not_inject_statement_baseline() -> None:
    """statement 自身 prompt 不应注入 baseline 避重块。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
        baseline_fragments=[
            StrategyFragment(
                strategy_name="statement",
                period_id="period_001",
                content_type="基础陈述",
                source_tag="exposition",
                content="不应出现在 statement 自身 prompt 中。",
            )
        ],
    )

    prompt = build_strategy_execution_prompt(
        strategy_name="statement",
        description="test",
        applicability_hint="test",
        source_tag="test",
        task_instruction="生成基础陈述。",
        context=context,
        style_instruction="",
    )

    assert "## statement baseline" not in prompt
    assert "不应出现在 statement 自身 prompt 中。" not in prompt


def test_faq_and_quiz_prompts_use_statement_baseline_for_checks() -> None:
    """FAQ 与 Quiz prompt 应围绕 statement baseline 做澄清和理解检查。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
        baseline_fragments=[
            StrategyFragment(
                strategy_name="statement",
                period_id="period_001",
                content_type="基础陈述",
                source_tag="exposition",
                content="statement 已覆盖基础概念。",
            )
        ],
    )

    faq_prompt = build_faq_strategy_execution_prompt(
        strategy_name="faq",
        description="test",
        applicability_hint="test",
        source_tag="faq",
        task_instruction="生成 FAQ。",
        context=context,
    )
    quiz_prompt = build_quiz_strategy_execution_prompt(
        strategy_name="quiz",
        description="test",
        applicability_hint="test",
        source_tag="quiz",
        task_instruction="生成 Quiz。",
        context=context,
    )

    assert "statement 已覆盖基础概念。" in faq_prompt
    assert "围绕 statement baseline" in faq_prompt
    assert "避免把答案写成 statement 正文的重复版本" in faq_prompt
    assert "statement 已覆盖基础概念。" in quiz_prompt
    assert "围绕 statement baseline" in quiz_prompt
    assert "避免把解析写成 statement 正文的重复版本" in quiz_prompt


def test_build_section_planning_context_uses_minimal_inputs() -> None:
    """section planning 上下文应携带规划必要信息和可引用来源证据。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(slide_id="slide_001", page_index=1, vlm_summary="第一页摘要。")
            ]
        }
    )
    context = build_section_planning_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup={item.subtitle_id: item for item in _build_subtitles()},
    )

    assert context.period.period_id == "period_001"
    assert context.content_briefs.period_summary == period.title
    assert [item.subtitle_id for item in context.subtitle_references] == [
        "sub_0001",
        "sub_0002",
    ]
    assert context.subtitle_references[0].text == "First part introduction."
    assert [item.slide_id for item in context.slide_references] == ["slide_001"]
    assert context.slide_references[0].vlm_summary == "第一页摘要。"
    assert not hasattr(context, "raw_transcript")
    assert not hasattr(context, "section_plan")


def test_period_section_planning_prompt_excludes_display_context() -> None:
    """section planner prompt 应包含引用证据但不包含展示层或重复块。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="第一页摘要。",
                    extracted_text="第一页抽取文字。",
                )
            ]
        }
    )
    context = build_section_planning_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup={item.subtitle_id: item for item in _build_subtitles()},
    )

    prompt = build_period_section_planning_prompt(context=context)

    assert "subtitle_id: sub_0001" in prompt
    assert "text: First part introduction." in prompt
    assert "slide_id: slide_001" in prompt
    assert "vlm_summary: 第一页摘要。" in prompt
    assert "extracted_text: 第一页抽取文字。" in prompt
    assert "source_subtitle_ids" in prompt
    assert "source_slide_ids" in prompt
    assert "## 原始资料解释层" not in prompt
    assert "课件参考：" not in prompt
    assert "原始字幕：" not in prompt
    assert "First part introduction. First part detail." not in prompt


def test_period_section_planning_prompt_guides_emphasis_allocation() -> None:
    """section planner prompt 应明确讲授时长只是重点分配的辅助信号。"""

    context = build_section_planning_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup={item.subtitle_id: item for item in _build_subtitles()},
    )

    prompt = build_period_section_planning_prompt(context=context)

    assert "讲授时长" in prompt
    assert "辅助证据" in prompt
    assert "不是 section 数量的硬规则" in prompt
    assert "重复表达" in prompt
    assert "课堂互动" in prompt
    assert "行政事务" in prompt
    assert "等待" in prompt
    assert "闲聊" in prompt
    assert "低信息密度" in prompt
    assert "长时间内容没有拆分" in prompt
    assert "boundary_rationale" in prompt


def test_period_section_emphasis_review_prompt_guides_budget_allocation() -> None:
    """section emphasis review prompt 应明确区分提一嘴与反复强调，并拒绝硬性字数规则。"""

    period = _build_periods()[0].model_copy(
        update={
            "title": "强调预算测试",
            "teaching_goal": "判断重点分配是否合理。",
        }
    )
    context = build_section_planning_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup={item.subtitle_id: item for item in _build_subtitles()},
    )
    section_plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="重点讲解",
                learning_goal="理解重点。",
                section_role="exposition",
                boundary_rationale="重点内容。",
            )
        ],
    )

    prompt = build_period_section_emphasis_review_prompt(
        context=context,
        section_plan=section_plan,
        strategy_catalog_text="statement, worked_example, quiz",
        global_teacher_emphasis="老师多次强调了这一段是重点。",
    )

    assert "section emphasis budget reviewer" in prompt
    assert "老师只是提了一嘴" in prompt
    assert "老师反复推进的教学重点" in prompt
    assert "不设置硬性字符数上限" in prompt
    assert "full" in prompt
    assert "skip" in prompt
    assert "planned sections" in prompt
    assert "validation issue" not in prompt
    assert "老师多次强调了这一段是重点" in prompt


def test_review_period_section_emphasis_invokes_dedicated_operation(monkeypatch) -> None:
    """review 节点应使用专门的 LLM operation 并落盘 section emphasis plans。"""

    captured: dict[str, object] = {}

    def _fake_invoke(**kwargs):
        captured["operation_name"] = kwargs["operation_name"]
        captured["schema"] = kwargs["schema"]
        captured["prompt"] = kwargs["invoke_input"]
        return LLMPeriodSectionEmphasisReviewResponse(
            sections=[
                {
                    "period_id": "period_001",
                    "section_id": "section_period_001_001",
                    "emphasis_level": "normal",
                    "evidence_strength": "medium",
                    "expansion_budget": "normal",
                    "allowed_strategy_names": ["statement"],
                    "disallowed_strategy_names": ["quiz"],
                    "rationale": "常规重点。",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )
    state = build_period_section_emphasis_review(
        {
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "period_section_plans": [
                PeriodSectionPlan(
                    period_id="period_001",
                    sections=[
                        PlannedSection(
                            section_id="section_period_001_001",
                            period_id="period_001",
                            order=1,
                            title="重点讲解",
                            learning_goal="理解重点。",
                            section_role="exposition",
                            boundary_rationale="重点内容。",
                        )
                    ],
                )
            ],
            "subtitle_units": _build_subtitles()[:2],
            "validation_issues": [],
            "course_overview": _build_course_overview(),
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    assert captured["operation_name"] == "period_section_emphasis_review"
    assert captured["schema"] is LLMPeriodSectionEmphasisReviewResponse
    assert state["period_section_emphasis_plans"][0].sections[0].section_id == (
        "section_period_001_001"
    )
    assert state["period_section_emphasis_plans"][0].sections[0].allowed_strategy_names == [
        "statement"
    ]


def test_build_period_section_plan_does_not_inject_raw_material_explanation(
    monkeypatch,
) -> None:
    """section plan 节点不应把原始资料解释层 companion 注入 planner prompt。"""

    captured_prompt = ""
    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(slide_id="slide_001", page_index=1, vlm_summary="第一页摘要。")
            ]
        }
    )

    def _fake_invoke(**kwargs):
        nonlocal captured_prompt
        captured_prompt = kwargs["invoke_input"]
        return LLMPeriodSectionPlanResponse(
            sections=[
                {
                    "period_id": "period_001",
                    "order": 1,
                    "title": "概念导入",
                    "learning_goal": "理解本段的核心概念入口。",
                    "section_role": "orientation",
                    "source_subtitle_ids": ["sub_0001"],
                    "source_slide_ids": ["slide_001"],
                    "boundary_rationale": "先建立学习目标，再进入后续解释。",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    build_period_section_plan(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "subtitle_units": _build_subtitles()[:2],
            "raw_material_explanation_layer": RawMaterialExplanationLayer(
                periods=[
                    RawMaterialPeriodExplanation(
                        period_id="period_001",
                        companion_content="### 原始资料解释\n\n这里是给用户看的解释。",
                    )
                ]
            ),
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    assert "这里是给用户看的解释" not in captured_prompt
    assert "## 原始资料解释层" not in captured_prompt
    assert "subtitle_id: sub_0001" in captured_prompt
    assert "slide_id: slide_001" in captured_prompt


def test_build_raw_material_explanation_layer_builds_subtitle_units_and_companion_markdown(
    monkeypatch,
) -> None:
    """原始资料解释层应输出字幕解释单元与独立 companion 视图。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="第一页在介绍核心概念。",
                    extracted_text="Core concept",
                ),
                SlideUnit(
                    slide_id="slide_002",
                    page_index=2,
                    vlm_summary="第二页是一个过渡页。",
                    extracted_text="Transition",
                ),
            ]
        }
    )
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )
    builder = RawMaterialExplanationBuilder(
        AppSettings(
            llm_model="test-model",
            llm_cache_enabled=False,
        )
    )

    def _fake_invoke(**kwargs):
        return LLMRawMaterialSubtitleExplanationResponse(
            subtitle_coverages=[
                {
                    "subtitle_id": "sub_0001",
                    "explanation": "这里在解释老师如何引出核心概念。",
                },
                {
                    "subtitle_id": "sub_0002",
                    "omission_reason": "这条与上一条高度重复，略去单独展开。",
                },
            ],
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.raw_material_restatement.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    explanation = builder.build_period_explanation(context)

    assert explanation.period_id == period.period_id
    assert [item.subtitle_id for item in explanation.subtitle_explanations] == [
        "sub_0001",
        "sub_0002",
    ]
    assert explanation.subtitle_explanations[0].explanation == "这里在解释老师如何引出核心概念。"
    assert (
        explanation.subtitle_explanations[1].omission_reason
        == "这条与上一条高度重复，略去单独展开。"
    )
    assert explanation.companion_content is not None
    assert "### 原始资料解释" in explanation.companion_content
    assert (
        "> [字幕 sub_0001 | 00:00-00:10] First part introduction." in explanation.companion_content
    )
    assert "> [PPT 第 1 页 | slide_001]" in explanation.companion_content
    assert "第一页在介绍核心概念。" in explanation.companion_content


def test_execute_strategies_injects_raw_transcript_per_strategy(monkeypatch) -> None:
    """执行层应按策略声明决定是否注入原始字幕和 slide 图片标记。"""

    statement_strategy = _RecordingSinglePeriodStrategy(
        name="statement",
        requires_raw_transcript=True,
        requires_slide_images=False,
    )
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
        lambda settings: StrategyRegistry(
            [statement_strategy, raw_strategy, summary_only_strategy]
        ),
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

    assert len(state["strategy_fragments"]) == 3
    assert [fragment.cite_id for fragment in state["strategy_fragments"]] == [
        "F0001",
        "F0002",
        "F0003",
    ]
    assert statement_strategy.seen_raw_transcripts == [
        "First part introduction. First part detail."
    ]
    assert raw_strategy.seen_raw_transcripts == ["First part introduction. First part detail."]
    assert summary_only_strategy.seen_raw_transcripts == [None]
    assert statement_strategy.seen_include_slide_images == [False]
    assert raw_strategy.seen_include_slide_images == [True]
    assert summary_only_strategy.seen_include_slide_images == [False]
    assert statement_strategy.seen_baseline_fragment_contents == [[]]
    assert raw_strategy.seen_baseline_fragment_contents == [["测试内容。"]]
    assert summary_only_strategy.seen_baseline_fragment_contents == [["测试内容。"]]


def test_execute_strategies_runs_statement_before_parallel_non_statement_strategies(
    monkeypatch,
) -> None:
    """执行层应先运行 statement，再让其他策略并行读取同一 baseline。"""

    call_log: list[str] = []
    statement_strategy = _OrderRecordingSinglePeriodStrategy(
        name="statement",
        call_log=call_log,
    )
    first_strategy = _OrderRecordingSinglePeriodStrategy(
        name="first",
        call_log=call_log,
    )
    second_strategy = _OrderRecordingSinglePeriodStrategy(
        name="second",
        call_log=call_log,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([statement_strategy, first_strategy, second_strategy]),
    )

    state = execute_strategies(
        {
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["statement", "first", "second"]},
                global_strategy_names=[],
            ),
            "subtitle_units": _build_subtitles()[:2],
        },
        AppSettings(llm_model="test-model", llm_max_parallel_calls=2),
    )

    assert call_log[0] == "statement:period_001"
    assert set(call_log[1:]) == {"first:period_001", "second:period_001"}
    assert first_strategy.seen_baseline_fragment_contents == [["statement content for period_001"]]
    assert second_strategy.seen_baseline_fragment_contents == [["statement content for period_001"]]
    assert [fragment.strategy_name for fragment in state["strategy_fragments"]] == [
        "statement",
        "first",
        "second",
    ]


def test_execute_strategies_allows_non_statement_after_empty_statement_baseline(
    monkeypatch,
) -> None:
    """statement 成功返回空片段时，其他策略仍应执行并看到空 baseline。"""

    class _EmptyStatementStrategy(_OrderRecordingSinglePeriodStrategy):
        """返回空结果的 statement 测试桩。"""

        def run(self, context) -> list[StrategyFragment]:
            self.call_log.append(f"{self.name}:{context.period.period_id}")
            self.seen_baseline_fragment_contents.append(
                [fragment.content for fragment in context.baseline_fragments]
            )
            return []

    call_log: list[str] = []
    statement_strategy = _EmptyStatementStrategy(name="statement", call_log=call_log)
    other_strategy = _OrderRecordingSinglePeriodStrategy(name="faq", call_log=call_log)
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([statement_strategy, other_strategy]),
    )

    state = execute_strategies(
        {
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["statement", "faq"]},
                global_strategy_names=[],
            ),
            "subtitle_units": _build_subtitles()[:2],
        },
        AppSettings(llm_model="test-model", llm_max_parallel_calls=2),
    )

    assert call_log == ["statement:period_001", "faq:period_001"]
    assert other_strategy.seen_baseline_fragment_contents == [[]]
    assert [fragment.strategy_name for fragment in state["strategy_fragments"]] == ["faq"]


def test_execute_strategies_passes_section_plan_and_builds_contributions(monkeypatch) -> None:
    """策略执行层应把当前 period 的 section plan 传入上下文并生成 contribution。"""

    strategy = _RecordingSinglePeriodStrategy(
        name="statement",
        requires_raw_transcript=True,
        requires_slide_images=False,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([strategy]),
    )
    section_plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="概念入口",
                learning_goal="理解核心概念。",
                section_role="orientation",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="先建立概念入口。",
            )
        ],
    )

    state = execute_strategies(
        {
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["statement"]},
                global_strategy_names=[],
            ),
            "period_section_plans": [section_plan],
            "subtitle_units": _build_subtitles()[:2],
        },
        AppSettings(llm_model="test-model"),
    )

    assert strategy.seen_section_plan_ids == ["period_001"]
    assert [item.section_id for item in state["section_contributions"]] == [
        "section_period_001_001"
    ]
    assert state["section_contributions"][0].strategy_name == "statement"
    assert strategy.seen_section_emphasis_plan_ids == [None]


def test_execute_strategies_passes_section_emphasis_plan_into_context(monkeypatch) -> None:
    """策略执行层应把 section emphasis review 透传到单 period 上下文。"""

    strategy = _RecordingSinglePeriodStrategy(
        name="statement",
        requires_raw_transcript=True,
        requires_slide_images=False,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([strategy]),
    )
    section_plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="概念入口",
                learning_goal="理解核心概念。",
                section_role="orientation",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="先建立概念入口。",
            )
        ],
    )
    emphasis_plan = PeriodSectionEmphasisPlan(
        period_id="period_001",
        sections=[
            SectionEmphasisReview(
                period_id="period_001",
                section_id="section_period_001_001",
                emphasis_level="normal",
                evidence_strength="medium",
                expansion_budget="normal",
                allowed_strategy_names=["statement"],
                disallowed_strategy_names=["quiz"],
                rationale="核心概念。",
            )
        ],
    )

    execute_strategies(
        {
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["statement"]},
                global_strategy_names=[],
            ),
            "period_section_plans": [section_plan],
            "period_section_emphasis_plans": [emphasis_plan],
            "subtitle_units": _build_subtitles()[:2],
        },
        AppSettings(llm_model="test-model"),
    )

    assert strategy.seen_section_plan_ids == ["period_001"]
    assert strategy.seen_section_emphasis_plan_ids == ["period_001"]


def test_execute_strategies_preserves_fragment_order_when_parallel(monkeypatch) -> None:
    """并行执行 single-period 策略后，片段顺序仍应与原串行顺序一致。"""

    slow_strategy = _DelayedSinglePeriodStrategy(
        name="ordered_strategy",
        delay_by_period_id={
            "period_001": 0.05,
            "period_002": 0.0,
        },
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([slow_strategy]),
    )

    state = execute_strategies(
        {
            "content_core": ContentCore(periods=_build_periods(), chunks=_build_chunks()),
            "strategy_plan": StrategyPlan(
                period_strategy_map={
                    "period_001": ["ordered_strategy"],
                    "period_002": ["ordered_strategy"],
                },
                global_strategy_names=[],
            ),
            "subtitle_units": _build_subtitles(),
        },
        AppSettings(llm_model="test-model", llm_max_parallel_calls=2),
    )

    assert [fragment.content for fragment in state["strategy_fragments"]] == [
        "ordered_strategy:period_001",
        "ordered_strategy:period_002",
    ]
    assert [fragment.cite_id for fragment in state["strategy_fragments"]] == [
        "F0001",
        "F0002",
    ]


def test_execute_strategies_validates_and_enriches_fragment_source_provenance(
    monkeypatch,
) -> None:
    """执行层应过滤非法 provenance id，并把合法来源富化到 fragment。"""

    strategy = _ProvenanceSinglePeriodStrategy(name="with_provenance")
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([strategy]),
    )

    periods = _build_periods()[:1]
    periods[0] = periods[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="第一页摘要",
                    extracted_text="第一页文字",
                )
            ]
        }
    )

    state = execute_strategies(
        {
            "content_core": ContentCore(periods=periods, chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["with_provenance"]},
                global_strategy_names=[],
            ),
            "subtitle_units": _build_subtitles()[:2],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    fragment = state["strategy_fragments"][0]
    assert fragment.source_subtitle_ids == ["sub_0001"]
    assert fragment.source_slide_ids == ["slide_001"]
    assert [item.subtitle_id for item in fragment.source_subtitles] == ["sub_0001"]
    assert [item.slide_id for item in fragment.source_slides] == ["slide_001"]
    assert any("sub_invalid" in item for item in state["validation_issues"])
    assert any("slide_invalid" in item for item in state["validation_issues"])


def test_execute_strategies_skips_non_core_multi_image_strategy_failure(
    monkeypatch,
) -> None:
    """非核心多图策略失败时应记录警告并跳过，不中断主材料生成。"""

    strategy = _FailingSinglePeriodStrategy(name="faq")
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([strategy]),
    )

    periods = _build_periods()[:1]
    periods[0] = periods[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    slide_type="diagram",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                ),
                SlideUnit(
                    slide_id="slide_002",
                    page_index=2,
                    slide_type="diagram",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                ),
            ]
        }
    )

    state = execute_strategies(
        {
            "content_core": ContentCore(periods=periods, chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["faq"]},
                global_strategy_names=[],
            ),
            "subtitle_units": _build_subtitles()[:2],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model", allow_strategy_slide_images=True),
    )

    assert state["strategy_fragments"] == []
    assert state["generation_warnings"]
    assert state["generation_warnings"] == state["validation_issues"]
    assert "period_001" in state["generation_warnings"][0]
    assert "faq" in state["generation_warnings"][0]
    assert "vision request failed" in state["generation_warnings"][0]


def test_execute_strategies_raises_core_multi_image_strategy_failure(
    monkeypatch,
) -> None:
    """核心多图策略失败仍应抛出，避免正文静默缺失。"""

    strategy = _FailingSinglePeriodStrategy(name="statement")
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([strategy]),
    )

    periods = _build_periods()[:1]
    periods[0] = periods[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    slide_type="diagram",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                ),
                SlideUnit(
                    slide_id="slide_002",
                    page_index=2,
                    slide_type="diagram",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                ),
            ]
        }
    )

    with pytest.raises(RuntimeError, match="vision request failed"):
        execute_strategies(
            {
                "content_core": ContentCore(periods=periods, chunks=_build_chunks()[:1]),
                "strategy_plan": StrategyPlan(
                    period_strategy_map={"period_001": ["statement"]},
                    global_strategy_names=[],
                ),
                "subtitle_units": _build_subtitles()[:2],
                "validation_issues": [],
            },
            AppSettings(llm_model="test-model", allow_strategy_slide_images=True),
        )


def test_execute_strategies_builds_same_context_variant_once_per_period(monkeypatch) -> None:
    """同一 period 内多个策略需要同类上下文时，只应构建一次。"""

    first_strategy = _RecordingSinglePeriodStrategy(
        name="first",
        requires_raw_transcript=True,
        requires_slide_images=True,
    )
    second_strategy = _RecordingSinglePeriodStrategy(
        name="second",
        requires_raw_transcript=True,
        requires_slide_images=True,
    )
    build_calls: list[tuple[bool, bool]] = []
    original_builder = build_single_period_context

    def _recording_builder(
        *,
        period,
        chunks,
        subtitle_lookup,
        include_raw_transcript,
        include_slide_images,
        section_plan=None,
        baseline_fragments=None,
    ):
        build_calls.append((include_raw_transcript, include_slide_images))
        return original_builder(
            period=period,
            chunks=chunks,
            subtitle_lookup=subtitle_lookup,
            include_raw_transcript=include_raw_transcript,
            include_slide_images=include_slide_images,
            section_plan=section_plan,
            baseline_fragments=baseline_fragments,
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_default_strategy_registry",
        lambda settings: StrategyRegistry([first_strategy, second_strategy]),
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.build_single_period_context",
        _recording_builder,
    )

    execute_strategies(
        {
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["first", "second"]},
                global_strategy_names=[],
            ),
            "subtitle_units": _build_subtitles()[:2],
        },
        AppSettings(llm_model="test-model", llm_max_parallel_calls=2),
    )

    assert build_calls == [(True, True)]


def test_base_strategy_only_attaches_graphic_rich_non_other_slide_images(monkeypatch) -> None:
    """策略执行时只应附带非 other 的图形类 slide 图片。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_text",
                    page_index=1,
                    vlm_summary="Text slide",
                    visual_content_type=SlideVisualContentType.TEXT_ONLY,
                    image_path=Path("/tmp/slide_text.png"),
                ),
                SlideUnit(
                    slide_id="slide_graphic",
                    page_index=2,
                    vlm_summary="Graphic slide",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                    image_path=Path("/tmp/slide_graphic.png"),
                ),
                SlideUnit(
                    slide_id="slide_other",
                    page_index=3,
                    vlm_summary="Other slide",
                    slide_type="other",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                    image_path=Path("/tmp/slide_other.png"),
                ),
            ]
        }
    )
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=False,
        include_slide_images=True,
    )
    fake_model = _RecordingVisionModel()
    strategy = _ImageAwareStrategy(
        AppSettings(
            llm_model="test-model",
            llm_cache_enabled=False,
            llm_openai_structured_output_strategy="native",
        )
    )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.build_vision_model",
        lambda settings: fake_model,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.load_slide_image",
        lambda unit: f"bytes-for-{unit.slide_id}".encode(),
    )

    fragments = strategy.run(context)

    assert len(fragments) == 1
    assert fake_model.last_messages is not None
    message = fake_model.last_messages[0]
    assert isinstance(message, HumanMessage)
    assert isinstance(message.content, list)
    image_blocks = [block for block in message.content if block["type"] == "image_url"]
    assert len(image_blocks) == 1
    encoded_graphic_bytes = base64.b64encode(b"bytes-for-slide_graphic").decode("ascii")
    assert image_blocks[0]["image_url"]["url"] == f"data:image/png;base64,{encoded_graphic_bytes}"
    prompt_text_blocks = [block for block in message.content if block["type"] == "text"]
    assert len(prompt_text_blocks) == 1
    assert "Text slide" in prompt_text_blocks[0]["text"]
    assert "Graphic slide" in prompt_text_blocks[0]["text"]
    assert "Other slide" in prompt_text_blocks[0]["text"]


def test_render_artifacts_persists_learning_material(tmp_path: Path) -> None:
    """最终渲染节点应写出 JSON 和 Markdown 两类产物。"""

    content_core = ContentCore(periods=_build_periods(), chunks=_build_chunks())
    state = render_artifacts(
        {
            "output_dir": str(tmp_path),
            "content_core": content_core,
            "course_overview": _build_course_overview(),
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
            "period_section_emphasis_plans": [
                PeriodSectionEmphasisPlan(
                    period_id="period_001",
                    sections=[
                        SectionEmphasisReview(
                            period_id="period_001",
                            section_id="section_period_001_001",
                            emphasis_level="normal",
                            evidence_strength="medium",
                            expansion_budget="normal",
                            allowed_strategy_names=["statement"],
                            disallowed_strategy_names=["quiz"],
                            rationale="常规重点。",
                        )
                    ],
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
    assert state["learning_material"].course_overview is not None
    assert "学习目标" in state["learning_material"].course_overview.content
    assert (tmp_path / "learning_material.json").exists()
    assert (tmp_path / "learning_material.md").exists()
    persisted = json.loads((tmp_path / "learning_material.json").read_text(encoding="utf-8"))
    assert persisted["period_section_emphasis_plans"][0]["sections"][0]["section_id"] == (
        "section_period_001_001"
    )
    assert "课程导读。" in (tmp_path / "learning_material.md").read_text(encoding="utf-8")


def test_render_artifacts_writes_registered_course_scope(tmp_path: Path) -> None:
    """最终产物应使用显式 material_key 写入 course_scope。"""

    project_root = tmp_path
    courses_dir = project_root / "courses"
    courses_dir.mkdir()
    (courses_dir / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "sample": {
                        "name": "测试样例",
                        "system_b_path": "sample",
                        "materials": [
                            {
                                "material_key": "sample_course",
                                "artifact_path": "sample/renamed_sample_course",
                            }
                        ],
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    output_dir = project_root / "artifacts" / "sample" / "renamed_sample_course"
    state = render_artifacts(
        {
            "output_dir": str(output_dir),
            "material_key": "sample_course",
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "course_overview": _build_course_overview(),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["statement"]},
                global_strategy_names=[],
            ),
            "strategy_fragments": [],
            "composed_sections": [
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
                )
            ],
            "subtitle_units": _build_subtitles()[:1],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    assert state["learning_material"].course_scope is not None
    assert state["learning_material"].course_scope.profile_scope_id == "course_category:sample"
    material_payload = json.loads(
        (output_dir / "learning_material.json").read_text(encoding="utf-8")
    )
    assert material_payload["course_scope"]["course_category"] == "sample"


def test_render_artifacts_marks_generation_warnings_in_outputs(tmp_path: Path) -> None:
    """最终产物应显式标注被跳过的非核心策略。"""

    warning = (
        "Non-core multi-image strategy skipped: "
        "period_id=period_001, strategy=faq, error=vision request failed"
    )
    content_core = ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1])

    state = render_artifacts(
        {
            "output_dir": str(tmp_path),
            "content_core": content_core,
            "course_overview": _build_course_overview(),
            "strategy_plan": StrategyPlan(
                period_strategy_map={"period_001": ["statement", "faq"]},
                global_strategy_names=[],
            ),
            "strategy_fragments": [],
            "composed_sections": [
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
            "validation_issues": [warning],
            "generation_warnings": [warning],
        },
        AppSettings(llm_model="test-model"),
    )

    markdown = (tmp_path / "learning_material.md").read_text(encoding="utf-8")
    material_json = (tmp_path / "learning_material.json").read_text(encoding="utf-8")
    assert "## 生成说明" in markdown
    assert warning in markdown
    assert warning in material_json
    assert state["learning_material"].generation_warnings == [warning]


def test_render_artifacts_applies_line_patches_to_markdown(tmp_path: Path) -> None:
    """Markdown 产物应输出 line patch 投影后的正文。"""

    content_core = ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1])
    source_section = ComposedSection(
        section_id="section_period_001_001",
        placement="within_period",
        period_id="period_001",
        order=1,
        content="第一行正文。\n第二行正文。",
        fused=False,
        source_strategy="statement",
        source_tag="exposition",
        content_type="基础陈述",
    )
    material_for_version = LearningMaterial(
        material_id="learning_material_v1",
        title="System A Learning Material Draft",
        content_core=content_core,
        strategy_plan=StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
        sections=[source_section],
    )
    base_version = MaterialLinePatchService().build_latest_projection(material_for_version).version
    patch = LinePatchRecord(
        patch_id="patch_slide_0001",
        batch_id="batch_slide_0001",
        batch_sequence=1,
        patch_sequence=1,
        base_version=base_version,
        result_version=f"{base_version}:slide",
        op="insert_after",
        target=LinePatchTarget(
            period_id="period_001",
            section_id="section_period_001_001",
            start_line=1,
            end_line=1,
        ),
        match=LinePatchMatch(text="第一行正文。"),
        payload=LinePatchPayload(
            kind="markdown",
            content="![PPT 第 1 页](https://viewer.example.com/api/assets?path=slide.png)",
        ),
    )

    render_artifacts(
        {
            "output_dir": str(tmp_path),
            "content_core": content_core,
            "course_overview": _build_course_overview(),
            "strategy_plan": StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
            "strategy_fragments": [],
            "composed_sections": [source_section],
            "line_patches": [patch],
            "subtitle_units": _build_subtitles()[:1],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    markdown = (tmp_path / "learning_material.md").read_text(encoding="utf-8")

    assert "第一行正文。\n![PPT 第 1 页]" in markdown
    assert "https://viewer.example.com/api/assets?path=slide.png" in markdown


def test_render_artifacts_applies_line_patches_to_markdown_output(tmp_path: Path) -> None:
    """Markdown 产物应渲染应用 line patch 后的正文视图。"""

    content_core = ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1])
    base_material = LearningMaterial(
        material_id="learning_material_v1",
        title="测试材料",
        content_core=content_core,
        strategy_plan=StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
        sections=[
            ComposedSection(
                section_id="section_period_001_001",
                placement="within_period",
                period_id="period_001",
                order=1,
                content="第一行正文。\n第二行正文。",
                fused=False,
                source_strategy="statement",
                source_tag="exposition",
                content_type="基础陈述",
            )
        ],
    )
    batch = MaterialLinePatchService().build_patch_batch(
        material=base_material,
        batch_id="ppt_batch_0001",
        batch_sequence=1,
        requests=[
            LinePatchRequest(
                op="insert_after",
                target=LinePatchTarget(
                    period_id="period_001",
                    section_id="section_period_001_001",
                    start_line=1,
                    end_line=1,
                ),
                match=LinePatchMatch(text="第一行正文。"),
                payload=LinePatchPayload(
                    kind="markdown",
                    content="![PPT 第 1 页](https://viewer.example.com/s1.png)\n\n*图示说明。*",
                    slide_id="slide_0001",
                ),
            )
        ],
    )

    render_artifacts(
        {
            "output_dir": str(tmp_path),
            "content_core": content_core,
            "course_overview": _build_course_overview(),
            "strategy_plan": StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
            "strategy_fragments": [],
            "composed_sections": base_material.sections,
            "line_patches": list(batch.patches),
            "subtitle_units": _build_subtitles()[:1],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    markdown = (tmp_path / "learning_material.md").read_text(encoding="utf-8")

    assert "第一行正文。\n![PPT 第 1 页](https://viewer.example.com/s1.png)" in markdown
    assert "*图示说明。*" in markdown


def test_insert_ppt_line_patches_invokes_period_local_agent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PPT 插入节点应按 period 调用 LLM，并把输出持久化为 line patches。"""

    image_path = Path("cache/slides/slide_0001.png")
    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_0001",
                    page_index=1,
                    image_path=image_path,
                    vlm_summary="展示共轭相乘整理复数分式。",
                    formula_notes=["z/(a+bi)"],
                    slide_type="content",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                )
            ]
        }
    )
    composed_section = ComposedSection(
        section_id="section_period_001_001",
        placement="within_period",
        period_id="period_001",
        order=1,
        content="第一行正文。\n同时乘以分母的共轭。",
        fused=False,
        source_strategy="statement",
        source_tag="exposition",
        content_type="基础陈述",
    )
    calls: list[dict] = []

    def _fake_invoke(**kwargs):
        """捕获 PPT 插入 LLM 调用并返回单条插入计划。"""

        calls.append(kwargs)
        assert kwargs["operation_name"] == "ppt_line_insertion"
        assert kwargs["cache_input_payload"]["period_id"] == "period_001"
        prompt = kwargs["cache_input_payload"]["prompt"]
        assert "section_period_001_001" in prompt
        assert "line 2" in prompt
        assert "slide_0001" in prompt
        assert "只在当前 period" in prompt
        assert "PPT 已经按 period 分类" in prompt
        return LLMPPTLineInsertionResponse.model_validate(
            {
                "insertions": [
                    {
                        "op": "insert_after",
                        "target": {
                            "period_id": "period_001",
                            "section_id": "section_period_001_001",
                            "start_line": 2,
                            "end_line": 2,
                        },
                        "match_text": "同时乘以分母的共轭。",
                        "markdown": (
                            "![PPT 第 1 页：共轭整理]"
                            "(https://viewer.example.com/api/assets?path=cache/slides/slide_0001.png)"
                        ),
                        "slide_id": "slide_0001",
                        "slide_url": (
                            "https://viewer.example.com/api/assets?path=cache/slides/slide_0001.png"
                        ),
                        "reason": "该页直接展示共轭相乘步骤。",
                    }
                ]
            }
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    result = insert_ppt_line_patches(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
            "composed_sections": [composed_section],
            "validation_issues": [],
        },
        AppSettings(
            llm_model="test-model",
            llm_cache_enabled=False,
            public_asset_base_url="https://viewer.example.com",
        ),
    )

    assert len(calls) == 1
    assert len(result["line_patches"]) == 1
    patch = result["line_patches"][0]
    assert patch.payload.kind == "markdown"
    assert patch.payload.slide_id == "slide_0001"
    assert "https://viewer.example.com/api/assets?path=cache/slides/slide_0001.png" in (
        patch.payload.content or ""
    )
    assert result["validation_issues"] == []


def test_insert_ppt_line_patches_skips_when_no_insertable_slides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """没有可插入 PPT 时，节点不应调用模型且应保持空 patch。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [SlideUnit(slide_id="slide_title", page_index=1, slide_type="title")]
        }
    )
    composed_section = ComposedSection(
        section_id="section_period_001_001",
        placement="within_period",
        period_id="period_001",
        order=1,
        content="第一行正文。",
        fused=False,
        source_strategy="statement",
        source_tag="exposition",
        content_type="基础陈述",
    )

    def _unexpected_invoke(**kwargs):
        """低价值 PPT 被过滤后不应触发 LLM。"""

        raise AssertionError("ppt_line_insertion should not be invoked")

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _unexpected_invoke,
    )

    result = insert_ppt_line_patches(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
            "composed_sections": [composed_section],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    assert result["line_patches"] == []
    assert result["validation_issues"] == []


def test_insert_ppt_line_patches_rejects_unknown_slide_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LLM 若输出非候选图片 URL，当前 period batch 应被拒绝。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_0001",
                    page_index=1,
                    image_path=Path("cache/slides/slide_0001.png"),
                    vlm_summary="展示关键图示。",
                    slide_type="content",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                )
            ]
        }
    )
    composed_section = ComposedSection(
        section_id="section_period_001_001",
        placement="within_period",
        period_id="period_001",
        order=1,
        content="第一行正文。",
        fused=False,
        source_strategy="statement",
        source_tag="exposition",
        content_type="基础陈述",
    )

    def _fake_invoke(**kwargs):
        """返回一个图片 URL 不属于候选集的插入计划。"""

        return LLMPPTLineInsertionResponse.model_validate(
            {
                "insertions": [
                    {
                        "op": "insert_after",
                        "target": {
                            "period_id": "period_001",
                            "section_id": "section_period_001_001",
                            "start_line": 1,
                            "end_line": 1,
                        },
                        "match_text": "第一行正文。",
                        "markdown": "![PPT 第 1 页](https://viewer.example.com/api/assets?path=other.png)",
                        "slide_id": "slide_0001",
                        "slide_url": "https://viewer.example.com/api/assets?path=other.png",
                        "reason": "测试非法 URL。",
                    }
                ]
            }
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    result = insert_ppt_line_patches(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
            "composed_sections": [composed_section],
            "validation_issues": [],
        },
        AppSettings(
            llm_model="test-model",
            llm_cache_enabled=False,
            public_asset_base_url="https://viewer.example.com",
        ),
    )

    assert result["line_patches"] == []
    assert any("slide URL is not a candidate" in item for item in result["validation_issues"])


def test_insert_ppt_line_patches_uses_snapshot_text_when_llm_match_text_drifts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PPT 插入应以已校验行坐标的快照文本兜底，避免摘抄漂移拒绝整批。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_0001",
                    page_index=1,
                    image_path=Path("cache/slides/slide_0001.png"),
                    vlm_summary="展示单位圆对应傅里叶变换。",
                    slide_type="content",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                )
            ]
        }
    )
    target_line = (
        "要回答这个问题，我们需要回到 Z 变换与傅里叶变换的定义。当我们在 Z 变换"
        "中令复变量位于单位圆上时，它就化简为了离散时间傅里叶变换。"
    )
    composed_section = ComposedSection(
        section_id="section_period_001_001",
        placement="within_period",
        period_id="period_001",
        order=1,
        content=f"### 为什么是单位圆？\n\n{target_line}",
        fused=False,
        source_strategy="statement",
        source_tag="exposition",
        content_type="基础陈述",
    )

    def _fake_invoke(**kwargs):
        """返回行号正确但 match_text 少抄行首的插入计划。"""

        slide_url = "https://viewer.example.com/api/assets?path=cache/slides/slide_0001.png"
        return LLMPPTLineInsertionResponse.model_validate(
            {
                "insertions": [
                    {
                        "op": "insert_after",
                        "target": {
                            "period_id": "period_001",
                            "section_id": "section_period_001_001",
                            "start_line": 3,
                            "end_line": 3,
                        },
                        "match_text": "当我们在 Z 变换中令复变量位于单位圆上时，它就化简为了离散时间傅里叶变换。",
                        "markdown": f"![PPT 第 1 页]({slide_url})",
                        "slide_id": "slide_0001",
                        "slide_url": slide_url,
                        "reason": "测试摘抄漂移。",
                    }
                ]
            }
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    result = insert_ppt_line_patches(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_plan": StrategyPlan(period_strategy_map={"period_001": ["statement"]}),
            "composed_sections": [composed_section],
            "validation_issues": [],
        },
        AppSettings(
            llm_model="test-model",
            llm_cache_enabled=False,
            public_asset_base_url="https://viewer.example.com",
        ),
    )

    assert len(result["line_patches"]) == 1
    assert result["line_patches"][0].match.text == target_line
    assert result["validation_issues"] == []


def test_assembly_subgraph_places_ppt_line_insertion_before_render() -> None:
    """assembly 子图应按 section review、composition 和渲染顺序执行关键节点。"""

    builder_source = Path("src/study_content_opt/system_a/graphs/assembly/builder.py").read_text(
        encoding="utf-8"
    )

    assert builder_source.index('"build_period_section_plan"') < builder_source.index(
        '"review_period_section_emphasis"'
    )
    assert builder_source.index('"review_period_section_emphasis"') < builder_source.index(
        '"orchestrate_strategies"'
    )
    assert builder_source.index('"compose_fragments"') < builder_source.index(
        '"insert_ppt_line_patches"'
    )
    assert builder_source.index('"insert_ppt_line_patches"') < builder_source.index(
        '"render_artifacts"'
    )


def test_compose_fragments_collects_period_local_issues_in_order(monkeypatch) -> None:
    """period 级结构润色并行后，仍应按 period 顺序归并段落和局部问题。"""

    periods = _build_periods()
    fragments = [
        StrategyFragment(
            strategy_name="statement",
            period_id="period_001",
            content_type="基础陈述",
            source_tag="statement",
            content="第一段片段。",
        ),
        StrategyFragment(
            strategy_name="statement",
            period_id="period_002",
            content_type="基础陈述",
            source_tag="statement",
            content="第二段片段。",
        ),
    ]

    def _fake_compose(*, period, fragments, registry, settings, issues):
        if period.period_id == "period_001":
            issues.append("period_001 回退到机械映射。")
        return [
            ComposedSection(
                section_id=f"section_{period.period_id}_001",
                placement="within_period",
                period_id=period.period_id,
                order=1,
                content=f"{period.period_id}: {fragments[0].content}",
                fused=False,
                source_strategy="statement",
                source_tag="statement",
                content_type="基础陈述",
            )
        ]

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.compose_within_period_fragments_with_llm",
        _fake_compose,
    )

    state = compose_fragments(
        {
            "content_core": ContentCore(periods=periods, chunks=_build_chunks()),
            "strategy_fragments": fragments,
            "validation_issues": ["已有问题"],
        },
        AppSettings(llm_model="test-model", llm_max_parallel_calls=2),
    )

    assert [section.period_id for section in state["composed_sections"]] == [
        "period_001",
        "period_002",
    ]
    assert state["validation_issues"] == [
        "已有问题",
        "period_001 回退到机械映射。",
    ]


def test_compose_fragments_uses_planned_sections_without_recutting(monkeypatch) -> None:
    """存在 section plan 时，composition 应按 planned section 一一产出最终 section。"""

    period = _build_periods()[0]
    plan = PeriodSectionPlan(
        period_id=period.period_id,
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id=period.period_id,
                order=1,
                title="第一锚点",
                learning_goal="理解第一步。",
                section_role="orientation",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="第一步先定位问题。",
            ),
            PlannedSection(
                section_id="section_period_001_002",
                period_id=period.period_id,
                order=2,
                title="第二锚点",
                learning_goal="理解第二步。",
                section_role="exposition",
                source_subtitle_ids=["sub_0002"],
                boundary_rationale="第二步展开主体解释。",
            ),
        ],
    )
    contributions = [
        SectionContribution(
            contribution_id="C0001",
            period_id=period.period_id,
            section_id="section_period_001_001",
            strategy_name="statement",
            contribution_role="mainline",
            content="第一段贡献。",
        )
    ]

    def _fake_compose_section(
        *, period, planned_section, contributions, registry, settings, issues
    ):
        return ComposedSection(
            section_id=planned_section.section_id,
            placement="within_period",
            period_id=period.period_id,
            order=planned_section.order,
            content=f"### {planned_section.title}\n\n{planned_section.learning_goal}",
            fused=False,
            content_type=planned_section.section_role,
            planned_section_id=planned_section.section_id,
            source_contribution_ids=[item.contribution_id for item in contributions],
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.compose_section_contributions_with_llm",
        _fake_compose_section,
    )

    state = compose_fragments(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_fragments": [],
            "period_section_plans": [plan],
            "section_contributions": contributions,
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    assert [section.section_id for section in state["composed_sections"]] == [
        "section_period_001_001",
        "section_period_001_002",
    ]
    assert [section.planned_section_id for section in state["composed_sections"]] == [
        "section_period_001_001",
        "section_period_001_002",
    ]


def test_compose_empty_planned_section_preserves_section_source_range() -> None:
    """空 contribution 的 planned section 仍应保留 section 级来源范围。"""

    period = _build_periods()[0]
    planned_section = PlannedSection(
        section_id="section_period_001_001",
        period_id=period.period_id,
        order=1,
        title="非连续字幕锚点",
        learning_goal="理解规划 section 覆盖的原始资料。",
        section_role="orientation",
        source_subtitle_ids=["sub_0001", "sub_0003"],
        source_slide_ids=["slide_0001"],
        boundary_rationale="测试显式来源列表不能被空 contribution 丢弃。",
    )

    section = compose_section_contributions_with_llm(
        period=period,
        planned_section=planned_section,
        contributions=[],
        registry=build_default_strategy_registry(AppSettings(llm_model="test-model")),
        settings=AppSettings(llm_model="test-model"),
    )

    assert section.source_subtitle_ids == ["sub_0001", "sub_0003"]
    assert section.source_slide_ids == ["slide_0001"]
    assert section.source_fragment_ids == []


def test_compose_fragments_records_unassigned_section_contribution(monkeypatch) -> None:
    """无法归属 planned section 的 contribution 应记录 validation issue。"""

    period = _build_periods()[0]
    plan = PeriodSectionPlan(
        period_id=period.period_id,
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id=period.period_id,
                order=1,
                title="第一锚点",
                learning_goal="理解第一步。",
                section_role="orientation",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="第一步先定位问题。",
            )
        ],
    )
    contributions = [
        SectionContribution(
            contribution_id="C9999",
            period_id=period.period_id,
            section_id="section_missing",
            strategy_name="statement",
            contribution_role="mainline",
            content="无法归属的贡献。",
        )
    ]

    def _fake_compose_section(
        *, period, planned_section, contributions, registry, settings, issues
    ):
        return ComposedSection(
            section_id=planned_section.section_id,
            placement="within_period",
            period_id=period.period_id,
            order=planned_section.order,
            content="### 第一锚点\n\n正文",
            fused=False,
            planned_section_id=planned_section.section_id,
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.compose_section_contributions_with_llm",
        _fake_compose_section,
    )

    state = compose_fragments(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_fragments": [],
            "period_section_plans": [plan],
            "section_contributions": contributions,
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    assert any("C9999" in item and "section_missing" in item for item in state["validation_issues"])


def test_compose_fragments_filters_low_budget_contributions_before_composer(
    monkeypatch,
) -> None:
    """compose 前应按 emphasis review 过滤低预算 section 的越界 contribution。"""

    period = _build_periods()[0]
    plan = PeriodSectionPlan(
        period_id=period.period_id,
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id=period.period_id,
                order=1,
                title="等待练习",
                learning_goal="知道这里无需展开。",
                section_role="application",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="课堂等待练习。",
            )
        ],
    )
    emphasis_plan = PeriodSectionEmphasisPlan(
        period_id=period.period_id,
        sections=[
            SectionEmphasisReview(
                period_id=period.period_id,
                section_id="section_period_001_001",
                emphasis_level="low",
                evidence_strength="weak",
                expansion_budget="skip",
                allowed_strategy_names=["statement"],
                disallowed_strategy_names=["worked_example"],
                rationale="老师只是让学生练习等待。",
            )
        ],
    )
    contributions = [
        SectionContribution(
            contribution_id="C0001",
            period_id=period.period_id,
            section_id="section_period_001_001",
            strategy_name="worked_example",
            contribution_role="example",
            content="不应进入 composer。",
        )
    ]
    seen_contribution_ids: list[str] = []

    def _fake_compose_section(
        *, period, planned_section, contributions, registry, settings, issues
    ):
        seen_contribution_ids.extend(item.contribution_id for item in contributions)
        return ComposedSection(
            section_id=planned_section.section_id,
            placement="within_period",
            period_id=period.period_id,
            order=planned_section.order,
            content="### 等待练习\n\n占位正文。",
            fused=False,
            planned_section_id=planned_section.section_id,
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.compose_section_contributions_with_llm",
        _fake_compose_section,
    )

    state = compose_fragments(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_fragments": [],
            "period_section_plans": [plan],
            "period_section_emphasis_plans": [emphasis_plan],
            "section_contributions": contributions,
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    assert seen_contribution_ids == []
    assert any("skip budget" in item for item in state["validation_issues"])


def test_compose_fragments_turns_interactive_fragments_into_adaptive_blocks() -> None:
    """结构化 quiz fragment 应只保留给 interactive block 通道。"""

    period = _build_periods()[0]
    quiz_fragment = StrategyFragment(
        cite_id="F0001",
        strategy_name="quiz",
        period_id=period.period_id,
        content_type="快速理解检查",
        source_tag="quiz",
        content="练习卡内容。",
        composition_mode="preserve_as_interactive_block",
        structured_payload=QuizStructuredPayload(
            title="检查自由度理解",
            questions=[
                QuizQuestionPayload(
                    question_id="q1",
                    prompt="自由度主要描述什么？",
                    options=[
                        QuizOptionPayload(option_id="A", text="独立变量个数"),
                        QuizOptionPayload(option_id="B", text="样本总数"),
                    ],
                    correct_option_id="A",
                    explanation="自由度描述系统状态所需的独立变量个数。",
                )
            ],
        ),
    )

    state = compose_fragments(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()[:1]),
            "strategy_fragments": [quiz_fragment],
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model"),
    )

    assert state["composed_sections"] == []
    assert state["adaptive_period_blocks"] == []


def test_compose_fragments_marks_composition_failure_unacceptable(monkeypatch) -> None:
    """单个 period 组合失败时应聚合 issue 并标记最终产物不可接受。"""

    periods = _build_periods()
    fragments = [
        StrategyFragment(
            strategy_name="statement",
            period_id="period_001",
            content_type="基础陈述",
            source_tag="statement",
            content="第一段片段。",
        ),
        StrategyFragment(
            strategy_name="statement",
            period_id="period_002",
            content_type="基础陈述",
            source_tag="statement",
            content="第二段片段。",
        ),
    ]

    def _fake_compose(*, period, fragments, registry, settings, issues):
        if period.period_id == "period_001":
            raise CompositionFailureError(
                period_id=period.period_id,
                fragment_count=len(fragments),
                stage="response_validation",
                reason="LLM-B composition returned no usable sections.",
            )
        return [
            ComposedSection(
                section_id=f"section_{period.period_id}_001",
                placement="within_period",
                period_id=period.period_id,
                order=1,
                content=f"{period.period_id}: {fragments[0].content}",
                fused=False,
                source_strategy="statement",
                source_tag="statement",
                content_type="基础陈述",
            )
        ]

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.compose_within_period_fragments_with_llm",
        _fake_compose,
    )

    state = compose_fragments(
        {
            "content_core": ContentCore(periods=periods, chunks=_build_chunks()),
            "strategy_fragments": fragments,
            "validation_issues": [],
        },
        AppSettings(llm_model="test-model", llm_max_parallel_calls=2),
    )

    assert state["composition_failed"] is True
    assert [section.period_id for section in state["composed_sections"]] == ["period_002"]
    assert any("period_001" in item for item in state["validation_issues"])
    assert any("response_validation" in item for item in state["validation_issues"])


def test_render_artifacts_rejects_composition_failed_state(tmp_path: Path) -> None:
    """composition_failed 状态不得落盘为成功学习材料。"""

    with pytest.raises(RuntimeError, match="composition failed"):
        render_artifacts(
            {
                "output_dir": str(tmp_path),
                "content_core": ContentCore(periods=_build_periods(), chunks=_build_chunks()),
                "course_overview": _build_course_overview(),
                "strategy_plan": StrategyPlan(
                    period_strategy_map={"period_001": ["statement"]},
                    global_strategy_names=[],
                ),
                "strategy_fragments": [],
                "composed_sections": [],
                "composition_failed": True,
                "validation_issues": [
                    "Composition failure for period 'period_001': response_validation.",
                ],
                "subtitle_units": _build_subtitles(),
            },
            AppSettings(llm_model="test-model"),
        )

    assert not (tmp_path / "learning_material.json").exists()
    issues_path = tmp_path / "validation_issues.json"
    assert issues_path.exists()
    assert "period_001" in issues_path.read_text(encoding="utf-8")


def test_render_artifacts_rejects_missing_course_overview(tmp_path: Path) -> None:
    """新产物缺少课程梗概时应显式失败。"""

    with pytest.raises(RuntimeError, match="Course overview is required"):
        render_artifacts(
            {
                "output_dir": str(tmp_path),
                "content_core": ContentCore(periods=_build_periods(), chunks=_build_chunks()),
                "strategy_plan": StrategyPlan(
                    period_strategy_map={"period_001": ["statement"]},
                    global_strategy_names=[],
                ),
                "strategy_fragments": [],
                "composed_sections": [
                    ComposedSection(
                        section_id="section_period_001_001",
                        placement="within_period",
                        period_id="period_001",
                        order=1,
                        content="第一段正文。",
                        fused=False,
                    )
                ],
                "validation_issues": [],
            },
            AppSettings(llm_model="test-model"),
        )

    assert not (tmp_path / "learning_material.json").exists()


def test_render_artifacts_writes_period_metadata_metrics(tmp_path: Path) -> None:
    """最终学习材料应为每个 period 落盘 period metadata/metrics。"""

    state = render_artifacts(
        {
            "output_dir": str(tmp_path),
            "content_core": ContentCore(periods=_build_periods(), chunks=_build_chunks()),
            "course_overview": _build_course_overview(),
            "strategy_plan": StrategyPlan(
                period_strategy_map={
                    "period_001": ["statement"],
                    "period_002": ["statement"],
                },
                global_strategy_names=[],
            ),
            "strategy_fragments": [
                StrategyFragment(
                    cite_id="F0001",
                    strategy_name="statement",
                    period_id="period_001",
                    content_type="基础陈述",
                    source_tag="statement",
                    content="第一段片段。",
                ),
                StrategyFragment(
                    cite_id="F0002",
                    strategy_name="statement",
                    period_id="period_002",
                    content_type="基础陈述",
                    source_tag="statement",
                    content="第二段片段。",
                ),
            ],
            "composed_sections": [
                ComposedSection(
                    section_id="section_period_001_001",
                    placement="within_period",
                    period_id="period_001",
                    order=1,
                    content="### 标题\n\n第一段内容。",
                    content_with_cite="### 标题\n\n第一段内容。[cite:F0001]",
                    fused=False,
                    source_strategy="statement",
                    source_tag="statement",
                    content_type="基础陈述",
                    source_fragment_ids=["F0001"],
                ),
                ComposedSection(
                    section_id="section_period_002_001",
                    placement="within_period",
                    period_id="period_002",
                    order=2,
                    content="Alpha beta 2024.",
                    fused=False,
                    source_strategy="statement",
                    source_tag="statement",
                    content_type="基础陈述",
                    source_fragment_ids=["F0002"],
                ),
            ],
            "subtitle_units": _build_subtitles(),
            "validation_issues": [],
        },
        AppSettings(
            llm_model="test-model",
            period_metadata_estimated_units_per_second=2.0,
        ),
    )

    learning_material = state["learning_material"]
    assert isinstance(learning_material, LearningMaterial)
    assert [item.period_id for item in learning_material.period_metadata] == [
        "period_001",
        "period_002",
    ]
    assert learning_material.period_metadata[0].actual_duration_seconds == 20.0
    assert learning_material.period_metadata[0].output_text_unit_count == 7
    assert learning_material.period_metadata[0].estimated_duration_seconds == 3.5
    assert learning_material.period_metadata[0].text_count_method == "plain_text_mixed_units_v1"
    assert (
        learning_material.period_metadata[0].duration_estimation_method
        == "fixed_rate_plain_text_mixed_units_v1"
    )
    assert learning_material.period_metadata[1].output_text_unit_count == 3


def test_build_strategy_execution_prompt_includes_style_instruction() -> None:
    """策略执行 prompt 应拼接可配置的文风约束。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = build_strategy_execution_prompt(
        strategy_name="statement",
        description="test",
        applicability_hint="test",
        source_tag="test",
        task_instruction="生成测试内容。",
        context=context,
        style_instruction="不要分点回复，写成有层次的一段话。",
    )

    assert "## 文风要求" in prompt
    assert "不要分点回复，写成有层次的一段话。" in prompt
    assert "禁止把公式放进 ```markdown```、```tex``` 或其他 fenced code block" in prompt
    assert "先提炼老师这一段真正想推进的思路" in prompt
    assert "每一处展开都必须明确说明这是补充说明、相关背景或帮助理解，不是本节重点" in prompt
    assert "不要把老师只是顺带提到的内容写成新的主线" in prompt
    assert "source_subtitle_ids" in prompt
    assert "source_slide_ids" in prompt
    assert "subtitle_id: sub_0001" in prompt


def test_faq_strategy_uses_model_specific_writing_style_configuration() -> None:
    """FAQ 策略应按路由解析文风，Gemini 显式空配置不注入文风。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="第一页摘要",
                    extracted_text="第一页文字",
                )
            ]
        }
    )
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )
    settings = AppSettings(
        llm_model="gpt-5.4-high",
        llm_writing_style_prompt="不要分点回复，写成有层次的一段话。",
        llm_writing_style_prompts=LLMWritingStylePrompts(
            providers={
                "openai": "不要分点回复，写成有层次的一段话。",
                "google_genai": "",
            }
        ),
        llm_operation_overrides={
            "strategy_execution_text_faq": LLMOperationOverride(
                provider="google_genai",
                model="gemini-3.1-pro",
            )
        },
        _env_file=None,
    )

    prompt = FAQStrategy(settings).build_prompt(context)

    assert "## 文风要求" not in prompt
    assert "不要分点回复，写成有层次的一段话。" not in prompt

    openai_prompt = FAQStrategy(
        AppSettings(
            llm_model="gpt-5.4-high",
            llm_writing_style_prompts=LLMWritingStylePrompts(
                providers={
                    "openai": "不要分点回复，写成有层次的一段话。",
                    "google_genai": "",
                }
            ),
            _env_file=None,
        )
    ).build_prompt(context)
    assert "## 文风要求" in openai_prompt
    assert "不要分点回复，写成有层次的一段话。" in openai_prompt


def test_period_summary_is_preserved_in_period_and_context() -> None:
    """period 摘要应作为稳定字段保留，并进入策略上下文。"""

    period = Period.model_validate(
        {
            "period_id": "period_001",
            "start_ts": 0.0,
            "end_ts": 20.0,
            "title": "第一段",
            "teaching_goal": "介绍核心概念",
            "period_summary": "这一段先定义核心概念，再说明它为什么重要，帮助学生建立后续学习所需的共同语言和目标感。",
            "boundary_reason": "test",
            "confidence": 0.9,
            "subtitle_ids": ["sub_0001", "sub_0002"],
        }
    )
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}

    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    assert period.model_dump(mode="json")["period_summary"].startswith("这一段先定义核心概念")
    assert context.content_briefs.period_summary == period.period_summary


def test_period_summary_prompt_includes_json_object_example() -> None:
    """Period 摘要 prompt 应给出 JSON 对象示例，避免模型返回裸文本。"""

    period = _build_periods()[0]
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = build_period_summary_prompt(context)

    assert '"summary"' in prompt
    assert '{\n  "summary":' in prompt
    assert "不要只返回裸摘要文本" in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_faq_strategy_prompt_uses_same_provenance_contract() -> None:
    """FAQ prompt 应与其他普通策略共用 provenance 输出约束。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="第一页摘要",
                    extracted_text="第一页文字",
                )
            ]
        }
    )
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = FAQStrategy(AppSettings(llm_model="test-model")).build_prompt(context)

    assert "source_subtitle_ids" in prompt
    assert "source_slide_ids" in prompt
    assert "subtitle_id: sub_0001" in prompt
    assert "slide_id: slide_001" in prompt
    assert '"question"' in prompt
    assert '"answer"' in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_faq_strategy_limits_fragment_count_in_prompt_and_schema() -> None:
    """FAQ 策略应把单次结构化输出限制在最多三个问答片段。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    period = _build_periods()[0]
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = FAQStrategy(AppSettings(llm_model="test-model")).build_prompt(context)

    assert "生成 1 到 3 个 FAQ fragments" in prompt
    assert "生成 1 到 8 个 FAQ fragments" not in prompt
    with pytest.raises(ValidationError):
        LLMFAQStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "概念辨析问答",
                    "question": f"问题 {index}",
                    "answer": "测试答案。",
                }
                for index in range(4)
            ]
        )


def test_default_strategy_limits_fragment_count_in_prompt_and_schema() -> None:
    """普通教学策略应把 GPT 单次结构化输出限制在最多四个片段。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    period = _build_periods()[0]
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = build_strategy_execution_prompt(
        strategy_name="statement",
        description="测试策略",
        applicability_hint="测试使用。",
        source_tag="statement",
        task_instruction="围绕当前 period 生成基础讲解。",
        context=context,
    )

    assert "返回 1 到 4 个 fragments" in prompt
    assert "返回 1 到 8 个 fragments" not in prompt
    assert "`section_id` 只是内容归属锚点，不表示必须覆盖所有 section" in prompt

    LLMStrategyFragmentResponse(
        fragments=[
            {
                "content_type": "基础陈述",
                "content": f"测试正文 {index}。",
            }
            for index in range(4)
        ]
    )
    with pytest.raises(ValidationError):
        LLMStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "基础陈述",
                    "content": f"测试正文 {index}。",
                }
                for index in range(5)
            ]
        )


def test_build_within_period_composition_prompt_includes_style_instruction() -> None:
    """结构润色 prompt 应复用文风约束，并显式要求去重与 Markdown 分层。"""

    prompt = build_within_period_composition_prompt(
        period_id="period_001",
        period_title="第一段",
        teaching_goal="介绍核心概念",
        fragment_text="测试片段",
        integration_hint_text="- 统一语气",
        style_instruction="不要使用破折号，不要频繁使用双引号。",
    )

    assert "## 文风要求" in prompt
    assert "不要使用破折号，不要频繁使用双引号。" in prompt
    assert "先提炼老师这一段真正想推进的思路" in prompt
    assert "补充说明、相关背景或帮助理解，不是本节重点" in prompt
    assert "正文的首要任务是组织学习主线" in prompt
    assert "不必把所有补充细节都展开在正文里" in prompt
    assert "不要为了保留片段边界而生成过多只对应单个 cite 的 section" in prompt
    assert "优先把语义相近、服务同一理解目标的片段融合成更少但更完整的 section" in prompt
    assert "必须使用有层次的 Markdown 输出" in prompt
    assert "[cite:F0001]" in prompt
    assert "每个自然段至少以一个 cite 结尾" in prompt
    assert "禁止把公式放进 ```markdown```、```tex``` 或其他 fenced code block" in prompt
    assert '"sections"' in prompt
    assert '"fused"' in prompt
    assert '"source_strategy"' in prompt
    assert '"source_tag"' in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_build_within_period_composition_prompt_preserves_intuitive_explanations() -> None:
    """结构润色 prompt 应保护直观解释片段，避免被压缩成公式讲解。"""

    prompt = build_within_period_composition_prompt(
        period_id="period_001",
        period_title="第一段",
        teaching_goal="理解核心公式",
        fragment_text=(
            "- cite_id: F0001\n"
            "  strategy_name: intuitive_explanation\n"
            "  source_tag: intuitive_explanation\n"
            "  content_type: 直观图景\n"
            "  content:\n"
            "想象系统像一个会回响的房间。"
        ),
        integration_hint_text="- 直观解释要保留为可见的心理模型。",
    )

    assert "直观解释片段不能只被压缩成公式讲解" in prompt
    assert "至少保留一个可见的直观图景、心理模型、物理画面或合理类比" in prompt
    assert "如果输入包含 `strategy_name: intuitive_explanation`" in prompt


def test_build_section_composition_prompt_requires_information_point_preservation() -> None:
    """section 润色 prompt 应要求保留所有独立信息点，只允许去重。"""

    prompt = build_section_composition_prompt(
        period_id="period_001",
        period_title="第一段",
        planned_section_text="- section_id: section_period_001_001",
        contribution_text="- cite_id: F0001\n  content:\n解释 A",
        integration_hint_text="- 保持主线",
        style_instruction="保持口语化。",
    )

    assert "你的任务不是改写文风，也不是重新摘要" in prompt
    assert "只允许做三类操作：重排现有片段、增加过渡句、补充必要的连接性说明" in prompt
    assert "不得改写、压缩、删减、替换或重述任何 fragment 原文内容" in prompt
    assert "每个 contribution 的独立信息点都必须在最终正文中可见" in prompt
    assert "只有重复或近重复表达可以通过并列排列来减少重复感" in prompt
    assert "每个输入 contribution 对应的 cite id 都必须至少出现一次" in prompt
    assert "保持口语化。" in prompt


def test_compose_section_contributions_warns_when_input_cite_is_not_covered(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """section 润色缺少输入 cite 覆盖时应记录告警但不中断流程。"""

    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
    )
    period = _build_periods()[0]
    planned_section = PlannedSection(
        section_id="section_period_001_001",
        period_id=period.period_id,
        order=1,
        title="第一锚点",
        learning_goal="理解第一步。",
        section_role="exposition",
        source_subtitle_ids=["sub_0001", "sub_0002"],
        boundary_rationale="第一步展开主体解释。",
    )
    contributions = [
        SectionContribution(
            contribution_id="C0001",
            period_id=period.period_id,
            section_id=planned_section.section_id,
            strategy_name="statement",
            contribution_role="mainline",
            content="第一段贡献。",
            source_fragment_ids=["F0001"],
        ),
        SectionContribution(
            contribution_id="C0002",
            period_id=period.period_id,
            section_id=planned_section.section_id,
            strategy_name="intuitive_explanation",
            contribution_role="supplement",
            content="第二段贡献有独立直观图景。",
            source_fragment_ids=["F0002"],
        ),
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        """模拟 LLM-B 漏掉一个输入 cite 的输出。"""

        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "### 第一锚点\n\n只保留第一段贡献。[cite:F0001]",
                    "content_type": "正文",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    section = compose_section_contributions_with_llm(
        period=period,
        planned_section=planned_section,
        contributions=contributions,
        registry=build_default_strategy_registry(settings),
        settings=settings,
        issues=issues,
    )

    assert section.source_fragment_ids == ["F0001"]
    assert any(
        "Section composition did not cite all input fragments" in item
        and "section_period_001_001" in item
        and "F0002" in item
        for item in issues
    )


def test_split_orchestration_prompts_separate_period_and_global_responsibilities() -> None:
    """拆分后的策略编排 prompt 应区分 period 级和全局职责。"""

    period_prompt = build_period_strategy_orchestration_prompt(
        period_brief_text="period_001: 导论",
        strategy_catalog_text="statement, multi_perspective",
        optional_strategy_catalog_text="faq",
    )
    global_prompt = build_global_strategy_orchestration_prompt(
        period_brief_text="period_001: 导论\nperiod_002: 总结",
        global_strategy_catalog_text="overview",
    )

    assert "只阅读当前这一个 period" in period_prompt
    assert "不要返回 global_strategy_names" in period_prompt
    assert '"period_exclusions"' in period_prompt
    assert '"period_inclusions"' in period_prompt
    assert '"global_strategy_names"' not in period_prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in period_prompt

    assert "只判断是否需要执行全局 all_periods 策略" in global_prompt
    assert "不要返回 period_exclusions 或 period_inclusions" in global_prompt
    assert '"global_strategy_names"' in global_prompt
    assert '"period_exclusions"' not in global_prompt
    assert '"period_inclusions"' not in global_prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in global_prompt


def test_sanitize_markdown_text_only_converts_pure_formula_fences() -> None:
    """Markdown 清洗应修复纯公式 code fence，但不能误伤普通代码块。"""

    source = (
        "页面给出 \x07u_r 的变化关系。\n\n"
        "```markdown\n"
        "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
        "\\qquad\n"
        "\\dot{\\mathbf{u}}_\\theta = -\\dot\\theta\\,\\mathbf{u}_r\n"
        "```\n\n"
        "```python\n"
        "print('hello')\n"
        "```\n"
    )

    sanitized = sanitize_markdown_text(source)

    assert "\x07" not in sanitized
    assert "\\[\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta" in sanitized
    assert "```python\nprint('hello')\n```" in sanitized
    assert "```markdown" not in sanitized


def test_build_raw_material_explanation_layer_does_not_enter_strategy_fragments(
    monkeypatch,
) -> None:
    """原始资料解释层不应作为策略片段回流到正文组合链路。"""

    def _fake_invoke(**kwargs):
        return LLMRawMaterialSubtitleExplanationResponse(
            subtitle_coverages=[
                {
                    "subtitle_id": "sub_0001",
                    "explanation": "解释一。",
                },
                {
                    "subtitle_id": "sub_0002",
                    "omission_reason": "略。",
                },
            ],
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.raw_material_restatement.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    state = build_raw_material_explanation_layer(
        {
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "subtitle_units": _build_subtitles()[:2],
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    assert "raw_material_explanation_layer" in state
    assert "strategy_fragments" not in state


def test_build_course_overview_layer_builds_fixed_material_background(monkeypatch) -> None:
    """课程梗概层应由固定节点生成，并保存为独立材料背景。"""

    def _fake_run(self, context):
        """返回可识别的全局梗概片段，避免测试触发真实 LLM。"""

        return [
            StrategyFragment(
                strategy_name="overview",
                content_type="课程梗概",
                source_tag="overview",
                content=(
                    "学习目标：掌握核心概念。\n"
                    "整体路线图：先定义再应用。\n"
                    "核心概念：自由度。\n"
                    "重点难点：概念迁移。\n"
                    "前置知识：基础代数。"
                ),
            )
        ]

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.overview.OverviewStrategy.run",
        _fake_run,
    )

    state = build_course_overview_layer(
        {
            "content_core": ContentCore(periods=_build_periods(), chunks=_build_chunks()),
        },
        AppSettings(llm_model="test-model"),
    )

    overview = state["course_overview"]
    assert overview.content.startswith("学习目标")
    assert overview.source_period_ids == ["period_001", "period_002"]
    assert "strategy_fragments" not in state


def test_build_period_summary_layer_generates_summary_for_each_period(monkeypatch) -> None:
    """固定 period 摘要层应为每个 period 回写一条摘要。"""

    def _fake_invoke(**kwargs):
        period_id = kwargs["cache_input_payload"]["period_id"]
        if period_id == "period_001":
            return LLMPeriodSummaryResponse(
                summary="这一段先介绍核心概念的定义、边界和作用，再帮助学生理解为什么它会成为后续推导、例子分析与课堂讨论的共同基础。"
            )
        return LLMPeriodSummaryResponse(
            summary="这一段围绕前面概念做结论整理与回收，帮助学生把零散信息收束成可复述、可迁移、可用于后续应用判断的整体认识。"
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.nodes.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    state = build_period_summary_layer(
        {
            "content_core": ContentCore(periods=_build_periods(), chunks=_build_chunks()),
            "subtitle_units": _build_subtitles(),
        },
        AppSettings(llm_model="test-model", llm_cache_enabled=False),
    )

    periods = state["content_core"].periods
    assert periods[0].period_summary.startswith("这一段先介绍核心概念")
    assert periods[1].period_summary.startswith("这一段围绕前面概念做结论整理")


def test_build_course_overview_layer_fails_explicitly_when_generation_fails(monkeypatch) -> None:
    """课程梗概生成失败时应显式失败，不生成保守回退梗概。"""

    def _fake_run(self, context):
        """模拟 OverviewStrategy 底层调用失败。"""

        raise RuntimeError("overview llm failed")

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.overview.OverviewStrategy.run",
        _fake_run,
    )

    with pytest.raises(RuntimeError, match="Course overview generation failed"):
        build_course_overview_layer(
            {
                "content_core": ContentCore(periods=_build_periods(), chunks=_build_chunks()),
            },
            AppSettings(llm_model="test-model"),
        )


def test_default_strategy_registry_does_not_expose_overview() -> None:
    """默认策略目录不应把 overview 作为 LLM-A 可选普通策略。"""

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))

    assert "overview" not in registry.names()
    assert "overview" not in registry.build_catalog_for_prompt()


def test_compose_within_period_fragments_accepts_short_valid_llm_output(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """短于输入的有效 LLM-B 结果不应再被压缩阈值拒绝。"""

    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        llm_writing_style_prompts=LLMWritingStylePrompts(
            providers={"openai": "组合正文要自然清楚。"}
        ),
        _env_file=None,
    )
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段很长的原始解释内容。" * 20,
        ),
        StrategyFragment(
            cite_id="F0002",
            strategy_name="faq",
            period_id=period.period_id,
            content_type="正文二",
            source_tag="faq",
            content="第二段同样很长的补充说明内容。" * 20,
        ),
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "一句很短的总结。[cite:F0001,F0002]",
                    "content_type": "总结",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    sections = compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=registry,
        settings=settings,
        issues=issues,
    )

    assert len(sections) == 1
    assert sections[0].content == "一句很短的总结。"
    assert sections[0].source_fragment_ids == ["F0001", "F0002"]
    assert issues == []


def test_build_raw_material_explanation_prompt_requires_subtitle_coverage() -> None:
    """原始资料解释 prompt 应明确要求逐字幕覆盖并说明 omissions。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="第一页摘要",
                )
            ]
        }
    )
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = build_raw_material_explanation_prompt(
        context=context,
        style_instruction="解释要平实、清楚。",
    )

    assert "逐条覆盖每个字幕单元" in prompt
    assert "不需要为 PPT 额外生成第二份解释" in prompt
    assert "要么给出解释，要么给出 omission_reason" in prompt
    assert "subtitle_id: sub_0001" in prompt
    assert "解释要平实、清楚。" in prompt
    assert '"subtitle_coverages"' in prompt
    assert '"explanation"' in prompt
    assert '"omission_reason"' in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_build_raw_material_restatement_prompt_includes_subtitle_and_slide_examples() -> None:
    """原始资料重述 prompt 应同时展示字幕和 PPT coverage 的 JSON 形态。"""

    period = _build_periods()[0].model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    vlm_summary="第一页摘要",
                    extracted_text="第一页文字",
                )
            ]
        }
    )
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = build_raw_material_restatement_prompt(context=context)

    assert '"subtitle_coverages"' in prompt
    assert '"slide_coverages"' in prompt
    assert '"explanation"' in prompt
    assert '"omission_reason"' in prompt
    assert "subtitle_id: sub_0001" in prompt
    assert "slide_id: slide_001" in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_render_artifacts_writes_raw_material_explanation_layer_and_ignores_it_in_metadata(
    tmp_path: Path,
) -> None:
    """最终学习材料应独立落盘 explanation layer，且不把它计入正文统计。"""

    state = render_artifacts(
        {
            "output_dir": str(tmp_path),
            "content_core": ContentCore(periods=_build_periods()[:1], chunks=_build_chunks()[:1]),
            "course_overview": _build_course_overview(),
            "strategy_plan": StrategyPlan(
                period_strategy_map={
                    "period_001": ["statement"],
                },
                global_strategy_names=[],
            ),
            "strategy_fragments": [
                StrategyFragment(
                    cite_id="F0001",
                    strategy_name="statement",
                    period_id="period_001",
                    content_type="基础陈述",
                    source_tag="statement",
                    content="第一段片段。",
                ),
            ],
            "composed_sections": [
                ComposedSection(
                    section_id="section_period_001_001",
                    placement="within_period",
                    period_id="period_001",
                    order=1,
                    content="正文内容。",
                    fused=False,
                    source_strategy="statement",
                    source_tag="statement",
                    content_type="基础陈述",
                    source_fragment_ids=["F0001"],
                ),
            ],
            "raw_material_explanation_layer": RawMaterialExplanationLayer(
                periods=[
                    RawMaterialPeriodExplanation(
                        period_id="period_001",
                        subtitle_explanations=[
                            RawMaterialSubtitleExplanation(
                                subtitle_id="sub_0001",
                                start_ts=0.0,
                                end_ts=10.0,
                                raw_text="First part introduction.",
                                explanation="这里是解释内容。",
                            )
                        ],
                        companion_content="### 原始资料解释\n\n这里是 companion。",
                    )
                ]
            ),
            "subtitle_units": _build_subtitles()[:1],
            "validation_issues": [],
        },
        AppSettings(
            llm_model="test-model",
            period_metadata_estimated_units_per_second=2.0,
        ),
    )

    learning_material = state["learning_material"]
    assert isinstance(learning_material, LearningMaterial)
    assert learning_material.raw_material_explanation_layer is not None
    assert learning_material.raw_material_explanation_layer.periods[0].companion_content
    assert learning_material.period_metadata[0].output_text_unit_count == 4


def test_compose_within_period_fragments_preserves_multi_source_provenance(monkeypatch) -> None:
    """融合后的 section 应通过 cite 还原多来源 provenance。"""

    class _FakeTextModel:
        """返回固定 cite 融合结果的最小模型桩。"""

        def with_structured_output(self, schema):
            """保持与真实模型接口一致。"""

            return self

        def invoke(self, prompt: str):
            """返回带多来源 cite 的固定结构化结果。"""

            return {
                "sections": [
                    {
                        "content": (
                            "这是来自第一段来源的说明。[cite:F0001]\n\n"
                            "这是融合后的解释段落。[cite:F0001,F0002]"
                        ),
                        "content_type": "综合讲解",
                    }
                ]
            }

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.build_text_model",
        lambda settings: _FakeTextModel(),
    )

    registry = build_default_strategy_registry(AppSettings(llm_model="test-model"))
    sections = compose_within_period_fragments_with_llm(
        period=_build_periods()[0],
        fragments=[
            StrategyFragment(
                cite_id="F0001",
                strategy_name="statement",
                period_id="period_001",
                content_type="基础陈述",
                source_tag="exposition",
                content="第一段片段。",
            ),
            StrategyFragment(
                cite_id="F0002",
                strategy_name="multi_perspective",
                period_id="period_001",
                content_type="总体理解",
                source_tag="multi_perspective",
                content="第二段片段。",
            ),
        ],
        registry=registry,
        settings=AppSettings(llm_model="test-model"),
    )

    assert len(sections) == 1
    assert sections[0].content_with_cite is not None
    assert "[cite:F0001,F0002]" in sections[0].content_with_cite
    assert sections[0].source_fragment_ids == ["F0001", "F0002"]
    assert sections[0].source_tags == ["exposition", "multi_perspective"]
    assert sections[0].source_strategies == ["statement", "multi_perspective"]
    assert sections[0].source_tag is None
    assert sections[0].source_strategy is None
    assert sections[0].fused is True
    assert len(sections[0].citation_spans) == 2


def test_compose_within_period_fragments_normalizes_formula_code_fences(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """结构润色输出中的纯公式 code fence 应在入库前改写为 MathJax 展示公式。"""

    class _FakeTextModel:
        """返回带公式 fenced block 的最小模型桩。"""

        def with_structured_output(self, schema):
            """保持与真实模型接口一致。"""

            return self

        def invoke(self, prompt: str):
            """返回需要被规范化的固定结构化结果。"""

            return {
                "sections": [
                    {
                        "content": (
                            "```markdown\n"
                            "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
                            "```\n"
                            "[cite:F0001]\n\n"
                            "这是解释段落。[cite:F0001]"
                        ),
                        "content_type": "公式讲解",
                    }
                ]
            }

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.build_text_model",
        lambda settings: _FakeTextModel(),
    )

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    registry = build_default_strategy_registry(settings)
    sections = compose_within_period_fragments_with_llm(
        period=_build_periods()[0],
        fragments=[
            StrategyFragment(
                cite_id="F0001",
                strategy_name="statement",
                period_id="period_001",
                content_type="基础陈述",
                source_tag="exposition",
                content="原始解释内容。",
            )
        ],
        registry=registry,
        settings=settings,
    )

    assert len(sections) == 1
    assert sections[0].content_with_cite is not None
    assert "```markdown" not in sections[0].content_with_cite
    assert "\\[\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n\\]" in (
        sections[0].content_with_cite
    )
    assert sections[0].content.endswith("这是解释段落。")


def test_compose_within_period_fragments_allows_formula_blocks_without_block_cites(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """公式引导句和公式块可由后续合法 cite 覆盖。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="公式说明",
            source_tag="exposition",
            content="原始公式说明。",
        )
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        """返回包含独立公式块且仅在解释段末尾挂 cite 的组合结果。"""

        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": (
                        "### 质心公式\n\n"
                        "若只关心竖直方向坐标 \\(\\bar y\\)，公式为\n\n"
                        "\\[\n"
                        "\\bar y=\\frac{\\sum m_i y_i}{\\sum m_i}\n"
                        "\\]\n\n"
                        "这个公式表示质量加权平均。[cite:F0001]"
                    ),
                    "content_type": "公式讲解",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    sections = compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=registry,
        settings=settings,
        issues=issues,
    )

    assert len(sections) == 1
    assert sections[0].content_with_cite is not None
    assert "\\bar y=\\frac{\\sum m_i y_i}{\\sum m_i}" in sections[0].content
    assert sections[0].source_fragment_ids == ["F0001"]
    assert len(sections[0].citation_spans) == 1
    assert any("does not end with a cite marker" in item for item in issues)


def test_compose_fragments_keeps_non_terminal_block_cite_issues_non_fatal(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """普通 Markdown block 未以 cite 结尾时不应单独设置 composition_failed。"""

    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        llm_max_parallel_calls=1,
    )
    period = _build_periods()[0]
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文",
            source_tag="exposition",
            content="第一段原文。",
        )
    ]

    def _fake_invoke(**kwargs):
        """返回首个普通 block 无 cite、后续 block 有合法 cite 的组合结果。"""

        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": (
                        "### 结构说明\n\n"
                        "第一段先建立上下文，但这一段末尾没有 cite。\n\n"
                        "第二段给出来源覆盖。[cite:F0001]"
                    ),
                    "content_type": "结构讲解",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    state = compose_fragments(
        {
            "content_core": ContentCore(periods=[period], chunks=_build_chunks()),
            "strategy_fragments": fragments,
            "validation_issues": [],
        },
        settings,
    )

    assert state["composition_failed"] is False
    assert len(state["composed_sections"]) == 1
    assert state["composed_sections"][0].source_fragment_ids == ["F0001"]
    assert any("does not end with a cite marker" in item for item in state["validation_issues"])


def test_compose_within_period_fragments_allows_punctuation_after_final_cite(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """LLM-B 在 cite 后追加中文标点时不应触发来源合法性失败。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段解释内容。",
        )
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        """返回 cite 后仅带中文句号的组合结果。"""

        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "### 标点容忍\n\n这段正文已经有合法来源。[cite:F0001]。",
                    "content_type": "正文讲解",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    sections = compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=registry,
        settings=settings,
        issues=issues,
    )

    assert len(sections) == 1
    assert sections[0].source_fragment_ids == ["F0001"]
    assert sections[0].citation_spans[0].cite_ids == ["F0001"]


def test_composed_section_response_accepts_top_level_list() -> None:
    """融合响应 schema 应兼容 Gemini 返回的顶层数组。"""

    response = LLMComposedSectionResponse.model_validate(
        [
            {
                "content": "第一段内容。[cite:F0001]",
                "content_type": "正文",
            }
        ]
    )

    assert len(response.sections) == 1
    assert response.sections[0].content == "第一段内容。[cite:F0001]"
    assert response.sections[0].content_type == "正文"


def test_composed_section_response_accepts_fenced_json_string() -> None:
    """融合响应 schema 应兼容被 Markdown 代码块包裹的 JSON 字符串。"""

    response = LLMComposedSectionResponse.model_validate(
        """```json
[
  {
    "content": "第二段内容。[cite:F0002]",
    "content_type": "总结"
  }
]
```"""
    )

    assert len(response.sections) == 1
    assert response.sections[0].content == "第二段内容。[cite:F0002]"
    assert response.sections[0].content_type == "总结"


def test_compose_within_period_fragments_discards_malformed_structured_output(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """结构化输出彻底跑偏时，应显式失败且不得机械映射。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段解释内容。",
        ),
        StrategyFragment(
            cite_id="F0002",
            strategy_name="faq",
            period_id=period.period_id,
            content_type="正文二",
            source_tag="faq",
            content="第二段补充内容。",
        ),
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        raise OutputParserException(
            "Invalid json output",
            llm_output="## 这是一段不合规的 Markdown 正文",
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    with pytest.raises(CompositionFailureError) as exc_info:
        compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=issues,
        )

    assert exc_info.value.period_id == period.period_id
    assert exc_info.value.fragment_count == 2
    assert exc_info.value.stage == "structured_output_parse"
    assert any("malformed structured output" in item for item in issues)


def test_compose_within_period_fragments_rejects_empty_llm_response_before_cache(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """空 section 响应应显式失败且避免写入可复用缓存。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段解释内容。",
        )
    ]
    issues: list[str] = []
    validator_called = False

    def _fake_invoke(**kwargs):
        """模拟缓存层在写入前执行业务级结构化结果校验。"""

        nonlocal validator_called
        response_validator = kwargs.get("response_validator")
        assert response_validator is not None
        validator_called = True
        response_validator(LLMComposedSectionResponse(sections=[]))
        pytest.fail("空 section 响应必须在返回前被校验器拒绝。")

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    with pytest.raises(CompositionFailureError) as exc_info:
        compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=issues,
        )

    assert validator_called is True
    assert exc_info.value.period_id == period.period_id
    assert exc_info.value.fragment_count == 1
    assert exc_info.value.stage == "response_validation"
    assert any("returned no usable sections" in item for item in issues)


def test_compose_within_period_fragments_rejects_empty_content_sections(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """仅包含空白正文的 LLM-B sections 应显式失败。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段解释内容。",
        )
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "   ",
                    "content_type": "空白正文",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    with pytest.raises(CompositionFailureError) as exc_info:
        compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=issues,
        )

    assert exc_info.value.stage == "response_validation"
    assert any("returned no usable sections" in item for item in issues)


def test_compose_within_period_fragments_rejects_unknown_cite_id(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """LLM-B 输出未知 cite id 时应显式失败。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段解释内容。",
        )
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "这段引用了不存在的片段。[cite:F9999]",
                    "content_type": "错误引用",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    with pytest.raises(CompositionFailureError) as exc_info:
        compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=issues,
        )

    assert exc_info.value.stage == "citation_validation"
    assert any("unknown cite ids" in item for item in issues)


def test_compose_within_period_fragments_rejects_content_without_any_cite(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """LLM-B 输出非空正文但没有任何 cite 时应显式失败。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段解释内容。",
        )
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        """返回完全缺少 cite marker 的正文。"""

        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "这段正文没有任何来源标记。",
                    "content_type": "无来源正文",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    with pytest.raises(CompositionFailureError) as exc_info:
        compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=issues,
        )

    assert exc_info.value.stage == "citation_validation"
    assert any("trailing text without a closing cite marker" in item for item in issues)


def test_compose_within_period_fragments_rejects_text_after_final_cite(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """最后一个 cite 之后继续输出正文时应显式失败。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="第一段解释内容。",
        )
    ]
    issues: list[str] = []

    def _fake_invoke(**kwargs):
        """返回 cite 后仍带裸文本的正文。"""

        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "有来源的正文。[cite:F0001]\n\n这段尾部文本没有来源覆盖。",
                    "content_type": "尾部裸文本",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    with pytest.raises(CompositionFailureError) as exc_info:
        compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=issues,
        )

    assert exc_info.value.stage == "citation_validation"
    assert any("trailing text without a closing cite marker" in item for item in issues)


def test_compose_within_period_fragments_does_not_return_preserved_only_on_failure(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """preserved 与 composable 混合时，组合失败不得只返回 preserved 内容。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="raw_material_restatement",
            period_id=period.period_id,
            content_type="原文保留",
            source_tag="raw_material_restatement",
            content="必须保留的原文。",
        ),
        StrategyFragment(
            cite_id="F0002",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="需要 LLM-B 组合的正文。",
        ),
    ]

    def _fake_invoke(**kwargs):
        response_validator = kwargs["response_validator"]
        response_validator(LLMComposedSectionResponse(sections=[]))
        pytest.fail("空 section 响应必须在返回前被校验器拒绝。")

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    with pytest.raises(CompositionFailureError) as exc_info:
        compose_within_period_fragments_with_llm(
            period=period,
            fragments=fragments,
            registry=registry,
            settings=settings,
            issues=[],
        )

    assert exc_info.value.fragment_count == 1


def test_mechanical_mapping_boundaries_remain_explicit(tmp_path: Path) -> None:
    """before_all、after_all 和 preserved fragments 仍允许机械映射。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    registry = StrategyRegistry(
        [
            _StaticStrategy(name="before_strategy", output_placement="before_all"),
            _StaticStrategy(name="after_strategy", output_placement="after_all"),
            _StaticStrategy(name="raw_material_restatement", output_placement="within_period"),
        ]
    )

    before_sections = build_mechanical_sections(
        fragments=[
            StrategyFragment(
                cite_id="F0001",
                strategy_name="before_strategy",
                period_id=None,
                content_type="课程导读",
                source_tag="before_strategy",
                content="课程导读内容。",
            )
        ],
        placement="before_all",
        section_id_prefix="section_before_all",
        registry=registry,
    )
    after_sections = build_mechanical_sections(
        fragments=[
            StrategyFragment(
                cite_id="F0002",
                strategy_name="after_strategy",
                period_id=None,
                content_type="课程总结",
                source_tag="after_strategy",
                content="课程总结内容。",
            )
        ],
        placement="after_all",
        section_id_prefix="section_after_all",
        registry=registry,
    )
    preserved_sections = compose_within_period_fragments_with_llm(
        period=_build_periods()[0],
        fragments=[
            StrategyFragment(
                cite_id="F0003",
                strategy_name="raw_material_restatement",
                period_id="period_001",
                content_type="原文保留",
                source_tag="raw_material_restatement",
                content="需要机械保留的原文。",
            )
        ],
        registry=registry,
        settings=settings,
    )

    assert before_sections[0].placement == "before_all"
    assert after_sections[0].placement == "after_all"
    assert preserved_sections[0].period_id == "period_001"
    assert preserved_sections[0].source_fragment_ids == ["F0003"]


def test_compose_within_period_skips_interactive_quiz_fragments(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """正文融合输入应跳过 interactive block，避免 quiz 答案解析泄露给 LLM-B。"""

    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        llm_writing_style_prompts=LLMWritingStylePrompts(
            providers={"openai": "组合正文要自然清楚。"}
        ),
        _env_file=None,
    )
    period = _build_periods()[0]
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文一",
            source_tag="exposition",
            content="需要 LLM-B 组合的正文。",
        ),
        StrategyFragment(
            cite_id="F0002",
            strategy_name="worked_example",
            period_id=period.period_id,
            content_type="逐步示例",
            source_tag="worked_example",
            content="WORKED_EXAMPLE_CONTENT 应进入正文融合。",
            contribution_role="example",
        ),
        StrategyFragment(
            cite_id="F0003",
            strategy_name="quiz",
            period_id=period.period_id,
            content_type="快速理解检查",
            source_tag="quiz",
            content="QUIZ_ANSWER_LEAK 不应进入正文融合。",
            composition_mode="preserve_as_interactive_block",
        ),
    ]

    def _fake_invoke(**kwargs):
        prompt = kwargs["cache_input_payload"]["prompt"]
        writing_style = kwargs["cache_input_payload"]["writing_style"]
        assert "需要 LLM-B 组合的正文" in prompt
        assert "WORKED_EXAMPLE_CONTENT" in prompt
        assert "QUIZ_ANSWER_LEAK" not in prompt
        assert "组合正文要自然清楚。" in prompt
        assert writing_style["injected"] is True
        assert writing_style["source"] == "providers.openai"
        assert writing_style["length"] == len("组合正文要自然清楚。")
        assert writing_style["hash"]
        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": "### 正文\n\n组合后的正文。[cite:F0001]",
                    "content_type": "正文讲解",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    sections = compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=registry,
        settings=settings,
        issues=[],
    )

    assert len(sections) == 1
    assert sections[0].source_fragment_ids == ["F0001"]


def test_faq_strategy_emits_structured_payload_and_synthesized_content(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """FAQ 策略应输出单条结构化问答，并由程序合成兼容 Markdown。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    chunks = [item for item in _build_chunks() if item.period_id == period.period_id]
    subtitles = _build_subtitles()
    subtitle_lookup = {item.subtitle_id: item for item in subtitles}
    context = build_single_period_context(
        period=period,
        chunks=chunks,
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    def _fake_invoke(**kwargs):
        return LLMFAQStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "概念辨析问答",
                    "question": "什么是自由度？",
                    "answer": "自由度表示描述系统状态所需的独立变量个数。",
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    fragments = FAQStrategy(settings).run(context)

    assert len(fragments) == 1
    assert fragments[0].structured_payload is not None
    assert fragments[0].structured_payload.model_dump(mode="json") == {
        "kind": "faq",
        "question": "什么是自由度？",
        "answer": "自由度表示描述系统状态所需的独立变量个数。",
    }
    assert "什么是自由度？" in fragments[0].content
    assert "自由度表示描述系统状态所需的独立变量个数。" in fragments[0].content


def test_strategy_fragment_defaults_to_article_composition() -> None:
    """普通策略片段默认应继续进入正文融合，保持历史策略兼容。"""

    fragment = StrategyFragment(
        strategy_name="statement",
        period_id="period_001",
        content_type="基础陈述",
        source_tag="exposition",
        content="测试内容。",
    )

    assert fragment.composition_mode == "compose_into_article"


def test_quiz_payload_validates_single_choice_question_boundaries() -> None:
    """Quiz 结构化载荷应约束 1 到 4 个单选小问。"""

    from study_content_opt.system_a.graphs.assembly.models import (
        QuizOptionPayload,
        QuizQuestionPayload,
        QuizStructuredPayload,
    )

    valid_question = QuizQuestionPayload(
        question_id="q1",
        prompt="自由度主要描述什么？",
        options=[
            QuizOptionPayload(option_id="A", text="独立变量个数"),
            QuizOptionPayload(option_id="B", text="样本总数"),
        ],
        correct_option_id="A",
        hint="关注“独立”这个关键词。",
        explanation="自由度描述系统状态所需的独立变量个数。",
    )

    payload = QuizStructuredPayload(
        title="检查自由度理解",
        purpose="确认学生能区分自由度和样本数量。",
        questions=[valid_question],
    )

    assert payload.kind == "quiz"
    assert payload.questions[0].question_type == "single_choice"

    with pytest.raises(ValidationError):
        QuizStructuredPayload(
            title="空练习",
            purpose=None,
            questions=[],
        )

    with pytest.raises(ValidationError):
        QuizStructuredPayload(
            title="过长练习",
            purpose=None,
            questions=[valid_question] * 5,
        )

    with pytest.raises(ValidationError):
        QuizQuestionPayload(
            question_id="q2",
            prompt="自由度主要描述什么？",
            options=[
                QuizOptionPayload(option_id="A", text="独立变量个数"),
                QuizOptionPayload(option_id="B", text="样本总数"),
            ],
            correct_option_id="C",
            hint=None,
            explanation="正确选项必须来自选项列表。",
        )


def test_llm_quiz_schema_validates_one_card_with_single_choice_questions() -> None:
    """Quiz LLM schema 应限制一个练习卡和单选题答案合法性。"""

    from study_content_opt.system_a.graphs.assembly.schemas import (
        LLMQuizQuestionItem,
        LLMQuizStrategyFragmentItem,
        LLMQuizStrategyFragmentResponse,
    )

    question = LLMQuizQuestionItem(
        question_id="q1",
        prompt="自由度主要描述什么？",
        options=[
            {"option_id": "A", "text": "独立变量个数"},
            {"option_id": "B", "text": "样本总数"},
        ],
        correct_option_id="A",
        hint="关注独立变量。",
        explanation="自由度描述独立变量个数。",
    )
    fragment = LLMQuizStrategyFragmentItem(
        content_type="快速理解检查",
        title="检查自由度理解",
        purpose="确认学生能区分自由度和样本数量。",
        questions=[question],
    )

    response = LLMQuizStrategyFragmentResponse(fragments=[fragment])

    assert response.fragments[0].questions[0].correct_option_id == "A"

    with pytest.raises(ValidationError):
        LLMQuizStrategyFragmentResponse(fragments=[fragment, fragment])

    with pytest.raises(ValidationError):
        LLMQuizQuestionItem(
            question_id="q2",
            prompt="自由度主要描述什么？",
            options=[
                {"option_id": "A", "text": "独立变量个数"},
                {"option_id": "B", "text": "样本总数"},
            ],
            correct_option_id="C",
            hint=None,
            explanation="正确选项必须来自选项列表。",
        )


def test_quiz_strategy_prompt_includes_schema_example_without_domain_reuse() -> None:
    """Quiz prompt 应给出 schema 示例，并声明示例内容不可复用。"""

    period = _build_periods()[0]
    chunks = [item for item in _build_chunks() if item.period_id == period.period_id]
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=chunks,
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = build_quiz_strategy_execution_prompt(
        strategy_name="quiz",
        description="生成短小、可快速完成的理解检查练习卡。",
        applicability_hint="适合核心概念、易混点、公式条件或边界判断。",
        source_tag="quiz",
        task_instruction="请生成一个快速理解检查练习卡。",
        context=context,
    )

    assert '"fragments"' in prompt
    assert '"question_id"' in prompt
    assert '"prompt"' in prompt
    assert '"option_id"' in prompt
    assert '"correct_option_id"' in prompt
    assert '"correct_answer"' not in prompt
    assert "sub_fake_example" in prompt
    assert "slide_fake_example" in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt
    assert "不要沿用示例中的主题、内容、id、答案或来源" in prompt


def test_quiz_strategy_emits_interactive_payload_without_answer_leakage(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Quiz 策略应输出交互块片段，兼容文本不提前泄露答案解析。"""

    from study_content_opt.system_a.graphs.assembly.schemas import (
        LLMQuizStrategyFragmentResponse,
    )
    from study_content_opt.system_a.graphs.assembly.strategies.quiz import QuizStrategy

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    chunks = [item for item in _build_chunks() if item.period_id == period.period_id]
    subtitles = _build_subtitles()
    subtitle_lookup = {item.subtitle_id: item for item in subtitles}
    context = build_single_period_context(
        period=period,
        chunks=chunks,
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    def _fake_invoke(**kwargs):
        return LLMQuizStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "快速理解检查",
                    "title": "检查自由度理解",
                    "purpose": "确认学生能区分自由度和样本数量。",
                    "questions": [
                        {
                            "question_id": "q1",
                            "prompt": "自由度主要描述什么？",
                            "options": [
                                {"option_id": "A", "text": "独立变量个数"},
                                {"option_id": "B", "text": "样本总数"},
                            ],
                            "correct_option_id": "A",
                            "hint": "关注“独立”这个关键词。",
                            "explanation": "自由度描述系统状态所需的独立变量个数。",
                        }
                    ],
                    "source_subtitle_ids": ["sub_0001"],
                    "source_slide_ids": [],
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    fragments = QuizStrategy(settings).run(context)

    assert len(fragments) == 1
    fragment = fragments[0]
    assert fragment.strategy_name == "quiz"
    assert fragment.composition_mode == "preserve_as_interactive_block"
    assert fragment.structured_payload is not None
    assert fragment.structured_payload.model_dump(mode="json") == {
        "kind": "quiz",
        "title": "检查自由度理解",
        "purpose": "确认学生能区分自由度和样本数量。",
        "questions": [
            {
                "question_id": "q1",
                "question_type": "single_choice",
                "prompt": "自由度主要描述什么？",
                "options": [
                    {"option_id": "A", "text": "独立变量个数"},
                    {"option_id": "B", "text": "样本总数"},
                ],
                "correct_option_id": "A",
                "hint": "关注“独立”这个关键词。",
                "explanation": "自由度描述系统状态所需的独立变量个数。",
            }
        ],
    }
    assert "自由度主要描述什么？" in fragment.content
    assert "独立变量个数" in fragment.content
    assert "自由度描述系统状态所需的独立变量个数" not in fragment.content
    assert "正确答案" not in fragment.content


def test_worked_example_strategy_is_registered_as_article_strategy(
    tmp_path: Path,
) -> None:
    """默认策略注册表应包含正文融合型 worked example 策略。"""

    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )
    strategy = registry.get("worked_example")
    catalog = registry.build_catalog_for_prompt()

    assert "worked_example" in registry.names()
    assert strategy.input_scope == "single_period"
    assert strategy.output_placement == "within_period"
    assert strategy.composition_mode == "compose_into_article"
    assert strategy.requires_raw_transcript is True
    assert strategy.requires_slide_images is True
    assert "step-by-step" in catalog
    assert "不适合纯过渡" in catalog


def test_worked_example_prompt_requires_step_mapping_and_baseline_complement(
    tmp_path: Path,
) -> None:
    """worked example prompt 应强调逐步示例、抽象映射、回扣概念和 baseline 互补。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    section_plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="概念入口",
                learning_goal="理解自由度如何落到具体变量。",
                section_role="exposition",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="测试 worked example 的 section 锚点。",
            )
        ],
    )
    context = build_single_period_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
        section_plan=section_plan,
        baseline_fragments=[
            StrategyFragment(
                strategy_name="statement",
                period_id="period_001",
                content_type="基础陈述",
                source_tag="exposition",
                content="statement 已经解释了核心定义和主线推导。",
            )
        ],
    )
    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )

    prompt = registry.get("worked_example").build_prompt(context)

    assert "- name: worked_example" in prompt
    assert "step-by-step" in prompt
    assert "2 到 5" in prompt
    assert "对应抽象概念" in prompt
    assert "回到当前概念" in prompt
    assert "contribution_role" in prompt
    assert "`example`" in prompt
    assert "section_period_001_001" in prompt
    assert "statement 已经解释了核心定义和主线推导。" in prompt
    assert "避免重复 statement" in prompt
    assert "source_subtitle_ids" in prompt
    assert "source_slide_ids" in prompt


def test_worked_example_strategy_emits_article_fragment_with_example_role(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """worked example 策略应输出正文融合 fragment，并保留 example 角色和来源。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    chunks = [item for item in _build_chunks() if item.period_id == period.period_id]
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=chunks,
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    def _fake_invoke(**kwargs):
        return LLMStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "逐步示例",
                    "content": "### 小例子\n\n第 1 步：选两个独立变量。\n\n第 2 步：说明它们如何决定状态。",
                    "section_id": "section_period_001_001",
                    "contribution_role": "example",
                    "source_subtitle_ids": ["sub_0001"],
                    "source_slide_ids": [],
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.invoke_structured_output_with_cache",
        _fake_invoke,
    )
    registry = build_default_strategy_registry(settings)

    fragments = registry.get("worked_example").run(context)

    assert len(fragments) == 1
    fragment = fragments[0]
    assert fragment.strategy_name == "worked_example"
    assert fragment.composition_mode == "compose_into_article"
    assert fragment.target_section_id == "section_period_001_001"
    assert fragment.contribution_role == "example"
    assert fragment.source_subtitle_ids == ["sub_0001"]
    assert fragment.structured_payload is None


def test_concept_motivation_strategy_is_registered_as_article_strategy(
    tmp_path: Path,
) -> None:
    """默认策略注册表应包含正文融合型概念动机策略。"""

    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )
    strategy = registry.get("concept_motivation")
    catalog = registry.build_catalog_for_prompt()

    assert "concept_motivation" in registry.names()
    assert strategy.input_scope == "single_period"
    assert strategy.output_placement == "within_period"
    assert strategy.composition_mode == "compose_into_article"
    assert strategy.requires_raw_transcript is True
    assert strategy.requires_slide_images is True
    assert "为什么需要引入" in catalog
    assert "旧视角" in catalog


def test_concept_motivation_prompt_requires_problem_role_and_baseline_complement(
    tmp_path: Path,
) -> None:
    """concept motivation prompt 应强调提出问题、旧视角局限、概念作用和 baseline 互补。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    section_plan = PeriodSectionPlan(
        period_id="period_001",
        sections=[
            PlannedSection(
                section_id="section_period_001_001",
                period_id="period_001",
                order=1,
                title="概念入口",
                learning_goal="理解为什么需要自由度这个概念。",
                section_role="exposition",
                source_subtitle_ids=["sub_0001"],
                boundary_rationale="测试 concept motivation 的 section 锚点。",
            )
        ],
    )
    context = build_single_period_context(
        period=_build_periods()[0],
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
        section_plan=section_plan,
        baseline_fragments=[
            StrategyFragment(
                strategy_name="statement",
                period_id="period_001",
                content_type="基础陈述",
                source_tag="exposition",
                content="statement 已经给出正式定义和主体解释。",
            )
        ],
    )
    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )

    prompt = registry.get("concept_motivation").build_prompt(context)

    assert "- name: concept_motivation" in prompt
    assert "解决什么问题" in prompt
    assert "旧视角" in prompt
    assert "新概念" in prompt
    assert "材料之外" in prompt
    assert "回到当前 period" in prompt
    assert "contribution_role" in prompt
    assert "`supplement`" in prompt
    assert "section_period_001_001" in prompt
    assert "statement 已经给出正式定义和主体解释。" in prompt
    assert "避免重复 statement" in prompt
    assert "source_subtitle_ids" in prompt
    assert "source_slide_ids" in prompt


def test_concept_motivation_strategy_emits_article_fragment_with_supplement_role(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """concept motivation 策略应输出正文融合 fragment，并保留 supplement 角色和来源。"""

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    period = _build_periods()[0]
    chunks = [item for item in _build_chunks() if item.period_id == period.period_id]
    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    context = build_single_period_context(
        period=period,
        chunks=chunks,
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    def _fake_invoke(**kwargs):
        return LLMStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "概念动机",
                    "content": "### 为什么需要自由度\n\n只描述坐标还不够，需要知道系统有多少独立变化方向。",
                    "section_id": "section_period_001_001",
                    "contribution_role": "supplement",
                    "source_subtitle_ids": ["sub_0001"],
                    "source_slide_ids": [],
                }
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.invoke_structured_output_with_cache",
        _fake_invoke,
    )
    registry = build_default_strategy_registry(settings)

    fragments = registry.get("concept_motivation").run(context)

    assert len(fragments) == 1
    fragment = fragments[0]
    assert fragment.strategy_name == "concept_motivation"
    assert fragment.composition_mode == "compose_into_article"
    assert fragment.target_section_id == "section_period_001_001"
    assert fragment.contribution_role == "supplement"
    assert fragment.source_subtitle_ids == ["sub_0001"]
    assert fragment.structured_payload is None


def test_section_composition_prompt_guides_concept_motivation_before_mainline(
    tmp_path: Path,
) -> None:
    """composer prompt 应把 concept motivation supplement 视为正式解释前的动机导入。"""

    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )
    prompt = build_section_composition_prompt(
        period_id="period_001",
        period_title="自由度",
        planned_section_text="- section_id: section_period_001_001\n- title: 概念入口",
        contribution_text=(
            "- cite_id: F0001\n"
            "  strategy_name: concept_motivation\n"
            "  content_type: supplement\n"
            "  content: 为什么需要自由度。\n\n"
            "- cite_id: F0002\n"
            "  strategy_name: statement\n"
            "  content_type: mainline\n"
            "  content: 自由度的定义。"
        ),
        integration_hint_text="\n".join(
            f"- {item.integration_hint}" for item in registry.list_all()
        ),
    )

    assert "strategy_name: concept_motivation" in prompt
    assert "正式定义" in prompt
    assert "主体解释" in prompt
    assert "之前" in prompt


def test_default_strategy_registry_includes_quiz_strategy(tmp_path: Path) -> None:
    """默认策略注册表应包含 quiz，并让编排器能够选择该策略。"""

    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )
    quiz = registry.get("quiz")

    assert "quiz" in registry.names()
    assert quiz.output_placement == "within_period"
    assert quiz.input_scope == "single_period"


def test_default_strategy_registry_marks_faq_as_optional_strategy(tmp_path: Path) -> None:
    """FAQ 应保留在注册表中，但不参与默认自动分配。"""

    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )
    faq = registry.get("faq")

    assert "faq" in registry.names()
    assert faq.output_placement == "within_period"
    assert faq.input_scope == "single_period"
    assert faq.automatic_assignment_enabled is False


def test_default_strategy_registry_includes_intuitive_explanation_strategy(
    tmp_path: Path,
) -> None:
    """默认策略注册表应包含选择性直观解释策略。"""

    registry = build_default_strategy_registry(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    )
    strategy = registry.get("intuitive_explanation")

    assert "intuitive_explanation" in registry.names()
    assert strategy.output_placement == "within_period"
    assert strategy.input_scope == "single_period"
    assert strategy.requires_raw_transcript is True
    assert strategy.requires_slide_images is True
    assert "不适合纯过渡" in registry.build_catalog_for_prompt()


def test_intuitive_explanation_prompt_requires_grounded_analogies(
    tmp_path: Path,
) -> None:
    """直观解释策略 prompt 应要求类比有依据并说明边界。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    period = _build_periods()[0]
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = IntuitiveExplanationStrategy(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    ).build_prompt(context)

    assert "- name: intuitive_explanation" in prompt
    assert "避免只堆砌公式" in prompt
    assert "类比必须合理、有依据" in prompt
    assert "对应关系是什么" in prompt
    assert "类比的边界在哪里" in prompt
    assert "可以返回空列表" in prompt


def test_intuitive_explanation_prompt_discourages_formula_first_restatement(
    tmp_path: Path,
) -> None:
    """直观解释策略 prompt 应禁止继续按公式罗列方式输出。"""

    subtitle_lookup = {item.subtitle_id: item for item in _build_subtitles()}
    period = _build_periods()[0]
    context = build_single_period_context(
        period=period,
        chunks=_build_chunks()[:1],
        subtitle_lookup=subtitle_lookup,
        include_raw_transcript=True,
        include_slide_images=False,
    )

    prompt = IntuitiveExplanationStrategy(
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    ).build_prompt(context)

    assert "禁止把公式作为段落的主要骨架" in prompt
    assert "先用不含公式的自然语言图景解释" in prompt
    assert "最多保留 1 到 2 个必要公式" in prompt
    assert "不要输出公式推导步骤、公式清单或变量表" in prompt
