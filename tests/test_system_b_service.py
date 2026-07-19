"""System B 服务测试模块。

作用：
    验证提问服务的材料指纹、上下文冻结、同步解答和后台画像更新契约。

调用场景：
    调整 `system_b.service` 的上下文构建、LLM 调用或画像更新流程时运行。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from study_content_opt.system_b.models import (
    ConversationDetail,
    DrawingExplanationPayload,
    LearnerProfile,
    ManualStrategyInvocationRequest,
    QuestionAnalysis,
    QuestionAnchor,
    QuestionSubmissionRequest,
    SystemBMaterialEnrichmentOverlay,
)
from study_content_opt.prompts.structured_output_examples import (
    STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER,
)
from study_content_opt.system_b.prompts import (
    build_profile_summary_prompt,
    build_question_answer_prompt,
    build_question_analysis_prompt,
)
from study_content_opt.system_b.service import LearnerProfileService, compute_material_fingerprint
from study_content_opt.system_b.storage import SystemBFileStorage
from study_content_opt.webapp.models import (
    InteractionContext,
    ViewerCapabilities,
    ViewerCitationSource,
    ViewerCourseOverview,
    ViewerMaterial,
    ViewerPeriod,
    ViewerQuizStructuredPayload,
    ViewerSection,
    ViewerSlide,
)

_COURSE_SCOPE = {
    "course_category": "sample",
    "course_category_name": "测试样例",
    "profile_scope_id": "course_category:sample",
}


class _MutableMaterialService:
    """测试用可变材料服务。

    作用：
        模拟 `ArtifactMaterialService` 的两个读取方法，并允许测试在提问后切换材料版本。
    """

    def __init__(self) -> None:
        """初始化第一版材料。"""

        self.raw_material: dict[str, Any] = {
            "title": "版本一",
            "sections": ["old"],
            "course_scope": _COURSE_SCOPE,
        }
        self.viewer_material = _build_viewer_material(title="版本一", section_content="旧正文")

    def load_raw_material(self, material_key: str) -> dict[str, object]:
        """返回当前原始材料 JSON。"""

        return self.raw_material

    def load_viewer_material(self, material_key: str) -> ViewerMaterial:
        """返回当前 viewer material。"""

        return self.viewer_material

    def switch_to_second_version(self) -> None:
        """切换到第二版材料，用于验证历史快照不会漂移。"""

        self.raw_material = {
            "title": "版本二",
            "sections": ["new"],
            "course_scope": _COURSE_SCOPE,
        }
        self.viewer_material = _build_viewer_material(title="版本二", section_content="新正文")


def _build_viewer_material(*, title: str, section_content: str) -> ViewerMaterial:
    """构造包含课程梗概、section 和 citation source 的 viewer material。"""

    citation = ViewerCitationSource(
        cite_id="F0001",
        strategy_name="statement",
        source_tag="statement",
        content_type="基础陈述",
        preview_text="引用预览",
        full_text="引用全文：自由度表示独立变量个数。",
    )
    section = ViewerSection(
        section_id="section_001",
        period_id="period_001",
        placement="within_period",
        order=1,
        content=section_content,
        content_with_cite=f"{section_content}[cite:F0001]",
        content_type="基础陈述",
        citation_sources=[citation],
        source_fragment_ids=["F0001"],
        source_strategies=["statement"],
        source_tags=["statement"],
        interaction_context=InteractionContext(
            material_id="material_test",
            period_id="period_001",
            section_id="section_001",
            anchor_type="section",
        ),
    )
    return ViewerMaterial(
        material_key="sample_course",
        material_id="material_test",
        course_scope=_COURSE_SCOPE,
        title=title,
        capabilities=ViewerCapabilities(
            question=True,
            manual_strategy_invocation=True,
            available_manual_strategies=["drawing_explanation"],
        ),
        course_overview=ViewerCourseOverview(
            content="学习目标：理解自由度。",
            source_period_ids=["period_001"],
            generated_at="2026-01-01T00:00:00+00:00",
        ),
        periods=[
            ViewerPeriod(
                period_id="period_001",
                title="第一段",
                teaching_goal="理解自由度。",
                topic_tags=["自由度"],
                sections=[section],
                interactive_blocks=[
                    {
                        "kind": "quiz",
                        "block_id": "interactive_period_001_001",
                        "period_id": "period_001",
                        "cite_id": "F0001",
                        "title": "检查自由度理解",
                        "structured_payload": ViewerQuizStructuredPayload(
                            kind="quiz",
                            title="检查自由度理解",
                            purpose="确认学生理解概念。",
                            questions=[],
                        ),
                        "citation_source": citation,
                    }
                ],
                slides=[
                    ViewerSlide(
                        slide_instance_id="period_001:slide_001:0",
                        period_id="period_001",
                        slide_id="slide_001",
                        page_index=1,
                        image_url="/api/assets?path=.cache/slide_001.png",
                        source_file_url="/api/assets?path=courses/sample.pdf",
                        slide_type="summary",
                        visual_content_type="text_only",
                        extracted_text="slide 提取文本：自由度定义",
                        vlm_summary="slide 摘要：本页解释自由度的直观含义。",
                        visual_entities=["自由度"],
                        formula_notes=[],
                        interaction_context=InteractionContext(
                            material_id="material_test",
                            period_id="period_001",
                            slide_instance_id="period_001:slide_001:0",
                            slide_id="slide_001",
                            anchor_type="slide",
                        ),
                    )
                ],
            )
        ],
        source_coverage={},
        generation_metadata={},
    )


def _build_service(
    tmp_path: Path,
    material_service: _MutableMaterialService,
) -> LearnerProfileService:
    """构造带可控生成器的画像服务实例。"""

    def _answer(record, snapshot, conversation_detail):
        """返回可识别的同步问题解答。"""

        return f"基于{snapshot.title}回答：{record.question_text}"

    def _analysis(record, snapshot):
        """返回可识别的问题分析对象。"""

        return QuestionAnalysis(
            analysis_id="analysis-test",
            question_id=record.question_id,
            material_key=record.material_key,
            material_id=record.material_id,
            profile_scope_id=record.profile_scope_id,
            status="completed",
            involved_knowledge_points=["自由度"],
            possible_blockers=[f"快照正文：{snapshot.question_section.content}"],
            missing_knowledge=["独立变量"],
            suggested_direction="先解释独立变量。",
            summary=f"来自快照标题：{snapshot.title}",
        )

    def _profile(analyses):
        """根据分析列表生成自然语言画像摘要。"""

        return "；".join(item.summary for item in analyses)

    return LearnerProfileService(
        material_service=material_service,
        storage=SystemBFileStorage(tmp_path / "system_b"),
        answer_generator=_answer,
        analysis_generator=_analysis,
        profile_generator=_profile,
    )


def test_material_fingerprint_uses_normalized_raw_material_content() -> None:
    """材料指纹应基于规范化原始 JSON，而不受 viewer DTO 变化影响。"""

    first = compute_material_fingerprint({"b": [2, 1], "a": {"x": "y"}})
    second = compute_material_fingerprint({"a": {"x": "y"}, "b": [2, 1]})
    changed = compute_material_fingerprint({"a": {"x": "z"}, "b": [2, 1]})

    assert first == second
    assert first != changed


def test_answer_question_saves_record_and_snapshot_before_returning_answer(
    tmp_path: Path,
) -> None:
    """提交问题应保存记录与冻结快照，并同步返回本次解答。"""

    material_service = _MutableMaterialService()
    service = _build_service(tmp_path, material_service)

    result = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="什么是自由度？",
            anchor=QuestionAnchor(
                anchor_type="fragment",
                period_id="period_001",
                section_id="section_001",
                cite_id="F0001",
            ),
            selected_text="自由度",
            context_excerpt="这里在解释自由度。",
        )
    )

    saved = service.storage.get_question(result.question_id)
    assert saved is not None
    assert result.conversation_id
    assert result.answer.status == "answered"
    assert "基于版本一回答" in result.answer.content
    assert not hasattr(result, "profile")
    assert saved.context_snapshot.course_overview == "学习目标：理解自由度。"
    assert saved.context_snapshot.question_section.content == "旧正文"
    assert saved.context_snapshot.citation_source is not None
    assert saved.context_snapshot.citation_source.full_text.startswith("引用全文")
    assert saved.selected_text == "自由度"
    assert saved.conversation_id == result.conversation_id
    assert saved.conversation_message_order == 1
    conversation = service.storage.get_conversation(result.conversation_id)
    assert conversation is not None
    assert conversation.anchor.section_id == "section_001"
    assert conversation.message_count == 2
    detail = service.get_conversation_detail(result.conversation_id)
    assert isinstance(detail, ConversationDetail)
    assert [message.role for message in detail.messages] == ["user", "assistant"]
    assert detail.messages[0].content == "什么是自由度？"
    assert "基于版本一回答" in detail.messages[1].content


def test_question_answer_prompt_treats_material_as_optional_background(
    tmp_path: Path,
) -> None:
    """答疑 prompt 应允许模型像通用答疑一样解释，而不是被材料边界束缚。"""

    material_service = _MutableMaterialService()
    service = _build_service(tmp_path, material_service)
    result = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="帮我用更通俗的例子解释自由度。",
            anchor=QuestionAnchor(anchor_type="section", section_id="section_001"),
        )
    )
    detail = service.get_conversation_detail(result.conversation_id)
    assert detail is not None

    prompt = build_question_answer_prompt(result.record, detail)

    assert "课程材料只是背景信息" in prompt
    assert "请直接回答用户问题" in prompt
    assert "通用学科知识" in prompt
    assert "只基于" not in prompt
    assert "上下文不足" not in prompt


def test_answer_question_flattens_provider_text_block_before_saving(
    tmp_path: Path,
) -> None:
    """答疑生成器返回 provider text block 时，会话中只保存可渲染正文。"""

    material_service = _MutableMaterialService()

    def _answer(record, snapshot, conversation_detail):
        """模拟上游返回带签名元数据的单个 text block。"""

        return {
            "type": "text",
            "text": "**这是回答正文**",
            "extras": {"signature": "ignored"},
        }

    def _analysis(record, snapshot):
        """返回最小分析对象，避免后台画像影响测试关注点。"""

        return QuestionAnalysis(
            analysis_id="analysis-test",
            question_id=record.question_id,
            material_key=record.material_key,
            material_id=record.material_id,
            profile_scope_id=record.profile_scope_id,
            status="completed",
            summary="测试分析",
        )

    service = LearnerProfileService(
        material_service=material_service,
        storage=SystemBFileStorage(tmp_path / "system_b"),
        answer_generator=_answer,
        analysis_generator=_analysis,
        profile_generator=lambda analyses: "测试画像",
    )

    result = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="这里怎么理解？",
            anchor=QuestionAnchor(anchor_type="section", section_id="section_001"),
        )
    )

    detail = service.get_conversation_detail(result.conversation_id)
    assert detail is not None
    assert result.answer.content == "**这是回答正文**"
    assert detail.messages[1].content == "**这是回答正文**"


def test_background_analysis_uses_frozen_snapshot_and_updates_profile(
    tmp_path: Path,
) -> None:
    """后台分析应使用原快照，并让画像证据追溯到 question_id。"""

    material_service = _MutableMaterialService()
    service = _build_service(tmp_path, material_service)
    result = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="为什么这里说是自由度？",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )
    material_service.switch_to_second_version()

    profile = service.update_profile_for_question(result.question_id)

    assert isinstance(profile, LearnerProfile)
    assert profile.profile_scope_id == "course_category:sample"
    assert profile.evidence_question_ids == [result.question_id]
    assert "版本一" in profile.summary
    assert "旧正文" in service.storage.get_analysis_for_question(result.question_id).possible_blockers[0]
    assert service.get_current_profile(material_key="sample_course") == profile


def test_background_analysis_parses_json_text_outputs(tmp_path: Path) -> None:
    """默认 LLM 生成 JSON 文本时，应映射到画像结构化字段而不是整段塞进 summary。"""

    material_service = _MutableMaterialService()

    def _answer(record, snapshot, conversation_detail):
        """返回最小同步回答，避免本测试关注点落到答疑链路。"""

        return "测试回答"

    def _analysis(record, snapshot):
        """模拟模型按 prompt 示例返回 JSON 对象字符串。"""

        return json.dumps(
            {
                "involved_knowledge_points": ["自由度"],
                "possible_blockers": ["混淆自由度和变量个数"],
                "missing_knowledge": ["独立变量"],
                "suggested_direction": "先解释独立变量再解释自由度。",
                "summary": "用户可能不清楚自由度的判断方式。",
            },
            ensure_ascii=False,
        )

    def _profile(analyses):
        """模拟画像汇总模型按 prompt 示例返回 JSON 对象字符串。"""

        return json.dumps(
            {
                "summary": "用户在 question_json_example 中追问自由度，需要补充独立变量背景。",
                "evidence_question_ids": [analyses[0].question_id],
            },
            ensure_ascii=False,
        )

    service = LearnerProfileService(
        material_service=material_service,
        storage=SystemBFileStorage(tmp_path / "system_b"),
        answer_generator=_answer,
        analysis_generator=_analysis,
        profile_generator=_profile,
    )
    result = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="自由度为什么这样算？",
            anchor=QuestionAnchor(anchor_type="section", section_id="section_001"),
        )
    )

    profile = service.update_profile_for_question(result.question_id)

    analysis = service.storage.get_analysis_for_question(result.question_id)
    assert analysis.involved_knowledge_points == ["自由度"]
    assert analysis.possible_blockers == ["混淆自由度和变量个数"]
    assert analysis.missing_knowledge == ["独立变量"]
    assert analysis.suggested_direction == "先解释独立变量再解释自由度。"
    assert analysis.summary == "用户可能不清楚自由度的判断方式。"
    assert profile.summary.startswith("用户在 question_json_example")
    assert profile.evidence_question_ids == [result.question_id]


def test_system_b_structured_prompts_include_examples(tmp_path: Path) -> None:
    """System B 分析和画像 prompt 应包含统一 JSON 示例约束。"""

    material_service = _MutableMaterialService()
    service = _build_service(tmp_path, material_service)
    result = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="自由度为什么这样算？",
            anchor=QuestionAnchor(anchor_type="section", section_id="section_001"),
        )
    )
    analysis_prompt = build_question_analysis_prompt(result.record)
    profile_prompt = build_profile_summary_prompt(
        [
            QuestionAnalysis(
                question_id=result.question_id,
                material_key=result.record.material_key,
                material_id=result.record.material_id,
                profile_scope_id=result.record.profile_scope_id,
                status="completed",
                involved_knowledge_points=["自由度"],
                possible_blockers=["混淆自由度"],
                missing_knowledge=["独立变量"],
                suggested_direction="先解释独立变量。",
                summary="用户追问自由度。",
            )
        ]
    )

    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in analysis_prompt
    assert '"involved_knowledge_points"' in analysis_prompt
    assert '"possible_blockers"' in analysis_prompt
    assert '"missing_knowledge"' in analysis_prompt
    assert '"suggested_direction"' in analysis_prompt
    assert '"summary"' in analysis_prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in profile_prompt
    assert '"summary"' in profile_prompt
    assert '"evidence_question_ids"' in profile_prompt


def test_answer_question_reuses_single_section_conversation_and_keeps_full_history(
    tmp_path: Path,
) -> None:
    """同一 section 连续提问时应复用唯一会话，并向回答生成器注入完整历史。"""

    material_service = _MutableMaterialService()
    received_history_lengths: list[int] = []

    def _answer(record, snapshot, conversation_detail):
        """记录历史消息长度，便于验证完整历史已经进入回答链路。"""

        received_history_lengths.append(len(conversation_detail.messages))
        return (
            f"历史消息数：{len(conversation_detail.messages)}；"
            f"最后问题：{record.question_text}"
        )

    service = LearnerProfileService(
        material_service=material_service,
        storage=SystemBFileStorage(tmp_path / "system_b"),
        answer_generator=_answer,
    )

    first = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="第一问是什么？",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )
    second = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="第二问接着追问。",
            conversation_id=first.conversation_id,
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )

    assert second.conversation_id == first.conversation_id
    assert received_history_lengths == [1, 3]
    detail = service.get_conversation_detail(first.conversation_id)
    assert detail is not None
    assert [message.content for message in detail.messages] == [
        "第一问是什么？",
        "历史消息数：1；最后问题：第一问是什么？",
        "第二问接着追问。",
        "历史消息数：3；最后问题：第二问接着追问。",
    ]
    assert service.storage.get_question(second.question_id).conversation_message_order == 3


def test_answer_question_without_conversation_id_creates_independent_section_conversation(
    tmp_path: Path,
) -> None:
    """未显式传入 conversation_id 时，同 section 再次提问也应创建独立会话。"""

    material_service = _MutableMaterialService()
    service = _build_service(tmp_path, material_service)

    first = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="第一次提问",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )
    second = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="第二次提问",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )

    assert second.conversation_id != first.conversation_id
    conversations = service.list_material_conversations(material_key="sample_course")
    assert [item.conversation_id for item in conversations] == [
        second.conversation_id,
        first.conversation_id,
    ]
    assert all(item.anchor.section_id == "section_001" for item in conversations)


def test_answer_question_allows_dynamic_update_conversation_append_with_same_scope(
    tmp_path: Path,
) -> None:
    """材料动态更新后，同课程分类的既有会话仍应允许继续追问。"""

    material_service = _MutableMaterialService()
    service = _build_service(tmp_path, material_service)
    first = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="第一版里的问题",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )

    material_service.switch_to_second_version()

    second = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="新版里继续追问",
            conversation_id=first.conversation_id,
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )

    assert second.conversation_id == first.conversation_id
    assert second.record.profile_scope_id == first.record.profile_scope_id


def test_answer_failure_still_preserves_question_record(tmp_path: Path) -> None:
    """同步解答失败时仍应保留原始问题和上下文快照。"""

    material_service = _MutableMaterialService()

    def _failing_answer(record, snapshot, conversation_detail):
        """模拟解答模型失败。"""

        raise RuntimeError("answer failed")

    service = LearnerProfileService(
        material_service=material_service,
        storage=SystemBFileStorage(tmp_path / "system_b"),
        answer_generator=_failing_answer,
    )

    result = service.answer_question(
        QuestionSubmissionRequest(
            material_key="sample_course",
            question_text="什么是自由度？",
            anchor=QuestionAnchor(anchor_type="material"),
        )
    )

    assert result.answer.status == "failed"
    assert service.storage.get_question(result.question_id) is not None
    assert service.get_conversation_detail(result.conversation_id) is not None


def test_build_drawing_explanation_context_supports_section_slide_and_interactive_block(
    tmp_path: Path,
) -> None:
    """绘图解释上下文应能覆盖 section、slide 和 interactive block 三类锚点。"""

    material_service = _MutableMaterialService()
    service = _build_service(tmp_path, material_service)
    material_fingerprint = compute_material_fingerprint(material_service.raw_material)

    section_context = service.build_drawing_explanation_context(
        ManualStrategyInvocationRequest(
            material_key="sample_course",
            material_fingerprint=material_fingerprint,
            strategy_name="drawing_explanation",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )
    slide_context = service.build_drawing_explanation_context(
        ManualStrategyInvocationRequest(
            material_key="sample_course",
            material_fingerprint=material_fingerprint,
            strategy_name="drawing_explanation",
            anchor=QuestionAnchor(
                anchor_type="slide",
                period_id="period_001",
                slide_id="slide_001",
                slide_instance_id="period_001:slide_001:0",
            ),
        )
    )
    block_context = service.build_drawing_explanation_context(
        ManualStrategyInvocationRequest(
            material_key="sample_course",
            material_fingerprint=material_fingerprint,
            strategy_name="drawing_explanation",
            anchor=QuestionAnchor(
                anchor_type="interactive_block",
                period_id="period_001",
                interactive_block_id="interactive_period_001_001",
            ),
        )
    )

    assert section_context.anchor_summary == "section: section_001"
    assert section_context.primary_excerpt == "旧正文"
    assert "slide 摘要" in slide_context.supporting_context
    assert block_context.primary_excerpt == "引用全文：自由度表示独立变量个数。"


def test_invoke_manual_strategy_generates_and_caches_drawing_explanation(
    tmp_path: Path,
) -> None:
    """相同绘图解释请求再次触发时应命中缓存，不重复调用 provider。"""

    material_service = _MutableMaterialService()
    provider_prompts: list[str] = []
    project_root = tmp_path

    def _fake_drawing_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """写入测试图片并记录 prompt，模拟真实 provider 行为。"""

        provider_prompts.append(prompt)
        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"fake-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="gpt-image-2",
        )

    service = LearnerProfileService(
        material_service=material_service,
        storage=SystemBFileStorage(tmp_path / "system_b"),
        drawing_explanation_provider=_fake_drawing_provider,
    )

    first = service.invoke_manual_strategy(
        ManualStrategyInvocationRequest(
            material_key="sample_course",
            material_fingerprint=compute_material_fingerprint(material_service.raw_material),
            strategy_name="drawing_explanation",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
            selected_text="自由度",
            drawing_instructions="画成流程图",
        )
    )
    second = service.invoke_manual_strategy(
        ManualStrategyInvocationRequest(
            material_key="sample_course",
            material_fingerprint=compute_material_fingerprint(material_service.raw_material),
            strategy_name="drawing_explanation",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
            selected_text="自由度",
            drawing_instructions="画成流程图",
        )
    )

    assert first.status == "success"
    assert first.cache_hit is False
    assert second.status == "success"
    assert second.cache_hit is True
    assert first.result.kind == "drawing_explanation"
    assert first.result.image_url.startswith("/api/assets?path=")
    assert first.result.artifact_path.suffix == ".png"
    assert len(provider_prompts) == 1
    assert "自由度" in provider_prompts[0]
    assert "画成流程图" in provider_prompts[0]


def test_manual_drawing_explanation_stays_separate_from_auto_overlay(
    tmp_path: Path,
) -> None:
    """自动 overlay 存在时，手动绘图解释仍应使用自己的 typed payload 和缓存目录。"""

    material_service = _MutableMaterialService()
    storage = SystemBFileStorage(
        tmp_path / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id="material_test",
            base_material_fingerprint=compute_material_fingerprint(material_service.raw_material),
        )
    )
    provider_calls: list[Path] = []

    def _fake_drawing_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """模拟手动绘图解释 provider。"""

        provider_calls.append(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"manual-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="manual-image-model",
        )

    service = LearnerProfileService(
        material_service=material_service,
        storage=storage,
        drawing_explanation_provider=_fake_drawing_provider,
    )

    result = service.invoke_manual_strategy(
        ManualStrategyInvocationRequest(
            material_key="sample_course",
            material_fingerprint=compute_material_fingerprint(material_service.raw_material),
            strategy_name="drawing_explanation",
            anchor=QuestionAnchor(
                anchor_type="section",
                period_id="period_001",
                section_id="section_001",
            ),
        )
    )

    assert result.status == "success"
    assert result.result is not None
    assert result.result.kind == "drawing_explanation"
    assert result.result.artifact_path.parent.name == "drawing_explanations"
    assert provider_calls == [tmp_path / "sample_course" / "drawing_explanations"]
    assert not (
        tmp_path / "system_b" / "sample" / "lesson_001" / "generated_images"
    ).exists()
