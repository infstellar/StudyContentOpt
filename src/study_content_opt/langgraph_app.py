"""LangGraph Studio 专用入口模块。

作用：
    向 `langgraph dev` 暴露系统 A 的已编译图，作为本地实时 trace 和 Studio
    调试的最小接入点。

调用场景：
    开发者启动 LangGraph Studio 或本地 LangSmith tracing 时，由 LangGraph CLI
    直接导入该模块并读取 `graph` 变量。
"""

from __future__ import annotations

from study_content_opt.config import AppSettings
from study_content_opt.system_a.builder import build_graph


def build_langgraph_studio_graph() -> object:
    """构建供 LangGraph Studio 使用的系统 A 图。

    作用：
        复用项目现有的系统 A 构图逻辑，避免为 Studio 维护一套平行实现。

    关键输入输出：
        无显式输入；输出为一个已经编译完成的 LangGraph 图对象。

    调用场景：
        `langgraph.json` 指向本模块时，LangGraph CLI 会在启动时读取这里的图。
    """

    settings = AppSettings()
    return build_graph(settings)


graph = build_langgraph_studio_graph()

