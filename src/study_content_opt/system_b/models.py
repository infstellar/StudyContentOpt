"""System B 数据模型模块。

作用：
    定义用户提问、上下文快照、单次分析、即时解答和学习者画像的稳定外壳。

调用场景：
    `system_b.service`、`system_b.storage` 和 webapp DTO 适配层都会复用这些模型。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator

AnchorType = Literal["material", "section", "fragment", "cite", "slide", "interactive_block"]
AnswerStatus = Literal["answered", "failed"]
AnalysisStatus = Literal["pending", "completed", "failed"]
ConversationMessageRole = Literal["user", "assistant"]
ManualStrategyErrorCode = Literal[
    "unsupported_strategy",
    "invalid_anchor",
    "stale_context",
    "configuration_error",
    "model_error",
    "unsupported_image_generation",
]


def _now_iso() -> str:
    """生成统一的 UTC ISO 时间字符串。"""

    return datetime.now(UTC).isoformat()


def _new_id(prefix: str) -> str:
    """生成带业务前缀的短随机标识。"""

    return f"{prefix}_{uuid4().hex}"


class QuestionAnchor(BaseModel):
    """用户提问发生位置锚点。

    作用：
        描述提问来自材料、section、fragment/cite、slide 或交互块附近的哪一个位置。

    核心字段含义：
        `anchor_type` 表示锚点类别；`section_id` 是正文默认稳定锚点；
        `cite_id`、`fragment_source_id`、`slide_id` 和 `interactive_block_id`
        保存更细粒度来源。

    调用场景：
        前端提交问题时由 webapp DTO 转换得到，问题记录和画像证据都保存该对象。
    """

    anchor_type: AnchorType
    period_id: str | None = None
    section_id: str | None = None
    cite_id: str | None = None
    fragment_source_id: str | None = None
    slide_instance_id: str | None = None
    slide_id: str | None = None
    interactive_block_id: str | None = None

    @field_validator(
        "period_id",
        "section_id",
        "cite_id",
        "fragment_source_id",
        "slide_instance_id",
        "slide_id",
        "interactive_block_id",
    )
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """把可选文本字段统一去掉首尾空白，空串视为缺失。"""

        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class SnapshotSection(BaseModel):
    """冻结快照中的 section 摘要。

    作用：
        保存提问时 viewer 中可见的 section 关键文本，避免异步分析读到新材料。

    核心字段含义：
        `section_id` 和 `period_id` 标识位置；`content` 是实际用于解答和分析的正文。

    调用场景：
        `QuestionContextSnapshot.period_sections` 和 `question_section` 使用该对象。
    """

    section_id: str
    period_id: str | None = None
    content: str
    content_type: str | None = None
    source_tag: str | None = None


class SnapshotCitationSource(BaseModel):
    """冻结快照中的 cite/fragment 来源内容。

    作用：
        保存用户从 fragment/cite 详情发问时实际指向的来源正文和来源元信息。

    调用场景：
        `QuestionContextSnapshot.citation_source` 在存在 `cite_id` 或交互块锚点时使用。
    """

    cite_id: str
    strategy_name: str
    source_tag: str | None = None
    content_type: str | None = None
    preview_text: str = ""
    full_text: str = ""


class QuestionContextSnapshot(BaseModel):
    """提问发生时冻结的材料上下文快照。

    作用：
        固化同步解答和异步分析实际使用的课程背景、period 内容和来源锚点。

    核心字段含义：
        `material_fingerprint` 标识原始学习材料版本；`course_overview` 是课程级背景；
        `period_sections` 保存当前 period 的全部正文；`question_section` 保存直接提问段落；
        `citation_source` 保存 fragment/cite 来源内容。

    调用场景：
        `answer_question()` 保存问题记录前构造，后续分析不得重新读取最新材料覆盖它。
    """

    material_key: str
    material_id: str
    material_fingerprint: str
    title: str
    course_overview: str | None = None
    period_id: str | None = None
    period_title: str | None = None
    period_teaching_goal: str | None = None
    period_topic_tags: list[str] = Field(default_factory=list)
    period_sections: list[SnapshotSection] = Field(default_factory=list)
    question_section: SnapshotSection | None = None
    citation_source: SnapshotCitationSource | None = None
    selected_text: str | None = None
    context_excerpt: str | None = None

    @field_validator("material_key", "material_id", "material_fingerprint", "title")
    @classmethod
    def require_non_blank_identity(cls, value: str) -> str:
        """校验上下文快照的材料身份字段必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required identity field must not be blank.")
        return stripped


class QuestionRecord(BaseModel):
    """用户主动提问记录。

    作用：
        保存原始问题、材料身份、发生锚点和冻结上下文，是画像证据追溯的最小单位。

    调用场景：
        `LearnerProfileService.answer_question()` 首先创建并落盘该对象。
    """

    question_id: str = Field(default_factory=lambda: _new_id("question"))
    created_at: str = Field(default_factory=_now_iso)
    material_key: str
    material_id: str
    material_fingerprint: str
    conversation_id: str | None = None
    conversation_message_order: int | None = None
    question_text: str
    anchor: QuestionAnchor
    selected_text: str | None = None
    context_excerpt: str | None = None
    context_snapshot: QuestionContextSnapshot

    @field_validator("material_key", "material_id", "material_fingerprint", "question_text")
    @classmethod
    def require_non_blank_text(cls, value: str) -> str:
        """校验问题记录的关键文本字段必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required question field must not be blank.")
        return stripped


class QuestionSubmissionRequest(BaseModel):
    """提交问题服务请求。

    作用：
        表示 webapp 传给 system_b 的最小问题输入，不包含前端用户身份。

    调用场景：
        webapp `POST /api/questions` DTO 转换后传入 `answer_question()`。
    """

    material_key: str
    question_text: str
    conversation_id: str | None = None
    anchor: QuestionAnchor = Field(default_factory=lambda: QuestionAnchor(anchor_type="material"))
    selected_text: str | None = None
    context_excerpt: str | None = None

    @field_validator("material_key", "question_text")
    @classmethod
    def require_non_blank_request_text(cls, value: str) -> str:
        """校验提交请求中的材料 key 和问题文本必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required request field must not be blank.")
        return stripped


class ManualStrategyInvocationRequest(BaseModel):
    """主动调用策略请求。

    作用：
        表示前端或未来 system_b 主动触发的按需策略请求，
        由 webapp 作为 HTTP 入口转交给 system_b 服务。

    调用场景：
        `POST /api/manual-strategy-invocations` 请求体使用该对象。
    """

    material_key: str
    material_fingerprint: str
    strategy_name: str
    anchor: QuestionAnchor = Field(default_factory=lambda: QuestionAnchor(anchor_type="material"))
    selected_text: str | None = None
    drawing_instructions: str | None = None

    @field_validator("material_key", "material_fingerprint", "strategy_name")
    @classmethod
    def require_non_blank_request_identity(cls, value: str) -> str:
        """校验主动调用请求的身份字段必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required manual strategy field must not be blank.")
        return stripped

    @field_validator("selected_text", "drawing_instructions")
    @classmethod
    def normalize_optional_request_text(cls, value: str | None) -> str | None:
        """把可选文本统一去掉首尾空白，空串视为缺失。"""

        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class QuestionAnswer(BaseModel):
    """单次问题即时解答。

    作用：
        面向用户返回本次问题解答状态和正文，与画像分析结果解耦。

    调用场景：
        `answer_question()` 同步返回，webapp 提交问题接口只暴露该对象的必要字段。
    """

    answer_id: str = Field(default_factory=lambda: _new_id("answer"))
    question_id: str
    status: AnswerStatus
    content: str = ""
    error_message: str | None = None
    created_at: str = Field(default_factory=_now_iso)


class QuestionChatStreamEvent(BaseModel):
    """流式提问事件对象。

    作用：
        表示 question chat SSE 传输中的增量文本、终局事件或错误事件，
        让 webapp 与前端在同一套事件格式上协作。

    调用场景：
        `LearnerProfileService.stream_question_chat()` 逐步产出该对象，
        webapp 路由再把它序列化为 SSE。
    """

    type: Literal["delta", "done", "error"]
    text: str | None = None
    conversation_id: str | None = None
    question_id: str | None = None
    content: str | None = None
    answer_status: AnswerStatus | None = None
    error_message: str | None = None
    created_at: str = Field(default_factory=_now_iso)


class ConversationRecord(BaseModel):
    """section 级连续问答会话元数据。

    作用：
        表示某个材料版本下、某个 section 当前唯一可追加会话的聚合外壳。

    核心字段含义：
        `conversation_id` 是稳定主键；`material_key`、`material_fingerprint`
        和 `anchor.section_id` 共同限定单会话边界；`message_count` 表示当前消息条数。

    调用场景：
        `LearnerProfileService.answer_question()` 创建或复用会话时保存，
        webapp 按 section 或 conversation_id 读取历史时复用该对象。
    """

    conversation_id: str = Field(default_factory=lambda: _new_id("conversation"))
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)
    material_key: str
    material_id: str
    material_fingerprint: str
    anchor: QuestionAnchor
    message_count: int = 0

    @field_validator("material_key", "material_id", "material_fingerprint")
    @classmethod
    def require_non_blank_conversation_identity(cls, value: str) -> str:
        """校验会话身份字段必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required conversation field must not be blank.")
        return stripped


class ConversationMessage(BaseModel):
    """会话中的单条消息记录。

    作用：
        保存连续问答里的用户消息或助手消息，供历史回读和 prompt 构造复用。

    核心字段含义：
        `message_order` 表示会话内稳定顺序；`question_id` 用于把消息追溯回问题证据；
        `answer_id` 与 `answer_status` 只在助手消息上出现。

    调用场景：
        问题提交成功后先写 user 消息，再写 assistant 消息；读取会话详情时按序返回。
    """

    message_id: str = Field(default_factory=lambda: _new_id("message"))
    conversation_id: str
    question_id: str
    answer_id: str | None = None
    role: ConversationMessageRole
    message_order: int
    content: str
    answer_status: AnswerStatus | None = None
    created_at: str = Field(default_factory=_now_iso)

    @field_validator("conversation_id", "question_id", "content")
    @classmethod
    def require_non_blank_message_text(cls, value: str) -> str:
        """校验消息身份字段和正文必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required conversation message field must not be blank.")
        return stripped


class ConversationDetail(BaseModel):
    """完整会话详情对象。

    作用：
        聚合会话元数据和按顺序排列的消息流，供 webapp 历史读取和回答 prompt 注入。

    调用场景：
        `SystemBFileStorage.get_conversation_detail()` 和
        `LearnerProfileService.get_conversation_detail()` 返回该对象。
    """

    conversation: ConversationRecord
    messages: list[ConversationMessage] = Field(default_factory=list)


class DrawingExplanationContext(BaseModel):
    """绘图解释上下文快照。

    作用：
        把某个阅读锚点周围的课程信息、正文和用户附加说明整理成稳定 prompt 输入。

    调用场景：
        system_b 的主动调用策略服务在真正调用图像模型前构造该对象。
    """

    material_key: str
    material_id: str
    material_fingerprint: str
    strategy_name: str = "drawing_explanation"
    anchor: QuestionAnchor
    anchor_summary: str
    primary_excerpt: str
    supporting_context: str
    title: str
    period_id: str | None = None
    period_title: str | None = None
    period_teaching_goal: str | None = None
    period_summary: str | None = None
    selected_text: str | None = None
    drawing_instructions: str | None = None


class DrawingExplanationPayload(BaseModel):
    """绘图解释结果载荷。

    作用：
        保存一张绘图解释图片的渲染信息、来源锚点和持久化路径，
        让 webapp 可以直接返回给前端渲染。

    调用场景：
        主动调用策略成功后由 system_b 返回，并作为 webapp 响应 payload。
    """

    kind: Literal["drawing_explanation"] = "drawing_explanation"
    strategy_name: Literal["drawing_explanation"] = "drawing_explanation"
    material_key: str = ""
    material_id: str = ""
    material_fingerprint: str = ""
    anchor: QuestionAnchor = Field(default_factory=lambda: QuestionAnchor(anchor_type="material"))
    title: str = "绘图解释"
    prompt_summary: str = ""
    image_url: str = ""
    artifact_path: Path = Field(default_factory=Path)
    model_name: str = "gpt-image-2"
    selected_text: str | None = None
    drawing_instructions: str | None = None
    created_at: str = Field(default_factory=_now_iso)

    @classmethod
    def build_generated_artifact(
        cls,
        *,
        image_url: str,
        artifact_path: Path,
        model_name: str,
    ) -> DrawingExplanationPayload:
        """构造最小可持久化绘图结果对象。

        作用：
            供图像 provider 在只知道文件路径与可访问 URL 的情况下，
            先生成一个最小结果，再由 system_b 填充上下文信息。

        调用场景：
            `generate_drawing_explanation_image()` 成功后调用。
        """

        return cls(
            image_url=image_url,
            artifact_path=artifact_path,
            model_name=model_name,
        )


class ManualStrategyInvocationResponse(BaseModel):
    """主动调用策略响应。

    作用：
        统一返回成功或失败状态、缓存命中情况和策略结果载荷，
        让 webapp 直接透传给前端。

    调用场景：
        `LearnerProfileService.invoke_manual_strategy()` 的返回值。
    """

    strategy_name: str
    material_key: str
    material_fingerprint: str
    anchor: QuestionAnchor
    status: Literal["success", "error"]
    cache_hit: bool = False
    result: DrawingExplanationPayload | None = None
    error_code: ManualStrategyErrorCode | None = None
    error_message: str | None = None
    created_at: str = Field(default_factory=_now_iso)


class QuestionAnalysis(BaseModel):
    """单次问题画像分析结果。

    作用：
        面向画像系统记录一个问题可能涉及的知识点、卡住原因和解释建议。

    调用场景：
        webapp 后台任务调用 `update_profile_for_question()` 后追加写入。
    """

    analysis_id: str = Field(default_factory=lambda: _new_id("analysis"))
    question_id: str
    material_key: str
    material_id: str
    material_fingerprint: str
    status: AnalysisStatus = "pending"
    involved_knowledge_points: list[str] = Field(default_factory=list)
    possible_blockers: list[str] = Field(default_factory=list)
    missing_knowledge: list[str] = Field(default_factory=list)
    suggested_direction: str = ""
    summary: str = ""
    error_message: str | None = None
    created_at: str = Field(default_factory=_now_iso)

    @field_validator("question_id", "material_key", "material_id", "material_fingerprint")
    @classmethod
    def require_non_blank_analysis_identity(cls, value: str) -> str:
        """校验分析记录的证据和材料身份必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required analysis field must not be blank.")
        return stripped


class LearnerProfile(BaseModel):
    """自然语言学习者画像。

    作用：
        在单用户、单材料产物版本范围内保存当前画像摘要和证据问题列表。

    调用场景：
        后台画像更新保存该对象，webapp 画像读取接口返回其摘要和证据 ID。
    """

    profile_id: str = Field(default_factory=lambda: _new_id("profile"))
    material_key: str
    material_id: str
    material_fingerprint: str
    summary: str
    evidence_question_ids: list[str] = Field(min_length=1)
    updated_at: str = Field(default_factory=_now_iso)

    @field_validator("material_key", "material_id", "material_fingerprint", "summary")
    @classmethod
    def require_non_blank_profile_text(cls, value: str) -> str:
        """校验画像身份和正文摘要必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("required profile field must not be blank.")
        return stripped

    @model_validator(mode="after")
    def ensure_evidence_ids_are_non_blank(self) -> LearnerProfile:
        """确保画像不会没有可追溯的问题证据。"""

        self.evidence_question_ids = [
            item.strip() for item in self.evidence_question_ids if item.strip()
        ]
        if not self.evidence_question_ids:
            raise ValueError("profile must reference at least one question id.")
        return self


class SubmitQuestionResult(BaseModel):
    """提交问题服务响应。

    作用：
        在 Python service 内同时携带问题记录和即时解答，便于 webapp 适配响应与后台任务。

    调用场景：
        `LearnerProfileService.answer_question()` 返回该对象。
    """

    question_id: str
    conversation_id: str
    record: QuestionRecord
    answer: QuestionAnswer
