"""渲染层 FastAPI 接口测试模块。

作用：
    验证最小 viewer/BFF 服务能正确列出材料、返回详情并提供资源文件访问。

调用场景：
    渲染层开发时通过 pytest 运行，确保最基本的 API 契约没有回退。
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from study_content_opt.webapp.main import create_webapp


def _write_sample_material(
    project_root: Path,
    *,
    include_dirty_math: bool = False,
    include_period_metadata: bool = False,
    include_faq_structured_payload: bool = False,
    include_quiz_interactive_block: bool = False,
    use_unknown_fragment_category: bool = False,
    include_fragment_provenance: bool = True,
    include_explanation_layer: bool = True,
    include_slide_image_asset: bool = True,
) -> None:
    """写入一份最小学习材料样例。

    作用：
        为测试生成一份包含单个 period、单个 section 和单个 slide 的最小合法材料。

    关键输入输出：
        输入为临时项目根目录；输出为写入到磁盘的样例文件和资源文件。

    调用场景：
        每个测试在构造临时 app 前调用。
    """

    artifacts_dir = project_root / "artifacts" / "sample_course"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = project_root / ".cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    image_path = cache_dir / "slide_0001.png"
    if include_slide_image_asset:
        image_path.write_bytes(b"fake-image")
    source_pdf = project_root / "courses" / "sample.pdf"
    source_pdf.parent.mkdir(parents=True, exist_ok=True)
    source_pdf.write_bytes(b"%PDF-1.4\n")
    fragment_content = "测试正文。"
    fragment_payload: dict[str, object] | None = None
    fragment_source_subtitle_ids: list[str] = []
    fragment_source_slide_ids: list[str] = []
    fragment_source_subtitles: list[dict[str, object]] = []
    fragment_source_slides: list[dict[str, object]] = []
    fragment_strategy_name = "statement"
    fragment_source_tag = "statement"
    fragment_content_type = "基础陈述"
    section_content = "### 基础陈述\n\n测试正文。"
    section_content_with_cite = "### 基础陈述\n\n测试正文。[cite:F0001]"
    slide_extracted_text = "Test slide text"
    slide_vlm_summary = "测试用 slide 摘要。"
    if include_dirty_math:
        fragment_content = (
            "页面给出 \x07u_r 和 \x07u_θ 的时间导数关系。\n\n"
            "```markdown\n"
            "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
            "```"
        )
        section_content = (
            "### 公式说明\n\n"
            "```markdown\n"
            "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
            "```\n\n"
            "解释文字。"
        )
        section_content_with_cite = (
            "### 公式说明\n\n"
            "```markdown\n"
            "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
            "```\n\n"
            "解释文字。[cite:F0001]"
        )
        slide_extracted_text = (
            "```markdown\n"
            "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
            "```"
        )
        slide_vlm_summary = (
            "页面给出 \x07u_r 和 \x07u_θ 的时间导数关系。\n\n"
            "```markdown\n"
            "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
            "```"
        )
    if include_faq_structured_payload:
        fragment_strategy_name = "faq"
        fragment_source_tag = "faq"
        fragment_content_type = "概念辨析问答"
        fragment_content = (
            "### 问题\n\n什么是自由度？\n\n"
            "### 回答\n\n自由度表示描述系统状态所需的独立变量个数。"
        )
        fragment_payload = {
            "kind": "faq",
            "question": "什么是自由度？",
            "answer": "自由度表示描述系统状态所需的独立变量个数。",
        }
        section_content = "### 自由度说明\n\n阅读这里的解释。"
        section_content_with_cite = "### 自由度说明\n\n阅读这里的解释。[cite:F0001]"
    if use_unknown_fragment_category:
        fragment_strategy_name = "custom_strategy"
        fragment_source_tag = "custom_strategy"
        fragment_content_type = "自定义策略内容"
    if include_fragment_provenance:
        fragment_source_subtitle_ids = ["sub_0001"]
        fragment_source_slide_ids = ["slide_0001"]
        fragment_source_subtitles = [
            {
                "subtitle_id": "sub_0001",
                "start_ts": 0.0,
                "end_ts": 12.0,
                "text": "老师先定义自由度。",
                "explanation": (
                    "```markdown\n"
                    "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
                    "```"
                    if include_dirty_math
                    else None
                ),
            }
        ]
        fragment_source_slides = [
            {
                "slide_id": "slide_0001",
                "page_index": 1,
                "vlm_summary": (
                    "页面给出 \x07u_r 的变化关系。\n\n"
                    "```markdown\n"
                    "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
                    "```"
                    if include_dirty_math
                    else "本页在定义自由度。"
                ),
                "extracted_text": (
                    "```markdown\n"
                    "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
                    "```"
                    if include_dirty_math
                    else "自由度定义"
                ),
                "formula_notes": (
                    [
                        "```markdown\n"
                        "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
                        "```"
                    ]
                    if include_dirty_math
                    else []
                ),
            }
        ]
    fragments = [
        {
            "cite_id": "F0001",
            "strategy_name": fragment_strategy_name,
            "period_id": "period_001",
            "content_type": fragment_content_type,
            "source_tag": fragment_source_tag,
            "content": fragment_content,
            "structured_payload": fragment_payload,
            "source_subtitle_ids": fragment_source_subtitle_ids,
            "source_slide_ids": fragment_source_slide_ids,
            "source_subtitles": fragment_source_subtitles,
            "source_slides": fragment_source_slides,
        }
    ]
    if include_quiz_interactive_block:
        fragments.append(
            {
                "cite_id": "F0002",
                "strategy_name": "quiz",
                "period_id": "period_001",
                "content_type": "快速理解检查",
                "source_tag": "quiz",
                "content": (
                    "### 检查自由度理解\n\n"
                    "1. 自由度主要描述什么？\n"
                    "   - A. 独立变量个数\n"
                    "   - B. 样本总数"
                ),
                "structured_payload": {
                    "kind": "quiz",
                    "title": "检查自由度理解",
                    "purpose": "确认学生能区分自由度和样本数量。",
                    "questions": [
                        {
                            "question_id": "q1",
                            "question_type": "single_choice",
                            "prompt": "自由度主要描述什么？",
                            "options": [
                                {"option_id": "A", "text": "独立变量个数"},
                                {"option_id": "B", "text": "样本总数"},
                            ],
                            "correct_option_id": "A",
                            "hint": "关注“独立”这个关键词。",
                            "explanation": "自由度描述系统状态所需的独立变量个数。",
                        }
                    ],
                },
                "composition_mode": "preserve_as_interactive_block",
                "source_subtitle_ids": ["sub_0001"],
                "source_slide_ids": ["slide_0001"],
                "source_subtitles": fragment_source_subtitles,
                "source_slides": fragment_source_slides,
            }
        )
    material_payload = {
        "material_id": "material_test",
        "title": "Viewer Sample Material",
        "content_core": {
            "periods": [
                {
                    "period_id": "period_001",
                    "start_ts": 0.0,
                    "end_ts": 120.0,
                    "title": "示例 Period",
                    "teaching_goal": "验证 viewer 渲染层的基础数据流。",
                    "topic_tags": ["viewer", "test"],
                    "boundary_reason": "测试数据。",
                    "confidence": 0.9,
                    "subtitle_ids": ["sub_0001"],
                    "slide_units": [
                        {
                            "slide_id": "slide_0001",
                            "page_index": 1,
                            "start_ts_optional": 0.0,
                            "end_ts_optional": 60.0,
                            "source_path": "courses/sample.pdf",
                            "image_path": (
                                ".cache/slide_0001.png" if include_slide_image_asset else None
                            ),
                            "extracted_text": slide_extracted_text,
                            "vlm_summary": slide_vlm_summary,
                            "visual_entities": ["entity_a"],
                            "formula_notes": ["E=mc^2"],
                            "slide_type": "summary",
                            "visual_content_type": "text_only",
                            "confidence": 0.8,
                            "alignment_score": 1.0,
                            "alignment_evidence": "test",
                        }
                    ],
                }
            ],
            "chunks": [],
        },
        "strategy_plan": {
            "period_strategy_map": {
                "period_001": [fragment_strategy_name],
            },
            "global_strategy_names": [],
        },
        "fragments": fragments,
        "sections": [
            {
                "section_id": "section_period_001_001",
                "placement": "within_period",
                "period_id": "period_001",
                "order": 1,
                "content": section_content,
                "content_with_cite": section_content_with_cite,
                "fused": False,
                "source_strategy": fragment_strategy_name,
                "source_tag": fragment_source_tag,
                "content_type": fragment_content_type,
                "citation_spans": [{"start": 13, "end": 18, "cite_ids": ["F0001"]}],
                "source_fragment_ids": ["F0001"],
                "source_strategies": [fragment_strategy_name],
                "source_tags": [fragment_source_tag],
            }
        ],
        "source_coverage": {
            "subtitle_count": 1,
            "period_count": 1,
            "chunk_count": 0,
            "slide_count": 1,
        },
        "generation_metadata": {
            "mode": "test",
            "fragment_count": 1,
            "section_count": 1,
        },
    }
    if include_explanation_layer:
        material_payload["raw_material_explanation_layer"] = {
            "periods": [
                {
                    "period_id": "period_001",
                    "subtitle_explanations": [
                        {
                            "subtitle_id": "sub_0001",
                            "start_ts": 0.0,
                            "end_ts": 12.0,
                            "raw_text": "老师先定义自由度。",
                            "explanation": (
                                "```markdown\n"
                                "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n"
                                "```"
                                if include_dirty_math
                                else "这里是在给“自由度”一个学生可理解的入口解释。"
                            ),
                            "omission_reason": None,
                        }
                    ],
                    "companion_content": "### 原始资料解释\n\n这是独立 companion 视图。",
                }
            ]
        }
    if include_period_metadata:
        material_payload["period_metadata"] = [
            {
                "period_id": "period_001",
                "actual_duration_seconds": 120.0,
                "output_text_unit_count": 12,
                "estimated_duration_seconds": 6.0,
                "text_count_method": "plain_text_mixed_units_v1",
                "duration_estimation_method": "fixed_rate_plain_text_mixed_units_v1",
            }
        ]
    (artifacts_dir / "learning_material.json").write_text(
        json.dumps(material_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def test_list_materials_returns_available_items(tmp_path: Path) -> None:
    """验证材料列表接口会返回临时产物目录中的样例材料。"""

    _write_sample_material(tmp_path)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials")

    assert response.status_code == 200
    payload = response.json()
    assert payload == [
        {
            "key": "sample_course",
            "title": "Viewer Sample Material",
            "path_label": "artifacts/sample_course",
            "period_count": 1,
            "section_count": 1,
        }
    ]


def test_get_viewer_material_builds_viewer_friendly_dto(tmp_path: Path) -> None:
    """验证材料详情接口会返回按阅读视图组织好的 DTO。"""

    _write_sample_material(tmp_path)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    payload = response.json()
    assert payload["material_key"] == "sample_course"
    assert payload["periods"][0]["period_id"] == "period_001"
    assert payload["periods"][0]["slides"][0]["slide_id"] == "slide_0001"
    assert payload["periods"][0]["slides"][0]["slide_instance_id"].startswith(
        "period_001:slide_0001"
    )
    assert payload["periods"][0]["sections"][0]["renderer_type"] == "markdown_default"
    assert payload["periods"][0]["sections"][0]["default_collapsed"] is False
    assert payload["periods"][0]["sections"][0]["content_with_cite"].endswith("[cite:F0001]")
    assert payload["periods"][0]["sections"][0]["source_fragment_ids"] == ["F0001"]
    assert payload["periods"][0]["sections"][0]["source_tags"] == ["statement"]
    assert (
        payload["periods"][0]["companion_block"]["content"]
        == "### 原始资料解释\n\n这是独立 companion 视图。"
    )
    assert payload["periods"][0]["sections"][0]["citation_sources"][0]["cite_id"] == "F0001"
    assert (
        payload["periods"][0]["sections"][0]["citation_sources"][0]["strategy_name"] == "statement"
    )
    assert payload["periods"][0]["sections"][0]["citation_sources"][0]["category_label"] == "陈述"
    assert payload["periods"][0]["sections"][0]["citation_sources"][0]["full_text"] == "测试正文。"
    assert payload["periods"][0]["sections"][0]["citation_sources"][0]["source_subtitles"][0][
        "explanation"
    ] == "这里是在给“自由度”一个学生可理解的入口解释。"
    assert payload["periods"][0]["interactive_blocks"] == []


def test_get_viewer_material_includes_period_metadata_metrics(tmp_path: Path) -> None:
    """材料详情接口应把 period metadata/metrics 一并返回给 viewer。"""

    _write_sample_material(tmp_path, include_period_metadata=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    payload = response.json()
    assert payload["periods"][0]["metadata"] == {
        "period_id": "period_001",
        "actual_duration_seconds": 120.0,
        "output_text_unit_count": 12,
        "estimated_duration_seconds": 6.0,
        "text_count_method": "plain_text_mixed_units_v1",
        "duration_estimation_method": "fixed_rate_plain_text_mixed_units_v1",
    }


def test_get_viewer_material_includes_structured_faq_citation_source(tmp_path: Path) -> None:
    """材料详情接口应把 FAQ cite source 的结构化载荷一并透传给前端。"""

    _write_sample_material(tmp_path, include_faq_structured_payload=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    citation_source = response.json()["periods"][0]["sections"][0]["citation_sources"][0]
    assert citation_source["strategy_name"] == "faq"
    assert citation_source["source_tag"] == "faq"
    assert citation_source["category_label"] == "问答"
    assert citation_source["structured_payload"] == {
        "kind": "faq",
        "question": "什么是自由度？",
        "answer": "自由度表示描述系统状态所需的独立变量个数。",
    }


def test_get_viewer_material_includes_quiz_interactive_block(tmp_path: Path) -> None:
    """材料详情接口应把 quiz fragment 映射为 period 内交互块。"""

    _write_sample_material(tmp_path, include_quiz_interactive_block=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    period = response.json()["periods"][0]
    assert len(period["sections"]) == 1
    assert len(period["interactive_blocks"]) == 1
    block = period["interactive_blocks"][0]
    assert block["kind"] == "quiz"
    assert block["cite_id"] == "F0002"
    assert block["title"] == "检查自由度理解"
    assert block["structured_payload"]["questions"][0]["correct_option_id"] == "A"
    assert block["citation_source"]["cite_id"] == "F0002"
    assert block["citation_source"]["category_label"] == "练习"
    assert block["citation_source"]["source_subtitle_ids"] == ["sub_0001"]


def test_get_viewer_material_omits_category_label_for_unknown_strategy(
    tmp_path: Path,
) -> None:
    """材料详情接口遇到未知策略时不应编造 cite 短类别。"""

    _write_sample_material(tmp_path, use_unknown_fragment_category=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    citation_source = response.json()["periods"][0]["sections"][0]["citation_sources"][0]
    assert citation_source["cite_id"] == "F0001"
    assert citation_source["strategy_name"] == "custom_strategy"
    assert citation_source["source_tag"] == "custom_strategy"
    assert citation_source["category_label"] is None
    assert citation_source["full_text"] == "测试正文。"


def test_get_viewer_material_includes_fragment_provenance_details(tmp_path: Path) -> None:
    """材料详情接口应把 fragment 对应的字幕与 PPT provenance 明细透传给前端。"""

    _write_sample_material(tmp_path, include_fragment_provenance=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    citation_source = response.json()["periods"][0]["sections"][0]["citation_sources"][0]
    assert citation_source["source_subtitle_ids"] == ["sub_0001"]
    assert citation_source["source_slide_ids"] == ["slide_0001"]
    assert citation_source["source_subtitles"] == [
        {
            "subtitle_id": "sub_0001",
            "start_ts": 0.0,
            "end_ts": 12.0,
            "text": "老师先定义自由度。",
            "explanation": "这里是在给“自由度”一个学生可理解的入口解释。",
            "omission_reason": None,
        }
    ]
    assert citation_source["source_slides"] == [
        {
            "slide_id": "slide_0001",
            "page_index": 1,
            "image_url": "/api/assets?path=.cache/slide_0001.png",
            "vlm_summary": "本页在定义自由度。",
            "extracted_text": "自由度定义",
            "visual_entities": [],
            "formula_notes": [],
        }
    ]


def test_get_viewer_material_sanitizes_historical_math_markup(tmp_path: Path) -> None:
    """材料详情接口应兼容历史产物中的控制字符和公式 code fence。"""

    _write_sample_material(tmp_path, include_dirty_math=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    payload = response.json()
    section = payload["periods"][0]["sections"][0]
    citation_source = section["citation_sources"][0]
    assert "\u0007" not in section["content_with_cite"]
    assert "```markdown" not in section["content_with_cite"]
    assert "\\[\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n\\]" in section[
        "content_with_cite"
    ]
    assert "\u0007" not in citation_source["full_text"]
    assert "```markdown" not in citation_source["full_text"]
    assert "```markdown" not in citation_source["source_subtitles"][0]["explanation"]
    assert "\\[\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n\\]" in citation_source[
        "source_subtitles"
    ][0]["explanation"]
    assert "\u0007" not in citation_source["source_slides"][0]["vlm_summary"]
    assert "```markdown" not in citation_source["source_slides"][0]["vlm_summary"]
    assert "```markdown" not in citation_source["source_slides"][0]["extracted_text"]
    assert "```markdown" not in citation_source["source_slides"][0]["formula_notes"][0]
    assert "\\[\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n\\]" in citation_source[
        "source_slides"
    ][0]["formula_notes"][0]


def test_get_viewer_material_sanitizes_slide_text_for_formula_rendering(tmp_path: Path) -> None:
    """材料详情接口应在 slide DTO 输出前清洗摘要与提取文本。"""

    _write_sample_material(tmp_path, include_dirty_math=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    payload = response.json()
    slide = payload["periods"][0]["slides"][0]
    assert "\u0007" not in slide["vlm_summary"]
    assert "```markdown" not in slide["vlm_summary"]
    assert "\\[\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n\\]" in slide[
        "vlm_summary"
    ]
    assert "```markdown" not in slide["extracted_text"]
    assert "\\[\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n\\]" in slide[
        "extracted_text"
    ]


def test_get_viewer_material_keeps_text_only_cite_slide_when_image_is_missing(
    tmp_path: Path,
) -> None:
    """材料详情接口应在 cite slide 缺图时保留 text-only 回退，而不是隐藏整条来源。"""

    _write_sample_material(tmp_path, include_slide_image_asset=False)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    citation_source = response.json()["periods"][0]["sections"][0]["citation_sources"][0]
    assert citation_source["source_slides"] == [
        {
            "slide_id": "slide_0001",
            "page_index": 1,
            "image_url": None,
            "vlm_summary": "本页在定义自由度。",
            "extracted_text": "自由度定义",
            "visual_entities": [],
            "formula_notes": [],
        }
    ]


def test_get_asset_serves_project_file(tmp_path: Path) -> None:
    """验证资源接口会返回仓库内的相对路径文件。"""

    _write_sample_material(tmp_path)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/assets", params={"path": ".cache/slide_0001.png"})

    assert response.status_code == 200
    assert response.content == b"fake-image"
