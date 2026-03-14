"""系统 A 结果目录协议模块。

作用：
    统一定义主运行脚本和评估脚本之间共享的结果目录结构与元数据格式。

调用场景：
    主运行脚本在一次实验结束后写入请求信息、运行结果和评估报告，
    后续评估脚本只读取这里约定的文件，不依赖图内部状态实现细节。
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from study_content_opt.system_a.state import GraphState

RUN_REQUEST_FILE_NAME = "run_request.json"
RUN_RESULT_FILE_NAME = "run_result.json"
EVALUATION_REPORT_FILE_NAME = "evaluation_report.json"


def build_run_id(sample_size: str) -> str:
    """生成一次运行的唯一标识。

    作用：
        用时间戳和样本规模组合出稳定易读的目录名，便于后续比较多次实验结果。

    关键输入输出：
        - 输入：`sample_size`，例如 `small` / `medium` / `large`
        - 输出：形如 `20260313T170501Z_small` 的字符串

    调用场景：
        主运行脚本在创建新的结果目录之前调用。
    """

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}_{sample_size}"


def build_run_request(
    *,
    sample_size: str,
    transcript_path: Path,
    slide_path: Path | None,
    output_dir: Path,
    llm_model: str | None,
    force_heuristic: bool,
) -> dict[str, Any]:
    """构造一次运行的输入元信息。

    作用：
        把外部输入参数固化到结果目录中，后续评估脚本只读此文件就能知道本次实验的配置。

    调用场景：
        主运行脚本在执行图之前写入该对象。
    """

    return {
        "sample_size": sample_size,
        "transcript_path": str(transcript_path),
        "slide_path": str(slide_path) if slide_path else None,
        "output_dir": str(output_dir),
        "llm_model": llm_model,
        "force_heuristic": force_heuristic,
        "started_at": datetime.now(UTC).isoformat(),
    }


def build_run_result(
    *,
    state: GraphState,
    sample_size: str,
    transcript_path: Path,
    slide_path: Path | None,
    output_dir: Path,
    duration_seconds: float,
    llm_model: str | None,
    force_heuristic: bool,
) -> dict[str, Any]:
    """从最终图状态提取一次运行的核心结果摘要。

    作用：
        将评估脚本真正关心的结构性指标提取出来，避免后续工具必须反序列化完整图状态。

    调用场景：
        主运行脚本在图执行完成后调用，并把结果写入 `run_result.json`。
    """

    issues = list(state.get("validation_issues", []))
    fallback_issues = [issue for issue in issues if issue.startswith("CRITICAL FALLBACK USED")]
    return {
        "sample_size": sample_size,
        "transcript_path": str(transcript_path),
        "slide_path": str(slide_path) if slide_path else None,
        "output_dir": str(output_dir),
        "duration_seconds": round(duration_seconds, 3),
        "llm_model": llm_model,
        "force_heuristic": force_heuristic,
        "period_count": len(state.get("periods", [])),
        "chunk_count": len(state.get("chunks", [])),
        "slide_count": len(state.get("slide_units", [])),
        "section_count": len(state.get("structured_lecture").sections)
        if state.get("structured_lecture")
        else 0,
        "artifact_paths": list(state.get("artifact_paths", [])),
        "validation_issue_count": len(issues),
        "fallback_count": len(fallback_issues),
        "status": "fallback" if fallback_issues else "ok",
        "finished_at": datetime.now(UTC).isoformat(),
    }


def build_error_result(
    *,
    sample_size: str,
    transcript_path: Path,
    slide_path: Path | None,
    output_dir: Path,
    duration_seconds: float,
    llm_model: str | None,
    force_heuristic: bool,
    error_message: str,
) -> dict[str, Any]:
    """构造异常终止时的运行结果摘要。

    作用：
        即使主流程失败，也保证结果目录协议完整存在，便于后续离线排查。

    调用场景：
        主运行脚本捕获异常后写入 `run_result.json` 时调用。
    """

    return {
        "sample_size": sample_size,
        "transcript_path": str(transcript_path),
        "slide_path": str(slide_path) if slide_path else None,
        "output_dir": str(output_dir),
        "duration_seconds": round(duration_seconds, 3),
        "llm_model": llm_model,
        "force_heuristic": force_heuristic,
        "period_count": 0,
        "chunk_count": 0,
        "slide_count": 0,
        "section_count": 0,
        "artifact_paths": [],
        "validation_issue_count": 0,
        "fallback_count": 0,
        "status": "error",
        "error_message": error_message,
        "finished_at": datetime.now(UTC).isoformat(),
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """把协议对象稳定写入磁盘。

    作用：
        统一 JSON 持久化格式，避免各脚本各自决定编码、缩进和字符集。

    调用场景：
        主运行脚本和评估脚本写协议文件时调用。
    """

    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> Any:
    """读取协议 JSON 文件。

    作用：
        提供统一的协议文件读取入口，便于后续集中做格式兼容。

    调用场景：
        评估脚本读取 `run_request.json`、`run_result.json`、`evaluation_report.json` 时调用。
    """

    return json.loads(path.read_text(encoding="utf-8"))
