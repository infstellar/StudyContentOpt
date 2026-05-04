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
from study_content_opt.logging import setup_logging, summarize_mapping_for_logging
from study_content_opt.system_a.builder import build_graph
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


def _resolve_course_dir_inputs(course_dir: Path) -> tuple[Path, Path]:
    """从课程目录中严格解析字幕与课件文件。

    作用：
        只在目录直属文件中查找输入文件，要求恰好存在 1 个 `.txt` 字幕文件
        和 1 个 `.pdf` 课件文件；任何缺失或多文件情况都直接报错，不做兜底猜测。

    关键输入输出：
        输入为课程目录路径；输出为 `(transcript_path, slide_path)` 二元组。

    调用场景：
        `run --course-dir ...` 时，在真正构造图状态前调用。
    """

    transcript_candidates = sorted(
        path for path in course_dir.iterdir() if path.is_file() and path.suffix.lower() == ".txt"
    )
    slide_candidates = sorted(
        path for path in course_dir.iterdir() if path.is_file() and path.suffix.lower() == ".pdf"
    )
    if len(transcript_candidates) != 1:
        raise typer.BadParameter(
            "课程目录中必须且只能有 1 个字幕 txt 文件，"
            f"当前找到 {len(transcript_candidates)} 个："
            f"{', '.join(path.name for path in transcript_candidates) or '无'}"
        )
    if len(slide_candidates) != 1:
        raise typer.BadParameter(
            "课程目录中必须且只能有 1 个课件 pdf 文件，"
            f"当前找到 {len(slide_candidates)} 个："
            f"{', '.join(path.name for path in slide_candidates) or '无'}"
        )
    return transcript_candidates[0], slide_candidates[0]


@app.command()
def run(
    transcript: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    slides: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    course_dir: Annotated[Path | None, typer.Option(exists=True, file_okay=False)] = None,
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
    if course_dir is not None:
        transcript, slides = _resolve_course_dir_inputs(course_dir)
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
    logger.debug(
        "Invoking compiled graph",
        initial_state=summarize_mapping_for_logging(initial_state),
    )
    try:
        state = graph.invoke(initial_state)
    except Exception:
        logger.exception(
            "Pipeline execution failed",
            initial_state=summarize_mapping_for_logging(initial_state),
        )
        raise
    logger.info(
        "Pipeline completed",
        artifacts=len(state.get("artifact_paths", [])),
        validation_issues=len(state.get("validation_issues", [])),
        final_state=summarize_mapping_for_logging(state),
    )
    console.print(f"Artifacts written to: {chosen_output_dir}")
    for artifact_path in state.get("artifact_paths", []):
        console.print(f"- {artifact_path}")
    if state.get("validation_issues"):
        console.print("Validation issues:")
        for issue in state["validation_issues"]:
            console.print(f"- {issue}")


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
