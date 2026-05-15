"""LangGraph Studio 入口测试模块。

作用：
    验证仓库的 LangGraph Studio 专用入口能够正常导入并暴露系统 A 图。

调用场景：
    作为最小回归测试，防止 Studio 接入入口在后续重构中失效。
"""

from __future__ import annotations

import importlib


def test_langgraph_studio_entry_exposes_system_a_graph(monkeypatch) -> None:
    """导入 Studio 入口后应能拿到已编译的系统 A 图。"""

    monkeypatch.setenv("SCO_LLM_MODEL", "test-model")
    module = importlib.import_module("study_content_opt.langgraph_app")

    graph = module.graph
    graph_view = graph.get_graph(xray=False)
    assert "segmentation" in graph_view.nodes
    assert "slide_processing" in graph_view.nodes
    assert "assembly" in graph_view.nodes
