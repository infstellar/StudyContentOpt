"""System B 材料级 overlay 拼接测试模块。

作用：
    验证 System B material enrichment overlay 与稳定 learning_material.json 的统一读取、
    拼接顺序和 stale overlay 回退行为。

调用场景：
    调整 viewer、System B planner 或 overlay 存储逻辑时运行，确保它们共用同一世界模型。
"""

from __future__ import annotations

import json
from pathlib import Path

from study_content_opt.domain.models import Period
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
from study_content_opt.system_b.material_enrichment import (
    compute_base_material_fingerprint,
    load_effective_learning_material,
)
from study_content_opt.system_b.models import SystemBMaterialEnrichmentOverlay
from study_content_opt.system_b.storage import SystemBFileStorage


def _build_material() -> LearningMaterial:
    """构造测试用稳定学习材料。"""

    return LearningMaterial(
        material_id="material_test",
        title="测试材料",
        content_core=ContentCore(
            periods=[
                Period(
                    period_id="period_001",
                    start_ts=0.0,
                    end_ts=10.0,
                    title="测试 period",
                    teaching_goal="验证 overlay 拼接",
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
                content="A\nB",
                content_with_cite="A\nB[cite:F0001]",
                fused=False,
            )
        ],
    )


def _request(content: str, *, match_text: str = "B") -> LinePatchRequest:
    """构造测试用插入 patch 请求。"""

    return LinePatchRequest(
        op="insert_after",
        target=LinePatchTarget(
            period_id="period_001",
            section_id="section_001",
            start_line=2,
            end_line=2,
        ),
        match=LinePatchMatch(text=match_text),
        payload=LinePatchPayload(kind="markdown", content=content),
    )


def _write_material(path: Path, material: LearningMaterial) -> None:
    """写入测试用 learning_material.json。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(material.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def test_effective_material_loader_combines_base_and_overlay_patches_in_order(
    tmp_path: Path,
) -> None:
    """统一 loader 应按 base patches 在前、overlay patches 在后的顺序构造 projection。"""

    service = MaterialLinePatchService()
    base_material = _build_material()
    base_batch = service.build_patch_batch(
        material=base_material,
        batch_id="sysa_ppt_batch_0001",
        batch_sequence=1,
        requests=[_request("base-ppt")],
    )
    base_material_with_patch, _ = service.apply_patch_batch(base_material, base_batch)
    material_path = tmp_path / "artifacts" / "sample" / "lesson" / "learning_material.json"
    _write_material(material_path, base_material_with_patch)
    base_fingerprint = compute_base_material_fingerprint(base_material_with_patch)
    overlay_batch = MaterialLinePatchService().build_patch_batch(
        material=base_material_with_patch,
        batch_id="sysb_concept_image_batch_0001",
        batch_sequence=2,
        requests=[_request("overlay-concept", match_text="B")],
    )
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson",
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id="material_test",
            base_material_fingerprint=base_fingerprint,
            line_patches=list(overlay_batch.patches),
        )
    )

    effective = load_effective_learning_material(
        material_key="sample_course",
        material_path=material_path,
        storage=storage,
    )

    assert [patch.batch_id for patch in effective.material.line_patches] == [
        "sysa_ppt_batch_0001",
        "sysb_concept_image_batch_0001",
    ]
    assert effective.projection.sections[0].content == "A\nB\noverlay-concept\nbase-ppt"
    assert effective.overlay is not None
    assert effective.diagnostics == []


def test_effective_material_loader_falls_back_when_overlay_is_absent(tmp_path: Path) -> None:
    """overlay 缺失时统一 loader 应只返回稳定 learning_material projection。"""

    material = _build_material()
    material_path = tmp_path / "artifacts" / "sample" / "lesson" / "learning_material.json"
    _write_material(material_path, material)
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson",
    )

    effective = load_effective_learning_material(
        material_key="sample_course",
        material_path=material_path,
        storage=storage,
    )

    assert effective.overlay is None
    assert effective.material.line_patches == []
    assert effective.projection.sections[0].content == "A\nB"


def test_effective_material_loader_ignores_stale_overlay(tmp_path: Path) -> None:
    """base fingerprint 变化时 loader 应忽略 stale overlay 并记录 diagnostics。"""

    material = _build_material()
    material_path = tmp_path / "artifacts" / "sample" / "lesson" / "learning_material.json"
    _write_material(material_path, material)
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson",
    )
    stale_batch = MaterialLinePatchService().build_patch_batch(
        material=material,
        batch_id="sysb_concept_image_batch_0001",
        batch_sequence=1,
        requests=[_request("stale-overlay")],
    )
    storage.save_material_enrichment_overlay(
        SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id="material_test",
            base_material_fingerprint="stale_fingerprint",
            line_patches=list(stale_batch.patches),
        )
    )

    effective = load_effective_learning_material(
        material_key="sample_course",
        material_path=material_path,
        storage=storage,
    )

    assert effective.overlay is None
    assert effective.material.line_patches == []
    assert effective.projection.sections[0].content == "A\nB"
    assert [issue.code for issue in effective.diagnostics] == ["stale_base_fingerprint"]
