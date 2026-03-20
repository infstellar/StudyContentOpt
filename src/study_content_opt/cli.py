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
from study_content_opt.logging import setup_logging, summarize_mapping_for_logging
from study_content_opt.system_a.builder import build_graph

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
    transcript: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    slides: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    output_dir: Annotated[Path | None, typer.Option(file_okay=False)] = None,
) -> None:
    """执行一轮完整的离线处理流程。

    作用：
        读取输入文件、构建图、执行节点并输出产物。

    调用场景：
        这是当前项目最主要的 CLI 命令，通常由开发者手工执行或在脚本中调用。
    """

    settings = AppSettings()
    chosen_output_dir = output_dir or settings.output_dir
    logger = setup_logging(settings, chosen_output_dir)
    logger.info(
        "Starting pipeline",
        transcript=str(transcript),
        slides=str(slides) if slides else None,
        output_dir=str(chosen_output_dir),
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


if __name__ == "__main__":
    app()
