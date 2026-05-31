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
from study_content_opt.course_registry import CourseScope
from study_content_opt.providers.image_generation import (
    ImageGenerationProviderError,
    generate_drawing_explanation_image,
)
from study_content_opt.providers.llm import build_text_model, extract_text_response_content
from study_content_opt.system_b.models import (
    ConversationDetail,
    ConversationMessage,
    ConversationRecord,
    DrawingExplanationContext,
    DrawingExplanationPayload,
    LearnerProfile,
    ManualStrategyInvocationRequest,
    ManualStrategyInvocationResponse,
    QuestionAnalysis,
    QuestionAnswer,
    QuestionAnchor,
    QuestionChatStreamEvent,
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
    ViewerInteractiveBlock,
    ViewerMaterial,
    ViewerPeriod,
    ViewerSection,
    ViewerSlide,
)

AnswerGenerator = Callable[
    [QuestionRecord, QuestionContextSnapshot, ConversationDetail],
    str | QuestionAnswer
]
AnalysisGenerator = Callable[[QuestionRecord, QuestionContextSnapshot], str | QuestionAnalysis]
ProfileGenerator = Callable[[list[QuestionAnalysis]], str | LearnerProfile]
DrawingExplanationProvider = Callable[..., DrawingExplanationPayload]


def _parse_json_object_text(value: object) -> dict[str, Any] | None:
    """尝试把模型返回的 JSON 对象文本解析为字典。

    作用：
        兼容画像相关 prompt 明确要求 JSON 对象后，普通文本模型返回字符串的情况。

    关键输入输出：
        输入为任意生成器返回值；若是 JSON 对象字符串则输出 dict，否则返回 None。

    调用场景：
        `_generate_analysis()` 和 `_generate_profile()` 在保留纯文本回退前调用。
    """

    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if stripped.startswith("```"):
        stripped = stripped.removeprefix("```json").removeprefix("```").strip()
        stripped = stripped.removesuffix("```").strip()
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _coerce_string_list(value: object) -> list[str]:
    """把模型返回的列表字段规范化为非空字符串列表。

    作用：
        避免画像 JSON 中混入空值或非字符串元素导致后续存储字段不稳定。

    关键输入输出：
        输入为任意对象；输出为去空白后的字符串列表。

    调用场景：
        解析 `QuestionAnalysis` 与 `LearnerProfile` 的 JSON 文本结果时使用。
    """

    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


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
        drawing_explanation_provider: DrawingExplanationProvider | None = None,
    ) -> None:
        """初始化画像服务。"""

        self.material_service = material_service
        self.storage = storage
        self.settings = settings
        self.answer_generator = answer_generator
        self.analysis_generator = analysis_generator
        self.profile_generator = profile_generator
        self.drawing_explanation_provider = drawing_explanation_provider

    @classmethod
    def create_default(
        cls,
        *,
        material_service: MaterialServiceProtocol,
        data_dir: Path,
        settings: AppSettings | None = None,
        system_b_path_resolver: Callable[[str], str] | None = None,
    ) -> LearnerProfileService:
        """用默认文件存储创建服务实例。"""

        return cls(
            material_service=material_service,
            storage=SystemBFileStorage(
                data_dir,
                system_b_path_resolver=system_b_path_resolver,
            ),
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
            profile_scope_id=snapshot.profile_scope_id,
            material_key=snapshot.material_key,
            material_id=snapshot.material_id,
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
            profile_scope_id=conversation.profile_scope_id,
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

    def stream_question_chat(
        self,
        request: QuestionSubmissionRequest,
    ) -> list[QuestionChatStreamEvent]:
        """生成适配聊天壳的流式事件，并复用同步问答持久化路径。

        关键输入输出：
            输入为前端问题请求；输出为按顺序排列的 delta/done 事件列表。

        调用场景：
            webapp `/api/question-chat/stream` 路由调用后把事件序列化为 SSE。
        """

        result = self.answer_question(request)
        answer_text = result.answer.content or (result.answer.error_message or "未生成回答。")
        delta_chunks = self._split_stream_text(answer_text)
        return [
            *[
                QuestionChatStreamEvent(
                    type="delta",
                    text=chunk,
                )
                for chunk in delta_chunks
            ],
            QuestionChatStreamEvent(
                type="done",
                conversation_id=result.conversation_id,
                question_id=result.question_id,
                content=answer_text,
                answer_status=result.answer.status,
                created_at=result.answer.created_at,
            ),
        ]

    def _split_stream_text(self, text: str) -> list[str]:
        """把同步答案切成适合 SSE 逐步推送的片段。

        作用：
            在不引入真正 token 流实现的前提下，让前端 deep-chat 至少能看到
            逐段增长的内容，而不是单次整段输出。

        调用场景：
            `stream_question_chat()` 在构造 delta 事件前调用。
        """

        normalized = text.strip()
        if not normalized:
            return [""]
        midpoint = max(1, len(normalized) // 2)
        if midpoint >= len(normalized):
            return [normalized]
        return [normalized[:midpoint], normalized[midpoint:]]

    def build_context_snapshot(
        self,
        request: QuestionSubmissionRequest,
    ) -> QuestionContextSnapshot:
        """基于当前 viewer material 构造冻结上下文快照。"""

        viewer_material = self.material_service.load_viewer_material(request.material_key)
        course_scope = self._resolve_course_scope(request.material_key)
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
            profile_scope_id=course_scope.profile_scope_id,
            material_key=request.material_key,
            material_id=viewer_material.material_id,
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
                profile_scope_id=record.profile_scope_id,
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
                    profile_scope_id=record.profile_scope_id,
                    material_key=record.material_key,
                    material_id=record.material_id,
                    status="failed",
                    error_message=str(error),
                )
            )
            return None

    def get_current_profile(
        self,
        *,
        material_key: str,
    ) -> LearnerProfile | None:
        """读取当前材料所属课程分类下的画像。"""

        course_scope = self._resolve_course_scope(material_key)
        return self.storage.get_profile(profile_scope_id=course_scope.profile_scope_id)

    def get_material_fingerprint(self, material_key: str) -> str:
        """计算指定材料当前原始产物指纹。"""

        return compute_material_fingerprint(self.material_service.load_raw_material(material_key))

    def resolve_course_scope(self, material_key: str) -> CourseScope:
        """读取指定材料的课程分类作用域。"""

        return self._resolve_course_scope(material_key)

    def _resolve_course_scope(self, material_key: str) -> CourseScope:
        """从当前学习材料原始 JSON 中读取课程分类作用域。

        作用：
            让 System B 的画像、问题分析和会话边界统一来自 artifact 中已固化的
            `course_scope`，而不是材料内容指纹。

        关键输入输出：
            输入为材料 key；输出为 `CourseScope`，缺失或非法时抛出 ValueError。

        调用场景：
            构造问题快照、读取画像和列出课程会话时调用。
        """

        raw_material = self.material_service.load_raw_material(material_key)
        if "course_scope" not in raw_material:
            raise ValueError(f"learning material is missing course_scope: {material_key}")
        return CourseScope.model_validate(raw_material["course_scope"])

    def _course_category_from_scope_id(self, profile_scope_id: str) -> str:
        """从标准画像作用域中提取课程分类。"""

        prefix = "course_category:"
        if not profile_scope_id.startswith(prefix):
            raise ValueError(f"unsupported profile_scope_id: {profile_scope_id}")
        category = profile_scope_id.removeprefix(prefix).strip()
        if not category:
            raise ValueError("profile_scope_id must include a course category.")
        return category

    def get_section_conversation(
        self,
        *,
        material_key: str,
        section_id: str,
    ) -> ConversationRecord | None:
        """读取某个 section 的兼容历史会话。"""

        course_scope = self._resolve_course_scope(material_key)
        return self.storage.get_section_conversation(
            profile_scope_id=course_scope.profile_scope_id,
            section_id=section_id,
        )

    def list_material_conversations(
        self,
        *,
        material_key: str,
    ) -> list[ConversationRecord]:
        """列出当前课程分类下的全部问答线程。

        关键输入输出：
            输入为材料 key；输出按最近活跃时间倒序排列的会话元数据。

        调用场景：
            课程级提问工作区左侧历史栏读取线程列表时调用。
        """

        course_scope = self._resolve_course_scope(material_key)
        return self.storage.list_material_conversations(
            profile_scope_id=course_scope.profile_scope_id,
        )

    def get_conversation_detail(self, conversation_id: str) -> ConversationDetail | None:
        """读取单个会话的完整详情。"""

        return self.storage.get_conversation_detail(conversation_id)

    def build_drawing_explanation_context(
        self,
        request: ManualStrategyInvocationRequest,
    ) -> DrawingExplanationContext:
        """为绘图解释构造冻结上下文。

        作用：
            基于 section、slide、cite 或 interactive block 锚点收集最相关的课程片段，
            让后续图片 prompt 既忠于材料又足够简洁。
        """

        viewer_material = self.material_service.load_viewer_material(request.material_key)
        raw_material = self.material_service.load_raw_material(request.material_key)
        actual_fingerprint = compute_material_fingerprint(raw_material)
        if actual_fingerprint != request.material_fingerprint:
            raise ValueError("stale_context")

        period = self._resolve_period(viewer_material, request.anchor)
        question_section = self._resolve_question_section(viewer_material, request.anchor)
        citation_source = self._resolve_citation_source(
            viewer_material=viewer_material,
            anchor=request.anchor,
            question_section=question_section,
        )
        slide = self._resolve_slide(viewer_material, request.anchor)
        interactive_block = self._resolve_interactive_block(viewer_material, request.anchor)
        primary_excerpt, supporting_context, anchor_summary = self._build_drawing_focus(
            anchor=request.anchor,
            question_section=question_section,
            citation_source=citation_source,
            slide=slide,
            interactive_block=interactive_block,
        )
        return DrawingExplanationContext(
            material_key=request.material_key,
            material_id=viewer_material.material_id,
            material_fingerprint=actual_fingerprint,
            anchor=request.anchor,
            anchor_summary=anchor_summary,
            primary_excerpt=primary_excerpt,
            supporting_context=supporting_context,
            title=viewer_material.title,
            period_id=period.period_id if period is not None else request.anchor.period_id,
            period_title=period.title if period is not None else None,
            period_teaching_goal=period.teaching_goal if period is not None else None,
            period_summary=period.period_summary if period is not None else None,
            selected_text=request.selected_text,
            drawing_instructions=request.drawing_instructions,
        )

    def invoke_manual_strategy(
        self,
        request: ManualStrategyInvocationRequest,
    ) -> ManualStrategyInvocationResponse:
        """执行一次主动调用策略。

        作用：
            第一版仅支持 `drawing_explanation`，负责锚点校验、缓存命中和图片结果持久化。
        """

        if request.strategy_name != "drawing_explanation":
            return ManualStrategyInvocationResponse(
                strategy_name=request.strategy_name,
                material_key=request.material_key,
                material_fingerprint=request.material_fingerprint,
                anchor=request.anchor,
                status="error",
                error_code="unsupported_strategy",
                error_message="Unsupported manual strategy.",
            )
        try:
            context = self.build_drawing_explanation_context(request)
        except ValueError as error:
            error_code = "stale_context" if str(error) == "stale_context" else "invalid_anchor"
            return ManualStrategyInvocationResponse(
                strategy_name=request.strategy_name,
                material_key=request.material_key,
                material_fingerprint=request.material_fingerprint,
                anchor=request.anchor,
                status="error",
                error_code=error_code,
                error_message="Invalid anchor or stale material context.",
            )

        cache_key = self._build_drawing_cache_key(request, context.material_fingerprint)
        artifact_dir = self._resolve_drawing_artifact_dir(request.material_key)
        artifact_path = artifact_dir / f"{cache_key}.png"
        if artifact_path.is_file():
            payload = self._build_cached_drawing_payload(
                request=request,
                context=context,
                artifact_path=artifact_path,
            )
            return ManualStrategyInvocationResponse(
                strategy_name=request.strategy_name,
                material_key=request.material_key,
                material_fingerprint=context.material_fingerprint,
                anchor=request.anchor,
                status="success",
                cache_hit=True,
                result=payload,
            )

        prompt = self._build_drawing_explanation_prompt(context)
        provider = self.drawing_explanation_provider or self._default_drawing_explanation_provider
        try:
            generated_payload = provider(
                settings=self.settings,
                prompt=prompt,
                output_dir=artifact_dir,
                output_stem=cache_key,
                asset_url_builder=self._build_asset_url_for_artifact,
            )
        except ImageGenerationProviderError as error:
            return ManualStrategyInvocationResponse(
                strategy_name=request.strategy_name,
                material_key=request.material_key,
                material_fingerprint=context.material_fingerprint,
                anchor=request.anchor,
                status="error",
                error_code=error.error_code,  # type: ignore[arg-type]
                error_message=str(error),
            )
        payload = self._finalize_generated_drawing_payload(
            request=request,
            context=context,
            prompt=prompt,
            generated_payload=generated_payload,
        )
        return ManualStrategyInvocationResponse(
            strategy_name=request.strategy_name,
            material_key=request.material_key,
            material_fingerprint=context.material_fingerprint,
            anchor=request.anchor,
            status="success",
            cache_hit=False,
            result=payload,
        )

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
            return generated.model_copy(
                update={
                    "content": extract_text_response_content(generated.content).strip(),
                }
            )
        return QuestionAnswer(
            question_id=record.question_id,
            status="answered",
            content=extract_text_response_content(generated).strip(),
        )

    def _resolve_conversation(
        self,
        *,
        request: QuestionSubmissionRequest,
        snapshot: QuestionContextSnapshot,
    ) -> ConversationRecord:
        """根据请求和课程分类作用域定位或创建当前会话。"""

        if request.conversation_id:
            existing = self.storage.get_conversation(request.conversation_id)
            if existing is None:
                raise ValueError("conversation_id does not exist.")
            if existing.profile_scope_id != snapshot.profile_scope_id:
                raise ValueError("conversation profile scope does not match current material profile scope.")
            return existing
        created = ConversationRecord(
            profile_scope_id=snapshot.profile_scope_id,
            material_key=snapshot.material_key,
            material_id=snapshot.material_id,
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
        parsed_generated = _parse_json_object_text(generated)
        if parsed_generated is not None:
            return QuestionAnalysis(
                question_id=record.question_id,
                profile_scope_id=record.profile_scope_id,
                material_key=record.material_key,
                material_id=record.material_id,
                status="completed",
                involved_knowledge_points=_coerce_string_list(
                    parsed_generated.get("involved_knowledge_points")
                ),
                possible_blockers=_coerce_string_list(parsed_generated.get("possible_blockers")),
                missing_knowledge=_coerce_string_list(parsed_generated.get("missing_knowledge")),
                suggested_direction=str(parsed_generated.get("suggested_direction") or "").strip(),
                summary=str(parsed_generated.get("summary") or "").strip(),
            )
        return QuestionAnalysis(
            question_id=record.question_id,
            profile_scope_id=record.profile_scope_id,
            material_key=record.material_key,
            material_id=record.material_id,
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
        parsed_generated = _parse_json_object_text(generated)
        if parsed_generated is not None:
            return LearnerProfile(
                profile_scope_id=first.profile_scope_id,
                course_category=self._course_category_from_scope_id(first.profile_scope_id),
                summary=str(parsed_generated.get("summary") or "").strip(),
                evidence_question_ids=_coerce_string_list(
                    parsed_generated.get("evidence_question_ids")
                )
                or [analysis.question_id for analysis in analyses],
            )
        return LearnerProfile(
            profile_scope_id=first.profile_scope_id,
            course_category=self._course_category_from_scope_id(first.profile_scope_id),
            summary=str(generated).strip(),
            evidence_question_ids=[analysis.question_id for analysis in analyses],
        )

    def _invoke_llm_text(self, prompt: str, *, operation_name: str) -> str:
        """调用默认文本模型并提取字符串响应。"""

        if self.settings is None:
            raise RuntimeError("LLM settings are not configured for system_b.")
        model = build_text_model(self.settings, operation_name=operation_name)
        return extract_text_response_content(model.invoke(prompt))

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

    def _resolve_slide(
        self,
        viewer_material: ViewerMaterial,
        anchor: QuestionAnchor,
    ) -> ViewerSlide | None:
        """根据锚点定位 slide。"""

        for period in viewer_material.periods:
            for slide in period.slides:
                if anchor.slide_instance_id and slide.slide_instance_id == anchor.slide_instance_id:
                    return slide
                if anchor.slide_id and slide.slide_id == anchor.slide_id:
                    return slide
        return None

    def _resolve_interactive_block(
        self,
        viewer_material: ViewerMaterial,
        anchor: QuestionAnchor,
    ) -> ViewerInteractiveBlock | None:
        """根据锚点定位 interactive block。"""

        for period in viewer_material.periods:
            for block in period.interactive_blocks or []:
                if anchor.interactive_block_id and block.block_id == anchor.interactive_block_id:
                    return block
                if anchor.cite_id and block.cite_id == anchor.cite_id:
                    return block
        return None

    def _build_drawing_focus(
        self,
        *,
        anchor: QuestionAnchor,
        question_section: ViewerSection | None,
        citation_source: ViewerCitationSource | None,
        slide: ViewerSlide | None,
        interactive_block: ViewerInteractiveBlock | None,
    ) -> tuple[str, str, str]:
        """根据锚点提取绘图解释主焦点和补充上下文。"""

        if anchor.anchor_type == "section" and question_section is not None:
            return (
                question_section.content,
                self._join_non_empty_lines(
                    [
                        f"section_id: {question_section.section_id}",
                        f"content_type: {question_section.content_type or 'none'}",
                    ]
                ),
                f"section: {question_section.section_id}",
            )
        if anchor.anchor_type == "slide" and slide is not None:
            return (
                slide.extracted_text or slide.vlm_summary,
                self._join_non_empty_lines(
                    [
                        f"slide_id: {slide.slide_id}",
                        slide.vlm_summary,
                    ]
                ),
                f"slide: {slide.slide_id}",
            )
        if anchor.anchor_type == "interactive_block" and interactive_block is not None:
            return (
                interactive_block.citation_source.full_text,
                self._join_non_empty_lines(
                    [
                        f"interactive_block_id: {interactive_block.block_id}",
                        interactive_block.title,
                    ]
                ),
                f"interactive_block: {interactive_block.block_id}",
            )
        if citation_source is not None:
            return (
                citation_source.full_text,
                self._join_non_empty_lines(
                    [
                        f"cite_id: {citation_source.cite_id}",
                        citation_source.preview_text,
                    ]
                ),
                f"cite: {citation_source.cite_id}",
            )
        raise ValueError("invalid_anchor")

    def _build_drawing_explanation_prompt(
        self,
        context: DrawingExplanationContext,
    ) -> str:
        """构造绘图解释 prompt。"""

        selected_text_block = (
            f"\n重点关注用户选中的文本：{context.selected_text}"
            if context.selected_text
            else ""
        )
        instruction_block = (
            f"\n用户希望图示风格或侧重点：{context.drawing_instructions}"
            if context.drawing_instructions
            else ""
        )
        return (
            "请为当前学习材料生成一张教学解释图。"
            "图片必须服务于理解，不要画成装饰性插画、海报或营销海报。"
            "请忠实于给定锚点上下文，只解释材料中已经出现的概念和关系。"
            "优先使用流程、结构、对比、分层、箭头或标注等教学图示语言。\n\n"
            f"课程标题：{context.title}\n"
            f"锚点：{context.anchor_summary}\n"
            f"Period 标题：{context.period_title or 'none'}\n"
            f"Period 教学目标：{context.period_teaching_goal or 'none'}\n"
            f"Period 摘要：{context.period_summary or 'none'}\n"
            f"当前需要解释的核心内容：{context.primary_excerpt}\n"
            f"补充上下文：{context.supporting_context or 'none'}"
            f"{selected_text_block}"
            f"{instruction_block}\n\n"
            "输出一张清晰、克制、面向学习理解的讲解图。"
        )

    def _build_drawing_cache_key(
        self,
        request: ManualStrategyInvocationRequest,
        material_fingerprint: str,
    ) -> str:
        """根据材料版本、锚点和用户附加说明构造稳定缓存键。"""

        identity = json.dumps(
            {
                "material_fingerprint": material_fingerprint,
                "anchor": request.anchor.model_dump(mode="json"),
                "selected_text": request.selected_text or "",
                "drawing_instructions": request.drawing_instructions or "",
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]

    def _resolve_drawing_artifact_dir(self, material_key: str) -> Path:
        """解析当前材料同级的绘图解释 artifacts 目录。"""

        material_service = self.material_service
        artifacts_dir = getattr(material_service, "artifacts_dir", None)
        if artifacts_dir is None:
            artifacts_dir = self.storage.data_dir.parent
        return Path(artifacts_dir) / material_key / "drawing_explanations"

    def _build_asset_url_for_artifact(self, artifact_path: Path) -> str:
        """把 artifact 路径转换为 viewer 可访问 URL。"""

        material_service = self.material_service
        project_root = getattr(material_service, "project_root", None)
        if project_root is None:
            project_root = self.storage.data_dir.parent
        relative_path = artifact_path.resolve().relative_to(Path(project_root).resolve())
        return f"/api/assets?path={relative_path.as_posix()}"

    def _build_cached_drawing_payload(
        self,
        *,
        request: ManualStrategyInvocationRequest,
        context: DrawingExplanationContext,
        artifact_path: Path,
    ) -> DrawingExplanationPayload:
        """根据已存在的 artifact 构造缓存命中 payload。"""

        return DrawingExplanationPayload(
            material_key=request.material_key,
            material_id=context.material_id,
            material_fingerprint=context.material_fingerprint,
            anchor=request.anchor,
            title="绘图解释",
            prompt_summary=context.primary_excerpt[:120],
            image_url=self._build_asset_url_for_artifact(artifact_path),
            artifact_path=artifact_path,
            model_name="gpt-image-2",
            selected_text=request.selected_text,
            drawing_instructions=request.drawing_instructions,
        )

    def _finalize_generated_drawing_payload(
        self,
        *,
        request: ManualStrategyInvocationRequest,
        context: DrawingExplanationContext,
        prompt: str,
        generated_payload: DrawingExplanationPayload,
    ) -> DrawingExplanationPayload:
        """把 provider 最小结果补全为业务完整 payload。"""

        return generated_payload.model_copy(
            update={
                "material_key": request.material_key,
                "material_id": context.material_id,
                "material_fingerprint": context.material_fingerprint,
                "anchor": request.anchor,
                "title": "绘图解释",
                "prompt_summary": prompt[:200],
                "selected_text": request.selected_text,
                "drawing_instructions": request.drawing_instructions,
            }
        )

    def _default_drawing_explanation_provider(
        self,
        *,
        settings: AppSettings | None,
        prompt: str,
        output_dir: Path,
        output_stem: str,
        asset_url_builder: Callable[[Path], str],
    ) -> DrawingExplanationPayload:
        """默认绘图解释 provider 适配器。"""

        if settings is None:
            raise ImageGenerationProviderError(
                "configuration_error",
                "LLM settings are not configured for drawing explanation image generation.",
            )
        artifact = generate_drawing_explanation_image(
            settings=settings,
            prompt=prompt,
            output_dir=output_dir,
            output_stem=output_stem,
            asset_url_builder=asset_url_builder,
        )
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=artifact.image_url,
            artifact_path=artifact.artifact_path,
            model_name=artifact.model_name,
        )

    def _join_non_empty_lines(self, values: list[str | None]) -> str:
        """把非空文本拼接成多行上下文。"""

        return "\n".join(value for value in values if value)
