"""系统 A 结果目录评估脚本。

作用：
    读取主运行脚本产出的标准结果目录，并生成独立的评估报告。

调用场景：
    当一次实验已经完成，希望离线检查结构完整性、运行指标和 fallback 情况时使用。
"""

from __future__ import annotations

from pathlib import Path
from statistics import mean
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from study_content_opt.system_a.result_protocol import (
    EVALUATION_REPORT_FILE_NAME,
    RUN_REQUEST_FILE_NAME,
    RUN_RESULT_FILE_NAME,
    read_json,
    write_json,
)

app = typer.Typer(add_completion=False)
console = Console()


def _safe_average(values: list[float]) -> float:
    """计算平均值，并在空列表时返回 0。

    作用：
        避免评估脚本在没有 chunk 或 period 时抛出异常。

    调用场景：
        统计 chunk 和 period 时长指标时调用。
    """

    return round(mean(values), 3) if values else 0.0


def _build_evaluation_report(run_dir: Path) -> dict[str, Any]:
    """从结果目录构造评估报告。

    作用：
        基于协议文件和讲义产物计算一组轻量、稳定的实验指标。

    调用场景：
        评估命令读取一个结果目录时调用。
    """

    request_payload = read_json(run_dir / RUN_REQUEST_FILE_NAME)
    result_payload = read_json(run_dir / RUN_RESULT_FILE_NAME)
    lecture_path = run_dir / "structured_lecture.json"
    lecture_payload = read_json(lecture_path) if lecture_path.exists() else {}
    validation_issues_path = run_dir / "validation_issues.json"
    validation_issues = read_json(validation_issues_path) if validation_issues_path.exists() else []

    periods = lecture_payload.get("periods", [])
    chunks = lecture_payload.get("chunks", [])
    sections = lecture_payload.get("sections", [])

    period_durations = [
        round(float(item["end_ts"]) - float(item["start_ts"]), 3) for item in periods
    ]
    chunk_durations = [
        round(float(item["end_ts"]) - float(item["start_ts"]), 3) for item in chunks
    ]

    empty_section_titles = [
        item["section_id"] for item in sections if not str(item["title"]).strip()
    ]
    empty_section_summaries = [
        item["section_id"] for item in sections if not str(item["summary"]).strip()
    ]
    empty_chunk_summaries = [
        item["chunk_id"] for item in chunks if not str(item["summary"]).strip()
    ]

    return {
        "sample_size": request_payload.get("sample_size"),
        "output_dir": str(run_dir),
        "status": result_payload.get("status"),
        "error_message": result_payload.get("error_message"),
        "duration_seconds": result_payload.get("duration_seconds"),
        "llm_model": result_payload.get("llm_model"),
        "force_heuristic": result_payload.get("force_heuristic"),
        "period_count": len(periods),
        "chunk_count": len(chunks),
        "section_count": len(sections),
        "fallback_count": result_payload.get("fallback_count", 0),
        "validation_issue_count": len(validation_issues),
        "avg_period_duration_seconds": _safe_average(period_durations),
        "max_period_duration_seconds": max(period_durations) if period_durations else 0.0,
        "avg_chunk_duration_seconds": _safe_average(chunk_durations),
        "max_chunk_duration_seconds": max(chunk_durations) if chunk_durations else 0.0,
        "empty_section_title_count": len(empty_section_titles),
        "empty_section_summary_count": len(empty_section_summaries),
        "empty_chunk_summary_count": len(empty_chunk_summaries),
        "checks": {
            "has_structured_lecture_json": lecture_path.exists(),
            "has_structured_lecture_md": (run_dir / "structured_lecture.md").exists(),
            "has_log_file": (run_dir / "study_content_opt.log").exists(),
            "has_periods": bool(periods),
            "has_chunks": bool(chunks),
            "has_sections": bool(sections),
            "no_fallback": result_payload.get("fallback_count", 0) == 0,
        },
    }


@app.command()
def run(
    run_dir: Annotated[
        Path, typer.Option(help="一次运行的结果目录", exists=True, file_okay=False, dir_okay=True)
    ],
) -> None:
    """读取结果目录并生成评估报告。

    作用：
        这是和主运行脚本解耦的离线评估入口，只消费结果目录协议。

    调用场景：
        例如 `uv run python scripts/evaluate_system_a_result.py --run-dir ...`。
    """

    report = _build_evaluation_report(run_dir)
    write_json(run_dir / EVALUATION_REPORT_FILE_NAME, report)

    metrics_table = Table(title="System A Evaluation")
    metrics_table.add_column("Metric")
    metrics_table.add_column("Value")
    metrics_table.add_row("sample_size", str(report["sample_size"]))
    metrics_table.add_row("status", str(report["status"]))
    metrics_table.add_row("duration_seconds", str(report["duration_seconds"]))
    metrics_table.add_row("period_count", str(report["period_count"]))
    metrics_table.add_row("chunk_count", str(report["chunk_count"]))
    metrics_table.add_row("section_count", str(report["section_count"]))
    metrics_table.add_row("fallback_count", str(report["fallback_count"]))
    metrics_table.add_row(
        "avg_period_duration_seconds", str(report["avg_period_duration_seconds"])
    )
    metrics_table.add_row("avg_chunk_duration_seconds", str(report["avg_chunk_duration_seconds"]))
    if report.get("error_message"):
        metrics_table.add_row("error_message", str(report["error_message"]))
    console.print(metrics_table)

    checks_table = Table(title="Evaluation Checks")
    checks_table.add_column("Check")
    checks_table.add_column("Passed")
    for key, value in report["checks"].items():
        checks_table.add_row(key, "yes" if value else "no")
    console.print(checks_table)
    console.print(f"Evaluation report written to: {run_dir / EVALUATION_REPORT_FILE_NAME}")


if __name__ == "__main__":
    app()
