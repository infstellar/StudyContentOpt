"""System B 画像服务模块。

作用：
    编排用户提问记录、材料上下文冻结、同步解答、异步问题分析和画像汇总。

调用场景：
    webapp 路由调用 `LearnerProfileService.answer_question()`，
    并在响应后通过后台任务调用 `update_profile_for_question()`。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import build_text_model
from study_content_opt.system_b.models import (
    ConversationDetail,
    ConversationMessage,
    ConversationRecord,
    LearnerProfile,
    QuestionAnalysis,
    QuestionAnswer,
    QuestionAnchor,
    QuestionContextSnapshot,
    QuestionRecord,
    QuestionSubmissionRequest,
    SnapshotCitationSource,
    SnapshotSection,
    SubmitQuestionResult,
)
from study_content_opt.system_b.prompts import (
    build_profile_summary_prompt,
    build_question_analysis_prompt,
    build_question_answer_prompt,
)
from study_content_opt.system_b.storage import SystemBFileStorage
from study_content_opt.webapp.models import (
    ViewerCitationSource,
    ViewerMaterial,
    ViewerPeriod,
    ViewerSection,
)

AnswerGenerator = Callable[
    [QuestionRecord, QuestionContextSnapshot, ConversationDetail],
    str | QuestionAnswer
]
AnalysisGenerator = Callable[[QuestionRecord, QuestionContextSnapshot], str | QuestionAnalysis]
ProfileGenerator = Callable[[list[QuestionAnalysis]], str | LearnerProfile]


class MaterialServiceProtocol(Protocol):
    """System B 依赖的材料读取服务协议。

    作用：
        只约束 `ArtifactMaterialService` 中 system_b 需要的两个读取方法，
        让测试可以注入轻量 fake。
    """

    def load_viewer_material(self, material_key: str) -> ViewerMaterial:
        """按材料 key 读取 viewer material。"""

    def load_raw_material(self, material_key: str) -> dict[str, object]:
        """按材料 key 读取原始 learning material JSON。"""


def compute_material_fingerprint(raw_material: dict[str, object]) -> str:
    """基于规范化原始学习材料 JSON 计算稳定指纹。

    作用：
        避免 viewer DTO 展示字段变化影响画像版本隔离。

    关键输入输出：
        输入为 `learning_material.json` 解析后的对象；输出为 SHA-256 十六进制字符串。

    调用场景：
        构造问题上下文快照和读取当前画像时调用。
    """

    normalized = json.dumps(
        raw_material,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class LearnerProfileService:
    """基于用户主动提问的学习者画像服务。

    作用：
        提供 system_b 第一版 Python service 边界，隐藏存储、LLM prompt 和画像更新细节。

    核心字段含义：
        `material_service` 用于读取当前 viewer material 和原始产物；
        `storage` 保存问题证据、分析和画像；
        三个 generator 允许测试或后续上层替换默认 LLM 调用。

    调用场景：
        webapp 创建单例服务后，在提交问题和后台任务中调用。
    """

    def __init__(
        self,
        *,
        material_service: MaterialServiceProtocol,
        storage: SystemBFileStorage,
        settings: AppSettings | None = None,
        answer_generator: AnswerGenerator | None = None,
        analysis_generator: AnalysisGenerator | None = None,
        profile_generator: ProfileGenerator | None = None,
    ) -> None:
        """初始化画像服务。"""

        self.material_service = material_service
        self.storage = storage
        self.settings = settings
        self.answer_generator = answer_generator
        self.analysis_generator = analysis_generator
        self.profile_generator = profile_generator

    @classmethod
    def create_default(
        cls,
        *,
        material_service: MaterialServiceProtocol,
        data_dir: Path,
        settings: AppSettings | None = None,
    ) -> LearnerProfileService:
        """用默认文件存储创建服务实例。"""

        return cls(
            material_service=material_service,
            storage=SystemBFileStorage(data_dir),
            settings=settings,
        )

    def answer_question(self, request: QuestionSubmissionRequest) -> SubmitQuestionResult:
        """保存提问和冻结快照，并同步返回本次问题解答。

        关键输入输出：
            输入为前端问题请求；输出为问题 ID、问题记录和即时解答。

        调用场景：
            webapp `POST /api/questions` 路由调用；画像更新不在这里等待完成。
        """

        snapshot = self.build_context_snapshot(request)
        conversation = self._resolve_conversation(request=request, snapshot=snapshot)
        next_user_message_order = conversation.message_count + 1
        record = QuestionRecord(
            material_key=snapshot.material_key,
            material_id=snapshot.material_id,
            material_fingerprint=snapshot.material_fingerprint,
            conversation_id=conversation.conversation_id,
            conversation_message_order=next_user_message_order,
            question_text=request.question_text,
            anchor=request.anchor,
            selected_text=request.selected_text,
            context_excerpt=request.context_excerpt,
            context_snapshot=snapshot,
        )
        self.storage.append_question(record)
        self.storage.append_conversation_message(
            ConversationMessage(
                conversation_id=conversation.conversation_id,
                question_id=record.question_id,
                role="user",
                message_order=next_user_message_order,
                content=record.question_text,
            )
        )
        answer_input_detail = self.get_conversation_detail(conversation.conversation_id)
        if answer_input_detail is None:
            raise ValueError("conversation detail should exist after appending user message.")

        try:
            answer = self._generate_answer(record, snapshot, answer_input_detail)
        except Exception as error:
            logger.exception("Question answer generation failed", question_id=record.question_id)
            answer = QuestionAnswer(
                question_id=record.question_id,
                status="failed",
                error_message=str(error),
            )
        self.storage.append_conversation_message(
            ConversationMessage(
                conversation_id=conversation.conversation_id,
                question_id=record.question_id,
                answer_id=answer.answer_id,
                role="assistant",
                message_order=next_user_message_order + 1,
                content=answer.content or (answer.error_message or "未生成回答。"),
                answer_status=answer.status,
            )
        )
        persisted_conversation = ConversationRecord(
            conversation_id=conversation.conversation_id,
            created_at=conversation.created_at,
            updated_at=answer.created_at,
            material_key=conversation.material_key,
            material_id=conversation.material_id,
            material_fingerprint=conversation.material_fingerprint,
            anchor=conversation.anchor,
            message_count=next_user_message_order + 1,
        )
        self.storage.append_conversation(persisted_conversation)
        return SubmitQuestionResult(
            question_id=record.question_id,
            conversation_id=conversation.conversation_id,
            record=record,
            answer=answer,
        )

    def build_context_snapshot(
        self,
        request: QuestionSubmissionRequest,
    ) -> QuestionContextSnapshot:
        """基于当前 viewer material 构造冻结上下文快照。"""

        viewer_material = self.material_service.load_viewer_material(request.material_key)
        raw_material = self.material_service.load_raw_material(request.material_key)
        material_fingerprint = compute_material_fingerprint(raw_material)
        period = self._resolve_period(viewer_material, request.anchor)
        period_sections = [
            self._snapshot_section(section)
            for section in (period.sections if period is not None else [])
        ]
        question_section = self._resolve_question_section(viewer_material, request.anchor)
        citation_source = self._resolve_citation_source(
            viewer_material=viewer_material,
            anchor=request.anchor,
            question_section=question_section,
        )
        return QuestionContextSnapshot(
            material_key=request.material_key,
            material_id=viewer_material.material_id,
            material_fingerprint=material_fingerprint,
            title=viewer_material.title,
            course_overview=(
                viewer_material.course_overview.content
                if viewer_material.course_overview is not None
                else None
            ),
            period_id=period.period_id if period is not None else request.anchor.period_id,
            period_title=period.title if period is not None else None,
            period_teaching_goal=period.teaching_goal if period is not None else None,
            period_topic_tags=list(period.topic_tags) if period is not None else [],
            period_sections=period_sections,
            question_section=(
                self._snapshot_section(question_section) if question_section is not None else None
            ),
            citation_source=(
                self._snapshot_citation_source(citation_source)
                if citation_source is not None
                else None
            ),
            selected_text=request.selected_text,
            context_excerpt=request.context_excerpt,
        )

    def update_profile_for_question(self, question_id: str) -> LearnerProfile | None:
        """基于已保存问题的冻结快照执行后台分析并更新画像。

        关键输入输出：
            输入为问题 ID；输出为更新后的画像，分析失败时返回 `None`。

        调用场景：
            webapp `BackgroundTasks` 在提交问题响应后调用。
        """

        record = self.storage.get_question(question_id)
        if record is None:
            logger.warning("Question record not found for profile update", question_id=question_id)
            return None
        snapshot = record.context_snapshot
        try:
            analysis = self._generate_analysis(record, snapshot)
            self.storage.append_analysis(analysis)
            if analysis.status != "completed":
                return None
            analyses = self.storage.list_analyses(
                material_key=record.material_key,
                material_fingerprint=record.material_fingerprint,
                completed_only=True,
            )
            profile = self._generate_profile(analyses)
            self.storage.save_profile(profile)
            return profile
        except Exception as error:
            logger.exception("Question analysis generation failed", question_id=question_id)
            self.storage.append_analysis(
                QuestionAnalysis(
                    question_id=record.question_id,
                    material_key=record.material_key,
                    material_id=record.material_id,
                    material_fingerprint=record.material_fingerprint,
                    status="failed",
                    error_message=str(error),
                )
            )
            return None

    def get_current_profile(
        self,
        *,
        material_key: str,
        material_fingerprint: str | None = None,
    ) -> LearnerProfile | None:
        """读取当前材料版本下的画像。"""

        resolved_fingerprint = material_fingerprint
        if resolved_fingerprint is None:
            resolved_fingerprint = compute_material_fingerprint(
                self.material_service.load_raw_material(material_key)
            )
        return self.storage.get_profile(
            material_key=material_key,
            material_fingerprint=resolved_fingerprint,
        )

    def get_material_fingerprint(self, material_key: str) -> str:
        """计算指定材料当前原始产物指纹。"""

        return compute_material_fingerprint(self.material_service.load_raw_material(material_key))

    def get_section_conversation(
        self,
        *,
        material_key: str,
        section_id: str,
        material_fingerprint: str | None = None,
    ) -> ConversationRecord | None:
        """读取某个 section 当前唯一会话。"""

        resolved_fingerprint = material_fingerprint or self.get_material_fingerprint(material_key)
        return self.storage.get_section_conversation(
            material_key=material_key,
            material_fingerprint=resolved_fingerprint,
            section_id=section_id,
        )

    def get_conversation_detail(self, conversation_id: str) -> ConversationDetail | None:
        """读取单个会话的完整详情。"""

        return self.storage.get_conversation_detail(conversation_id)

    def _generate_answer(
        self,
        record: QuestionRecord,
        snapshot: QuestionContextSnapshot,
        conversation_detail: ConversationDetail,
    ) -> QuestionAnswer:
        """执行同步问题解答生成。"""

        if self.answer_generator is not None:
            generated = self.answer_generator(record, snapshot, conversation_detail)
        else:
            generated = self._invoke_llm_text(
                build_question_answer_prompt(record, conversation_detail),
                operation_name="system_b_answer_question",
            )
        if isinstance(generated, QuestionAnswer):
            return generated
        return QuestionAnswer(
            question_id=record.question_id,
            status="answered",
            content=str(generated).strip(),
        )

    def _resolve_conversation(
        self,
        *,
        request: QuestionSubmissionRequest,
        snapshot: QuestionContextSnapshot,
    ) -> ConversationRecord:
        """根据请求和材料指纹定位或创建当前会话。"""

        if request.conversation_id:
            existing = self.storage.get_conversation(request.conversation_id)
            if existing is None:
                raise ValueError("conversation_id does not exist.")
            if existing.material_fingerprint != snapshot.material_fingerprint:
                raise ValueError("conversation material fingerprint does not match current material fingerprint.")
            return existing
        section_id = request.anchor.section_id
        if section_id:
            existing = self.storage.get_section_conversation(
                material_key=snapshot.material_key,
                material_fingerprint=snapshot.material_fingerprint,
                section_id=section_id,
            )
            if existing is not None:
                return existing
        created = ConversationRecord(
            material_key=snapshot.material_key,
            material_id=snapshot.material_id,
            material_fingerprint=snapshot.material_fingerprint,
            anchor=request.anchor,
            message_count=0,
        )
        self.storage.append_conversation(created)
        return created

    def _generate_analysis(
        self,
        record: QuestionRecord,
        snapshot: QuestionContextSnapshot,
    ) -> QuestionAnalysis:
        """执行单次问题画像分析生成。"""

        if self.analysis_generator is not None:
            generated = self.analysis_generator(record, snapshot)
        else:
            generated = self._invoke_llm_text(
                build_question_analysis_prompt(record),
                operation_name="system_b_analyze_question",
            )
        if isinstance(generated, QuestionAnalysis):
            return generated
        return QuestionAnalysis(
            question_id=record.question_id,
            material_key=record.material_key,
            material_id=record.material_id,
            material_fingerprint=record.material_fingerprint,
            status="completed",
            summary=str(generated).strip(),
        )

    def _generate_profile(self, analyses: list[QuestionAnalysis]) -> LearnerProfile:
        """基于已完成问题分析生成自然语言画像。"""

        if not analyses:
            raise ValueError("profile update requires at least one completed analysis.")
        if self.profile_generator is not None:
            generated = self.profile_generator(analyses)
        else:
            generated = self._invoke_llm_text(
                build_profile_summary_prompt(analyses),
                operation_name="system_b_summarize_profile",
            )
        if isinstance(generated, LearnerProfile):
            return generated
        first = analyses[0]
        return LearnerProfile(
            material_key=first.material_key,
            material_id=first.material_id,
            material_fingerprint=first.material_fingerprint,
            summary=str(generated).strip(),
            evidence_question_ids=[analysis.question_id for analysis in analyses],
        )

    def _invoke_llm_text(self, prompt: str, *, operation_name: str) -> str:
        """调用默认文本模型并提取字符串响应。"""

        if self.settings is None:
            raise RuntimeError("LLM settings are not configured for system_b.")
        model = build_text_model(self.settings, operation_name=operation_name)
        response = model.invoke(prompt)
        content = getattr(response, "content", response)
        if isinstance(content, list):
            return "\n".join(str(item) for item in content)
        return str(content)

    def _resolve_period(
        self,
        viewer_material: ViewerMaterial,
        anchor: QuestionAnchor,
    ) -> ViewerPeriod | None:
        """根据锚点定位当前 period。"""

        if anchor.period_id:
            for period in viewer_material.periods:
                if period.period_id == anchor.period_id:
                    return period
        question_section = self._resolve_question_section(viewer_material, anchor)
        if question_section is not None and question_section.period_id:
            for period in viewer_material.periods:
                if period.period_id == question_section.period_id:
                    return period
        return viewer_material.periods[0] if viewer_material.periods else None

    def _resolve_question_section(
        self,
        viewer_material: ViewerMaterial,
        anchor: QuestionAnchor,
    ) -> ViewerSection | None:
        """根据锚点定位直接提问 section。"""

        all_sections = [
            *viewer_material.before_all_sections,
            *[
                section
                for period in viewer_material.periods
                for section in period.sections
            ],
            *viewer_material.after_all_sections,
        ]
        if anchor.section_id:
            for section in all_sections:
                if section.section_id == anchor.section_id:
                    return section
        if anchor.cite_id:
            for section in all_sections:
                if anchor.cite_id in section.source_fragment_ids:
                    return section
        return None

    def _resolve_citation_source(
        self,
        *,
        viewer_material: ViewerMaterial,
        anchor: QuestionAnchor,
        question_section: ViewerSection | None,
    ) -> ViewerCitationSource | None:
        """根据 cite 或交互块锚点定位来源内容。"""

        if anchor.cite_id and question_section is not None:
            for source in question_section.citation_sources:
                if source.cite_id == anchor.cite_id:
                    return source
        for period in viewer_material.periods:
            for section in period.sections:
                for source in section.citation_sources:
                    if anchor.cite_id and source.cite_id == anchor.cite_id:
                        return source
            for block in period.interactive_blocks or []:
                if anchor.interactive_block_id and block.block_id == anchor.interactive_block_id:
                    return block.citation_source
                if anchor.cite_id and block.cite_id == anchor.cite_id:
                    return block.citation_source
        return None

    def _snapshot_section(self, section: ViewerSection) -> SnapshotSection:
        """把 viewer section 压缩为冻结快照 section。"""

        return SnapshotSection(
            section_id=section.section_id,
            period_id=section.period_id,
            content=section.content,
            content_type=section.content_type,
            source_tag=section.source_tag,
        )

    def _snapshot_citation_source(
        self,
        source: ViewerCitationSource,
    ) -> SnapshotCitationSource:
        """把 viewer citation source 压缩为冻结快照来源。"""

        return SnapshotCitationSource(
            cite_id=source.cite_id,
            strategy_name=source.strategy_name,
            source_tag=source.source_tag,
            content_type=source.content_type,
            preview_text=source.preview_text,
            full_text=source.full_text,
        )
