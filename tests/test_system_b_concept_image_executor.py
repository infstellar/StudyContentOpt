"""System B 自动概念图 executor 测试模块。

作用：
    验证 `draw_concept_image` action 的 target 校验、图片落盘、Markdown patch 构造、
    action hash 幂等和自动/手动绘图路径隔离。

调用场景：
    修改 System B 自动解释图 executor 或图片 provider 适配时运行。
"""

from __future__ import annotations

from pathlib import Path

from study_content_opt.domain.models import Period
from study_content_opt.material_editing import MaterialLinePatchService
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    ContentCore,
    LearningMaterial,
    StrategyPlan,
)
from study_content_opt.system_b.concept_image_executor import (
    execute_draw_concept_image_actions,
)
from study_content_opt.system_b.concept_image_planner import (
    DrawConceptImageAction,
    SystemBConceptImageEnrichmentPlan,
)
from study_content_opt.system_b.material_enrichment import compute_base_material_fingerprint
from study_content_opt.system_b.models import (
    DrawingExplanationPayload,
    SystemBMaterialEnrichmentOverlay,
)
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
                    teaching_goal="验证自动概念图 executor",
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
                content="A\n自由度表示独立变量个数。",
                fused=False,
            )
        ],
    )


def _action(caption: str = "自由度概念图") -> DrawConceptImageAction:
    """构造合法 draw action。"""

    return DrawConceptImageAction.model_validate(
        {
            "tool_name": "draw_concept_image",
            "op": "insert_after",
            "target": {
                "period_id": "period_001",
                "section_id": "section_001",
                "start_line": 2,
                "end_line": 2,
            },
            "match_text": "自由度表示独立变量个数。",
            "reason": "这一行适合用图解释。",
            "drawing_prompt": "画一张中文概念图，说明自由度与独立变量。",
            "caption": caption,
            "learning_purpose": "帮助建立结构化理解。",
            "context_summary": "当前 section 正在解释自由度。",
        }
    )


def test_draw_concept_image_executor_writes_material_level_asset_and_overlay_patch(
    tmp_path: Path,
) -> None:
    """executor 应把图片写入材料级 System B 目录，并追加 Markdown overlay patch。"""

    material = _build_material()
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    provider_calls: list[str] = []

    def _fake_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """模拟图片 provider，写入自动概念图目录。"""

        provider_calls.append(prompt)
        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"concept-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="fake-image-model",
        )

    result = execute_draw_concept_image_actions(
        material_key="sample_course",
        effective_material=material,
        base_material_fingerprint=compute_base_material_fingerprint(material),
        plan=SystemBConceptImageEnrichmentPlan(actions=[_action()]),
        storage=storage,
        project_root=tmp_path,
        provider=_fake_provider,
        settings=None,
    )

    assert len(provider_calls) == 1
    overlay = storage.get_material_enrichment_overlay("sample_course")
    assert overlay is not None
    assert len(overlay.line_patches) == 1
    patch = overlay.line_patches[0]
    assert patch.patch_id.startswith("sysb_")
    assert patch.payload.kind == "markdown"
    assert "![自由度概念图](/api/assets?path=artifacts/system_b/sample/lesson_001/" in (
        patch.payload.content or ""
    )
    assert overlay.generated_assets[0].relative_path.startswith(
        "sample/lesson_001/generated_images/"
    )
    assert overlay.generated_assets[0].image_url.startswith("/api/assets?path=")
    assert overlay.tool_runs[0].status == "succeeded"
    assert result.added_patch_ids == [patch.patch_id]
    assert (tmp_path / "artifacts" / "system_b" / "sample" / "lesson_001" / "generated_images").is_dir()
    assert not (
        tmp_path / "artifacts" / "system_b" / "sample_course" / "drawing_explanations"
    ).exists()


def test_draw_concept_image_executor_skips_existing_action_hash(tmp_path: Path) -> None:
    """同一 action hash 已成功时，executor 不应重复调用 provider 或追加 patch。"""

    material = _build_material()
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    provider_calls = {"count": 0}

    def _fake_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """模拟图片 provider 并记录调用次数。"""

        provider_calls["count"] += 1
        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"concept-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="fake-image-model",
        )

    kwargs = {
        "material_key": "sample_course",
        "effective_material": material,
        "base_material_fingerprint": compute_base_material_fingerprint(material),
        "plan": SystemBConceptImageEnrichmentPlan(actions=[_action()]),
        "storage": storage,
        "project_root": tmp_path,
        "provider": _fake_provider,
        "settings": None,
    }

    first = execute_draw_concept_image_actions(**kwargs)
    second = execute_draw_concept_image_actions(**kwargs)

    overlay = storage.get_material_enrichment_overlay("sample_course")
    assert overlay is not None
    assert provider_calls["count"] == 1
    assert len(overlay.line_patches) == 1
    assert first.added_patch_ids
    assert second.added_patch_ids == []
    assert second.skipped_action_hashes == [overlay.tool_runs[0].action_hash]


def test_draw_concept_image_executor_skips_duplicate_action_hash_in_same_plan(
    tmp_path: Path,
) -> None:
    """同一轮 plan 内重复 action hash 也不应重复调用 provider 或追加 patch。"""

    material = _build_material()
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    provider_calls = {"count": 0}

    def _fake_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """模拟图片 provider 并记录同轮调用次数。"""

        provider_calls["count"] += 1
        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"concept-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="fake-image-model",
        )

    result = execute_draw_concept_image_actions(
        material_key="sample_course",
        effective_material=material,
        base_material_fingerprint=compute_base_material_fingerprint(material),
        plan=SystemBConceptImageEnrichmentPlan(actions=[_action(), _action()]),
        storage=storage,
        project_root=tmp_path,
        provider=_fake_provider,
        settings=None,
    )

    overlay = storage.get_material_enrichment_overlay("sample_course")
    assert overlay is not None
    assert provider_calls["count"] == 1
    assert len(overlay.line_patches) == 1
    assert result.added_patch_ids == [overlay.line_patches[0].patch_id]
    assert result.skipped_action_hashes == [overlay.tool_runs[0].action_hash]


def test_draw_concept_image_executor_records_diagnostic_for_match_drift(
    tmp_path: Path,
) -> None:
    """match_text 与 latest projection 不一致时，应记录诊断且不调用 provider。"""

    material = _build_material()
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    calls = {"count": 0}
    bad_action = _action().model_copy(update={"match_text": "模型摘抄错了"})

    def _fake_provider(**kwargs):
        """不应被调用的 provider。"""

        calls["count"] += 1
        raise AssertionError("provider should not be called")

    result = execute_draw_concept_image_actions(
        material_key="sample_course",
        effective_material=material,
        base_material_fingerprint=compute_base_material_fingerprint(material),
        plan=SystemBConceptImageEnrichmentPlan(actions=[bad_action]),
        storage=storage,
        project_root=tmp_path,
        provider=_fake_provider,
        settings=None,
    )

    overlay = storage.get_material_enrichment_overlay("sample_course")
    assert overlay is not None
    assert calls["count"] == 0
    assert result.added_patch_ids == []
    assert [issue.code for issue in overlay.validation_issues] == ["match_text_mismatch"]
    issue = overlay.validation_issues[0]
    assert issue.material_key == "sample_course"
    assert issue.period_id == "period_001"
    assert issue.section_id == "section_001"
    assert issue.tool_name == "draw_concept_image"
    assert issue.action_hash


def test_draw_concept_image_executor_accepts_unique_match_fragment(
    tmp_path: Path,
) -> None:
    """executor 应接受目标行中的唯一片段，以复用共享 line patch 锚点语义。"""

    material = _build_material()
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )
    fragment_action = _action().model_copy(update={"match_text": "独立变量"})
    provider_calls = {"count": 0}

    def _fake_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """模拟图片 provider，并确认唯一片段不会在上层校验被拦截。"""

        provider_calls["count"] += 1
        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"concept-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="fake-image-model",
        )

    result = execute_draw_concept_image_actions(
        material_key="sample_course",
        effective_material=material,
        base_material_fingerprint=compute_base_material_fingerprint(material),
        plan=SystemBConceptImageEnrichmentPlan(actions=[fragment_action]),
        storage=storage,
        project_root=tmp_path,
        provider=_fake_provider,
        settings=None,
    )

    overlay = storage.get_material_enrichment_overlay("sample_course")
    assert overlay is not None
    assert provider_calls["count"] == 1
    assert result.added_patch_ids == [overlay.line_patches[0].patch_id]
    assert overlay.validation_issues == []


def test_draw_concept_image_executor_applies_multiple_actions_as_one_ordered_batch(
    tmp_path: Path,
) -> None:
    """同一轮多个 draw action 应按 planner 顺序形成一个 sysb batch。"""

    material = _build_material()
    storage = SystemBFileStorage(
        tmp_path / "artifacts" / "system_b",
        system_b_material_path_resolver=lambda material_key: "sample/lesson_001",
    )

    def _fake_provider(*, settings, prompt, output_dir, output_stem, asset_url_builder):
        """模拟图片 provider。"""

        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{output_stem}.png"
        artifact_path.write_bytes(b"concept-image")
        return DrawingExplanationPayload.build_generated_artifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name="fake-image-model",
        )

    result = execute_draw_concept_image_actions(
        material_key="sample_course",
        effective_material=material,
        base_material_fingerprint=compute_base_material_fingerprint(material),
        plan=SystemBConceptImageEnrichmentPlan(
            actions=[_action("第一张概念图"), _action("第二张概念图")]
        ),
        storage=storage,
        project_root=tmp_path,
        provider=_fake_provider,
        settings=None,
    )

    overlay = storage.get_material_enrichment_overlay("sample_course")
    assert overlay is not None
    assert len(overlay.line_patches) == 2
    assert len({patch.batch_id for patch in overlay.line_patches}) == 1
    assert [patch.patch_sequence for patch in overlay.line_patches] == [1, 2]
    assert [tool_run.patch_ids for tool_run in overlay.tool_runs] == [
        [overlay.line_patches[0].patch_id],
        [overlay.line_patches[1].patch_id],
    ]
    projection = MaterialLinePatchService().rebuild_latest_projection(
        material.model_copy(update={"line_patches": overlay.line_patches})
    )
    assert projection.sections[0].content.endswith(
        "![第一张概念图]("
        + overlay.generated_assets[0].image_url
        + ")\n\n*第一张概念图*\n![第二张概念图]("
        + overlay.generated_assets[1].image_url
        + ")\n\n*第二张概念图*"
    )
    assert result.added_patch_ids == [patch.patch_id for patch in overlay.line_patches]
