"""渲染层 FastAPI 应用入口模块。

作用：
    创建最小 viewer/BFF 服务，暴露学习材料列表、详情和资源访问接口。

调用场景：
    CLI 启动本地开发服务、前端联调和后续部署时都会从这里创建应用对象。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

from study_content_opt.config import AppSettings
from study_content_opt.course_content import (
    CourseContentService,
    CourseDataIntegrityError,
    CourseNotFoundError,
    CourseRegistryConflictError,
    CourseSyncInProgressError,
    HttpCourseUpstreamClient,
    UpstreamCourseError,
)
from study_content_opt.course_registry import CourseRegistryError
from study_content_opt.providers.llm import extract_text_response_content
from study_content_opt.system_b.models import QuestionAnchor, QuestionSubmissionRequest
from study_content_opt.system_b.service import LearnerProfileService
from study_content_opt.webapp import PROJECT_ROOT
from study_content_opt.webapp.models import (
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationMessageResponse,
    ConversationSummaryResponse,
    CourseLessonDetail,
    CourseLessonSummary,
    CourseSummary,
    CourseSyncRequest,
    CourseSyncResult,
    DrawingExplanationResultPayloadDTO,
    LearnerProfileResponse,
    ManualStrategyInvocationRequestDTO,
    ManualStrategyInvocationResponseDTO,
    QuestionAnchorDTO,
    QuestionAnswerResponse,
    QuestionChatStreamEventResponse,
    QuestionChatStreamRequest,
    SubmitQuestionRequest,
    SubmitQuestionResponse,
    ViewerMaterial,
    ViewerMaterialSummary,
    ViewerTextPolishingRequest,
    ViewerTextPolishingResponse,
)
from study_content_opt.webapp.service import ArtifactMaterialService
from study_content_opt.webapp.text_polishing import ViewerTextPolishingService
from study_content_opt.webapp.user_context import (
    UserContext,
    get_current_user_context,
)
from study_content_opt.webapp.user_data_paths import UserScope, resolve_user_scope

UserContextDependency = Annotated[UserContext, Depends(get_current_user_context)]


def create_webapp(
    *,
    artifacts_dir: Path | None = None,
    project_root: Path | None = None,
    settings: AppSettings | None = None,
    learner_profile_service: LearnerProfileService | None = None,
    text_polishing_service: ViewerTextPolishingService | None = None,
    course_content_service: CourseContentService | None = None,
) -> FastAPI:
    """创建渲染层 FastAPI 应用。

    作用：
        组装 viewer 所需的服务对象、中间件和路由，
        返回一个可直接运行的 FastAPI 实例。

    关键输入输出：
        输入为可选的产物目录、仓库根目录和运行配置；
        输出为配置完成的 FastAPI 应用。

    调用场景：
        CLI 启动命令和测试用例都会调用该工厂函数。
    """

    resolved_project_root = (project_root or PROJECT_ROOT).resolve()
    resolved_settings = settings or AppSettings()
    resolved_artifacts_dir = (artifacts_dir or resolved_project_root / "artifacts").resolve()
    material_service = ArtifactMaterialService(
        artifacts_dir=resolved_artifacts_dir,
        project_root=resolved_project_root,
        settings=resolved_settings,
    )
    system_b_service = learner_profile_service or LearnerProfileService.create_default(
        material_service=material_service,
        data_dir=resolved_artifacts_dir / "system_b",
        settings=resolved_settings,
        system_b_path_resolver=material_service.course_registry.resolve_system_b_path_for_scope,
    )
    viewer_text_polishing_service = text_polishing_service or ViewerTextPolishingService(
        settings=resolved_settings
    )
    configured_user_data_dir = resolved_settings.user_data_dir
    resolved_user_data_dir = (
        configured_user_data_dir.resolve()
        if configured_user_data_dir.is_absolute()
        else (resolved_project_root / configured_user_data_dir).resolve()
    )
    user_course_service = course_content_service or CourseContentService(
        upstream_client=HttpCourseUpstreamClient(
            base_url=resolved_settings.course_materials_api_base_url,
            connect_timeout_seconds=(resolved_settings.course_materials_connect_timeout_seconds),
            read_timeout_seconds=resolved_settings.course_materials_read_timeout_seconds,
            file_retry_count=resolved_settings.course_materials_file_retry_count,
            allowed_origins=resolved_settings.course_materials_allowed_origins,
        )
    )

    app = FastAPI(title="Study Content Opt Viewer API", version="0.1.0")
    app.state.settings = resolved_settings
    app.state.material_service = material_service
    app.state.learner_profile_service = system_b_service
    app.state.text_polishing_service = viewer_text_polishing_service
    app.state.course_content_service = user_course_service
    app.add_middleware(
        CORSMiddleware,
        # 这里采用本地开发优先的全开放 CORS 策略，
        # 便于不同端口、不同网卡地址或独立前端页面直接访问当前 API。
        allow_origins=["*"],
        # `allow_origins=["*"]` 与携带凭证的跨域响应语义不兼容，
        # 因此这里显式关闭 credentials，保持行为清晰且符合 Starlette 约束。
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api_router = APIRouter(
        prefix="/api",
        dependencies=[Depends(get_current_user_context)],
    )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """返回最小健康检查结果。

        作用：
            供本地联调或后续部署时快速确认 web 服务是否存活。

        关键输入输出：
            无输入；输出固定的健康状态字典。

        调用场景：
            浏览器、脚本或反向代理探活调用。
        """

        return {"status": "ok"}

    def current_course_scope(user_context: UserContext) -> UserScope:
        """把请求身份解析为当前应用配置下的用户课程作用域。

        关键输入输出：
            输入统一 dependency 产生的 UserContext；输出绝对 UserScope。

        调用场景：
            每个课程路由进入课程内容服务前调用。
        """

        return resolve_user_scope(user_context, resolved_user_data_dir)

    @api_router.post(
        "/courses/{course_id}/sync",
        response_model=CourseSyncResult,
    )
    def sync_course(
        course_id: str,
        _request: CourseSyncRequest,
        user_context: UserContextDependency,
        response: Response,
    ) -> CourseSyncResult:
        """同步当前请求用户的一门课程。

        关键输入输出：
            路径只接收纯数字课程 ID，请求体必须为空对象；输出四态同步结果。

        调用场景：
            HTTP 客户端需要从服务端配置的上游拉取课程资料时调用。
        """

        try:
            result = user_course_service.sync_course(
                current_course_scope(user_context),
                course_id,
            )
        except CourseRegistryError as error:
            raise _course_http_error(
                409,
                "course_registry_invalid",
                "用户课程注册表已损坏。",
            ) from error
        except ValueError as error:
            raise _course_http_error(400, "invalid_course_id", str(error)) from error
        except CourseSyncInProgressError as error:
            raise _course_http_error(
                409,
                "course_sync_in_progress",
                "课程正在同步。",
            ) from error
        except CourseRegistryConflictError as error:
            raise _course_http_error(
                409,
                "course_registry_conflict",
                "课程登记发生冲突。",
            ) from error
        except UpstreamCourseError as error:
            raise _course_http_error(
                502,
                "course_upstream_error",
                "上游课程资料不可用。",
            ) from error
        except CourseDataIntegrityError as error:
            raise _course_http_error(409, "course_data_invalid", "用户课程数据已损坏。") from error
        if result.status == "failed":
            response.status_code = 502
        return result

    @api_router.get("/courses", response_model=list[CourseSummary])
    def list_courses(
        user_context: UserContextDependency,
    ) -> list[CourseSummary]:
        """列出当前请求用户已登记的课程摘要。"""

        try:
            return user_course_service.list_courses(current_course_scope(user_context))
        except CourseRegistryError as error:
            raise _course_http_error(
                409,
                "course_registry_invalid",
                "用户课程注册表已损坏。",
            ) from error
        except CourseDataIntegrityError as error:
            raise _course_http_error(409, "course_data_invalid", "用户课程数据已损坏。") from error

    @api_router.get(
        "/courses/{course_id}/lessons",
        response_model=list[CourseLessonSummary],
    )
    def list_course_lessons(
        course_id: str,
        user_context: UserContextDependency,
    ) -> list[CourseLessonSummary]:
        """列出当前请求用户指定课程的规范课次摘要。"""

        try:
            return user_course_service.list_lessons(
                current_course_scope(user_context),
                course_id,
            )
        except CourseNotFoundError as error:
            raise _course_http_error(404, "course_not_found", "课程不存在。") from error
        except (CourseRegistryError, CourseDataIntegrityError) as error:
            raise _course_http_error(409, "course_data_invalid", "用户课程数据已损坏。") from error
        except ValueError as error:
            raise _course_http_error(400, "invalid_course_id", str(error)) from error

    @api_router.get(
        "/courses/{course_id}/lessons/{lesson_id}",
        response_model=CourseLessonDetail,
    )
    def get_course_lesson(
        course_id: str,
        lesson_id: str,
        user_context: UserContextDependency,
    ) -> CourseLessonDetail:
        """读取当前请求用户单个规范课次的逻辑详情。"""

        try:
            return user_course_service.get_lesson(
                current_course_scope(user_context),
                course_id,
                lesson_id,
            )
        except CourseNotFoundError as error:
            raise _course_http_error(404, "lesson_not_found", "课次不存在。") from error
        except (CourseRegistryError, CourseDataIntegrityError) as error:
            raise _course_http_error(409, "course_data_invalid", "用户课程数据已损坏。") from error
        except ValueError as error:
            raise _course_http_error(400, "invalid_lesson_identity", str(error)) from error

    @api_router.get("/materials", response_model=list[ViewerMaterialSummary])
    def list_materials(_user_context: UserContextDependency) -> list[ViewerMaterialSummary]:
        """返回可用学习材料摘要列表。

        作用：
            提供材料选择页或材料下拉框所需的最小信息。

        关键输入输出：
            无输入；输出材料摘要列表。

        调用场景：
            前端初始加载时调用。
        """

        return material_service.list_materials()

    @api_router.get("/materials/{material_key:path}/raw")
    def get_raw_material(
        material_key: str,
        _user_context: UserContextDependency,
    ) -> dict[str, object]:
        """返回单个材料的原始 JSON。

        作用：
            便于开发者在 viewer 与原始产物之间做差异对照。

        关键输入输出：
            输入为材料 key；输出原始 JSON 字典。

        调用场景：
            调试或开发者视图调用。
        """

        return material_service.load_raw_material(material_key)

    @api_router.get(
        "/materials/{material_key:path}/learner-profile",
        response_model=LearnerProfileResponse,
    )
    def get_learner_profile(
        material_key: str,
        _user_context: UserContextDependency,
    ) -> LearnerProfileResponse:
        """读取当前材料所属课程分类下的自然语言学习者画像。

        作用：
            按当前材料的 `course_scope` 读取 system_b 已生成的画像。

        关键输入输出：
            输入为材料 key；输出画像摘要、更新时间和证据问题 ID。

        调用场景：
            前端需要展示或调试当前画像时调用。
        """

        course_scope = system_b_service.resolve_course_scope(material_key)
        profile = system_b_service.get_current_profile(material_key=material_key)
        if profile is None:
            return LearnerProfileResponse(
                material_key=material_key,
                profile_scope_id=course_scope.profile_scope_id,
                course_category=course_scope.course_category,
            )
        return LearnerProfileResponse(
            material_key=material_key,
            profile_scope_id=profile.profile_scope_id,
            course_category=profile.course_category,
            summary=profile.summary,
            updated_at=profile.updated_at,
            evidence_question_ids=list(profile.evidence_question_ids),
        )

    @api_router.post("/questions", response_model=SubmitQuestionResponse)
    def submit_question(
        request: SubmitQuestionRequest,
        background_tasks: BackgroundTasks,
        _user_context: UserContextDependency,
    ) -> SubmitQuestionResponse:
        """提交用户主动提问并同步返回本次解答。

        作用：
            把 HTTP DTO 转换为 system_b 服务请求，提交响应后再调起后台画像更新。

        关键输入输出：
            输入为材料 key、问题文本和锚点；输出问题 ID 与本次问题解答。

        调用场景：
            前端在 section 或 fragment/cite 详情中提交提问时调用。
        """

        result = system_b_service.answer_question(
            QuestionSubmissionRequest(
                material_key=request.material_key,
                question_text=request.question_text,
                conversation_id=request.conversation_id,
                anchor=QuestionAnchor.model_validate(request.anchor.model_dump()),
                selected_text=request.selected_text,
                context_excerpt=request.context_excerpt,
            )
        )
        background_tasks.add_task(
            system_b_service.update_profile_for_question,
            result.question_id,
        )
        return SubmitQuestionResponse(
            conversation_id=result.conversation_id,
            question_id=result.question_id,
            answer=QuestionAnswerResponse(
                status=result.answer.status,
                content=result.answer.content,
                error_message=result.answer.error_message,
            ),
        )

    @api_router.post("/question-chat/stream")
    def stream_question_chat(
        request: QuestionChatStreamRequest,
        background_tasks: BackgroundTasks,
        _user_context: UserContextDependency,
    ) -> StreamingResponse:
        """以 SSE 方式返回适合 deep-chat 的流式问答事件。

        作用：
            让前端可以在同一会话内发送问题、消费增量文本，并在结束后拿到定稿元数据。

        关键输入输出：
            输入为材料 key、问题文本、会话 ID 和锚点；输出为 text/event-stream。

        调用场景：
            deep-chat 自定义 handler 提交消息时调用。
        """

        result_events = system_b_service.stream_question_chat(
            QuestionSubmissionRequest(
                material_key=request.material_key,
                question_text=request.question_text,
                conversation_id=request.conversation_id,
                anchor=QuestionAnchor.model_validate(request.anchor.model_dump()),
                selected_text=request.selected_text,
                context_excerpt=request.context_excerpt,
            )
        )
        if result_events:
            background_tasks.add_task(
                system_b_service.update_profile_for_question,
                result_events[-1].question_id or "",
            )

        def event_stream():
            for event in result_events:
                payload = QuestionChatStreamEventResponse(
                    type=event.type,
                    text=event.text,
                    conversation_id=event.conversation_id,
                    question_id=event.question_id,
                    content=event.content,
                    answer_status=event.answer_status,
                    error_message=event.error_message,
                    created_at=event.created_at,
                ).model_dump(mode="json")
                yield f"data:{json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    @api_router.get(
        "/materials/{material_key:path}/sections/{section_id:path}/question-conversation",
        response_model=ConversationSummaryResponse | None,
    )
    def get_section_question_conversation(
        material_key: str,
        section_id: str,
        _user_context: UserContextDependency,
    ) -> ConversationSummaryResponse | None:
        """读取 section 当前唯一历史会话摘要。"""

        conversation = system_b_service.get_section_conversation(
            material_key=material_key,
            section_id=section_id,
        )
        if conversation is None:
            return None
        return ConversationSummaryResponse(
            conversation_id=conversation.conversation_id,
            profile_scope_id=conversation.profile_scope_id,
            material_key=conversation.material_key,
            material_id=conversation.material_id,
            message_count=conversation.message_count,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            anchor=QuestionAnchorDTO.model_validate(conversation.anchor.model_dump()),
            preview_text=_build_conversation_preview(
                system_b_service,
                conversation.conversation_id,
            ),
        )

    @api_router.get(
        "/materials/{material_key:path}/question-conversations",
        response_model=ConversationListResponse,
    )
    def list_material_question_conversations(
        material_key: str,
        _user_context: UserContextDependency,
    ) -> ConversationListResponse:
        """读取当前课程分类下的全部历史问答线程。

        作用：
            为提问工作区左侧栏提供课程分类级会话索引。

        关键输入输出：
            输入为材料 key；输出当前课程分类的会话摘要列表。

        调用场景：
            前端打开提问工作区、发送新消息后刷新历史栏、页面刷新恢复历史时调用。
        """

        course_scope = system_b_service.resolve_course_scope(material_key)
        conversations = system_b_service.list_material_conversations(material_key=material_key)
        return ConversationListResponse(
            material_key=material_key,
            profile_scope_id=course_scope.profile_scope_id,
            items=[
                ConversationSummaryResponse(
                    conversation_id=conversation.conversation_id,
                    profile_scope_id=conversation.profile_scope_id,
                    material_key=conversation.material_key,
                    material_id=conversation.material_id,
                    message_count=conversation.message_count,
                    created_at=conversation.created_at,
                    updated_at=conversation.updated_at,
                    anchor=QuestionAnchorDTO.model_validate(conversation.anchor.model_dump()),
                    preview_text=_build_conversation_preview(
                        system_b_service,
                        conversation.conversation_id,
                    ),
                )
                for conversation in conversations
            ],
        )

    @api_router.get(
        "/question-conversations/{conversation_id:path}",
        response_model=ConversationDetailResponse,
    )
    def get_question_conversation(
        conversation_id: str,
        _user_context: UserContextDependency,
    ) -> ConversationDetailResponse:
        """读取单个会话的完整详情。"""

        detail = system_b_service.get_conversation_detail(conversation_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="conversation not found")
        return ConversationDetailResponse(
            conversation_id=detail.conversation.conversation_id,
            profile_scope_id=detail.conversation.profile_scope_id,
            material_key=detail.conversation.material_key,
            material_id=detail.conversation.material_id,
            message_count=detail.conversation.message_count,
            created_at=detail.conversation.created_at,
            updated_at=detail.conversation.updated_at,
            anchor=QuestionAnchorDTO.model_validate(detail.conversation.anchor.model_dump()),
            messages=[
                ConversationMessageResponse(
                    message_id=message.message_id,
                    question_id=message.question_id,
                    answer_id=message.answer_id,
                    role=message.role,
                    message_order=message.message_order,
                    content=extract_text_response_content(message.content),
                    answer_status=message.answer_status,
                    created_at=message.created_at,
                )
                for message in detail.messages
            ],
        )

    @api_router.get("/materials/{material_key:path}", response_model=ViewerMaterial)
    def get_viewer_material(
        material_key: str,
        _user_context: UserContextDependency,
    ) -> ViewerMaterial:
        """返回单个材料的 viewer 详情。

        作用：
            提供阅读页真正消费的主数据结构。

        关键输入输出：
            输入为材料 key；输出 `ViewerMaterial`。

        调用场景：
            前端打开某个学习材料时调用。
        """

        return material_service.load_viewer_material(material_key)

    @api_router.post(
        "/manual-strategy-invocations",
        response_model=ManualStrategyInvocationResponseDTO,
    )
    def invoke_manual_strategy(
        request: ManualStrategyInvocationRequestDTO,
        _user_context: UserContextDependency,
    ) -> ManualStrategyInvocationResponseDTO:
        """执行一次主动调用策略。

        作用：
            接收前端显式触发的策略请求，校验材料上下文后转交给 system_b，
            并把统一结果转换为前端可直接渲染的响应 DTO。

        调用场景：
            section 工具栏中的“主动调用策略”入口点击后调用。
        """

        result = system_b_service.invoke_manual_strategy(
            request.model_copy(
                update={
                    "anchor": QuestionAnchor.model_validate(request.anchor.model_dump()),
                }
            )
        )
        if result.status == "error":
            status_code = {
                "unsupported_strategy": 400,
                "invalid_anchor": 400,
                "stale_context": 409,
                "configuration_error": 503,
                "model_error": 502,
                "unsupported_image_generation": 503,
            }.get(result.error_code, 500)
            raise HTTPException(
                status_code=status_code,
                detail={
                    "error_code": result.error_code,
                    "error_message": result.error_message,
                },
            )
        payload = result.result
        if payload is None:
            raise HTTPException(status_code=500, detail="manual strategy returned no result")
        return ManualStrategyInvocationResponseDTO(
            strategy_name=result.strategy_name,
            material_key=result.material_key,
            material_fingerprint=result.material_fingerprint,
            anchor=QuestionAnchorDTO.model_validate(result.anchor.model_dump()),
            status=result.status,
            cache_hit=result.cache_hit,
            result=DrawingExplanationResultPayloadDTO(
                kind=payload.kind,
                strategy_name=payload.strategy_name,
                material_key=payload.material_key,
                material_id=payload.material_id,
                material_fingerprint=payload.material_fingerprint,
                anchor=QuestionAnchorDTO.model_validate(payload.anchor.model_dump()),
                title=payload.title,
                prompt_summary=payload.prompt_summary,
                image_url=payload.image_url,
                artifact_path=payload.artifact_path.as_posix(),
                model_name=payload.model_name,
                selected_text=payload.selected_text,
                drawing_instructions=payload.drawing_instructions,
                created_at=payload.created_at,
            ),
            created_at=result.created_at,
        )

    @api_router.post("/text-polish", response_model=ViewerTextPolishingResponse)
    def polish_viewer_text(
        request: ViewerTextPolishingRequest,
        _user_context: UserContextDependency,
    ) -> ViewerTextPolishingResponse:
        """执行 viewer 侧按需文本润色。

        作用：
            接收前端发来的 section 或 fragment 原文，返回润色后的展示文本或安全错误结构。

        关键输入输出：
            输入为目标身份、原文和原文 hash；输出统一的润色响应 DTO。

        调用场景：
            前端在单目标润色或全局润色阅读模式下按需调用。
        """

        return viewer_text_polishing_service.polish_text(request)

    @api_router.get("/assets")
    def get_asset(
        _user_context: UserContextDependency,
        path: str = Query(..., description="项目根目录内的相对资源路径"),
    ) -> FileResponse:
        """返回项目内的静态资源文件。

        作用：
            把原始 JSON 中的本地路径转换为浏览器可访问的文件响应。

        关键输入输出：
            输入为资源路径 query 参数；输出文件响应。

        调用场景：
            前端加载 slide 图片或源 PDF 时调用。
        """

        resolved_path = material_service.resolve_asset_path(path)
        return FileResponse(resolved_path)

    app.include_router(api_router)
    return app


def _build_conversation_preview(
    system_b_service: LearnerProfileService,
    conversation_id: str,
) -> str | None:
    """从会话详情中提取适合侧栏展示的预览文本。

    作用：
        优先选取最近一条用户消息，避免侧栏只显示助手回答而难以识别会话主题。

    关键输入输出：
        输入为画像服务和 conversation_id；输出短预览文本，找不到消息时返回 None。

    调用场景：
        课程级会话列表接口和兼容 section 摘要接口构造响应时调用。
    """

    detail = system_b_service.get_conversation_detail(conversation_id)
    if detail is None:
        return None
    for message in reversed(detail.messages):
        if message.role == "user":
            return message.content[:120]
    if detail.messages:
        return detail.messages[-1].content[:120]
    return None


def _course_http_error(
    status_code: int,
    error_code: str,
    error_message: str,
) -> HTTPException:
    """构造不泄漏服务端路径的课程 API 错误。

    关键输入输出：
        输入 HTTP 状态、机器错误码和面向客户端的消息；输出 FastAPI 异常。

    调用场景：
        课程路由把领域错误映射为稳定 HTTP 响应时调用。
    """

    return HTTPException(
        status_code=status_code,
        detail={
            "error_code": error_code,
            "error_message": error_message,
        },
    )


app = create_webapp()
