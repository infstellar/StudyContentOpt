"""系统 A 主运行脚本。

作用：
    提供一个面向实验的简单主入口：
    选择 `small` / `medium` / `large` 其中一个输入样本，运行系统 A，
    并把结果写入标准化结果目录。

调用场景：
    开发者需要快速执行一轮真实样本实验，再交给其他评估脚本读取结果目录时使用。
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from study_content_opt.config import AppSettings
from study_content_opt.logging import setup_logging
from study_content_opt.system_a.builder import build_graph
from study_content_opt.system_a.result_protocol import (
    RUN_REQUEST_FILE_NAME,
    RUN_RESULT_FILE_NAME,
    build_error_result,
    build_run_id,
    build_run_request,
    build_run_result,
    write_json,
)

SAMPLE_TRANSCRIPTS = {
    "small": Path("taska_test_input/selected_subtitles_small_40.txt"),
    "medium": Path("taska_test_input/selected_subtitles_medium_80.txt"),
    "large": Path("taska_test_input/selected_subtitles_large_130.txt"),
}
DEFAULT_SLIDE_PATH = Path("taska_test_input/ppt_51050_267750-1.pdf")
DEFAULT_RUN_BASE_DIR = Path("artifacts/system_a_runs")

app = typer.Typer(add_completion=False)
console = Console()


def _resolve_output_dir(base_output_dir: Path, sample_size: str) -> Path:
    """为一次运行创建独立结果目录。

    作用：
        确保每次实验都有独立目录，便于后续对比和复盘。

    调用场景：
        主运行命令在真正执行图之前调用。
    """

    return base_output_dir / build_run_id(sample_size)


@app.command()
def run(
    size: Annotated[str, typer.Option(help="输入样本规模：small / medium / large")] = "small",
    slides: Annotated[
        Path, typer.Option(help="课件 PDF 路径", exists=True, dir_okay=False)
    ] = DEFAULT_SLIDE_PATH,
    base_output_dir: Annotated[
        Path, typer.Option(help="结果目录根路径", file_okay=False)
    ] = DEFAULT_RUN_BASE_DIR,
    force_heuristic: Annotated[
        bool, typer.Option(help="强制关闭真实 LLM，直接走启发式分段")
    ] = False,
) -> None:
    """按指定样本规模运行系统 A 并写出标准结果目录。

    作用：
        这是实验阶段的主入口脚本，重点是产出可被其他脚本复用的结果目录。

    调用场景：
        例如 `uv run python scripts/run_system_a_sample.py --size medium`。
    """

    if size not in SAMPLE_TRANSCRIPTS:
        available_sizes = ", ".join(sorted(SAMPLE_TRANSCRIPTS))
        raise typer.BadParameter(f"Unknown size: {size}. Available values: {available_sizes}")

    transcript_path = SAMPLE_TRANSCRIPTS[size]
    output_dir = _resolve_output_dir(base_output_dir, size)
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = AppSettings()
    if force_heuristic:
        # 实验脚本需要显式区分“真实 LLM 路径”和“只跑启发式”两种模式。
        settings = settings.model_copy(update={"llm_model": None})

    write_json(
        output_dir / RUN_REQUEST_FILE_NAME,
        build_run_request(
            sample_size=size,
            transcript_path=transcript_path,
            slide_path=slides,
            output_dir=output_dir,
            llm_model=settings.llm_model,
            force_heuristic=force_heuristic,
        ),
    )

    logger = setup_logging(settings, output_dir)
    logger.info(
        "Starting System A sample run",
        size=size,
        transcript_path=str(transcript_path),
        slides=str(slides),
        output_dir=str(output_dir),
        llm_model=settings.llm_model,
        force_heuristic=force_heuristic,
    )

    started_at = time.perf_counter()
    state = None
    try:
        graph = build_graph(settings)
        state = graph.invoke(
            {
                "transcript_path": str(transcript_path),
                "slide_path": str(slides),
                "output_dir": str(output_dir),
            }
        )
        duration_seconds = time.perf_counter() - started_at
        run_result = build_run_result(
            state=state,
            sample_size=size,
            transcript_path=transcript_path,
            slide_path=slides,
            output_dir=output_dir,
            duration_seconds=duration_seconds,
            llm_model=settings.llm_model,
            force_heuristic=force_heuristic,
        )
    except Exception as exc:
        duration_seconds = time.perf_counter() - started_at
        logger.exception("System A sample run failed", error=str(exc))
        run_result = build_error_result(
            sample_size=size,
            transcript_path=transcript_path,
            slide_path=slides,
            output_dir=output_dir,
            duration_seconds=duration_seconds,
            llm_model=settings.llm_model,
            force_heuristic=force_heuristic,
            error_message=str(exc),
        )
        write_json(output_dir / RUN_RESULT_FILE_NAME, run_result)
        console.print(
            Panel.fit(
                str(exc),
                title="RUN FAILED",
                border_style="bold red",
            )
        )
        raise typer.Exit(code=1) from exc

    write_json(output_dir / RUN_RESULT_FILE_NAME, run_result)

    summary_table = Table(title="System A Sample Run")
    summary_table.add_column("Field")
    summary_table.add_column("Value")
    summary_table.add_row("size", size)
    summary_table.add_row("status", str(run_result["status"]))
    summary_table.add_row("duration_seconds", str(run_result["duration_seconds"]))
    summary_table.add_row("period_count", str(run_result["period_count"]))
    summary_table.add_row("chunk_count", str(run_result["chunk_count"]))
    summary_table.add_row("section_count", str(run_result["section_count"]))
    summary_table.add_row("fallback_count", str(run_result["fallback_count"]))
    summary_table.add_row("output_dir", str(output_dir))
    console.print(summary_table)

    if run_result["fallback_count"] and state is not None:
        fallback_issues = [
            issue
            for issue in state.get("validation_issues", [])
            if issue.startswith("CRITICAL FALLBACK USED")
        ]
        console.print(
            Panel.fit(
                "\n".join(fallback_issues),
                title="CRITICAL FALLBACK",
                border_style="bold red",
            )
        )

    console.print(f"Result directory: {output_dir}")


if __name__ == "__main__":
    app()
