"""共享材料编辑服务测试模块。

作用：
    验证 line patch 基础服务的快照、补丁、版本、重建和共享边界契约。

调用场景：
    修改 `study_content_opt.material_editing` 后通过 pytest 运行本文件做回归验证。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from study_content_opt.domain.models import Period
from study_content_opt.material_editing import (
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRequest,
    LinePatchTarget,
    MaterialLinePatchConflictError,
    MaterialLinePatchService,
)
from study_content_opt.system_a.graphs.assembly.models import (
    ComposedSection,
    ContentCore,
    LearningMaterial,
    StrategyPlan,
)


def _build_material(content: str = "第一行\n\n第三行") -> LearningMaterial:
    """构造带单个 section 的最小学习材料。"""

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
                    teaching_goal="验证 line patch",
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
                content=content,
                fused=False,
            )
        ],
    )


def _request(
    *,
    op: str,
    start_line: int,
    end_line: int,
    match_text: str,
    content: str | None = None,
) -> LinePatchRequest:
    """构造测试用 patch 请求。"""

    return LinePatchRequest(
        op=op,
        target=LinePatchTarget(
            period_id="period_001",
            section_id="section_001",
            start_line=start_line,
            end_line=end_line,
        ),
        match=LinePatchMatch(text=match_text),
        payload=LinePatchPayload(kind="text", content=content),
    )


def test_line_snapshot_preserves_empty_lines_and_numbers() -> None:
    """line snapshot 应保留空行并生成连续行号。"""

    material = _build_material()
    projection = MaterialLinePatchService().build_latest_projection(material)

    section = projection.sections[0]
    assert [line.line_id for line in section.line_snapshots] == ["L001", "L002", "L003"]
    assert [line.text for line in section.line_snapshots] == ["第一行", "", "第三行"]


def test_patch_batch_applies_insert_replace_and_delete_without_mutating_source() -> None:
    """批次应基于同一 base snapshot 支持插入、替换和删除。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB\nC\nD")
    base_version = service.build_latest_projection(material).version
    batch = service.build_patch_batch(
        material=material,
        base_version=base_version,
        batch_sequence=1,
        requests=[
            _request(op="insert_after", start_line=1, end_line=1, match_text="A", content="A.5"),
            _request(op="replace_line", start_line=2, end_line=2, match_text="B", content="B2"),
            _request(op="delete_range", start_line=3, end_line=3, match_text="C"),
        ],
    )

    updated_material, projection = service.apply_patch_batch(material, batch)

    assert material.sections[0].content == "A\nB\nC\nD"
    assert projection.sections[0].content == "A\nA.5\nB2\nD"
    assert updated_material.sections[0].content == "A\nB\nC\nD"
    assert len(updated_material.line_patches) == 3


def test_patch_batch_uses_base_snapshot_coordinates_for_multiple_inserts() -> None:
    """同一批次内的多个插入应全部以 base snapshot 行号定位。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB\nC\nD")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="insert_after", start_line=2, end_line=2, match_text="B", content="B.5"),
            _request(op="insert_after", start_line=4, end_line=4, match_text="D", content="D.5"),
        ],
    )

    _updated_material, projection = service.apply_patch_batch(material, batch)

    assert projection.sections[0].content == "A\nB\nB.5\nC\nD\nD.5"


def test_patch_batch_preserves_insert_order_around_same_base_line() -> None:
    """同一 base 行前后的多个插入应按 patch_sequence 稳定排序。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="insert_before", start_line=2, end_line=2, match_text="B", content="before-1"),
            _request(op="insert_before", start_line=2, end_line=2, match_text="B", content="before-2"),
            _request(op="insert_after", start_line=2, end_line=2, match_text="B", content="after-1"),
            _request(op="insert_after", start_line=2, end_line=2, match_text="B", content="after-2"),
        ],
    )

    _updated_material, projection = service.apply_patch_batch(material, batch)

    assert projection.sections[0].content == "A\nbefore-1\nbefore-2\nB\nafter-1\nafter-2"


def test_patch_conflict_rejects_entire_batch() -> None:
    """任一 patch 冲突时整批应失败且不产生部分写入。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="insert_after", start_line=1, end_line=1, match_text="A", content="A.5"),
            _request(op="replace_line", start_line=2, end_line=2, match_text="not-B", content="B2"),
        ],
    )

    with pytest.raises(MaterialLinePatchConflictError):
        service.apply_patch_batch(material, batch)

    assert material.line_patches == []
    assert service.build_latest_projection(material).sections[0].content == "A\nB"


def test_patch_match_accepts_unique_fragment_in_target_line() -> None:
    """目标行内唯一片段应可作为 match.text，降低 LLM 锚点复制整行的脆弱性。"""

    service = MaterialLinePatchService()
    material = _build_material("开头。关键句。后续解释很长。")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(
                op="insert_after",
                start_line=1,
                end_line=1,
                match_text="关键句。",
                content="插入内容",
            )
        ],
    )

    _updated_material, projection = service.apply_patch_batch(material, batch)

    assert projection.sections[0].content == "开头。关键句。后续解释很长。\n插入内容"


def test_patch_match_rejects_ambiguous_fragment_in_target_range() -> None:
    """目标范围内重复出现的片段应保持冲突，避免模糊锚点误通过。"""

    service = MaterialLinePatchService()
    material = _build_material("重复片段，然后再次出现重复片段。")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(
                op="insert_after",
                start_line=1,
                end_line=1,
                match_text="重复片段",
                content="插入内容",
            )
        ],
    )

    with pytest.raises(MaterialLinePatchConflictError):
        service.apply_patch_batch(material, batch)

    assert service.build_latest_projection(material).sections[0].content == (
        "重复片段，然后再次出现重复片段。"
    )


def test_patch_batch_rejects_overlapping_destructive_ranges() -> None:
    """同一批次内重叠的替换或删除区间应整批拒绝。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB\nC")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="replace_range", start_line=1, end_line=2, match_text="A\nB", content="AB"),
            _request(op="delete_range", start_line=2, end_line=3, match_text="B\nC"),
        ],
    )

    with pytest.raises(MaterialLinePatchConflictError):
        service.apply_patch_batch(material, batch)

    assert service.build_latest_projection(material).sections[0].content == "A\nB\nC"


def test_patch_batch_rejects_insert_into_deleted_range() -> None:
    """同一批次不得在被删除的 base 行前后插入内容。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB\nC")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="delete_range", start_line=2, end_line=2, match_text="B"),
            _request(op="insert_after", start_line=2, end_line=2, match_text="B", content="B.5"),
        ],
    )

    with pytest.raises(MaterialLinePatchConflictError):
        service.apply_patch_batch(material, batch)

    assert service.build_latest_projection(material).sections[0].content == "A\nB\nC"


def test_outdated_base_version_is_rejected() -> None:
    """服务必须拒绝基于过期版本生成的 patch batch。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB")
    first_batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="insert_after", start_line=1, end_line=1, match_text="A", content="A.5")
        ],
    )
    updated_material, _ = service.apply_patch_batch(material, first_batch)

    stale_batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(
                op="replace_line",
                start_line=2,
                end_line=2,
                match_text="B",
                content="B2",
            )
        ],
    )
    with pytest.raises(MaterialLinePatchConflictError):
        service.apply_patch_batch(updated_material, stale_batch)


def test_projection_rebuilds_from_persisted_patch_log() -> None:
    """重新加载材料后应按 base snapshot batch 语义重建 latest projection。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="insert_after", start_line=1, end_line=1, match_text="A", content="A.5"),
            _request(op="insert_after", start_line=2, end_line=2, match_text="B", content="B.5"),
        ],
    )
    updated_material, projection = service.apply_patch_batch(material, batch)
    reloaded_material = LearningMaterial.model_validate_json(
        updated_material.model_dump_json()
    )

    rebuilt_projection = MaterialLinePatchService().rebuild_latest_projection(reloaded_material)

    assert rebuilt_projection.version == projection.version
    assert rebuilt_projection.sections[0].content == "A\nA.5\nB\nB.5"


def test_historical_learning_material_without_line_patches_loads() -> None:
    """历史材料缺少 line_patches 字段时应按默认空列表加载。"""

    material = _build_material()
    raw_payload = material.model_dump(mode="json")
    raw_payload.pop("line_patches")

    loaded = LearningMaterial.model_validate(raw_payload)

    assert loaded.line_patches == []


def test_range_match_uses_joined_physical_lines() -> None:
    """range 操作的 match.text 应等于物理行按换行拼接的原文。"""

    service = MaterialLinePatchService()
    material = _build_material("A\nB\nC")
    batch = service.build_patch_batch(
        material=material,
        requests=[
            _request(op="replace_range", start_line=1, end_line=2, match_text="A\nB", content="AB")
        ],
    )

    _, projection = service.apply_patch_batch(material, batch)

    assert projection.sections[0].content == "AB\nC"


def test_material_editing_module_does_not_import_system_a_or_b() -> None:
    """共享模块不应依赖 System A 或 System B 内部模块。"""

    module_root = Path("src/study_content_opt/material_editing")
    for path in module_root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "study_content_opt.system_a" not in text
        assert "study_content_opt.system_b" not in text
