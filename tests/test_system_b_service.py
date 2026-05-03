"""System B 服务测试模块。

作用：
    验证提问服务的材料指纹、上下文冻结、同步解答和后台画像更新契约。

调用场景：
    调整 `system_b.service` 的上下文构建、LLM 调用或画像更新流程时运行。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from study_content_opt.system_b.models import (
    LearnerProfile,
    QuestionAnalysis,
    QuestionAnchor,
    QuestionSubmissionRequest,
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
    ViewerSection,
)


class _MutableMaterialService:
    """测试用可变材料服务。

    作用：
        模拟 `ArtifactMaterialService` 的两个读取方法，并允许测试在提问后切换材料版本。
    """

    def __init__(self) -> None:
        """初始化第一版材料。"""

        self.raw_material: dict[str, Any] = {"title": "版本一", "sections": ["old"]}
        self.viewer_material = _build_viewer_material(title="版本一", section_content="旧正文")

    def load_raw_material(self, material_key: str) -> dict[str, object]:
        """返回当前原始材料 JSON。"""

        return self.raw_material

    def load_viewer_material(self, material_key: str) -> ViewerMaterial:
        """返回当前 viewer material。"""

        return self.viewer_material

    def switch_to_second_version(self) -> None:
        """切换到第二版材料，用于验证历史快照不会漂移。"""

        self.raw_material = {"title": "版本二", "sections": ["new"]}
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
        title=title,
        capabilities=ViewerCapabilities(question=True),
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
                slides=[],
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

    def _answer(record, snapshot):
        """返回可识别的同步问题解答。"""

        return f"基于{snapshot.title}回答：{record.question_text}"

    def _analysis(record, snapshot):
        """返回可识别的问题分析对象。"""

        return QuestionAnalysis(
            analysis_id="analysis-test",
            question_id=record.question_id,
            material_key=record.material_key,
            material_id=record.material_id,
            material_fingerprint=record.material_fingerprint,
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
    assert result.answer.status == "answered"
    assert "基于版本一回答" in result.answer.content
    assert not hasattr(result, "profile")
    assert saved.context_snapshot.course_overview == "学习目标：理解自由度。"
    assert saved.context_snapshot.question_section.content == "旧正文"
    assert saved.context_snapshot.citation_source is not None
    assert saved.context_snapshot.citation_source.full_text.startswith("引用全文")
    assert saved.selected_text == "自由度"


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
    old_fingerprint = result.record.material_fingerprint
    material_service.switch_to_second_version()

    profile = service.update_profile_for_question(result.question_id)

    assert isinstance(profile, LearnerProfile)
    assert profile.material_fingerprint == old_fingerprint
    assert profile.evidence_question_ids == [result.question_id]
    assert "版本一" in profile.summary
    assert "旧正文" in service.storage.get_analysis_for_question(result.question_id).possible_blockers[0]
    assert (
        service.get_current_profile(
            material_key="sample_course",
            material_fingerprint=compute_material_fingerprint(material_service.raw_material),
        )
        is None
    )


def test_answer_failure_still_preserves_question_record(tmp_path: Path) -> None:
    """同步解答失败时仍应保留原始问题和上下文快照。"""

    material_service = _MutableMaterialService()

    def _failing_answer(record, snapshot):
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
