"""System B 自动概念图 enrichment service 测试模块。

作用：
    验证 enrichment service 复用 unified effective projection 构造 planner context，
    并把已有 PPT/图片摘要传给 planner provider。
"""

from __future__ import annotations

import json
from pathlib import Path

from study_content_opt.domain.models import Period
from study_content_opt.config import AppSettings
from study_content_opt.material_editing import (
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRequest,
    LinePatchTarget,
    MaterialLinePatchService,
)
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    ContentCore,
    LearningMaterial,
    StrategyPlan,
)
from study_content_opt.system_b.concept_image_planner import (
    SystemBConceptImageEnrichmentPlan,
)
from study_content_opt.system_b.concept_image_service import (
    SystemBConceptImageEnrichmentService,
)
from study_content_opt.system_b.material_enrichment import compute_base_material_fingerprint
from study_content_opt.system_b.models import SystemBMaterialEnrichmentOverlay
from study_content_opt.system_b.storage import SystemBFileStorage


def _build_material_with_ppt_patch() -> LearningMaterial:
    """构造含 System A PPT patch 的测试材料。"""

    material = LearningMaterial(
        material_id="material_test",
        title="测试材料",
        content_core=ContentCore(
            periods=[
                Period(
                    period_id="period_001",
                    start_ts=0.0,
                    end_ts=10.0,
                    title="自由度",
                    teaching_goal="理解自由度。",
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
                content="自由度表示独立变量个数。",
                fused=False,
            )
        ],
    )
    batch = MaterialLinePatchService().build_patch_batch(
        material=material,
        batch_id="sysa_ppt_batch_0001",
        batch_sequence=1,
        requests=[
            LinePatchRequest(
                op="insert_after",
                target=LinePatchTarget(
                    period_id="period_001",
                    section_id="section_001",
                    start_line=1,
                    end_line=1,
                ),
                match=LinePatchMatch(text="自由度表示独立变量个数。"),
                payload=LinePatchPayload(
                    kind="markdown",
                    content="![PPT 第 1 页](/api/assets?path=.cache/ppt.png)",
                ),
            )
        ],
    )
    updated, _projection = MaterialLinePatchService().apply_patch_batch(material, batch)
    return updated


def test_enrichment_service_planner_context_uses_effective_projection(
    tmp_path: Path,
) -> None:
    """service 应把 base patches 和 overlay patches 叠加后的 projection 传给 planner。"""

    material = _build_material_with_ppt_patch()
    material_path = tmp_path / "artifacts" / "sample" / "lesson" / "learning_material.json"
    material_path.parent.mkdir(parents=True, exist_ok=True)
    material_path.write_text(
        json.dumps(material.model_dump(mode="json"), ensure_ascii=False),
        encoding="utf-8",
    )
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson",
    )
    overlay_batch = MaterialLinePatchService().build_patch_batch(
        material=material,
        batch_id="sysb_existing_batch_0001",
        batch_sequence=2,
        requests=[
            LinePatchRequest(
                op="insert_after",
                target=LinePatchTarget(
                    period_id="period_001",
                    section_id="section_001",
                    start_line=1,
                    end_line=1,
                ),
                match=LinePatchMatch(text="自由度表示独立变量个数。"),
                payload=LinePatchPayload(kind="markdown", content="![已有概念图](url)"),
            )
        ],
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id="material_test",
            base_material_fingerprint=compute_base_material_fingerprint(material),
            line_patches=list(overlay_batch.patches),
        )
    )
    captured: dict[str, object] = {}

    def _planner_provider(*, context, prompt, **_kwargs):
        """捕获 service 传给 planner 的上下文和 prompt。"""

        captured["context"] = context
        captured["prompt"] = prompt
        return SystemBConceptImageEnrichmentPlan()

    service = SystemBConceptImageEnrichmentService(
        storage=storage,
        project_root=tmp_path,
        planner_provider=_planner_provider,
        image_provider=lambda **_kwargs: None,
    )

    service.enrich_material(material_key="sample_course", material_path=material_path)

    context = captured["context"]
    prompt = captured["prompt"]
    visible_lines = [line.text for line in context.effective_line_snapshot]
    assert "自由度表示独立变量个数。" in visible_lines
    assert "![已有概念图](url)" in visible_lines
    assert "![PPT 第 1 页](/api/assets?path=.cache/ppt.png)" in visible_lines
    assert "PPT" in context.existing_image_summary
    assert "System B overlay patches: 1" in context.existing_overlay_summary
    assert "draw_concept_image" in prompt


def test_default_enrichment_planner_invokes_structured_llm(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """默认 planner provider 应使用 system_b_concept_image_enrichment_planner operation。"""

    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson",
    )
    service = SystemBConceptImageEnrichmentService(
        storage=storage,
        project_root=tmp_path,
        settings=AppSettings(llm_model="test-model", _env_file=None),
    )
    captured: dict[str, object] = {}

    def _fake_invoke(**kwargs):
        """捕获 structured LLM 调用参数并返回空计划。"""

        captured.update(kwargs)
        return SystemBConceptImageEnrichmentPlan()

    monkeypatch.setattr(
        "study_content_opt.system_b.concept_image_service.invoke_structured_output_with_cache",
        _fake_invoke,
    )

    plan = service._default_planner_provider(
        prompt="planner prompt",
        context=None,
        effective_material=None,
        settings=service.settings,
    )

    assert plan.actions == []
    assert captured["operation_name"] == "system_b_concept_image_enrichment_planner"
    assert captured["schema"] is SystemBConceptImageEnrichmentPlan
    assert captured["invoke_input"] == "planner prompt"
