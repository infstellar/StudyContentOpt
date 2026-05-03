"""渲染层 FastAPI 应用入口模块。

作用：
    创建最小 viewer/BFF 服务，暴露学习材料列表、详情和资源访问接口。

调用场景：
    CLI 启动本地开发服务、前端联调和后续部署时都会从这里创建应用对象。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from study_content_opt.webapp import PROJECT_ROOT
from study_content_opt.system_b.models import QuestionAnchor, QuestionSubmissionRequest
from study_content_opt.system_b.service import LearnerProfileService
from study_content_opt.webapp.models import (
    LearnerProfileResponse,
    QuestionAnswerResponse,
    SubmitQuestionRequest,
    SubmitQuestionResponse,
    ViewerMaterial,
    ViewerMaterialSummary,
)
from study_content_opt.webapp.service import ArtifactMaterialService


def create_webapp(
    *,
    artifacts_dir: Path | None = None,
    project_root: Path | None = None,
    learner_profile_service: LearnerProfileService | None = None,
) -> FastAPI:
    """创建渲染层 FastAPI 应用。

    作用：
        组装 viewer 所需的服务对象、中间件和路由，
        返回一个可直接运行的 FastAPI 实例。

    关键输入输出：
        输入为可选的产物目录和仓库根目录；
        输出为配置完成的 FastAPI 应用。

    调用场景：
        CLI 启动命令和测试用例都会调用该工厂函数。
    """

    resolved_project_root = (project_root or PROJECT_ROOT).resolve()
    resolved_artifacts_dir = (artifacts_dir or resolved_project_root / "artifacts").resolve()
    material_service = ArtifactMaterialService(
        artifacts_dir=resolved_artifacts_dir,
        project_root=resolved_project_root,
    )
    system_b_service = learner_profile_service or LearnerProfileService.create_default(
        material_service=material_service,
        data_dir=resolved_artifacts_dir / "system_b",
    )

    app = FastAPI(title="Study Content Opt Viewer API", version="0.1.0")
    app.state.material_service = material_service
    app.state.learner_profile_service = system_b_service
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

    @app.get("/api/materials", response_model=list[ViewerMaterialSummary])
    def list_materials() -> list[ViewerMaterialSummary]:
        """返回可用学习材料摘要列表。

        作用：
            提供材料选择页或材料下拉框所需的最小信息。

        关键输入输出：
            无输入；输出材料摘要列表。

        调用场景：
            前端初始加载时调用。
        """

        return material_service.list_materials()

    @app.get("/api/materials/{material_key:path}/raw")
    def get_raw_material(material_key: str) -> dict[str, object]:
        """返回单个材料的原始 JSON。

        作用：
            便于开发者在 viewer 与原始产物之间做差异对照。

        关键输入输出：
            输入为材料 key；输出原始 JSON 字典。

        调用场景：
            调试或开发者视图调用。
        """

        return material_service.load_raw_material(material_key)

    @app.get(
        "/api/materials/{material_key:path}/learner-profile",
        response_model=LearnerProfileResponse,
    )
    def get_learner_profile(material_key: str) -> LearnerProfileResponse:
        """读取当前材料版本下的自然语言学习者画像。

        作用：
            按当前 `learning_material.json` 指纹读取 system_b 已生成的画像。

        关键输入输出：
            输入为材料 key；输出画像摘要、更新时间和证据问题 ID。

        调用场景：
            前端需要展示或调试当前画像时调用。
        """

        material_fingerprint = system_b_service.get_material_fingerprint(material_key)
        profile = system_b_service.get_current_profile(
            material_key=material_key,
            material_fingerprint=material_fingerprint,
        )
        if profile is None:
            return LearnerProfileResponse(
                material_key=material_key,
                material_fingerprint=material_fingerprint,
            )
        return LearnerProfileResponse(
            material_key=profile.material_key,
            material_id=profile.material_id,
            material_fingerprint=profile.material_fingerprint,
            summary=profile.summary,
            updated_at=profile.updated_at,
            evidence_question_ids=list(profile.evidence_question_ids),
        )

    @app.get("/api/materials/{material_key:path}", response_model=ViewerMaterial)
    def get_viewer_material(material_key: str) -> ViewerMaterial:
        """返回单个材料的 viewer 详情。

        作用：
            提供阅读页真正消费的主数据结构。

        关键输入输出：
            输入为材料 key；输出 `ViewerMaterial`。

        调用场景：
            前端打开某个学习材料时调用。
        """

        return material_service.load_viewer_material(material_key)

    @app.post("/api/questions", response_model=SubmitQuestionResponse)
    def submit_question(
        request: SubmitQuestionRequest,
        background_tasks: BackgroundTasks,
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
            question_id=result.question_id,
            answer=QuestionAnswerResponse(
                status=result.answer.status,
                content=result.answer.content,
                error_message=result.answer.error_message,
            ),
        )

    @app.get("/api/assets")
    def get_asset(path: str = Query(..., description="项目根目录内的相对资源路径")) -> FileResponse:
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

    return app


app = create_webapp()
