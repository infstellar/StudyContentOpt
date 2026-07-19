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

from study_content_opt.config import AppSettings
from study_content_opt.material_editing import (
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRequest,
    LinePatchTarget,
    MaterialLinePatchService,
)
from study_content_opt.system_a.graphs.assembly.models import LearningMaterial
from study_content_opt.system_b.models import (
    DrawingExplanationPayload,
    LearnerProfile,
    QuestionAnalysis,
    SystemBMaterialEnrichmentOverlay,
)
from study_content_opt.system_b.material_enrichment import compute_base_material_fingerprint
from study_content_opt.system_b.service import LearnerProfileService
from study_content_opt.system_b.storage import SystemBFileStorage
from study_content_opt.webapp.main import create_webapp


def _write_sample_material(
    project_root: Path,
    *,
    include_course_scope: bool = True,
    include_dirty_math: bool = False,
    include_period_metadata: bool = False,
    include_period_summary: bool = False,
    include_faq_structured_payload: bool = False,
    include_quiz_interactive_block: bool = False,
    use_unknown_fragment_category: bool = False,
    include_fragment_provenance: bool = True,
    include_explanation_layer: bool = True,
    include_course_overview: bool = True,
    include_slide_image_asset: bool = True,
    include_section_plan_and_adaptive_blocks: bool = False,
    include_section_source_range: bool = False,
    include_administrative_chunk: bool = False,
    include_line_patch: bool = False,
) -> None:
    """写入一份最小学习材料样例。

    作用：
        为测试生成一份包含单个 period、单个 section 和单个 slide 的最小合法材料。

    关键输入输出：
        输入为临时项目根目录；输出为写入到磁盘的样例文件和资源文件。

    调用场景：
        每个测试在构造临时 app 前调用。
    """

    artifacts_dir = project_root / "artifacts" / "sample" / "sample_course"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = project_root / ".cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    image_path = cache_dir / "slide_0001.png"
    if include_slide_image_asset:
        image_path.write_bytes(b"fake-image")
    source_pdf = project_root / "courses" / "sample.pdf"
    source_pdf.parent.mkdir(parents=True, exist_ok=True)
    registry_path = project_root / "courses" / "course_registry.json"
    registry_path.write_text(
        json.dumps(
            {
                "categories": {
                    "sample": {
                        "name": "测试样例",
                        "system_b_path": "sample",
                        "materials": [
                            {
                                "material_key": "sample_course",
                                "artifact_path": "sample/sample_course",
                            }
                        ],
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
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
    chunks: list[dict[str, object]] = []
    if include_administrative_chunk:
        chunks.append(
            {
                "chunk_id": "chunk_admin_001",
                "period_id": "period_001",
                "start_ts": 24.0,
                "end_ts": 36.0,
                "chunk_type": "administrative",
                "micro_topic": "行政安排",
                "speaker_intent": "提醒下节课的材料准备。",
                "summary": "下节课请带上作业。",
                "subtitle_ids": ["sub_admin_001"],
                "depends_on": [],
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
                    "period_summary": (
                        "这一段先介绍 viewer 需要消费的最小 period 数据，"
                        "再说明为什么这些字段足以支撑页面渲染。"
                        if include_period_summary
                        else ""
                    ),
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
            "chunks": chunks,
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
                "planned_section_id": (
                    "section_period_001_001"
                    if include_section_plan_and_adaptive_blocks
                    else None
                ),
                "section_role": "exposition" if include_section_plan_and_adaptive_blocks else None,
                "learning_goal": (
                    "理解 viewer 的基础数据流。"
                    if include_section_plan_and_adaptive_blocks
                    else None
                ),
                "citation_spans": [{"start": 13, "end": 18, "cite_ids": ["F0001"]}],
                "source_fragment_ids": ["F0001"],
                "source_subtitle_ids": ["sub_0001"] if include_section_source_range else [],
                "source_slide_ids": ["slide_0001"] if include_section_source_range else [],
                "source_contribution_ids": (
                    ["C0001"] if include_section_plan_and_adaptive_blocks else []
                ),
                "source_strategies": [fragment_strategy_name],
                "source_tags": [fragment_source_tag],
            }
        ],
        "source_coverage": {
            "subtitle_count": 1,
            "period_count": 1,
            "chunk_count": 1 if include_administrative_chunk else 0,
            "slide_count": 1,
        },
        "generation_metadata": {
            "mode": "test",
            "fragment_count": 1,
            "section_count": 1,
        },
    }
    if include_course_scope:
        material_payload["course_scope"] = {
            "course_category": "sample",
            "course_category_name": "测试样例",
            "profile_scope_id": "course_category:sample",
        }
    if include_line_patch:
        base_material = LearningMaterial.model_validate(material_payload)
        batch = MaterialLinePatchService().build_patch_batch(
            material=base_material,
            batch_id="viewer_ppt_batch_0001",
            batch_sequence=1,
            requests=[
                LinePatchRequest(
                    op="insert_after",
                    target=LinePatchTarget(
                        period_id="period_001",
                        section_id="section_period_001_001",
                        start_line=3,
                        end_line=3,
                    ),
                    match=LinePatchMatch(text="测试正文。"),
                    payload=LinePatchPayload(
                        kind="markdown",
                        content=(
                            "![PPT 第 1 页](https://viewer.example.com/s1.png)\n\n"
                            "*正文内 PPT 图示。*"
                        ),
                        slide_id="slide_0001",
                    ),
                )
            ],
        )
        material_payload["line_patches"] = [
            patch.model_dump(mode="json")
            for patch in batch.patches
        ]
    if include_course_overview:
        material_payload["course_overview"] = {
            "content": (
                "学习目标：理解自由度。\n"
                "整体路线图：先看定义，再看例子。\n"
                "核心概念：自由度。\n"
                "重点难点：区分自由度和样本数量。\n"
                "前置知识：基础统计。"
            ),
            "source_period_ids": ["period_001"],
            "generated_at": "2026-01-01T00:00:00+00:00",
        }
    if include_explanation_layer:
        subtitle_explanations = [
            {
                "subtitle_id": "sub_0001",
                "start_ts": 0.0,
                "end_ts": 12.0,
                "raw_text": "老师先定义自由度。",
                "explanation": (
                    "```markdown\n"
                    "\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\theta\n"
                    "```"
                    if include_dirty_math
                    else "这里是在给“自由度”一个学生可理解的入口解释。"
                ),
                "omission_reason": None,
            }
        ]
        if include_administrative_chunk:
            subtitle_explanations.append(
                {
                    "subtitle_id": "sub_admin_001",
                    "start_ts": 24.0,
                    "end_ts": 36.0,
                    "raw_text": "下节课请带上作业。",
                    "explanation": "这是课程事务提醒。",
                    "omission_reason": None,
                }
            )
        material_payload["raw_material_explanation_layer"] = {
            "periods": [
                {
                    "period_id": "period_001",
                    "subtitle_explanations": subtitle_explanations,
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
    if include_section_plan_and_adaptive_blocks:
        material_payload["period_section_plans"] = [
            {
                "period_id": "period_001",
                "sections": [
                    {
                        "section_id": "section_period_001_001",
                        "period_id": "period_001",
                        "order": 1,
                        "title": "基础陈述锚点",
                        "learning_goal": "理解 viewer 的基础数据流。",
                        "section_role": "exposition",
                        "topic_label": "viewer 数据流",
                        "facets": ["quality_check"],
                        "source_subtitle_ids": ["sub_0001"],
                        "source_slide_ids": ["slide_0001"],
                        "boundary_rationale": "该 section 承载 period 的主体说明。",
                    }
                ],
            }
        ]
        material_payload["adaptive_period_blocks"] = [
            {
                "block_id": "adaptive_period_001_001",
                "period_id": "period_001",
                "placement": "inside_section",
                "purpose": "补充一个 section 内理解检查。",
                "content": "这是 section 内补充说明。",
                "anchor_section_id": "section_period_001_001",
                "interaction_type": "rhetorical_check",
                "source_subtitle_ids": ["sub_0001"],
                "source_slide_ids": ["slide_0001"],
            },
            {
                "block_id": "adaptive_period_001_002",
                "period_id": "period_001",
                "placement": "derived_section",
                "purpose": "形成一个派生学习目标。",
                "content": "这是派生 section。",
                "is_derived": True,
                "base_section_ids": ["section_period_001_001"],
                "insertion_after_section_id": "section_period_001_001",
            },
        ]
    (artifacts_dir / "learning_material.json").write_text(
        json.dumps(material_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _copy_sample_artifact(
    project_root: Path,
    *,
    artifact_path: str,
    title: str,
) -> None:
    """复制样例学习材料到指定 artifact 目录，并替换标题。

    作用：
        让材料列表测试能快速构造多个已注册材料，而不用重复维护完整
        `learning_material.json` 结构。

    关键输入输出：
        输入为项目根目录、artifact 相对路径和标题；输出为写入磁盘的材料文件。

    调用场景：
        `/api/materials` 分组排序测试需要构造多课程、多课次材料时调用。
    """

    source_path = project_root / "artifacts" / "sample" / "sample_course" / "learning_material.json"
    payload = json.loads(source_path.read_text(encoding="utf-8"))
    payload["title"] = title
    target_dir = project_root / "artifacts" / artifact_path
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "learning_material.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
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
            "path_label": "artifacts/sample/sample_course",
            "period_count": 1,
            "section_count": 1,
            "course_id": "sample",
            "course_name": "测试样例",
            "lesson_id": None,
            "lesson_order": None,
        }
    ]


def test_list_materials_reloads_course_registry_after_file_changes(tmp_path: Path) -> None:
    """验证后端运行中修改课程注册表后，材料列表请求会自动重载注册表。"""

    _write_sample_material(tmp_path)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    first_response = client.get("/api/materials")

    assert first_response.status_code == 200
    assert [item["key"] for item in first_response.json()] == ["sample_course"]

    registry_path = tmp_path / "courses" / "course_registry.json"
    registry_payload = json.loads(registry_path.read_text(encoding="utf-8"))
    registry_payload["categories"]["sample"]["materials"].append(
        {
            "material_key": "sample_course_next",
            "artifact_path": "sample/sample_course_next",
        }
    )
    registry_path.write_text(
        json.dumps(registry_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    next_artifacts_dir = tmp_path / "artifacts" / "sample" / "sample_course_next"
    next_artifacts_dir.mkdir(parents=True)
    next_material = json.loads(
        (tmp_path / "artifacts" / "sample" / "sample_course" / "learning_material.json").read_text(
            encoding="utf-8"
        )
    )
    next_material["title"] = "Viewer Sample Material Next"
    (next_artifacts_dir / "learning_material.json").write_text(
        json.dumps(next_material, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    second_response = client.get("/api/materials")

    assert second_response.status_code == 200
    assert [item["key"] for item in second_response.json()] == [
        "sample_course",
        "sample_course_next",
    ]


def test_list_materials_returns_course_metadata_and_lesson_order(
    tmp_path: Path,
) -> None:
    """材料列表接口应返回课程分组元数据，并按课次 order 稳定排序。"""

    _write_sample_material(tmp_path)
    artifact_titles = {
        "71998/courses_71998_10": "旧序号第 10 讲",
        "71998/courses_71998_2": "旧序号第 2 讲",
        "71998/courses_71998_524638": "稳定 sub_id 课次",
        "debug/zeta": "调试样例 Z",
        "debug/alpha": "调试样例 A",
    }
    for artifact_path, title in artifact_titles.items():
        _copy_sample_artifact(tmp_path, artifact_path=artifact_path, title=title)
    registry_path = tmp_path / "courses" / "course_registry.json"
    registry_path.write_text(
        json.dumps(
            {
                "categories": {
                    "71998": {
                        "name": "信号与系统",
                        "system_b_path": "71998",
                        "materials": [
                            {
                                "material_key": "courses_71998_10",
                                "artifact_path": "71998/courses_71998_10",
                            },
                            {
                                "material_key": "courses_71998_2",
                                "artifact_path": "71998/courses_71998_2",
                            },
                            {
                                "material_key": "courses_71998_524638",
                                "artifact_path": "71998/courses_71998_524638",
                            },
                        ],
                    },
                    "debug-sample": {
                        "name": "调试样例",
                        "system_b_path": "debug-sample",
                        "materials": [
                            {
                                "material_key": "zeta_material",
                                "artifact_path": "debug/zeta",
                            },
                            {
                                "material_key": "alpha_material",
                                "artifact_path": "debug/alpha",
                            },
                        ],
                    },
                }
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "courses" / "71998" / ".course_materials_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "course_id": "71998",
                "lessons": [
                    {
                        "order": 14,
                        "sub_id": "524638",
                        "title": "稳定 sub_id 课次",
                        "video_name": "video",
                        "files": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials")

    assert response.status_code == 200
    payload = response.json()
    assert [item["key"] for item in payload] == [
        "courses_71998_2",
        "courses_71998_10",
        "courses_71998_524638",
        "zeta_material",
        "alpha_material",
    ]
    assert [
        (
            item["key"],
            item["course_id"],
            item["course_name"],
            item["lesson_id"],
            item["lesson_order"],
        )
        for item in payload
    ] == [
        ("courses_71998_2", "71998", "信号与系统", "2", 2),
        ("courses_71998_10", "71998", "信号与系统", "10", 10),
        ("courses_71998_524638", "71998", "信号与系统", "524638", 14),
        ("zeta_material", "debug-sample", "调试样例", None, None),
        ("alpha_material", "debug-sample", "调试样例", None, None),
    ]


def test_get_viewer_material_builds_viewer_friendly_dto(tmp_path: Path) -> None:
    """验证材料详情接口会返回按阅读视图组织好的 DTO。"""

    _write_sample_material(tmp_path)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    payload = response.json()
    assert payload["material_key"] == "sample_course"
    assert payload["course_scope"] == {
        "course_category": "sample",
        "course_category_name": "测试样例",
        "profile_scope_id": "course_category:sample",
    }
    assert payload["capabilities"]["question"] is True
    assert payload["capabilities"]["manual_strategy_invocation"] is True
    assert payload["capabilities"]["available_manual_strategies"] == ["drawing_explanation"]
    assert payload["course_overview"]["content"].startswith("学习目标")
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


def test_get_viewer_material_applies_line_patches_to_section_content(
    tmp_path: Path,
) -> None:
    """viewer section 正文应返回 line patch 投影后的 Markdown。"""

    _write_sample_material(tmp_path, include_line_patch=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    section = response.json()["periods"][0]["sections"][0]
    assert "![PPT 第 1 页](https://viewer.example.com/s1.png)" in section["content"]
    assert "*正文内 PPT 图示。*" in section["content"]
    assert "![PPT 第 1 页](https://viewer.example.com/s1.png)" in section["content_with_cite"]
    assert "测试正文。[cite:F0001]" in section["content_with_cite"]


def test_get_viewer_material_applies_system_b_overlay_patches(
    tmp_path: Path,
) -> None:
    """viewer 应通过统一 effective loader 叠加 System B overlay patches。"""

    _write_sample_material(tmp_path, include_line_patch=True)
    material_path = tmp_path / "artifacts" / "sample" / "sample_course" / "learning_material.json"
    base_material = LearningMaterial.model_validate_json(material_path.read_text(encoding="utf-8"))
    overlay_batch = MaterialLinePatchService().build_patch_batch(
        material=base_material,
        batch_id="sysb_concept_image_batch_0001",
        batch_sequence=2,
        requests=[
            LinePatchRequest(
                op="insert_after",
                target=LinePatchTarget(
                    period_id="period_001",
                    section_id="section_period_001_001",
                    start_line=3,
                    end_line=3,
                ),
                match=LinePatchMatch(text="测试正文。"),
                payload=LinePatchPayload(
                    kind="markdown",
                    content=(
                        "![概念图](/api/assets?path=artifacts/system_b/sample/sample_course/"
                        "generated_images/concept.png)\n\n"
                        "*自动解释图。*"
                    ),
                    metadata={"source": "system_b_concept_image"},
                ),
            )
        ],
    )
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/sample_course",
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id=base_material.material_id,
            base_material_fingerprint=compute_base_material_fingerprint(base_material),
            line_patches=list(overlay_batch.patches),
        )
    )
    before_payload = json.loads(material_path.read_text(encoding="utf-8"))
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    section = response.json()["periods"][0]["sections"][0]
    assert "![PPT 第 1 页](https://viewer.example.com/s1.png)" in section["content"]
    assert "![概念图](/api/assets?path=artifacts/system_b/sample/sample_course/" in section[
        "content"
    ]
    assert "![概念图](/api/assets?path=artifacts/system_b/sample/sample_course/" in section[
        "content_with_cite"
    ]
    assert json.loads(material_path.read_text(encoding="utf-8")) == before_payload


def test_get_viewer_material_uses_unified_patch_logic_for_content_with_cite(
    tmp_path: Path,
) -> None:
    """content_with_cite 应复用统一 patch 服务的包含匹配语义。"""

    _write_sample_material(tmp_path)
    material_path = tmp_path / "artifacts" / "sample" / "sample_course" / "learning_material.json"
    raw_payload = json.loads(material_path.read_text(encoding="utf-8"))
    raw_payload["sections"][0]["content"] = "开头。\n锚点句。后续解释。"
    raw_payload["sections"][0]["content_with_cite"] = "开头。\n锚点句。后续解释。[cite:F0001]"
    material_path.write_text(json.dumps(raw_payload, ensure_ascii=False), encoding="utf-8")
    base_material = LearningMaterial.model_validate(raw_payload)
    overlay_batch = MaterialLinePatchService().build_patch_batch(
        material=base_material,
        batch_id="sysb_concept_image_batch_0001",
        batch_sequence=1,
        requests=[
            LinePatchRequest(
                op="insert_after",
                target=LinePatchTarget(
                    period_id="period_001",
                    section_id="section_period_001_001",
                    start_line=2,
                    end_line=2,
                ),
                match=LinePatchMatch(text="锚点句。"),
                payload=LinePatchPayload(
                    kind="markdown",
                    content=(
                        "![概念图](/api/assets?path=artifacts/system_b/sample/sample_course/"
                        "generated_images/concept.png)\n\n"
                        "*自动解释图。*"
                    ),
                    metadata={"source": "system_b_concept_image"},
                ),
            )
        ],
    )
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/sample_course",
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id=base_material.material_id,
            base_material_fingerprint=compute_base_material_fingerprint(base_material),
            line_patches=list(overlay_batch.patches),
        )
    )
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    section = response.json()["periods"][0]["sections"][0]
    assert "![概念图](/api/assets?path=artifacts/system_b/sample/sample_course/" in section[
        "content"
    ]
    assert "![概念图](/api/assets?path=artifacts/system_b/sample/sample_course/" in section[
        "content_with_cite"
    ]
    assert "锚点句。后续解释。[cite:F0001]" in section["content_with_cite"]


def test_get_viewer_material_ignores_stale_system_b_overlay(
    tmp_path: Path,
) -> None:
    """viewer 发现 stale overlay 时应回退到 stable projection。"""

    _write_sample_material(tmp_path)
    material_path = tmp_path / "artifacts" / "sample" / "sample_course" / "learning_material.json"
    base_material = LearningMaterial.model_validate_json(material_path.read_text(encoding="utf-8"))
    overlay_batch = MaterialLinePatchService().build_patch_batch(
        material=base_material,
        batch_id="sysb_concept_image_batch_0001",
        batch_sequence=1,
        requests=[
            LinePatchRequest(
                op="insert_after",
                target=LinePatchTarget(
                    period_id="period_001",
                    section_id="section_period_001_001",
                    start_line=3,
                    end_line=3,
                ),
                match=LinePatchMatch(text="测试正文。"),
                payload=LinePatchPayload(kind="markdown", content="stale concept image"),
            )
        ],
    )
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/sample_course",
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id=base_material.material_id,
            base_material_fingerprint="stale_fingerprint",
            line_patches=list(overlay_batch.patches),
        )
    )
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    section = response.json()["periods"][0]["sections"][0]
    assert "stale concept image" not in section["content"]
    assert section["content"].strip().endswith("测试正文。")


def test_get_viewer_material_rejects_registered_material_without_course_scope(
    tmp_path: Path,
) -> None:
    """已登记材料缺少 course_scope 时应要求迁移。"""

    _write_sample_material(tmp_path, include_course_scope=False)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 400
    assert "course_scope" in response.json()["detail"]


def test_get_viewer_material_allows_historical_material_without_course_overview(
    tmp_path: Path,
) -> None:
    """历史材料缺少课程梗概时 viewer 仍应可读取。"""

    _write_sample_material(tmp_path, include_course_overview=False)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    assert response.json()["course_overview"] is None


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


def test_get_viewer_material_includes_period_summary(tmp_path: Path) -> None:
    """材料详情接口应把当前 period 摘要一并返回给 viewer。"""

    _write_sample_material(tmp_path, include_period_summary=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    assert response.json()["periods"][0]["period_summary"].startswith("这一段先介绍 viewer")


def test_get_viewer_material_includes_section_plan_and_adaptive_blocks(
    tmp_path: Path,
) -> None:
    """viewer DTO 应透传新 section plan 元数据和 adaptive blocks。"""

    _write_sample_material(tmp_path, include_section_plan_and_adaptive_blocks=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    period = response.json()["periods"][0]
    assert period["section_plan"]["sections"][0]["section_role"] == "exposition"
    assert period["sections"][0]["planned_section_id"] == "section_period_001_001"
    assert len(period["adaptive_blocks"]) == 2
    assert period["adaptive_blocks"][0]["placement"] == "inside_section"
    assert period["adaptive_blocks"][0]["interaction_type"] == "rhetorical_check"
    assert period["adaptive_blocks"][1]["placement"] == "derived_section"
    assert period["adaptive_blocks"][1]["is_derived"] is True


def test_get_viewer_material_allows_historical_material_without_period_summary(
    tmp_path: Path,
) -> None:
    """历史产物缺少 period 摘要时 viewer 应返回兼容空值。"""

    _write_sample_material(tmp_path, include_period_summary=False)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    assert response.json()["periods"][0]["period_summary"] == ""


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


def test_get_viewer_material_includes_section_source_subtitles(tmp_path: Path) -> None:
    """viewer DTO 应按 section 来源范围返回字幕解释。"""

    _write_sample_material(tmp_path, include_section_source_range=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    section = response.json()["periods"][0]["sections"][0]
    assert section["source_subtitle_ids"] == ["sub_0001"]
    assert section["source_slide_ids"] == ["slide_0001"]
    assert section["section_subtitles"] == [
        {
            "subtitle_id": "sub_0001",
            "start_ts": 0.0,
            "end_ts": 12.0,
            "text": "老师先定义自由度。",
            "explanation": "这里是在给“自由度”一个学生可理解的入口解释。",
            "omission_reason": None,
        }
    ]


def test_get_viewer_material_includes_administrative_auxiliary_sidebar(
    tmp_path: Path,
) -> None:
    """viewer DTO 应把行政字幕整理进独立的附加内容入口。"""

    _write_sample_material(tmp_path, include_administrative_chunk=True)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    auxiliary_sidebar = response.json()["auxiliary_sidebar"]
    assert auxiliary_sidebar["label"] == "附加内容"
    assert auxiliary_sidebar["entries"][0]["entry_id"] == "administrative_arrangements"
    assert auxiliary_sidebar["entries"][0]["title"] == "行政安排"
    assert auxiliary_sidebar["entries"][0]["kind"] == "marked_subtitles"
    assert auxiliary_sidebar["entries"][0]["items"] == [
        {
            "subtitle_id": "sub_admin_001",
            "period_id": "period_001",
            "period_title": "示例 Period",
            "start_ts": 24.0,
            "end_ts": 36.0,
            "text": "下节课请带上作业。",
            "marker": "administrative",
            "source_chunk_id": "chunk_admin_001",
            "source_chunk_summary": "下节课请带上作业。",
        }
    ]


def test_get_viewer_material_keeps_auxiliary_sidebar_empty_without_administrative_chunks(
    tmp_path: Path,
) -> None:
    """没有行政字幕时 viewer 仍应返回空的附加内容入口。"""

    _write_sample_material(tmp_path)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    auxiliary_sidebar = response.json()["auxiliary_sidebar"]
    assert auxiliary_sidebar["entries"][0]["items"] == []


def test_get_viewer_material_allows_auxiliary_sidebar_without_explanation_layer(
    tmp_path: Path,
) -> None:
    """历史材料缺少原始资料解释层时，不应因为行政字幕而报错。"""

    _write_sample_material(
        tmp_path,
        include_administrative_chunk=True,
        include_explanation_layer=False,
    )
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    auxiliary_sidebar = response.json()["auxiliary_sidebar"]
    assert auxiliary_sidebar["entries"][0]["items"] == []


def test_get_viewer_material_allows_historical_section_without_source_range(
    tmp_path: Path,
) -> None:
    """历史 section 缺少来源范围时 viewer 应返回兼容空列表。"""

    _write_sample_material(tmp_path, include_section_source_range=False)
    client = TestClient(create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path))

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    section = response.json()["periods"][0]["sections"][0]
    assert section["source_subtitle_ids"] == []
    assert section["source_slide_ids"] == []
    assert section["section_subtitles"] == []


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
    explanation = citation_source["source_subtitles"][0]["explanation"]
    assert explanation.startswith("\\[\n\\dot{\\mathbf{u}}_r = \\dot")
    assert explanation.endswith("\n\\]")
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


def test_get_asset_serves_cache_file_when_cache_dir_is_symlink(tmp_path: Path) -> None:
    """资源接口应允许访问项目根目录下符号链接缓存目录里的文件。"""

    external_cache_dir = tmp_path / "external-cache"
    external_cache_dir.mkdir()
    project_root = tmp_path / "project"
    project_root.mkdir()
    (project_root / ".cache").symlink_to(external_cache_dir, target_is_directory=True)
    _write_sample_material(project_root, include_slide_image_asset=False)
    image_path = external_cache_dir / "courses" / "demo" / "understanding" / "slide_0022.png"
    image_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"fake-symlink-cache-image")
    client = TestClient(
        create_webapp(artifacts_dir=project_root / "artifacts", project_root=project_root)
    )

    response = client.get(
        "/api/assets",
        params={"path": ".cache/courses/demo/understanding/slide_0022.png"},
    )

    assert response.status_code == 200
    assert response.content == b"fake-symlink-cache-image"


def test_get_asset_rejects_path_traversal_through_symlink_cache_dir(tmp_path: Path) -> None:
    """资源接口不应因为缓存目录是符号链接而允许路径穿越到任意文件。"""

    external_cache_dir = tmp_path / "external-cache"
    external_cache_dir.mkdir()
    project_root = tmp_path / "project"
    project_root.mkdir()
    (project_root / ".cache").symlink_to(external_cache_dir, target_is_directory=True)
    _write_sample_material(project_root, include_slide_image_asset=False)
    outside_file = tmp_path / "secret.txt"
    outside_file.write_text("secret", encoding="utf-8")
    client = TestClient(
        create_webapp(artifacts_dir=project_root / "artifacts", project_root=project_root)
    )

    response = client.get(
        "/api/assets",
        params={"path": ".cache/../secret.txt"},
    )

    assert response.status_code == 400


def _build_question_service(tmp_path: Path) -> LearnerProfileService:
    """构造 webapp API 测试用画像服务。"""

    material_service = create_webapp(
        artifacts_dir=tmp_path / "artifacts",
        project_root=tmp_path,
    ).state.material_service

    def _answer(record, snapshot, conversation_detail):
        """返回固定问题解答。"""

        return f"回答：{record.question_text}"

    def _analysis(record, snapshot):
        """返回固定问题分析。"""

        return QuestionAnalysis(
            question_id=record.question_id,
            profile_scope_id=record.profile_scope_id,
            material_key=record.material_key,
            material_id=record.material_id,
            status="completed",
            involved_knowledge_points=["自由度"],
            possible_blockers=["可能不知道独立变量。"],
            missing_knowledge=["变量独立性"],
            suggested_direction="先给例子。",
            summary="用户可能卡在自由度定义。",
        )

    def _profile(analyses):
        """返回固定画像摘要。"""

        return "当前用户可能需要更多自由度例子。"

    def _drawing_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """返回固定绘图解释结果，避免 API 测试依赖真实模型。"""

        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"fake-drawing-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="gpt-image-2",
        )

    return LearnerProfileService(
        material_service=material_service,
        storage=SystemBFileStorage(tmp_path / "artifacts" / "system_b"),
        answer_generator=_answer,
        analysis_generator=_analysis,
        profile_generator=_profile,
        drawing_explanation_provider=_drawing_provider,
    )


def test_submit_question_returns_answer_without_profile_and_updates_profile(
    tmp_path: Path,
) -> None:
    """提交问题接口应同步返回解答且不返回画像，画像由后台任务更新。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    response = client.post(
        "/api/questions",
        json={
            "material_key": "sample_course",
            "question_text": "什么是自由度？",
            "anchor": {
                "anchor_type": "fragment",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
                "cite_id": "F0001",
            },
            "selected_text": "自由度",
            "context_excerpt": "这里在解释自由度。",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["conversation_id"]
    assert payload["question_id"]
    assert payload["answer"]["status"] == "answered"
    assert payload["answer"]["content"] == "回答：什么是自由度？"
    assert "profile" not in payload
    assert service.storage.get_question(payload["question_id"]) is not None

    profile_response = client.get("/api/materials/sample_course/learner-profile")
    assert profile_response.status_code == 200
    profile_payload = profile_response.json()
    assert profile_payload["summary"] == "当前用户可能需要更多自由度例子。"
    assert profile_payload["evidence_question_ids"] == [payload["question_id"]]


def test_submit_question_creates_new_threads_and_lists_course_conversations(
    tmp_path: Path,
) -> None:
    """同一 section 默认创建新线程，课程级列表应返回当前材料版本的全部会话。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    first = client.post(
        "/api/questions",
        json={
            "material_key": "sample_course",
            "question_text": "第一问是什么？",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    )
    second = client.post(
        "/api/questions",
        json={
            "material_key": "sample_course",
            "question_text": "第二问继续追问。",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["conversation_id"] != first.json()["conversation_id"]

    conversations_response = client.get(
        "/api/materials/sample_course/question-conversations"
    )
    assert conversations_response.status_code == 200
    conversations_payload = conversations_response.json()
    assert [item["conversation_id"] for item in conversations_payload["items"]] == [
        second.json()["conversation_id"],
        first.json()["conversation_id"],
    ]
    assert conversations_payload["items"][0]["message_count"] == 2
    assert conversations_payload["items"][0]["preview_text"] == "第二问继续追问。"
    assert conversations_payload["items"][0]["anchor"]["section_id"] == "section_period_001_001"

    detail_response = client.get(
        f"/api/question-conversations/{first.json()['conversation_id']}"
    )
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert [message["role"] for message in detail_payload["messages"]] == [
        "user",
        "assistant",
    ]
    assert detail_payload["messages"][0]["content"] == "第一问是什么？"


def test_submit_question_appends_only_with_explicit_conversation_id(
    tmp_path: Path,
) -> None:
    """继续追问必须显式携带 conversation_id，接口才会追加到旧线程。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    first = client.post(
        "/api/questions",
        json={
            "material_key": "sample_course",
            "question_text": "第一问是什么？",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    )
    second = client.post(
        "/api/questions",
        json={
            "material_key": "sample_course",
            "question_text": "继续解释。",
            "conversation_id": first.json()["conversation_id"],
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    )

    assert second.status_code == 200
    assert second.json()["conversation_id"] == first.json()["conversation_id"]
    detail_response = client.get(
        f"/api/question-conversations/{first.json()['conversation_id']}"
    )
    assert [message["role"] for message in detail_response.json()["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]


def test_stream_question_chat_returns_sse_and_persists_history(tmp_path: Path) -> None:
    """流式提问接口应返回 SSE 片段，并复用后端会话历史持久化。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    with client.stream(
        "POST",
        "/api/question-chat/stream",
        json={
            "material_key": "sample_course",
            "question_text": "第一问是什么？",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    ) as response:
        body = response.read().decode("utf-8")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'data:{"type":"delta"' in body
    assert "回答：第一问是什么？" in body
    assert '"type":"done"' in body
    conversation_id = service.list_material_conversations(material_key="sample_course")[
        0
    ].conversation_id
    detail = service.get_conversation_detail(conversation_id)
    assert detail is not None
    assert [message.role for message in detail.messages] == ["user", "assistant"]
    assert detail.messages[1].content == "回答：第一问是什么？"


def test_stream_question_chat_reuses_existing_conversation_id(tmp_path: Path) -> None:
    """流式提问接口应在追加提问时复用既有 conversation_id。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    first = client.post(
        "/api/questions",
        json={
            "material_key": "sample_course",
            "question_text": "第一问是什么？",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    )
    assert first.status_code == 200

    with client.stream(
        "POST",
        "/api/question-chat/stream",
        json={
            "material_key": "sample_course",
            "question_text": "继续问一个例子。",
            "conversation_id": first.json()["conversation_id"],
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    ) as response:
        body = response.read().decode("utf-8")

    assert response.status_code == 200
    assert body.count('data:{"type":"delta"') >= 1
    assert 'data:{"type":"done"' in body
    detail = service.get_conversation_detail(first.json()["conversation_id"])
    assert detail is not None
    assert [message.role for message in detail.messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]


def test_get_section_question_conversation_returns_null_when_missing(tmp_path: Path) -> None:
    """section 尚未有会话时，历史读取接口应返回空结果。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    response = client.get(
        "/api/materials/sample_course/sections/section_period_001_001/question-conversation"
    )

    assert response.status_code == 200
    assert response.json() is None


def test_get_learner_profile_returns_empty_payload_when_profile_missing(tmp_path: Path) -> None:
    """当前材料版本还没有画像时，读取接口应返回空画像响应而不是报错。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    response = client.get("/api/materials/sample_course/learner-profile")

    assert response.status_code == 200
    assert response.json()["summary"] is None
    assert response.json()["evidence_question_ids"] == []


def test_system_b_does_not_register_direct_http_routes(tmp_path: Path) -> None:
    """system_b 不应直接向前端暴露 HTTP 路由。"""

    _write_sample_material(tmp_path)
    app = create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path)

    paths = {route.path for route in app.routes}

    assert "/api/questions" in paths
    assert not any(path.startswith("/system_b") for path in paths)


def test_default_system_b_service_receives_webapp_settings(tmp_path: Path) -> None:
    """默认 system_b 服务应复用 webapp 启动时解析的 LLM 配置。"""

    _write_sample_material(tmp_path)
    settings = AppSettings(llm_model="test-model", _env_file=None)

    app = create_webapp(
        artifacts_dir=tmp_path / "artifacts",
        project_root=tmp_path,
        settings=settings,
    )

    assert app.state.learner_profile_service.settings is settings


def test_default_system_b_service_uses_course_partition_storage(tmp_path: Path) -> None:
    """默认 system_b 服务应按注册表 system_b_path 写入课程分片目录。"""

    _write_sample_material(tmp_path)
    app = create_webapp(artifacts_dir=tmp_path / "artifacts", project_root=tmp_path)
    profile = LearnerProfile(
        profile_id="profile_sample",
        profile_scope_id="course_category:sample",
        course_category="sample",
        summary="样例画像。",
        evidence_question_ids=["q1"],
    )

    app.state.learner_profile_service.storage.save_profile(profile)

    assert (tmp_path / "artifacts" / "system_b" / "sample" / "profiles.json").is_file()
    assert not (tmp_path / "artifacts" / "system_b" / "profiles.json").exists()


def test_post_manual_strategy_invocation_returns_success_payload(tmp_path: Path) -> None:
    """主动调用策略接口成功时应返回稳定 payload，并附带 cache_hit 信息。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )
    material = client.get("/api/materials/sample_course").json()

    response = client.post(
        "/api/manual-strategy-invocations",
        json={
            "material_key": "sample_course",
            "material_fingerprint": material["material_fingerprint"],
            "strategy_name": "drawing_explanation",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
            "selected_text": "测试正文",
            "drawing_instructions": "强调概念关系",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["strategy_name"] == "drawing_explanation"
    assert payload["cache_hit"] is False
    assert payload["result"]["kind"] == "drawing_explanation"
    assert payload["result"]["image_url"].startswith("/api/assets?path=")
    assert payload["result"]["drawing_instructions"] == "强调概念关系"


def test_post_manual_strategy_invocation_rejects_unsupported_strategy(tmp_path: Path) -> None:
    """第一版接口只允许 `drawing_explanation`。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )
    material = client.get("/api/materials/sample_course").json()

    response = client.post(
        "/api/manual-strategy-invocations",
        json={
            "material_key": "sample_course",
            "material_fingerprint": material["material_fingerprint"],
            "strategy_name": "unsupported_strategy",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "unsupported_strategy"


def test_post_manual_strategy_invocation_rejects_invalid_anchor(tmp_path: Path) -> None:
    """锚点无法解析时不应调用模型。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )
    material = client.get("/api/materials/sample_course").json()

    response = client.post(
        "/api/manual-strategy-invocations",
        json={
            "material_key": "sample_course",
            "material_fingerprint": material["material_fingerprint"],
            "strategy_name": "drawing_explanation",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "missing_section",
            },
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "invalid_anchor"


def test_post_manual_strategy_invocation_rejects_stale_material_fingerprint(
    tmp_path: Path,
) -> None:
    """前端传来的材料指纹过期时，应返回稳定 stale_context 错误。"""

    _write_sample_material(tmp_path)
    service = _build_question_service(tmp_path)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            learner_profile_service=service,
        )
    )

    response = client.post(
        "/api/manual-strategy-invocations",
        json={
            "material_key": "sample_course",
            "material_fingerprint": "stale_fingerprint",
            "strategy_name": "drawing_explanation",
            "anchor": {
                "anchor_type": "section",
                "period_id": "period_001",
                "section_id": "section_period_001_001",
            },
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"]["error_code"] == "stale_context"
