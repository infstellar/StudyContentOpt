"""LangGraph Studio 课程运行模块。

作用：
    按课程 ID 和课次身份构造系统 A 图初始 state，并通过 LangGraph 本地
    Agent Server 发起 Studio 可见的运行。

调用场景：
    `scripts/start_studio_course_run.py` 和项目根 Studio 课程启动脚本会调用这里。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import typer
from langgraph_sdk import get_sync_client
from rich.console import Console

from study_content_opt.course_cache import build_course_cache_key
from study_content_opt.course_inputs import CourseInputError, resolve_course_identity_inputs

DEFAULT_SERVER_URL = "http://127.0.0.1:2024"
DEFAULT_ASSISTANT_ID = "system_a"
DEFAULT_STUDIO_BASE_URL = "https://smith.langchain.com/studio/"

app = typer.Typer(add_completion=False)
console = Console()


class StudioCourseRunError(RuntimeError):
    """Studio 课程运行提交错误。

    作用：
        用统一异常承载课程解析或本地 Agent Server 提交失败的可读信息。

    调用场景：
        CLI wrapper 捕获后输出错误并返回非零退出码。
    """


@dataclass(frozen=True)
class StudioCourseRunRequest:
    """Studio 课程运行请求。

    作用：
        保存课程身份、server 地址、输出目录和最终传给 LangGraph 的初始 state。

    核心字段含义：
        `initial_state` 是提交给 `system_a` 图的输入；`studio_url` 是浏览器观察入口。

    调用场景：
        发起 LangGraph run 前构造，并在成功输出中回显关键字段。
    """

    course_id: str
    lesson_id: str
    server_url: str
    studio_url: str
    output_dir: Path
    initial_state: dict[str, str]


@dataclass(frozen=True)
class StudioCourseRunResult:
    """Studio 课程运行提交结果。

    作用：
        记录本地 Agent Server 接收运行后的 thread/run 标识。

    核心字段含义：
        `thread_id` 对应 Studio 中的 thread；`run_id` 对应本次提交的运行。

    调用场景：
        CLI 成功提交后打印给开发者定位 Studio run。
    """

    request: StudioCourseRunRequest
    thread_id: str
    run_id: str


def build_studio_url(server_url: str) -> str:
    """构造 LangSmith Studio 本地 server 入口地址。

    作用：
        把本地 Agent Server 地址拼入 Studio URL，确保用户打开的是同一个 baseUrl。

    关键输入输出：
        输入为本地 server URL；输出为可直接打开的 Studio URL。

    调用场景：
        helper 构造请求和脚本帮助信息时调用。
    """

    return f"{DEFAULT_STUDIO_BASE_URL}?baseUrl={server_url}"


def _extract_identifier(payload: Any, key: str) -> str:
    """从 SDK 返回对象中提取稳定标识。

    作用：
        兼容 LangGraph SDK 返回 dict 或类型化对象两种形态。

    关键输入输出：
        输入为 SDK 返回负载和字段名；输出为字符串标识。

    调用场景：
        创建 thread/run 后读取 `thread_id` 与 `run_id`。
    """

    if isinstance(payload, dict):
        value = payload.get(key)
    else:
        value = getattr(payload, key, None)
    if not value:
        raise StudioCourseRunError(f"LangGraph SDK 返回缺少字段: {key}")
    return str(value)


def build_studio_course_run_request(
    *,
    project_root: Path,
    course_id: str,
    lesson_id: str,
    output_dir: Path | None,
    server_url: str,
) -> StudioCourseRunRequest:
    """构造 Studio 课程运行请求。

    作用：
        复用课程输入解析和课程缓存键算法，生成与 CLI 课程运行对齐的图初始 state。

    关键输入输出：
        输入为项目根目录、课程身份、可选输出目录和 server URL；
        输出为包含初始 state 的请求对象。

    调用场景：
        提交 Studio run 前调用；测试可直接断言其 state 内容。
    """

    try:
        resolved_inputs = resolve_course_identity_inputs(
            project_root=project_root,
            course_id=course_id,
            lesson_id=lesson_id,
            output_dir=output_dir,
        )
    except CourseInputError as error:
        raise StudioCourseRunError(str(error)) from error

    course_cache_key = build_course_cache_key(
        transcript_path=resolved_inputs.transcript_path,
        slide_path=resolved_inputs.slide_path,
    )
    initial_state = {
        "transcript_path": str(resolved_inputs.transcript_path),
        "slide_path": str(resolved_inputs.slide_path),
        "output_dir": str(resolved_inputs.output_dir),
        "material_key": resolved_inputs.material_key,
        "course_cache_key": course_cache_key,
    }
    return StudioCourseRunRequest(
        course_id=course_id,
        lesson_id=lesson_id,
        server_url=server_url,
        studio_url=build_studio_url(server_url),
        output_dir=resolved_inputs.output_dir,
        initial_state=initial_state,
    )


def submit_studio_course_run(
    *,
    project_root: Path,
    course_id: str,
    lesson_id: str,
    output_dir: Path | None,
    server_url: str,
) -> StudioCourseRunResult:
    """向 LangGraph 本地 Agent Server 提交系统 A 课程运行。

    作用：
        创建 Studio thread，并向 `system_a` assistant 提交包含课程输入的 run。

    关键输入输出：
        输入为课程身份与 server 连接信息；输出为 thread/run 标识。

    调用场景：
        CLI helper 或项目根脚本在开发者希望 Studio 观察某次课程运行时调用。
    """

    request = build_studio_course_run_request(
        project_root=project_root,
        course_id=course_id,
        lesson_id=lesson_id,
        output_dir=output_dir,
        server_url=server_url,
    )
    try:
        client = get_sync_client(url=server_url)
        thread_payload = client.threads.create(
            metadata={
                "course_id": course_id,
                "lesson_id": lesson_id,
                "launcher": "run_course_in_studio",
            }
        )
        thread_id = _extract_identifier(thread_payload, "thread_id")
        run_payload = client.runs.create(
            thread_id,
            DEFAULT_ASSISTANT_ID,
            input=request.initial_state,
            metadata={
                "course_id": course_id,
                "lesson_id": lesson_id,
                "output_dir": str(request.output_dir),
            },
        )
        run_id = _extract_identifier(run_payload, "run_id")
    except StudioCourseRunError:
        raise
    except Exception as error:
        raise StudioCourseRunError(
            "无法连接或提交到 LangGraph 本地 Agent Server。"
            f"请先运行 ./run_langgraph_studio_in_tmux.sh。server_url={server_url}。"
            f"原始错误: {error}"
        ) from error

    return StudioCourseRunResult(
        request=request,
        thread_id=thread_id,
        run_id=run_id,
    )


@app.command()
def run(
    course_id: Annotated[str, typer.Option(help="课程 ID，例如 71998")],
    lesson_id: Annotated[str, typer.Option(help="课次身份，优先使用 sub_id，旧序号兼容")],
    project_root: Annotated[
        Path | None,
        typer.Option(help="项目根目录"),
    ] = None,
    server_url: Annotated[
        str,
        typer.Option(help="LangGraph 本地 Agent Server 地址"),
    ] = DEFAULT_SERVER_URL,
    output_dir: Annotated[
        Path | None,
        typer.Option(help="可选自定义输出目录"),
    ] = None,
) -> None:
    """提交一次可在 LangGraph Studio 观察的系统 A 课程运行。

    作用：
        解析课程输入并通过本地 Agent Server 发起 `system_a` run。

    关键输入输出：
        输入为课程身份、server 地址和可选输出目录；输出为终端中的 run 定位信息。

    调用场景：
        `run_course_in_studio.sh` 在收集课程参数后调用本命令。
    """

    try:
        resolved_project_root = project_root or Path.cwd()
        result = submit_studio_course_run(
            project_root=resolved_project_root,
            course_id=course_id,
            lesson_id=lesson_id,
            output_dir=output_dir,
            server_url=server_url,
        )
    except StudioCourseRunError as error:
        console.print(f"[bold red]Studio course run failed:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print("LangGraph Studio course run submitted.", soft_wrap=True)
    console.print(f"Studio URL: {result.request.studio_url}", soft_wrap=True)
    console.print(f"Server URL: {result.request.server_url}", soft_wrap=True)
    console.print(f"Thread ID: {result.thread_id}", soft_wrap=True)
    console.print(f"Run ID: {result.run_id}", soft_wrap=True)
    console.print(f"Output dir: {result.request.output_dir}", soft_wrap=True)


if __name__ == "__main__":
    app()
