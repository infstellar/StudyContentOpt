"""图构建辅助工具测试模块。

作用：
    验证节点绑定工具在保留调用行为的同时，也保留更友好的调试元信息。

调用场景：
    作为 `bind_node()` 的回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.utils import bind_node
from study_content_opt.system_a.state import GraphState


def _sample_node(state: GraphState, settings: AppSettings) -> GraphState:
    """构造一个最小示例节点。

    作用：
        为 `bind_node()` 测试提供稳定的被绑定函数。

    关键输入输出：
        输入为图状态和配置，输出为带环境标记的部分状态更新。

    调用场景：
        `test_bind_node_*` 用它验证绑定后的调用行为和调试信息。
    """

    return {
        "raw_transcript_text": settings.app_env,
        "artifact_paths": list(state.get("artifact_paths", [])),
    }


def test_bind_node_executes_wrapped_node() -> None:
    """绑定后的节点应保持原始调用行为。"""

    bound = bind_node(_sample_node, AppSettings(app_env="test", llm_model="test-model"))

    assert bound({"artifact_paths": []}) == {
        "raw_transcript_text": "test",
        "artifact_paths": [],
    }


def test_bind_node_preserves_debug_friendly_name() -> None:
    """绑定后的节点名不应退化成 `<lambda>`。"""

    bound = bind_node(_sample_node, AppSettings(llm_model="test-model"))

    assert bound.__name__ == "_sample_node"
    assert "<lambda>" not in bound.__qualname__
