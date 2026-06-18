"""PPT 正文行级插入测试模块。

作用：
    验证 PPT 插入 agent 的 URL 拼接、LLM 输出 schema 和 line patch 转换契约。

调用场景：
    修改 PPT 插入流程、资源 URL 配置或 line patch 适配逻辑后运行本文件做回归验证。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from study_content_opt.asset_urls import build_asset_url
from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Period, SlideUnit, SlideVisualContentType
from study_content_opt.material_editing import MaterialLinePatchService
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    ContentCore,
    LearningMaterial,
    StrategyPlan,
)
from study_content_opt.system_a.graphs.assembly.ppt_line_insertion import (
    apply_ppt_insertions_to_current_snapshot,
    convert_ppt_insertions_to_patch_requests,
    is_low_value_slide,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMPPTLineInsertionResponse,
)


def test_public_asset_base_url_loads_from_env(monkeypatch) -> None:
    """公开资源 URL 前缀应能从 `.env` 同名环境变量读取。"""

    monkeypatch.setenv("SCO_PUBLIC_ASSET_BASE_URL", "https://viewer.example.com/")

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert settings.public_asset_base_url == "https://viewer.example.com/"


def test_build_asset_url_uses_public_base_url(tmp_path: Path) -> None:
    """配置公开域名时，资源 URL 应拼成绝对 URL 并去掉重复斜杠。"""

    project_root = tmp_path
    image_path = project_root / ".cache" / "slides" / "slide 001.png"
    image_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"image")

    url = build_asset_url(
        image_path,
        project_root=project_root,
        public_asset_base_url="https://viewer.example.com/",
    )

    assert url == "https://viewer.example.com/api/assets?path=.cache/slides/slide%20001.png"


def test_build_asset_url_falls_back_to_relative_url(tmp_path: Path) -> None:
    """未配置公开域名时，本地开发应使用 viewer 相对资源 URL。"""

    image_path = Path(".cache/slides/slide_001.png")

    assert (
        build_asset_url(image_path, project_root=tmp_path, public_asset_base_url=None)
        == "/api/assets?path=.cache/slides/slide_001.png"
    )


def test_ppt_line_insertion_schema_rejects_local_image_path() -> None:
    """LLM 输出的 Markdown 图片不得包含本地文件系统绝对路径。"""

    with pytest.raises(ValidationError):
        LLMPPTLineInsertionResponse.model_validate(
            {
                "insertions": [
                    {
                        "op": "insert_after",
                        "target": {
                            "period_id": "period_001",
                            "section_id": "section_001",
                            "start_line": 2,
                            "end_line": 2,
                        },
                        "match_text": "正文第二行",
                        "markdown": "![PPT 第 1 页](/home/user/slide.png)",
                        "slide_id": "slide_0001",
                        "slide_url": "/home/user/slide.png",
                        "reason": "测试非法路径。",
                    }
                ]
            }
        )


def test_ppt_line_insertion_schema_allows_asset_route_url() -> None:
    """viewer 资源路由是可公开访问 URL，不应被当作本地路径。"""

    response = LLMPPTLineInsertionResponse.model_validate(
        {
            "insertions": [
                {
                    "op": "insert_after",
                    "target": {
                        "period_id": "period_001",
                        "section_id": "section_001",
                        "start_line": 2,
                        "end_line": 2,
                    },
                    "match_text": "正文第二行",
                    "markdown": (
                        "![PPT 第 1 页]"
                        "(/api/assets?path=.cache/courses/demo/slide_0001.png)"
                    ),
                    "slide_id": "slide_0001",
                    "slide_url": "/api/assets?path=.cache/courses/demo/slide_0001.png",
                    "reason": "测试合法 viewer 资源路由。",
                }
            ]
        }
    )

    assert response.insertions[0].slide_url.startswith("/api/assets?path=")


def test_convert_ppt_insertions_to_line_patch_requests_allows_repeated_slide() -> None:
    """同一页 PPT 可被转换为多个不同插入位置的 line patch。"""

    response = LLMPPTLineInsertionResponse.model_validate(
        {
            "insertions": [
                {
                    "op": "insert_after",
                    "target": {
                        "period_id": "period_001",
                        "section_id": "section_001",
                        "start_line": 2,
                        "end_line": 2,
                    },
                    "match_text": "正文第二行",
                    "markdown": "![PPT 第 1 页](https://viewer.example.com/s1.png)\n\n*第一次插入。*",
                    "slide_id": "slide_0001",
                    "slide_url": "https://viewer.example.com/s1.png",
                    "reason": "第一次解释。",
                },
                {
                    "op": "insert_before",
                    "target": {
                        "period_id": "period_001",
                        "section_id": "section_001",
                        "start_line": 4,
                        "end_line": 4,
                    },
                    "match_text": "正文第四行",
                    "markdown": "![PPT 第 1 页](https://viewer.example.com/s1.png)\n\n*第二次插入。*",
                    "slide_id": "slide_0001",
                    "slide_url": "https://viewer.example.com/s1.png",
                    "reason": "第二次解释。",
                },
            ]
        }
    )

    requests = convert_ppt_insertions_to_patch_requests(response)

    assert len(requests) == 2
    assert [request.op for request in requests] == ["insert_after", "insert_before"]
    assert [request.target.start_line for request in requests] == [2, 4]
    assert [request.payload.kind for request in requests] == ["markdown", "markdown"]
    assert [request.payload.slide_id for request in requests] == ["slide_0001", "slide_0001"]
    assert {request.payload.metadata["reason"] for request in requests} == {
        "第一次解释。",
        "第二次解释。",
    }


def test_convert_ppt_insertions_preserves_order_and_uses_base_snapshot_service() -> None:
    """PPT adapter 保留 LLM 顺序，由共享服务处理 base snapshot 坐标。"""

    response = LLMPPTLineInsertionResponse.model_validate(
        {
            "insertions": [
                {
                    "op": "insert_after",
                    "target": {
                        "period_id": "period_001",
                        "section_id": "section_001",
                        "start_line": 2,
                        "end_line": 2,
                    },
                    "match_text": "B",
                    "markdown": "![PPT 第 1 页](https://viewer.example.com/s1.png)",
                    "slide_id": "slide_0001",
                    "slide_url": "https://viewer.example.com/s1.png",
                },
                {
                    "op": "insert_after",
                    "target": {
                        "period_id": "period_001",
                        "section_id": "section_001",
                        "start_line": 4,
                        "end_line": 4,
                    },
                    "match_text": "D",
                    "markdown": "![PPT 第 2 页](https://viewer.example.com/s2.png)",
                    "slide_id": "slide_0002",
                    "slide_url": "https://viewer.example.com/s2.png",
                },
            ]
        }
    )
    material = LearningMaterial(
        material_id="material_001",
        title="测试材料",
        content_core=ContentCore(
            periods=[
                Period(
                    period_id="period_001",
                    start_ts=0.0,
                    end_ts=10.0,
                    title="测试 period",
                    teaching_goal="测试 PPT 插入",
                    boundary_reason="test",
                )
            ],
            chunks=[],
        ),
        strategy_plan=StrategyPlan(),
        sections=[
            ComposedSection(
                section_id="section_001",
                placement="within_period",
                period_id="period_001",
                order=1,
                content="A\nB\nC\nD",
                fused=False,
            )
        ],
    )
    service = MaterialLinePatchService()

    requests = convert_ppt_insertions_to_patch_requests(response)
    batch = service.build_patch_batch(material=material, requests=requests)
    _updated_material, projection = service.apply_patch_batch(material, batch)

    assert [request.target.start_line for request in requests] == [2, 4]
    assert projection.sections[0].content == (
        "A\n"
        "B\n"
        "![PPT 第 1 页](https://viewer.example.com/s1.png)\n"
        "C\n"
        "D\n"
        "![PPT 第 2 页](https://viewer.example.com/s2.png)"
    )


def test_apply_ppt_insertions_uses_current_snapshot_text_for_match() -> None:
    """PPT 插入转换应使用当前投影行文本作为 match，避免依赖 LLM 摘抄。"""

    response = LLMPPTLineInsertionResponse.model_validate(
        {
            "insertions": [
                {
                    "op": "insert_after",
                    "target": {
                        "period_id": "period_001",
                        "section_id": "section_001",
                        "start_line": 2,
                        "end_line": 2,
                    },
                    "match_text": "Z 变换定义。",
                    "markdown": "![PPT](/api/assets?path=s1.png)",
                    "slide_id": "slide_0001",
                    "slide_url": "/api/assets?path=s1.png",
                    "reason": "测试行快照兜底。",
                }
            ]
        }
    )
    material = LearningMaterial(
        material_id="material_001",
        title="测试材料",
        content_core=ContentCore(
            periods=[
                Period(
                    period_id="period_001",
                    start_ts=0.0,
                    end_ts=10.0,
                    title="测试 period",
                    teaching_goal="测试 PPT 插入",
                    boundary_reason="test",
                )
            ],
            chunks=[],
        ),
        strategy_plan=StrategyPlan(),
        sections=[
            ComposedSection(
                section_id="section_001",
                placement="within_period",
                period_id="period_001",
                order=1,
                content="A\n要回答这个问题，我们需要回到 Z 变换定义。",
                fused=False,
            )
        ],
    )

    requests = apply_ppt_insertions_to_current_snapshot(material=material, response=response)

    assert requests[0].match.text == "要回答这个问题，我们需要回到 Z 变换定义。"


@pytest.mark.parametrize(
    "slide",
    [
        SlideUnit(slide_id="slide_title", page_index=1, slide_type="title"),
        SlideUnit(slide_id="slide_other", page_index=2, slide_type="other"),
        SlideUnit(slide_id="slide_agenda", page_index=3, slide_type="agenda"),
    ],
)
def test_low_value_slide_filter_marks_title_transition_and_other(slide: SlideUnit) -> None:
    """低信息 PPT 类型默认不应进入插入候选。"""

    assert is_low_value_slide(slide) is True


def test_low_value_slide_filter_keeps_graphic_formula_slide() -> None:
    """包含图形信息的正文页应保留为候选。"""

    slide = SlideUnit(
        slide_id="slide_graph",
        page_index=4,
        slide_type="content",
        visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
        formula_notes=["H(e^{j\\omega})"],
    )

    assert is_low_value_slide(slide) is False
