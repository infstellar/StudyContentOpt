"""渲染层接口数据模型模块。

作用：
    定义 FastAPI viewer/BFF 对外暴露的 DTO，
    让前端读取的结构更接近阅读页面，而不是直接复用原始产物模型。

调用场景：
    `study_content_opt.webapp` 在列表、详情和后续交互接口中都会复用这里的模型。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from study_content_opt.course_registry import CourseScope


class CourseSyncRequest(BaseModel):
    """课程同步空请求对象。

    作用：
        明确禁止客户端把上游地址或服务端路径带入同步入口。

    调用场景：
        课程同步 POST 接口校验请求体时使用。
    """

    model_config = ConfigDict(extra="forbid")


class CourseFileSummary(BaseModel):
    """课程源文件公开摘要。

    作用：
        只暴露文件角色、大小和内容摘要，不暴露服务端路径或下载 URL。

    调用场景：
        课次列表和详情响应携带已提交源文件信息时使用。
    """

    file_type: Literal["subtitle", "courseware"]
    size: int
    sha256: str


class CourseLessonSummary(BaseModel):
    """用户课程课次摘要 DTO。"""

    course_id: str
    lesson_id: str
    lesson_order: int
    title: str
    sync_status: Literal["completed", "failed"] = "completed"
    files: list[CourseFileSummary] = Field(default_factory=list)


class CourseLessonDetail(CourseLessonSummary):
    """用户课程课次详情 DTO。

    当前详情与摘要字段一致，独立类型为后续兼容扩展保留清晰 API 契约。
    """


class CourseSummary(BaseModel):
    """用户课程摘要 DTO。"""

    course_id: str
    name: str
    lesson_count: int
    sync_status: Literal["completed", "partial"] = "completed"


class CourseSyncFailure(BaseModel):
    """单个课次同步失败摘要。"""

    lesson_id: str
    title: str = ""
    reason: str


class CourseSyncResult(BaseModel):
    """课程同步结果 DTO。"""

    status: Literal["completed", "partial", "unchanged", "failed"]
    course_id: str
    succeeded_lesson_ids: list[str] = Field(default_factory=list)
    failures: list[CourseSyncFailure] = Field(default_factory=list)
    retained_lesson_ids: list[str] = Field(default_factory=list)


class ViewerCapabilities(BaseModel):
    """viewer 能力开关对象。

    作用：
        用统一字段告诉前端当前后端支持哪些交互能力，
        避免前端通过猜测接口是否存在来决定 UI 展示。

    调用场景：
        材料详情接口返回时附带该对象，供前端按能力渐进展示功能入口。
    """

    question: bool = False
    feedback: bool = False
    annotation: bool = False
    text_polishing: bool = False
    text_polishing_min_length: int = 0
    manual_strategy_invocation: bool = False
    available_manual_strategies: list[str] = Field(default_factory=list)


class InteractionContext(BaseModel):
    """交互定位上下文对象。

    作用：
        把当前用户操作所在的材料、period、section 或 slide 实例位置标准化，
        便于前端后续直接回传给提问、反馈等写接口。

    调用场景：
        section 和 slide 的 viewer DTO 都会附带该对象。
    """

    material_id: str
    period_id: str | None = None
    section_id: str | None = None
    slide_instance_id: str | None = None
    slide_id: str | None = None
    anchor_type: Literal["section", "slide", "material"]


class ViewerCitationSpan(BaseModel):
    """viewer 引用区间对象。

    作用：
        表示正文去掉 cite 语法后的字符区间与来源 id 的对应关系，
        供前端后续做 cite 渲染与来源高亮。

    调用场景：
        材料详情接口中的 section 会附带该对象列表。
    """

    start: int
    end: int
    cite_ids: list[str] = Field(default_factory=list)


class ViewerFAQStructuredPayload(BaseModel):
    """viewer FAQ 结构化载荷对象。

    作用：
        为 cite companion 中的 FAQ 组件提供稳定的交互字段，
        避免前端从 Markdown 文本里逆向解析问题和答案。

    调用场景：
        FAQ 类型的 `ViewerCitationSource` 会附带该对象。
    """

    kind: Literal["faq"]
    question: str
    answer: str


class ViewerQuizOptionPayload(BaseModel):
    """viewer Quiz 选项载荷对象。

    作用：
        为前端练习卡提供单选题选项的稳定字段。

    调用场景：
        `ViewerQuizQuestionPayload.options` 持有该对象列表。
    """

    option_id: str
    text: str


class ViewerQuizQuestionPayload(BaseModel):
    """viewer Quiz 小问载荷对象。

    作用：
        为前端练习卡提供可独立作答和反馈的单选小问结构。

    调用场景：
        `ViewerQuizStructuredPayload.questions` 持有该对象列表。
    """

    question_id: str
    question_type: Literal["single_choice"]
    prompt: str
    options: list[ViewerQuizOptionPayload] = Field(default_factory=list)
    correct_option_id: str
    hint: str | None = None
    explanation: str


class ViewerQuizStructuredPayload(BaseModel):
    """viewer Quiz 结构化载荷对象。

    作用：
        为 period 内 Quiz 练习卡提供稳定的题目、答案、提示和解析字段。

    调用场景：
        Quiz 类型的 citation source 和 interactive block 会复用该对象。
    """

    kind: Literal["quiz"]
    title: str
    purpose: str | None = None
    questions: list[ViewerQuizQuestionPayload] = Field(default_factory=list)


ViewerStructuredPayload = ViewerFAQStructuredPayload | ViewerQuizStructuredPayload


class ViewerCitationSubtitleSource(BaseModel):
    """viewer 字幕来源详情对象。

    作用：
        表达某个 fragment 引用的单条字幕快照，供 cite 弹窗直接展示时间范围与原文。

    调用场景：
        `ViewerCitationSource` 在透传 fragment provenance 时会附带该对象列表。
    """

    subtitle_id: str
    start_ts: float
    end_ts: float
    text: str
    explanation: str | None = None
    omission_reason: str | None = None


class ViewerCitationSlideSource(BaseModel):
    """viewer PPT 来源详情对象。

    作用：
        表达某个 fragment 引用的单页 PPT 快照，供 cite 弹窗直接展示页码、
        图片锚点与文字摘要。

    调用场景：
        `ViewerCitationSource` 在透传 fragment provenance 时会附带该对象列表。
    """

    slide_id: str
    page_index: int
    image_url: str | None = None
    vlm_summary: str
    extracted_text: str
    visual_entities: list[str] = Field(default_factory=list)
    formula_notes: list[str] = Field(default_factory=list)


class ViewerCompanionBlock(BaseModel):
    """viewer period companion 视图对象。

    作用：
        表示挂在某个 period 开头的原始资料解释视图，
        与正文 section 并列存在，但不属于正文主线。

    调用场景：
        材料详情接口在组织单个 `ViewerPeriod` 时按需附带该对象。
    """

    period_id: str
    title: str
    content: str
    renderer_type: str = "raw_material_explanation"
    default_collapsed: bool = True


class ViewerAuxiliarySubtitleItem(BaseModel):
    """viewer 辅助入口中的字幕条目对象。

    作用：
        表示一个可直接展示的标记字幕条目，保留原始字幕、时间范围、
        所属 period 与来源 chunk 信息，供辅助侧栏和主内容区统一消费。

    调用场景：
        行政安排这类辅助入口在 viewer 详情接口中逐条返回时使用。
    """

    subtitle_id: str
    period_id: str
    period_title: str
    start_ts: float
    end_ts: float
    text: str
    marker: str
    source_chunk_id: str
    source_chunk_summary: str | None = None


class ViewerAuxiliaryEntry(BaseModel):
    """viewer 辅助侧栏入口对象。

    作用：
        描述左侧辅助区中的一个入口，例如“行政安排”，并携带该入口下的条目列表。

    调用场景：
        `ViewerMaterial.auxiliary_sidebar.entries` 用于前端渲染左侧辅助导航和主内容区。
    """

    entry_id: str
    title: str
    kind: Literal["marked_subtitles"]
    items: list[ViewerAuxiliarySubtitleItem] = Field(default_factory=list)


class ViewerAuxiliarySidebar(BaseModel):
    """viewer 辅助侧栏对象。

    作用：
        为左侧栏提供独立于 period 的附加内容入口区，当前首版承载行政安排，
        后续可继续扩展课程资料或其它非主线内容入口。

    调用场景：
        `ViewerMaterial` 详情接口返回时附带该对象，前端按入口列表渲染辅助导航。
    """

    label: str = "附加内容"
    entries: list[ViewerAuxiliaryEntry] = Field(default_factory=list)


class ViewerCourseOverview(BaseModel):
    """viewer 课程梗概对象。

    作用：
        把学习材料中的稳定课程梗概层以明确字段返回给前端和 system_b 上下文构建器。

    核心字段含义：
        `content` 是课程级自然语言梗概；
        `source_period_ids` 表示该梗概覆盖的 period；
        `generated_at` 是生成时间或历史产物中的空值。

    调用场景：
        `ViewerMaterial.course_overview` 持有该对象，历史材料缺失时为 `None`。
    """

    content: str
    source_period_ids: list[str] = Field(default_factory=list)
    generated_at: str | None = None


class ViewerCitationSource(BaseModel):
    """viewer 单条引用来源对象。

    作用：
        为正文中的 cite hover 卡片提供可直接展示的来源元信息，
        避免前端再去原始 fragment 列表中做推断和查找。
        `category_label` 是正文 inline cite 使用的短类别标签；
        若后端无法安全识别类别则保持为空，由前端回退显示原始 cite id。

    调用场景：
        材料详情接口中的 section 会附带该对象列表，供前端建立 cite id 到来源详情的映射。
    """

    cite_id: str
    strategy_name: str
    source_tag: str | None = None
    content_type: str | None = None
    category_label: str | None = None
    preview_text: str
    full_text: str
    structured_payload: ViewerStructuredPayload | None = None
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    source_subtitles: list[ViewerCitationSubtitleSource] = Field(default_factory=list)
    source_slides: list[ViewerCitationSlideSource] = Field(default_factory=list)


class ViewerQuizInteractiveBlock(BaseModel):
    """viewer Quiz 交互块对象。

    作用：
        表示 period 阅读流中的一个 Quiz 练习卡，并保留对应 citation source。

    调用场景：
        `ViewerPeriod.interactive_blocks` 中承载该对象，前端据此渲染练习卡。
    """

    kind: Literal["quiz"] = "quiz"
    block_id: str
    period_id: str
    cite_id: str
    title: str
    structured_payload: ViewerQuizStructuredPayload
    citation_source: ViewerCitationSource


ViewerInteractiveBlock = ViewerQuizInteractiveBlock


class ViewerPlannedSection(BaseModel):
    """viewer base section plan 项。

    作用：
        透传 planner 生成的稳定 section 锚点，供前端展示元数据和后续交互定位。

    调用场景：
        `ViewerPeriod.section_plan` 持有该对象列表。
    """

    section_id: str
    period_id: str
    order: int
    title: str
    learning_goal: str
    section_role: str
    topic_label: str | None = None
    facets: list[str] = Field(default_factory=list)
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    boundary_rationale: str


class ViewerPeriodSectionPlan(BaseModel):
    """viewer period section plan 对象。"""

    period_id: str
    sections: list[ViewerPlannedSection] = Field(default_factory=list)


class ViewerAdaptivePeriodBlock(BaseModel):
    """viewer adaptive period block 对象。

    作用：
        表示挂载在 section 内、section 间、period 补充区或 inline derived section 的内容。

    调用场景：
        `ViewerPeriod.adaptive_blocks` 透传该对象，前端按 placement 渲染。
    """

    block_id: str
    period_id: str
    placement: str
    purpose: str
    content: str
    anchor_section_id: str | None = None
    insertion_after_section_id: str | None = None
    insertion_before_section_id: str | None = None
    base_section_ids: list[str] = Field(default_factory=list)
    interaction_type: str | None = None
    is_derived: bool = False
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    source_fragment_ids: list[str] = Field(default_factory=list)


class ViewerSection(BaseModel):
    """viewer 段落对象。

    作用：
        表示前端正文阅读区使用的单个 section，
        除正文外还补充渲染提示、交互上下文和 section 级原始资料覆盖范围。
        `source_subtitle_ids`/`source_slide_ids` 是 section 覆盖范围，
        `citation_sources` 仍表示正文 cite 的 fragment 级来源。

    调用场景：
        材料详情接口中的前置段落、period 段落和后置段落都会使用该对象。
    """

    section_id: str
    period_id: str | None = None
    placement: str
    order: int
    content: str
    content_with_cite: str | None = None
    renderer_type: str = "markdown_default"
    default_collapsed: bool = False
    source_tag: str | None = None
    content_type: str | None = None
    planned_section_id: str | None = None
    section_role: str | None = None
    learning_goal: str | None = None
    citation_spans: list[ViewerCitationSpan] = Field(default_factory=list)
    citation_sources: list[ViewerCitationSource] = Field(default_factory=list)
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    section_subtitles: list[ViewerCitationSubtitleSource] = Field(default_factory=list)
    source_fragment_ids: list[str] = Field(default_factory=list)
    source_contribution_ids: list[str] = Field(default_factory=list)
    source_strategies: list[str] = Field(default_factory=list)
    source_tags: list[str] = Field(default_factory=list)
    interaction_context: InteractionContext


class ViewerSlide(BaseModel):
    """viewer slide 对象。

    作用：
        表示某个 period 阅读上下文中的单个 slide 挂载实例，
        同时保留物理页身份和 viewer 实例身份。

    调用场景：
        前端侧栏或抽屉中的 slide 卡片列表读取该对象。
    """

    slide_instance_id: str
    period_id: str
    slide_id: str
    page_index: int
    image_url: str | None = None
    source_file_url: str | None = None
    slide_type: str
    visual_content_type: str
    extracted_text: str
    vlm_summary: str
    visual_entities: list[str] = Field(default_factory=list)
    formula_notes: list[str] = Field(default_factory=list)
    renderer_type: str = "slide_card"
    interaction_context: InteractionContext


class ViewerPeriodMetadata(BaseModel):
    """viewer period 元数据对象。

    作用：
        承载当前 period 的真实时长、输出文本单位数和预测用时，
        让前端只负责展示，不必重复实现统计逻辑。

    调用场景：
        材料详情接口返回的 `ViewerPeriod` 会按需附带该对象。
    """

    period_id: str
    actual_duration_seconds: float
    output_text_unit_count: int
    estimated_duration_seconds: float
    text_count_method: str
    duration_estimation_method: str


class ViewerPeriod(BaseModel):
    """viewer period 对象。

    作用：
        把 period 基础信息、正文段落和 slide 列表组织到一起，
        让前端可以直接按阅读单元渲染。

    调用场景：
        材料详情接口返回的 `periods` 列表使用该对象。
    """

    period_id: str
    title: str
    teaching_goal: str
    period_summary: str = ""
    topic_tags: list[str] = Field(default_factory=list)
    metadata: ViewerPeriodMetadata | None = None
    companion_block: ViewerCompanionBlock | None = None
    section_plan: ViewerPeriodSectionPlan | None = None
    sections: list[ViewerSection] = Field(default_factory=list)
    interactive_blocks: list[ViewerInteractiveBlock] = Field(default_factory=list)
    adaptive_blocks: list[ViewerAdaptivePeriodBlock] = Field(default_factory=list)
    slides: list[ViewerSlide] = Field(default_factory=list)


class ViewerMaterialSummary(BaseModel):
    """viewer 材料摘要对象。

    作用：
        为材料列表页提供轻量级索引数据，
        避免前端为了展示列表而加载完整详情。

    调用场景：
        材料列表接口返回该对象列表。
    """

    key: str
    title: str
    path_label: str
    period_count: int
    section_count: int
    course_id: str
    course_name: str
    lesson_id: str | None = None
    lesson_order: int | None = None


class ViewerMaterial(BaseModel):
    """viewer 材料详情对象。

    作用：
        表示前端阅读页的主数据载体，
        聚合前置段落、period 列表、后置段落和调试统计信息。

    调用场景：
        材料详情接口返回该对象。
    """

    api_version: str = "v1"
    material_key: str
    material_id: str
    course_scope: CourseScope
    material_fingerprint: str | None = None
    title: str
    capabilities: ViewerCapabilities = Field(default_factory=ViewerCapabilities)
    course_overview: ViewerCourseOverview | None = None
    auxiliary_sidebar: ViewerAuxiliarySidebar = Field(default_factory=ViewerAuxiliarySidebar)
    before_all_sections: list[ViewerSection] = Field(default_factory=list)
    periods: list[ViewerPeriod] = Field(default_factory=list)
    after_all_sections: list[ViewerSection] = Field(default_factory=list)
    source_coverage: dict[str, int | float] = Field(default_factory=dict)
    generation_metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class QuestionAnchorDTO(BaseModel):
    """提交问题锚点 DTO。

    作用：
        接收前端传回的 section、fragment/cite、slide 或交互块定位信息。

    调用场景：
        `POST /api/questions` 请求体中使用，路由层再转换为 system_b 模型。
    """

    anchor_type: Literal["material", "section", "fragment", "cite", "slide", "interactive_block"]
    period_id: str | None = None
    section_id: str | None = None
    cite_id: str | None = None
    fragment_source_id: str | None = None
    slide_instance_id: str | None = None
    slide_id: str | None = None
    interactive_block_id: str | None = None


class SubmitQuestionRequest(BaseModel):
    """提交问题请求 DTO。

    作用：
        表示前端主动提问的最小 HTTP 输入，不包含用户身份。

    调用场景：
        webapp `POST /api/questions` 读取后转换为 `QuestionSubmissionRequest`。
    """

    material_key: str
    question_text: str
    conversation_id: str | None = None
    anchor: QuestionAnchorDTO = Field(
        default_factory=lambda: QuestionAnchorDTO(anchor_type="material")
    )
    selected_text: str | None = None
    context_excerpt: str | None = None


class QuestionAnswerResponse(BaseModel):
    """问题解答响应 DTO。

    作用：
        只返回本次问题的同步解答状态和正文，不携带学习者画像。

    调用场景：
        `SubmitQuestionResponse.answer` 使用该对象。
    """

    status: Literal["answered", "failed"]
    content: str = ""
    error_message: str | None = None


class SubmitQuestionResponse(BaseModel):
    """提交问题响应 DTO。

    作用：
        返回问题 ID 和本次解答，并刻意不包含画像字段。

    调用场景：
        webapp `POST /api/questions` 的 response model。
    """

    conversation_id: str
    question_id: str
    answer: QuestionAnswerResponse


class QuestionChatStreamRequest(SubmitQuestionRequest):
    """流式提问请求 DTO。

    作用：
        复用普通提问的材料、问题、会话和锚点字段，作为 deep-chat 流式入口请求体。

    调用场景：
        `POST /api/question-chat/stream` 路由读取后转换为 system_b 请求。
    """


class QuestionChatStreamEventResponse(BaseModel):
    """流式提问 SSE 事件 DTO。

    作用：
        约束后端写入 SSE `data:` 的 JSON 形状，包含增量文本和最终会话元数据。

    调用场景：
        question chat 流式路由序列化每个事件时使用。
    """

    type: Literal["delta", "done", "error"]
    text: str | None = None
    conversation_id: str | None = None
    question_id: str | None = None
    content: str | None = None
    answer_status: Literal["answered", "failed"] | None = None
    error_message: str | None = None
    created_at: str | None = None


class ManualStrategyInvocationRequestDTO(BaseModel):
    """主动调用策略请求 DTO。

    作用：
        接收前端提交的策略名、材料指纹、锚点和绘图附加说明，
        并在路由层转换为 system_b 请求对象。

    调用场景：
        `POST /api/manual-strategy-invocations` 请求体使用该对象。
    """

    material_key: str
    material_fingerprint: str
    strategy_name: str
    anchor: QuestionAnchorDTO = Field(
        default_factory=lambda: QuestionAnchorDTO(anchor_type="material")
    )
    selected_text: str | None = None
    drawing_instructions: str | None = None


class DrawingExplanationResultPayloadDTO(BaseModel):
    """绘图解释结果 DTO。

    作用：
        为前端提供可直接渲染的图片结果、来源锚点和调试元信息，
        无需解析 Markdown 或 provider 原始返回。

    调用场景：
        主动调用策略成功响应中的 `result` 字段使用该对象。
    """

    kind: Literal["drawing_explanation"]
    strategy_name: Literal["drawing_explanation"]
    material_key: str
    material_id: str
    material_fingerprint: str
    anchor: QuestionAnchorDTO
    title: str
    prompt_summary: str
    image_url: str
    artifact_path: str
    model_name: str
    selected_text: str | None = None
    drawing_instructions: str | None = None
    created_at: str


class ManualStrategyInvocationResponseDTO(BaseModel):
    """主动调用策略响应 DTO。

    作用：
        统一对前端返回成功/失败状态、缓存命中标记与稳定错误码。

    调用场景：
        `POST /api/manual-strategy-invocations` 的响应体使用该对象。
    """

    strategy_name: str
    material_key: str
    material_fingerprint: str
    anchor: QuestionAnchorDTO
    status: Literal["success", "error"]
    cache_hit: bool = False
    result: DrawingExplanationResultPayloadDTO | None = None
    error_code: (
        Literal[
            "unsupported_strategy",
            "invalid_anchor",
            "stale_context",
            "configuration_error",
            "model_error",
            "unsupported_image_generation",
        ]
        | None
    ) = None
    error_message: str | None = None
    created_at: str


class ConversationMessageResponse(BaseModel):
    """会话消息响应 DTO。

    作用：
        返回 section 历史会话中的单条消息，供前端展示消息流和继续追问上下文。

    调用场景：
        会话详情读取接口返回该对象列表。
    """

    message_id: str
    question_id: str
    answer_id: str | None = None
    role: Literal["user", "assistant"]
    message_order: int
    content: str
    answer_status: Literal["answered", "failed"] | None = None
    created_at: str


class ConversationSummaryResponse(BaseModel):
    """课程会话摘要响应 DTO。

    作用：
        返回课程级历史侧栏渲染单条线程所需的最小元数据。

    调用场景：
        课程级会话列表接口和兼容的 section 会话摘要接口返回该对象。
    """

    conversation_id: str
    profile_scope_id: str
    material_key: str
    material_id: str
    message_count: int
    created_at: str
    updated_at: str
    anchor: QuestionAnchorDTO
    preview_text: str | None = None


class ConversationListResponse(BaseModel):
    """课程会话列表响应 DTO。

    作用：
        承载当前课程分类画像作用域内的全部历史线程摘要。

    核心字段含义：
        `items` 按最近活跃时间倒序排列；每一项都包含来源锚点、消息数量和预览文本。

    调用场景：
        前端提问工作区左侧栏打开、刷新或发送新消息后同步历史列表时调用。
    """

    material_key: str
    profile_scope_id: str
    items: list[ConversationSummaryResponse] = Field(default_factory=list)


class ConversationDetailResponse(BaseModel):
    """完整会话详情响应 DTO。

    作用：
        返回会话元数据和按顺序排列的消息流，供前端会话面板回读历史。

    调用场景：
        按 `conversation_id` 读取会话详情接口返回该对象。
    """

    conversation_id: str
    profile_scope_id: str
    material_key: str
    material_id: str
    message_count: int
    created_at: str
    updated_at: str
    anchor: QuestionAnchorDTO
    messages: list[ConversationMessageResponse] = Field(default_factory=list)


class LearnerProfileResponse(BaseModel):
    """学习者画像读取响应 DTO。

    作用：
        返回当前材料所属课程分类下的自然语言画像摘要和证据问题 ID。

    调用场景：
        webapp 画像读取接口返回该对象；画像未生成时摘要为空、证据列表为空。
    """

    material_key: str
    profile_scope_id: str
    course_category: str
    summary: str | None = None
    updated_at: str | None = None
    evidence_question_ids: list[str] = Field(default_factory=list)


class ViewerTextPolishingRequest(BaseModel):
    """viewer 文本润色请求 DTO。

    作用：
        接收前端发来的按需润色请求，只包含目标身份和当前展示原文，
        不与原始学习材料产物做写回耦合。

    调用场景：
        `POST /api/text-polish` 请求体使用该对象。
    """

    target_type: Literal["section", "fragment", "period_summary"]
    target_id: str
    source_text: str
    source_hash: str


class ViewerTextPolishingResponse(BaseModel):
    """viewer 文本润色响应 DTO。

    作用：
        返回润色成功结果或可安全回退原文的失败状态，
        让前端无需区分网络错误与业务级跳过逻辑。

    调用场景：
        `POST /api/text-polish` 的响应体使用该对象。
    """

    target_type: Literal["section", "fragment", "period_summary"]
    target_id: str
    source_hash: str
    status: Literal["success", "error"]
    polished_text: str | None = None
    cache_hit: bool = False
    error_code: Literal["disabled", "empty_text", "text_too_short", "model_error"] | None = None
    error_message: str | None = None
