"""结构化输出示例 helper 测试模块。

作用：
    验证 prompt 共享基础设施会稳定输出统一免责声明、最小 JSON 示例和空结果说明。

调用场景：
    结构化 prompt 更新时作为低成本回归测试，避免各模块示例文案重新漂移。
"""

from __future__ import annotations

import json

from study_content_opt.prompts.structured_output_examples import (
    STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER,
    render_structured_output_example,
)


def test_render_structured_output_example_includes_disclaimer_and_json_shape() -> None:
    """helper 应输出统一免责声明和可解析的 fenced-free JSON 示例。"""

    rendered = render_structured_output_example(
        title="示例",
        payload={
            "fragments": [
                {
                    "content_type": "概念解释",
                    "content": "示例正文",
                    "source_subtitle_ids": ["sub_fake_example"],
                    "source_slide_ids": ["slide_fake_example"],
                }
            ]
        },
    )

    assert "## 示例" in rendered
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in rendered
    assert "不要沿用示例中的主题、内容、id、答案或来源" in rendered
    assert "```" not in rendered

    json_text = rendered.split("\n\n", maxsplit=2)[-1]
    assert json.loads(json_text)["fragments"][0]["source_subtitle_ids"] == [
        "sub_fake_example"
    ]


def test_render_structured_output_example_can_describe_empty_result() -> None:
    """允许空结果的 schema 应把空列表形态紧贴示例说明。"""

    rendered = render_structured_output_example(
        title="可空示例",
        payload={"alignments": [{"period_id": "period_fake_example", "score": 0.8}]},
        empty_payload={"alignments": []},
        empty_result_note="如果没有明显归属，请返回空 alignment 列表。",
    )

    assert "如果没有明显归属，请返回空 alignment 列表。" in rendered
    assert '{"alignments": []}' in rendered
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in rendered
