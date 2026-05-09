"""系统 A LangGraph 可视化导出脚本。

作用：
    编译系统 A 主图，并把 LangGraph 自带 introspection 生成的 Mermaid 图写入文档。

调用场景：
    开发者需要查看主流程或展开后的子图节点关系时使用。
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from rich.console import Console

from study_content_opt.config import AppSettings
from study_content_opt.system_a.builder import build_graph

GraphView = Literal["overview", "expanded", "both"]

DEFAULT_OUTPUT_PATH = Path("docs/system_a_langgraph.md")

app = typer.Typer(add_completion=False)
console = Console()


def _build_mermaid_documents(compiled_graph: Any, view: GraphView) -> dict[str, str]:
    """生成指定视图的 Mermaid 文本。

    作用：
        从编译后的 LangGraph 读取概览图和展开图，避免手写图和真实流程漂移。

    关键输入输出：
        `compiled_graph` 是系统 A 编译图，`view` 控制返回概览、展开或两者；
        返回值以视图名称映射 Mermaid 源码。

    调用场景：
        导出命令写 Markdown 文档前调用。
    """

    documents: dict[str, str] = {}

    if view in {"overview", "both"}:
        documents["overview"] = compiled_graph.get_graph(xray=False).draw_mermaid()
    if view in {"expanded", "both"}:
        documents["expanded"] = compiled_graph.get_graph(xray=True).draw_mermaid()

    return documents


def _write_png(compiled_graph: Any, output: Path, view: Literal["overview", "expanded"]) -> None:
    """把指定 LangGraph 视图渲染成 PNG。

    作用：
        使用 LangGraph 的 Mermaid PNG 渲染能力，生成更方便分享的静态图片。

    关键输入输出：
        输入为编译图、图片路径和视图模式；输出为写入磁盘的 PNG 文件。

    调用场景：
        导出命令传入 `--png-output` 时调用。
    """

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(compiled_graph.get_graph(xray=view == "expanded").draw_mermaid_png())


def _build_markdown(documents: dict[str, str]) -> str:
    """把 Mermaid 文本包装成 Markdown 文档。

    作用：
        生成可由 GitHub、VS Code Mermaid 插件或 Markdown 预览直接渲染的文档。

    关键输入输出：
        输入为视图名称到 Mermaid 源码的映射，输出为完整 Markdown 字符串。

    调用场景：
        导出命令写入 `docs/system_a_langgraph.md` 前调用。
    """

    title_by_view = {
        "overview": "Overview",
        "expanded": "Expanded Subgraphs",
    }
    sections = [
        "# System A LangGraph",
        "",
        "Generated from `study_content_opt.system_a.builder.build_graph()`.",
        "",
        "Regenerate with:",
        "",
        "```bash",
        "uv run python scripts/export_system_a_langgraph.py",
        "```",
    ]

    for view_name, mermaid in documents.items():
        sections.extend(
            [
                "",
                f"## {title_by_view[view_name]}",
                "",
                "```mermaid",
                mermaid.rstrip(),
                "```",
            ]
        )

    return "\n".join(sections) + "\n"


@app.command()
def run(
    output: Annotated[
        Path,
        typer.Option(help="Mermaid Markdown 输出路径"),
    ] = DEFAULT_OUTPUT_PATH,
    view: Annotated[
        GraphView,
        typer.Option(help="导出视图：overview / expanded / both"),
    ] = "both",
    png_output: Annotated[
        Path | None,
        typer.Option(help="可选 PNG 输出路径；不传则只写 Markdown"),
    ] = None,
    png_view: Annotated[
        Literal["overview", "expanded"],
        typer.Option(help="PNG 导出视图：overview / expanded"),
    ] = "expanded",
) -> None:
    """导出系统 A LangGraph 的 Mermaid Markdown 文档。

    作用：
        生成包含主图概览和子图展开视图的可视化文档。

    关键输入输出：
        输入为输出路径、视图模式和可选 PNG 路径；输出为写入磁盘的可视化文件。

    调用场景：
        需要检查系统 A 节点顺序、阶段边界或子图展开结构时调用。
    """

    output.parent.mkdir(parents=True, exist_ok=True)
    compiled_graph = build_graph(AppSettings())
    markdown = _build_markdown(_build_mermaid_documents(compiled_graph, view))
    output.write_text(markdown, encoding="utf-8")
    console.print(f"LangGraph Mermaid written to: {output}")
    if png_output:
        _write_png(compiled_graph, png_output, png_view)
        console.print(f"LangGraph PNG written to: {png_output}")


if __name__ == "__main__":
    app()
