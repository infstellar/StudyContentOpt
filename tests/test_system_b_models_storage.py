"""System B 模型与文件存储测试模块。

作用：
    验证问题锚点、上下文快照、问题记录、分析记录和画像文件存储的基础契约。

调用场景：
    修改 `study_content_opt.system_b` 模型或存储实现后，通过 pytest 做回归验证。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from study_content_opt.system_b.models import (
    ConversationDetail,
    ConversationMessage,
    ConversationRecord,
    LearnerProfile,
    QuestionAnchor,
    QuestionAnalysis,
    QuestionContextSnapshot,
    QuestionRecord,
    SnapshotSection,
    SystemBGeneratedAsset,
    SystemBMaterialEnrichmentOverlay,
    SystemBToolRun,
    SystemBValidationIssue,
)
from study_content_opt.material_editing import (
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRecord,
    LinePatchTarget,
)
from study_content_opt.system_b.storage import (
    MaterialOverlayConflictError,
    MaterialOverlayStaleError,
    SystemBFileStorage,
    SystemBStorageConflictError,
)


def _build_snapshot() -> QuestionContextSnapshot:
    """构造测试用冻结上下文快照。"""

    return QuestionContextSnapshot(
        profile_scope_id="course_category:sample",
        material_key="sample_course",
        material_id="material_test",
        title="示例材料",
        course_overview="学习目标：理解自由度。",
        period_id="period_001",
        period_title="第一段",
        period_teaching_goal="理解自由度。",
        period_topic_tags=["test"],
        period_sections=[
            SnapshotSection(
                section_id="section_001",
                period_id="period_001",
                content="正文内容。",
                content_type="基础陈述",
            )
        ],
        question_section=SnapshotSection(
            section_id="section_001",
            period_id="period_001",
            content="正文内容。",
            content_type="基础陈述",
        ),
        selected_text="自由度",
        context_excerpt="这里在解释自由度。",
    )


def test_question_anchor_supports_section_fragment_slide_and_interactive_block() -> None:
    """问题锚点应支持 section、fragment/cite、slide 和交互块来源。"""

    section_anchor = QuestionAnchor(
        anchor_type="section",
        period_id="period_001",
        section_id="section_001",
    )
    fragment_anchor = QuestionAnchor(
        anchor_type="fragment",
        period_id="period_001",
        section_id="section_001",
        cite_id="F0001",
        fragment_source_id="fragment_001",
    )
    slide_anchor = QuestionAnchor(
        anchor_type="slide",
        period_id="period_001",
        slide_id="slide_001",
    )
    interactive_anchor = QuestionAnchor(
        anchor_type="interactive_block",
        period_id="period_001",
        interactive_block_id="interactive_period_001_001",
    )

    assert section_anchor.section_id == "section_001"
    assert fragment_anchor.cite_id == "F0001"
    assert slide_anchor.slide_id == "slide_001"
    assert interactive_anchor.interactive_block_id == "interactive_period_001_001"


def test_required_question_fields_reject_blank_values() -> None:
    """问题记录和上下文快照的关键材料字段不得为空。"""

    with pytest.raises(ValidationError):
        QuestionRecord(
            question_id="q1",
            profile_scope_id="",
            material_key="",
            material_id="material_test",
            question_text="什么是自由度？",
            anchor=QuestionAnchor(anchor_type="material"),
            context_snapshot=_build_snapshot(),
        )

    with pytest.raises(ValidationError):
        QuestionContextSnapshot(
            material_key="sample_course",
            profile_scope_id="",
            material_id="material_test",
            title="示例材料",
        )


def test_file_storage_round_trips_questions_analyses_and_profiles(tmp_path: Path) -> None:
    """文件存储应支持问题、分析和画像的写入与回读。"""

    storage = SystemBFileStorage(tmp_path / "system_b")
    snapshot = _build_snapshot()
    record = QuestionRecord(
        question_id="q1",
        profile_scope_id=snapshot.profile_scope_id,
        material_key=snapshot.material_key,
        material_id=snapshot.material_id,
        question_text="什么是自由度？",
        anchor=QuestionAnchor(
            anchor_type="fragment",
            period_id="period_001",
            section_id="section_001",
            cite_id="F0001",
        ),
        selected_text="自由度",
        context_excerpt="这里在解释自由度。",
        context_snapshot=snapshot,
    )
    analysis = QuestionAnalysis(
        analysis_id="a1",
        question_id="q1",
        profile_scope_id=snapshot.profile_scope_id,
        material_key=snapshot.material_key,
        material_id=snapshot.material_id,
        status="completed",
        involved_knowledge_points=["自由度"],
        possible_blockers=["不知道独立变量的含义"],
        missing_knowledge=["变量独立性"],
        suggested_direction="先解释独立变量。",
        summary="用户可能卡在自由度和变量数量的关系上。",
    )
    profile = LearnerProfile(
        profile_id="p1",
        profile_scope_id=snapshot.profile_scope_id,
        course_category="sample",
        summary="当前用户可能需要更多自由度例子。",
        evidence_question_ids=["q1"],
    )

    storage.append_question(record)
    storage.append_analysis(analysis)
    storage.save_profile(profile)

    assert storage.get_question("q1") == record
    assert storage.list_questions(
        profile_scope_id="course_category:sample",
    ) == [record]
    assert storage.get_analysis_for_question("q1") == analysis
    assert storage.list_analyses(
        profile_scope_id="course_category:sample",
    ) == [analysis]
    assert storage.get_profile(
        profile_scope_id="course_category:sample",
    ) == profile


def test_file_storage_partitions_records_by_profile_scope(tmp_path: Path) -> None:
    """启用课程分片后，记录应写入各自课程目录。"""

    storage = SystemBFileStorage(
        tmp_path / "system_b",
        system_b_path_resolver=lambda profile_scope_id: {
            "course_category:sample": "sample",
            "course_category:other": "other",
        }[profile_scope_id],
    )
    snapshot = _build_snapshot()
    sample_record = QuestionRecord(
        question_id="q1",
        profile_scope_id="course_category:sample",
        material_key="sample_course",
        material_id="material_test",
        question_text="什么是自由度？",
        anchor=QuestionAnchor(anchor_type="material"),
        context_snapshot=snapshot,
    )
    other_record = sample_record.model_copy(
        update={
            "question_id": "q2",
            "profile_scope_id": "course_category:other",
            "material_key": "other_course",
        }
    )

    storage.append_question(sample_record)
    storage.append_question(other_record)

    assert (tmp_path / "system_b" / "sample" / "questions.jsonl").is_file()
    assert (tmp_path / "system_b" / "other" / "questions.jsonl").is_file()
    assert storage.list_questions(profile_scope_id="course_category:sample") == [sample_record]
    assert storage.list_questions(profile_scope_id="course_category:other") == [other_record]
    assert storage.get_question("q1") == sample_record


def test_file_storage_scans_partitions_for_conversation_detail_and_detects_conflicts(
    tmp_path: Path,
) -> None:
    """只按 conversation_id 查询详情时，应扫描分片并拒绝多命中。"""

    storage = SystemBFileStorage(
        tmp_path / "system_b",
        system_b_path_resolver=lambda profile_scope_id: {
            "course_category:sample": "sample",
            "course_category:other": "other",
        }[profile_scope_id],
    )
    sample_conversation = ConversationRecord(
        conversation_id="conversation_001",
        profile_scope_id="course_category:sample",
        material_key="sample_course",
        material_id="material_test",
        anchor=QuestionAnchor(anchor_type="material"),
        message_count=1,
    )
    sample_message = ConversationMessage(
        conversation_id="conversation_001",
        question_id="q1",
        role="user",
        message_order=1,
        content="样例问题",
    )

    assert storage.get_conversation_detail("missing") is None

    storage.append_conversation(sample_conversation)
    storage.append_conversation_message(sample_message)

    detail = storage.get_conversation_detail("conversation_001")
    assert detail == ConversationDetail(
        conversation=sample_conversation,
        messages=[sample_message],
    )

    storage.append_conversation(
        sample_conversation.model_copy(
            update={
                "profile_scope_id": "course_category:other",
                "material_key": "other_course",
            }
        )
    )

    with pytest.raises(SystemBStorageConflictError, match="conversation_001"):
        storage.get_conversation_detail("conversation_001")


def test_file_storage_round_trips_conversations_and_messages(tmp_path: Path) -> None:
    """文件存储应支持显式会话元数据和消息流的写入与回读。"""

    storage = SystemBFileStorage(tmp_path / "system_b")
    snapshot = _build_snapshot()
    conversation = ConversationRecord(
        conversation_id="conversation_001",
        profile_scope_id=snapshot.profile_scope_id,
        material_key=snapshot.material_key,
        material_id=snapshot.material_id,
        anchor=QuestionAnchor(
            anchor_type="section",
            period_id="period_001",
            section_id="section_001",
        ),
        message_count=4,
    )
    user_message = ConversationMessage(
        message_id="message_001",
        conversation_id="conversation_001",
        question_id="q1",
        role="user",
        message_order=1,
        content="什么是自由度？",
    )
    assistant_message = ConversationMessage(
        message_id="message_002",
        conversation_id="conversation_001",
        question_id="q1",
        answer_id="a1",
        role="assistant",
        message_order=2,
        content="自由度表示描述系统状态所需的独立变量个数。",
        answer_status="answered",
    )

    storage.append_conversation(conversation)
    storage.append_conversation_message(user_message)
    storage.append_conversation_message(assistant_message)

    assert storage.get_conversation("conversation_001") == conversation
    assert (
        storage.get_section_conversation(
            profile_scope_id="course_category:sample",
            section_id="section_001",
        )
        == conversation
    )
    assert storage.list_conversation_messages("conversation_001") == [
        user_message,
        assistant_message,
    ]
    assert storage.get_conversation_detail("conversation_001") == ConversationDetail(
        conversation=conversation,
        messages=[user_message, assistant_message],
    )


def test_file_storage_lists_material_conversations_by_recent_activity(
    tmp_path: Path,
) -> None:
    """课程级会话列表应按课程分类隔离，并按最近更新时间倒序返回。"""

    storage = SystemBFileStorage(tmp_path / "system_b")
    first = ConversationRecord(
        conversation_id="conversation_old",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:10+00:00",
        profile_scope_id="course_category:sample",
        material_key="sample_course",
        material_id="material_test",
        anchor=QuestionAnchor(anchor_type="section", section_id="section_001"),
        message_count=2,
    )
    updated_first = first.model_copy(
        update={
            "updated_at": "2026-01-01T00:00:30+00:00",
            "message_count": 4,
        }
    )
    second = ConversationRecord(
        conversation_id="conversation_new",
        created_at="2026-01-01T00:00:05+00:00",
        updated_at="2026-01-01T00:00:20+00:00",
        profile_scope_id="course_category:sample",
        material_key="sample_course",
        material_id="material_test",
        anchor=QuestionAnchor(anchor_type="section", section_id="section_001"),
        message_count=2,
    )
    other_version = ConversationRecord(
        conversation_id="conversation_other_scope",
        profile_scope_id="course_category:other",
        material_key="other_course",
        material_id="material_test",
        anchor=QuestionAnchor(anchor_type="section", section_id="section_001"),
        message_count=2,
    )

    storage.append_conversation(first)
    storage.append_conversation(second)
    storage.append_conversation(other_version)
    storage.append_conversation(updated_first)

    conversations = storage.list_material_conversations(
        profile_scope_id="course_category:sample",
    )

    assert [item.conversation_id for item in conversations] == [
        "conversation_old",
        "conversation_new",
    ]
    assert conversations[0].message_count == 4


def test_file_storage_builds_implicit_legacy_section_conversation(tmp_path: Path) -> None:
    """旧问题记录没有显式会话时，仍应能按 section 回读隐式单消息会话。"""

    storage = SystemBFileStorage(tmp_path / "system_b")
    snapshot = _build_snapshot()
    legacy_record = QuestionRecord(
        question_id="legacy_q1",
        profile_scope_id=snapshot.profile_scope_id,
        material_key=snapshot.material_key,
        material_id=snapshot.material_id,
        question_text="旧问题还能看到吗？",
        anchor=QuestionAnchor(
            anchor_type="section",
            period_id="period_001",
            section_id="section_001",
        ),
        context_snapshot=snapshot,
    )
    storage.append_question(legacy_record)

    implicit_conversation = storage.get_section_conversation(
        profile_scope_id="course_category:sample",
        section_id="section_001",
    )
    assert implicit_conversation is not None
    assert implicit_conversation.conversation_id == "legacy::legacy_q1"
    assert implicit_conversation.message_count == 1

    detail = storage.get_conversation_detail("legacy::legacy_q1")
    assert detail is not None
    assert detail.conversation == implicit_conversation
    assert [message.role for message in detail.messages] == ["user"]
    assert detail.messages[0].content == "旧问题还能看到吗？"


def _build_overlay_patch() -> LinePatchRecord:
    """构造测试用 System B overlay patch。"""

    return LinePatchRecord(
        patch_id="sysb_concept_image_patch_0001",
        batch_id="sysb_concept_image_batch_0001",
        batch_sequence=1,
        patch_sequence=1,
        base_version="base_001",
        result_version="v_001",
        op="insert_after",
        target=LinePatchTarget(
            period_id="period_001",
            section_id="section_001",
            start_line=1,
            end_line=1,
        ),
        match=LinePatchMatch(text="正文内容。"),
        payload=LinePatchPayload(
            kind="markdown",
            content="![概念图](/api/assets?path=artifacts/system_b/sample/lesson/generated_images/a.png)",
            metadata={"source": "system_b_concept_image"},
        ),
    )


def test_material_enrichment_overlay_model_contains_only_dynamic_increments() -> None:
    """overlay 模型只应保存增量、工具记录、资源和诊断，不复制稳定正文。"""

    overlay = SystemBMaterialEnrichmentOverlay(
        material_key="sample_course",
        material_id="material_test",
        base_material_fingerprint="fingerprint_001",
        line_patches=[_build_overlay_patch()],
        tool_runs=[
            SystemBToolRun(
                tool_run_id="tool_run_001",
                planner_operation="system_b_concept_image_enrichment_planner",
                period_id="period_001",
                action_hash="hash_001",
                status="succeeded",
                patch_ids=["sysb_concept_image_patch_0001"],
                asset_ids=["asset_001"],
                prompt_hash="prompt_001",
            )
        ],
        generated_assets=[
            SystemBGeneratedAsset(
                asset_id="asset_001",
                action_hash="hash_001",
                period_id="period_001",
                relative_path="sample/lesson/generated_images/a.png",
                image_url="/api/assets?path=artifacts/system_b/sample/lesson/generated_images/a.png",
                model_name="gpt-image-2",
                prompt_hash="prompt_001",
            )
        ],
        validation_issues=[
            SystemBValidationIssue(
                code="stale_base_fingerprint",
                message="base fingerprint changed",
                material_key="sample_course",
                period_id="period_001",
                tool_name="draw_concept_image",
                action_hash="hash_001",
            )
        ],
    )

    payload = overlay.model_dump(mode="json")
    assert payload["schema_version"] == "system_b_material_enrichment_v1"
    assert payload["line_patches"][0]["patch_id"].startswith("sysb_")
    assert payload["tool_runs"][0]["patch_ids"] == ["sysb_concept_image_patch_0001"]
    assert "periods" not in payload
    assert "sections" not in payload
    assert "fragments" not in payload
    assert "content_core" not in payload


def test_file_storage_round_trips_material_enrichment_overlay_at_material_level(
    tmp_path: Path,
) -> None:
    """material enrichment overlay 应写入材料级目录，不影响课程级画像目录。"""

    storage = SystemBFileStorage(
        tmp_path / "system_b",
        system_b_path_resolver=lambda profile_scope_id: {"course_category:sample": "sample"}[
            profile_scope_id
        ],
        system_b_material_path_resolver=lambda material_key: {
            "sample_course": "sample/lesson_001"
        }[material_key],
    )
    overlay = SystemBMaterialEnrichmentOverlay(
        material_key="sample_course",
        material_id="material_test",
        base_material_fingerprint="fingerprint_001",
        line_patches=[_build_overlay_patch()],
    )
    profile = LearnerProfile(
        profile_id="p1",
        profile_scope_id="course_category:sample",
        course_category="sample",
        summary="课程级画像仍保存在课程目录。",
        evidence_question_ids=["q1"],
    )

    storage.save_profile(profile)
    storage.save_material_enrichment_overlay(overlay)

    assert (tmp_path / "system_b" / "sample" / "profiles.json").is_file()
    overlay_path = tmp_path / "system_b" / "sample" / "lesson_001" / "material_enrichment.json"
    assert overlay_path.is_file()
    assert storage.get_material_enrichment_overlay("sample_course") == overlay
    assert (
        storage.resolve_material_generated_images_dir("sample_course")
        == tmp_path / "system_b" / "sample" / "lesson_001" / "generated_images"
    )


def test_material_overlay_append_rejects_stale_base_fingerprint(tmp_path: Path) -> None:
    """追加 overlay patch 前应校验 base fingerprint，不一致时拒绝写入。"""

    storage = SystemBFileStorage(
        tmp_path / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    overlay = SystemBMaterialEnrichmentOverlay(
        material_key="sample_course",
        material_id="material_test",
        base_material_fingerprint="fingerprint_old",
    )
    storage.save_material_enrichment_overlay(overlay)

    with pytest.raises(MaterialOverlayStaleError, match="fingerprint_new"):
        storage.append_material_overlay_patch_records(
            material_key="sample_course",
            current_base_material_fingerprint="fingerprint_new",
            patches=[_build_overlay_patch()],
            tool_runs=[],
            generated_assets=[],
            validation_issues=[],
        )

    stored = storage.get_material_enrichment_overlay("sample_course")
    assert stored is not None
    assert stored.line_patches == []
    assert [issue.code for issue in stored.validation_issues] == ["stale_base_fingerprint"]


def test_material_overlay_append_detects_concurrent_update(tmp_path: Path) -> None:
    """读取和写回之间 overlay 被修改时，应拒绝覆盖他人写入。"""

    storage = SystemBFileStorage(
        tmp_path / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id="material_test",
            base_material_fingerprint="fingerprint_001",
        )
    )
    read_state = storage.read_material_enrichment_overlay_for_update("sample_course")
    storage.append_material_overlay_patch_records(
        material_key="sample_course",
        current_base_material_fingerprint="fingerprint_001",
        patches=[_build_overlay_patch()],
        tool_runs=[],
        generated_assets=[],
        validation_issues=[],
    )

    with pytest.raises(MaterialOverlayConflictError):
        storage.write_material_enrichment_overlay_for_update(
            expected_state=read_state,
            overlay=read_state.overlay.model_copy(
                update={"validation_issues": [SystemBValidationIssue(code="late", message="late")]}
            ),
        )

    stored = storage.get_material_enrichment_overlay("sample_course")
    assert stored is not None
    assert [patch.patch_id for patch in stored.line_patches] == [
        "sysb_concept_image_patch_0001"
    ]
