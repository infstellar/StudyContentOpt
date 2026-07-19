"""命令行入口模块。

作用：
    提供 `study-content-opt` 的命令行界面。

调用场景：
    用户或自动化脚本通过 CLI 触发整条离线内容处理流程时会经过这里。
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from study_content_opt.config import AppSettings
from study_content_opt.course_cache import build_course_cache_key
from study_content_opt.course_inputs import (
    CourseInputError,
    resolve_course_dir_inputs,
    resolve_course_identity_inputs,
)
from study_content_opt.langfuse_tracing import (
    build_langfuse_invoke_config,
    flush_langfuse_traces,
)
from study_content_opt.logging import setup_logging, summarize_mapping_for_logging
from study_content_opt.system_a.builder import build_graph
from study_content_opt.course_registry import load_project_course_registry
from study_content_opt.system_b.concept_image_service import (
    SystemBConceptImageEnrichmentService,
)
from study_content_opt.system_b.storage import SystemBFileStorage
from study_content_opt.webapp.main import create_webapp

app = typer.Typer(add_completion=False)
console = Console()


@app.callback()
def main() -> None:
    """CLI 命令组入口。

    作用：
        作为 Typer 的根命令组，占位后续更多子命令。

    调用场景：
        任何 `study-content-opt ...` 命令都会先进入这里。
    """


@app.command()
def run(
    transcript: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    slides: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    course_dir: Annotated[Path | None, typer.Option(exists=True, file_okay=False)] = None,
    course_id: Annotated[str | None, typer.Option()] = None,
    lesson_id: Annotated[str | None, typer.Option()] = None,
    output_dir: Annotated[Path | None, typer.Option(file_okay=False)] = None,
) -> None:
    """执行一轮完整的离线处理流程。

    作用：
        读取输入文件、构建图、执行节点并输出产物。

    调用场景：
        这是当前项目最主要的 CLI 命令，通常由开发者手工执行或在脚本中调用。
    """

    if course_dir is not None and (transcript is not None or slides is not None):
        raise typer.BadParameter("`--course-dir` 不能和 `--transcript` / `--slides` 同时使用。")
    if (course_id is None) != (lesson_id is None):
        raise typer.BadParameter("`--course-id` 和 `--lesson-id` 必须同时提供。")
    if course_id is not None and (
        course_dir is not None or transcript is not None or slides is not None
    ):
        raise typer.BadParameter(
            "`--course-id` / `--lesson-id` 不能和 `--course-dir` / `--transcript` / `--slides` 同时使用。"
        )
    material_key: str | None = None
    if course_id is not None and lesson_id is not None:
        try:
            resolved_identity_inputs = resolve_course_identity_inputs(
                project_root=Path.cwd(),
                course_id=course_id,
                lesson_id=lesson_id,
                output_dir=output_dir,
            )
        except CourseInputError as error:
            raise typer.BadParameter(str(error)) from error
        transcript = resolved_identity_inputs.transcript_path
        slides = resolved_identity_inputs.slide_path
        output_dir = resolved_identity_inputs.output_dir
        material_key = resolved_identity_inputs.material_key
    if course_dir is not None:
        try:
            resolved_inputs = resolve_course_dir_inputs(course_dir)
        except CourseInputError as error:
            raise typer.BadParameter(str(error)) from error
        transcript = resolved_inputs.transcript_path
        slides = resolved_inputs.slide_path
    if transcript is None:
        raise typer.BadParameter("请提供 `--transcript`，或使用 `--course-dir` 自动解析输入文件。")

    settings = AppSettings()
    chosen_output_dir = output_dir or settings.output_dir
    course_cache_key = build_course_cache_key(
        transcript_path=transcript,
        slide_path=slides,
    )
    logger = setup_logging(settings, chosen_output_dir)
    logger.info(
        "Starting pipeline",
        transcript=str(transcript),
        slides=str(slides) if slides else None,
        output_dir=str(chosen_output_dir),
        course_cache_key=course_cache_key,
    )
    logger.debug(
        "Resolved runtime settings",
        settings_summary=summarize_mapping_for_logging(
            {
                "app_env": settings.app_env,
                "log_level": settings.log_level,
                "llm_provider": settings.llm_provider,
                "llm_model": settings.llm_model,
                "vlm_model": settings.vlm_model,
                "llm_operation_override_count": len(settings.llm_operation_overrides),
                "llm_operation_model_override_count": len(
                    settings.llm_operation_model_overrides
                ),
                "cache_dir": settings.cache_dir,
                "default_period_target_seconds": settings.default_period_target_seconds,
                "default_chunk_target_seconds": settings.default_chunk_target_seconds,
            }
        ),
    )
    graph = build_graph(settings)
    initial_state = {
        "transcript_path": str(transcript),
        "slide_path": str(slides) if slides else None,
        "output_dir": str(chosen_output_dir),
        "course_cache_key": course_cache_key,
    }
    if material_key is not None:
        initial_state["material_key"] = material_key
    logger.debug(
        "Invoking compiled graph",
        initial_state=summarize_mapping_for_logging(initial_state),
    )
    langfuse_config = build_langfuse_invoke_config(
        settings,
        transcript=transcript,
        slides=slides,
        output_dir=chosen_output_dir,
        course_cache_key=course_cache_key,
        logger=logger,
    )
    try:
        state = graph.invoke(initial_state, config=langfuse_config or None)
    except Exception:
        logger.exception(
            "Pipeline execution failed",
            initial_state=summarize_mapping_for_logging(initial_state),
        )
        raise
    finally:
        flush_langfuse_traces(logger)
    logger.info(
        "Pipeline completed",
        artifacts=len(state.get("artifact_paths", [])),
        validation_issues=len(state.get("validation_issues", [])),
        final_state=summarize_mapping_for_logging(state),
    )
    logger.info(f"Artifacts written to: {chosen_output_dir}")
    for artifact_path in state.get("artifact_paths", []):
        logger.info(f"Artifact written: {artifact_path}")
    if state.get("validation_issues"):
        logger.info("Validation issues:")
        for issue in state["validation_issues"]:
            logger.info(f"- {issue}")

    console.print(f"Artifacts written to: {chosen_output_dir}")
    for artifact_path in state.get("artifact_paths", []):
        console.print(f"- {artifact_path}")
    if state.get("validation_issues"):
        console.print("Validation issues:")
        for issue in state["validation_issues"]:
            console.print(f"- {issue}")


@app.command("enrich-material")
def enrich_material(
    course_id: Annotated[str, typer.Option()],
    lesson_id: Annotated[str, typer.Option()],
) -> None:
    """执行独立的 System B 材料级自动概念图增强。

    作用：
        复用课程身份解析定位 stable `learning_material.json`，然后只调用 System B
        enrichment service 写入材料级 overlay，不触发 System A graph。

    调用场景：
        `run_course_in_tmux.sh` 在 System A `run` 成功后作为外部 orchestrator 调用。
    """

    try:
        resolved_identity_inputs = resolve_course_identity_inputs(
            project_root=Path.cwd(),
            course_id=course_id,
            lesson_id=lesson_id,
        )
    except CourseInputError as error:
        raise typer.BadParameter(str(error)) from error
    settings = AppSettings()
    registry = load_project_course_registry(Path.cwd())
    storage = SystemBFileStorage(
        Path.cwd() / "artifacts" / "system_b",
        system_b_material_path_resolver=registry.resolve_system_b_material_path,
    )
    service = SystemBConceptImageEnrichmentService(
        storage=storage,
        project_root=Path.cwd(),
        settings=settings,
    )
    material_path = resolved_identity_inputs.output_dir / "learning_material.json"
    result = service.enrich_material(
        material_key=resolved_identity_inputs.material_key,
        material_path=material_path,
    )
    console.print(
        "System B material enrichment completed: "
        f"added={len(result.added_patch_ids)}, "
        f"skipped={len(result.skipped_action_hashes)}, "
        f"diagnostics={len(result.validation_issues)}"
    )


@app.command()
def webapp(
    artifacts_dir: Annotated[Path | None, typer.Option(file_okay=False)] = None,
    host: Annotated[str, typer.Option()] = "0.0.0.0",
    port: Annotated[int, typer.Option(min=1, max=65535)] = 8174,
) -> None:
    """启动最小渲染层 Web 服务。

    作用：
        启动 FastAPI viewer/BFF 服务，用于本地联调学习材料渲染层。

    关键输入输出：
        输入为可选产物目录、监听地址和端口；
        输出为启动中的 Web 服务进程。

    调用场景：
        开发者需要联调 FastAPI + Vue3 渲染层时调用。
    """

    import uvicorn

    settings = AppSettings()
    resolved_artifacts_dir = artifacts_dir or Path("artifacts")
    console.print(
        f"Starting viewer API on http://{host}:{port} "
        f"(artifacts: {resolved_artifacts_dir})"
    )
    uvicorn.run(
        create_webapp(artifacts_dir=resolved_artifacts_dir, settings=settings),
        host=host,
        port=port,
    )


if __name__ == "__main__":
    app()
